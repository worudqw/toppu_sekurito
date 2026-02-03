"""Price IO (LIVE) + provider fallback + returns utilities.

Release: v10.0.1 (2026-02-03)
Contract
--------
- Cockpit prices are **visual-only** (deltas / proximity scoring / alerts).
- Workbook remains the state machine; prices must never override workbook state.
- Do not invent prices. If a provider fails, surface it and degrade gracefully.

Providers
---------
Primary: yfinance (Yahoo)
Fallback: Stooq (daily close only; may be delayed)

Safety
------
- The fallback is best-effort and is **not** a guarantee of real-time quotes.
- If you need real-time intraday bars and yfinance is down, switch the cockpit
  interval to 1d and treat the view as "risk / proximity" rather than scalping.
"""

from __future__ import annotations

from datetime import datetime

import time as pytime
import urllib.error
import urllib.request
from io import StringIO
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
try:
    import streamlit as st  # type: ignore
except Exception:  # pragma: no cover
    st = None

# Optional convenience data source
try:
    import yfinance as yf
except Exception:  # pragma: no cover
    yf = None


# Streamlit-optional cache store (for CLI/QA)
_MEM_CACHE: Dict[str, object] = {}


def _get_cache_store(cache_key: str) -> Dict:
    if st is not None:
        try:
            return st.session_state.get(cache_key, {})
        except Exception:
            return {}
    return _MEM_CACHE.get(cache_key, {}) or {}


def _set_cache_store(cache_key: str, cache: Dict) -> None:
    if st is not None:
        try:
            st.session_state[cache_key] = cache
            return
        except Exception:
            pass
    _MEM_CACHE[cache_key] = cache


# =========================================================
# Provider: yfinance (Yahoo)
# =========================================================

def normalize_yf_download_to_long(df: pd.DataFrame, tickers: List[str]) -> pd.DataFrame:
    """Normalize yfinance.download output into long format.

    Expected output columns
    ----------------------
    - Date
    - Ticker
    - Close
    - Volume (optional; when present in yfinance output)

    This is split out so QA can unit-test the MultiIndex flattening behavior
    without hitting the network.
    """
    if df is None or len(df) == 0:
        raise RuntimeError("Empty yfinance DataFrame.")

    def _extract_multi(want: str) -> Optional[pd.DataFrame]:
        if not isinstance(df.columns, pd.MultiIndex):
            return None
        want_lc = str(want).lower()

        # Try case-insensitive match in either level
        for lvl in range(min(2, df.columns.nlevels)):
            vals = [str(x) for x in df.columns.get_level_values(lvl).unique()]
            mapping = {v.lower(): v for v in vals}
            if want_lc in mapping:
                key = mapping[want_lc]
                return df.xs(key, axis=1, level=lvl)

        return None

    # MultiIndex: (Ticker, Field) or (Field, Ticker)
    if isinstance(df.columns, pd.MultiIndex):
        close = None
        for want in ("Close", "Adj Close"):
            close = _extract_multi(want)
            if close is not None:
                break

        if close is None:
            raise RuntimeError("Could not locate a Close column in yfinance MultiIndex output.")

        vol = _extract_multi("Volume")  # optional

        close = close.copy()
        close.index = pd.to_datetime(close.index)

        tmp = close.reset_index()
        idx_col = tmp.columns[0]  # could be Date / Datetime / index
        tmp = tmp.rename(columns={idx_col: "Date"})
        long_close = tmp.melt(id_vars=["Date"], var_name="Ticker", value_name="Close")

        if vol is not None:
            vol = vol.copy()
            vol.index = pd.to_datetime(vol.index)
            tmpv = vol.reset_index()
            idx_col2 = tmpv.columns[0]
            tmpv = tmpv.rename(columns={idx_col2: "Date"})
            long_vol = tmpv.melt(id_vars=["Date"], var_name="Ticker", value_name="Volume")
            long = long_close.merge(long_vol, on=["Date", "Ticker"], how="left")
        else:
            long = long_close

        long["Ticker"] = long["Ticker"].astype(str).str.upper()
        long = long.dropna(subset=["Close"])
        if long.empty:
            raise RuntimeError("yfinance returned no usable Close values (all NaN).")
        return long

    # Single ticker: columns are typically OHLCV
    if "Close" in df.columns:
        close_series = df["Close"]
    elif "Adj Close" in df.columns:
        close_series = df["Adj Close"]
    else:
        # Last-resort: use the first numeric column
        close_series = df[df.columns[0]]

    if not tickers:
        raise RuntimeError("tickers list is empty (cannot label single-ticker output).")

    long = pd.DataFrame({"Date": pd.to_datetime(df.index), "Ticker": tickers[0], "Close": close_series.values})

    if "Volume" in df.columns:
        try:
            long["Volume"] = pd.to_numeric(df["Volume"].values, errors="coerce")
        except Exception:
            long["Volume"] = df["Volume"].values

    long["Ticker"] = long["Ticker"].astype(str).str.upper()
    long = long.dropna(subset=["Close"])
    if long.empty:
        raise RuntimeError("yfinance returned no usable Close values (all NaN).")
    return long


def _price_asof_and_age(price_long: pd.DataFrame) -> Tuple[Optional[pd.Timestamp], Optional[float]]:
    """Compute max bar timestamp and its age in minutes (best-effort).

    Notes
    -----
    yfinance can emit tz-aware bars (especially intraday). We normalize to UTC to
    avoid tz-aware vs tz-naive comparison errors and keep the age calculation stable.
    """
    try:
        if price_long is None or price_long.empty or "Date" not in price_long.columns:
            return None, None

        dt = pd.to_datetime(price_long["Date"], errors="coerce", utc=True)
        dt_max = dt.max()
        if pd.isna(dt_max):
            return None, None

        now = pd.Timestamp.utcnow().tz_localize("UTC")
        age_min = (now - dt_max).total_seconds() / 60.0
        return dt_max, float(age_min)
    except Exception:
        return None, None


def _format_age(age_min: Optional[float]) -> str:
    if age_min is None:
        return ""
    try:
        if age_min < 0:
            return "0m old"
        if age_min < 120:
            return f"{age_min:.0f}m old"
        hours = age_min / 60.0
        if hours < 48:
            return f"{hours:.1f}h old"
        days = hours / 24.0
        return f"{days:.1f}d old"
    except Exception:
        return ""


def summarize_price_freshness(price_long: pd.DataFrame) -> Tuple[str, str]:
    """Public helper: (as_of, age_str) for UI captions."""
    dt_max, age_min = _price_asof_and_age(price_long)
    as_of = str(dt_max) if dt_max is not None else "?"
    age = _format_age(age_min)
    return as_of, age


def fetch_prices_yf(tickers: List[str], period: str, interval: str) -> pd.DataFrame:
    """Fetch prices from yfinance and normalize into long format.

    Output columns: Date, Ticker, Close (+ optional Volume).
    """
    if yf is None:
        raise RuntimeError("yfinance is not available. Install requirements.txt (LIVE pricing requires it).")

    df = yf.download(
        tickers=tickers,
        period=period,
        interval=interval,
        auto_adjust=True,
        progress=False,
        group_by="ticker",
    )

    if df is None or len(df) == 0:
        raise RuntimeError("No price data returned. Check tickers/period/interval.")

    return normalize_yf_download_to_long(df, tickers)


def fetch_prices_yf_throttled(tickers: List[str], period: str, interval: str, ttl_s: int, *, cache_ns: str = "") -> pd.DataFrame:
    """Session-state cache wrapper to avoid re-hitting yfinance on every Streamlit rerun."""
    ttl_s = max(5, int(ttl_s))
    key = ("|".join(sorted([str(t).upper() for t in tickers])), str(period), str(interval), "yf")

    cache_key = "_price_cache" + (f"_{cache_ns}" if (cache_ns or "").strip() else "")
    cache = _get_cache_store(cache_key)
    cached = cache.get(key)

    now_ts = pytime.time()
    if cached and (now_ts - cached.get("ts", 0) < ttl_s):
        return cached["df"]

    df = fetch_prices_yf(tickers, period=period, interval=interval)
    cache[key] = {"ts": now_ts, "df": df}
    _set_cache_store(cache_key, cache)
    return df



def peek_prices_yf_cached(tickers: List[str], period: str, interval: str, *, cache_ns: str = "") -> Optional[pd.DataFrame]:
    """Return cached yfinance prices without fetching.

    This is used for "manual refresh" modes where we want one account panel to stay
    static even if another account is auto-refreshing (Streamlit reruns the whole app).

    Returns None if no cached frame exists for this key.
    """
    key = ("|".join(sorted([str(t).upper() for t in tickers])), str(period), str(interval), "yf")
    cache_key = "_price_cache" + (f"_{cache_ns}" if (cache_ns or "").strip() else "")
    cache = _get_cache_store(cache_key)
    cached = cache.get(key)
    if cached and isinstance(cached, dict) and cached.get("df") is not None:
        return cached["df"]
    return None



# =========================================================
# Provider: Stooq (daily close fallback)
# =========================================================

def _period_to_days(period: str) -> int:
    p = str(period or "").strip().lower()
    if p.endswith("d") and p[:-1].isdigit():
        return int(p[:-1]) + 2
    if p.endswith("mo") and p[:-2].isdigit():
        return int(p[:-2]) * 35
    if p.endswith("y") and p[:-1].isdigit():
        return int(p[:-1]) * 370
    # common tokens
    m = {
        "5d": 10,
        "1mo": 35,
        "3mo": 110,
        "6mo": 220,
        "1y": 370,
        "2y": 740,
    }
    return int(m.get(p, 220))


def _stooq_symbol(ticker: str) -> Optional[str]:
    """Best-effort mapping from common tickers to Stooq symbols."""
    t = str(ticker or "").strip().upper()
    if not t:
        return None

    # Stooq uses symbols without ^ prefix (best-effort)
    if t.startswith("^"):
        t = t[1:]

    # VIX special-case (commonly available as "vix")
    if t in {"VIX"}:
        return "vix"

    # Stooq uses '.' instead of '-' for share classes (e.g., BRK-B → BRK.B)
    t = t.replace("-", ".")

    # Default to US suffix
    return f"{t.lower()}.us"


def fetch_prices_stooq(tickers: List[str], period: str, interval: str) -> pd.DataFrame:
    """Fetch daily close bars from Stooq (fallback).

    Notes:
    - Stooq is used as a best-effort *fallback* when yfinance fails.
    - Stooq is primarily daily; intraday is not supported here.
    """
    interval_lc = str(interval or "").strip().lower()
    if not interval_lc.endswith("d"):
        raise RuntimeError("Stooq fallback only supports daily interval (1d).")

    days = _period_to_days(period)
    frames: List[pd.DataFrame] = []

    # Identify ourselves (some hosts block default Python user agents)
    headers = {"User-Agent": "Mozilla/5.0 (St0ckOS; cockpit price fallback)"}

    for t in (tickers or []):
        sym = _stooq_symbol(t)
        if not sym:
            continue
        url = f"https://stooq.com/q/d/l/?s={sym}&i=d"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
        except Exception:
            continue

        try:
            df = pd.read_csv(StringIO(raw))
        except Exception:
            continue

        if df is None or df.empty or "Date" not in df.columns:
            continue

        # Normalize
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
        if "Close" not in df.columns:
            # Some series may use different headers; skip
            continue

        df = df.dropna(subset=["Date", "Close"])
        if df.empty:
            continue

        # Keep only the requested trailing window
        try:
            df = df.sort_values("Date").tail(days)
        except Exception:
            df = df.tail(days)

        out = pd.DataFrame({
            "Date": df["Date"].values,
            "Ticker": str(t).upper().strip(),
            "Close": pd.to_numeric(df["Close"], errors="coerce"),
        })
        out = out.dropna(subset=["Close"])
        if not out.empty:
            frames.append(out)

    if not frames:
        raise RuntimeError("Stooq fallback returned no usable bars.")

    long = pd.concat(frames, ignore_index=True)
    long["Ticker"] = long["Ticker"].astype(str).str.upper()
    long["Date"] = pd.to_datetime(long["Date"])
    long = long.dropna(subset=["Date", "Close"])
    return long


# =========================================================
# Auto provider chooser (yfinance → fallback)
# =========================================================

def fetch_prices_auto(
    tickers: List[str],
    period: str,
    interval: str,
    *,
    allow_stooq_fallback: bool = True,
) -> Tuple[pd.DataFrame, str, str]:
    """Try yfinance first; if it fails, optionally fall back to Stooq (daily only).

    Returns
    -------
    (price_long, provider_id, provider_note)
    """
    # Primary: yfinance
    try:
        long = fetch_prices_yf(tickers, period=period, interval=interval)
        dt_max, age_min = _price_asof_and_age(long)
        age = _format_age(age_min)

        if dt_max is not None:
            as_of = str(dt_max)
            note = f"LIVE (yfinance • as of {as_of}" + (f" • {age}" if age else "") + ")"
        else:
            fetched = datetime.utcnow().isoformat(timespec="seconds") + "Z"
            note = f"LIVE (yfinance • fetched {fetched}" + (f" • {age}" if age else "") + ")"

        return long, "yfinance", note
    except Exception as e_yf:
        if not allow_stooq_fallback:
            raise

        # Fallback: Stooq only for daily
        try:
            long = fetch_prices_stooq(tickers, period=period, interval=interval)
            dt_max, age_min = _price_asof_and_age(long)
            as_of = str(pd.to_datetime(dt_max).date()) if dt_max is not None else "?"

            # For daily bars, express age in whole days when possible
            age_str = ""
            try:
                if dt_max is not None:
                    age_days = (pd.Timestamp.utcnow().date() - pd.to_datetime(dt_max).date()).days
                    if age_days >= 0:
                        age_str = f"{age_days}d old"
            except Exception:
                age_str = _format_age(age_min)

            note = "FALLBACK (stooq • daily close • as of " + str(as_of)
            if age_str:
                note += f" • {age_str}"
            note += ")"
            return long, "stooq", note
        except Exception:
            # Raise the original yfinance error for clarity (operator can retry)
            raise e_yf


def fetch_prices_auto_throttled(
    tickers: List[str],
    period: str,
    interval: str,
    ttl_s: int,
    *,
    cache_ns: str = "",
    allow_stooq_fallback: bool = True,
) -> Tuple[pd.DataFrame, str, str]:
    """Session-state cached fetch with provider fallback.

    Returns
    -------
    (price_long, provider_id, provider_note)
    """
    ttl_s = max(5, int(ttl_s))
    key = ("|".join(sorted([str(t).upper() for t in tickers])), str(period), str(interval), "auto")

    cache_key = "_price_cache" + (f"_{cache_ns}" if (cache_ns or "").strip() else "")
    cache = _get_cache_store(cache_key)
    cached = cache.get(key)

    now_ts = pytime.time()
    if cached and (now_ts - cached.get("ts", 0) < ttl_s):
        df = cached.get("df")
        provider = cached.get("provider", "?")

        # Recompute note from the cached frame so the UI stays correct even if code changed.
        note = cached.get("note", "") or ""
        try:
            dt_max, age_min = _price_asof_and_age(df)
            age = _format_age(age_min)

            if str(provider) == "yfinance":
                if dt_max is not None:
                    as_of = str(dt_max)
                    note = f"LIVE (yfinance • as of {as_of}" + (f" • {age}" if age else "") + ")"
                else:
                    fetched = datetime.utcnow().isoformat(timespec="seconds") + "Z"
                    note = f"LIVE (yfinance • fetched {fetched}" + (f" • {age}" if age else "") + ")"

            elif str(provider) == "stooq":
                as_of = str(pd.to_datetime(dt_max).date()) if dt_max is not None else "?"
                age_str = ""
                try:
                    if dt_max is not None:
                        age_days = (pd.Timestamp.utcnow().date() - pd.to_datetime(dt_max).date()).days
                        if age_days >= 0:
                            age_str = f"{age_days}d old"
                except Exception:
                    age_str = _format_age(age_min)

                if not age_str:
                    age_str = _format_age(age_min)

                note = "FALLBACK (stooq • daily close • as of " + str(as_of)
                if age_str:
                    note += f" • {age_str}"
                note += ")"
        except Exception:
            pass

        return df, provider, note

    df, provider, note = fetch_prices_auto(
        tickers,
        period=period,
        interval=interval,
        allow_stooq_fallback=allow_stooq_fallback,
    )

    cache[key] = {"ts": now_ts, "df": df, "provider": provider, "note": note}
    _set_cache_store(cache_key, cache)
    return df, provider, note


# =========================================================
# Analytics utilities
# =========================================================

def compute_returns(price_long: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    wide = price_long.pivot_table(index="Date", columns="Ticker", values="Close", aggfunc="last").sort_index()
    rets = wide.pct_change().dropna(how="all")
    return wide, rets
