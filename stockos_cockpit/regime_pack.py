"""Regime Context Pack (cockpit, advisory).

Release: v10.0.1 (2026-02-03)
Goal
----
Provide a deeper tape/regime read (cross-asset + participation) that can inform
profit-taking posture **without** changing the execution schema.

Hard rules
----------
- Advisory only: never mutates workbook or plan.
- Never invents prices.
- Never auto-generates pings.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


@dataclass
class RegimePackResult:
    as_of: str
    regime_label: str
    posture_label: str
    posture_notes: List[str]
    core_table: pd.DataFrame
    ratios_table: pd.DataFrame
    sectors_table: Optional[pd.DataFrame] = None
    debug: Optional[Dict] = None


def _wide_from_long(price_long: pd.DataFrame) -> pd.DataFrame:
    req = {"Date", "Ticker", "Close"}
    if price_long is None or price_long.empty or not req.issubset(set(price_long.columns)):
        return pd.DataFrame()
    df = price_long.copy()
    df["Date"] = pd.to_datetime(df["Date"])
    df["Ticker"] = df["Ticker"].astype(str).str.upper()
    wide = df.pivot_table(index="Date", columns="Ticker", values="Close", aggfunc="last").sort_index()
    return wide


def _last(series: pd.Series) -> float:
    s = series.dropna()
    if s.empty:
        return np.nan
    return float(s.iloc[-1])


def _pct_change(series: pd.Series, periods: int) -> float:
    s = series.dropna()
    if len(s) <= periods:
        return np.nan
    a = float(s.iloc[-1])
    b = float(s.iloc[-1 - periods])
    if b == 0:
        return np.nan
    return (a / b - 1.0) * 100.0


def _ma(series: pd.Series, window: int) -> float:
    s = series.dropna()
    if len(s) < window:
        return np.nan
    return float(s.rolling(window).mean().iloc[-1])


def _above_below(px: float, ma: float) -> str:
    if np.isnan(px) or np.isnan(ma):
        return "—"
    return "Above" if px > ma else "Below"


def _trend_stack(series: pd.Series) -> str:
    s = series.dropna()
    if len(s) < 220:
        return "—"
    last = float(s.iloc[-1])
    ma20 = float(s.rolling(20).mean().iloc[-1])
    ma50 = float(s.rolling(50).mean().iloc[-1])
    ma200 = float(s.rolling(200).mean().iloc[-1])

    parts = []
    parts.append("P>20" if last > ma20 else "P<20")
    parts.append("20>50" if ma20 > ma50 else "20<50")
    parts.append("50>200" if ma50 > ma200 else "50<200")
    return " / ".join(parts)


def _vix_bucket(vix_level: float) -> str:
    # Heuristic buckets (advisory only).
    if np.isnan(vix_level):
        return "—"
    if vix_level < 16:
        return "Low (heuristic)"
    if vix_level < 22:
        return "Normal (heuristic)"
    return "High (heuristic)"


def compute_regime_context_pack(
    price_long_daily: pd.DataFrame,
    include_sectors: bool = False,
    benchmark: str = "SPY",
) -> RegimePackResult:
    """Compute regime context pack from daily prices in long format.

    Parameters
    ----------
    price_long_daily:
        DataFrame with columns: Date, Ticker, Close (daily preferred).
    include_sectors:
        If True, compute sector participation table (requires XL* tickers).
    benchmark:
        Typically SPY.

    Returns
    -------
    RegimePackResult
    """
    wide = _wide_from_long(price_long_daily)
    if wide.empty:
        raise ValueError("Empty price data (regime pack requires Date/Ticker/Close).")

    as_of = str(pd.to_datetime(wide.index.max()).date())

    bench = str(benchmark).upper().strip() or "SPY"
    core_tickers = [
        bench,
        "QQQ",
        "IWM",
        "RSP",
        "^VIX",
        "TLT",
        "IEF",
        "HYG",
        "GLD",
        "USO",
    ]

    # Core table: last + returns + trend flags
    core_rows = []
    for t in core_tickers:
        if t not in wide.columns:
            continue
        s = wide[t]
        last = _last(s)
        r1 = _pct_change(s, 1)
        r5 = _pct_change(s, 5)
        r20 = _pct_change(s, 20)
        ma50 = _ma(s, 50)
        ma200 = _ma(s, 200)
        core_rows.append(
            {
                "Ticker": t,
                "Last": last,
                "1D %": r1,
                "5D %": r5,
                "20D %": r20,
                "Vs 50D": _above_below(last, ma50),
                "Vs 200D": _above_below(last, ma200),
                "Trend Stack": _trend_stack(s) if t in {bench, "QQQ", "IWM"} else "",
            }
        )

    core_df = pd.DataFrame(core_rows)
    if not core_df.empty:
        # formatting-friendly ordering
        col_order = ["Ticker", "Last", "1D %", "5D %", "20D %", "Vs 50D", "Vs 200D", "Trend Stack"]
        core_df = core_df[[c for c in col_order if c in core_df.columns]]

    # Ratios table
    ratios = [
        ("QQQ/SPY", "QQQ", bench),
        ("HYG/IEF", "HYG", "IEF"),
        ("RSP/SPY", "RSP", bench),
    ]
    ratio_rows = []
    for name, num, den in ratios:
        if num not in wide.columns or den not in wide.columns:
            continue
        ratio = (wide[num] / wide[den]).dropna()
        last = _last(ratio)
        chg20 = _pct_change(ratio, 20)
        ma50 = _ma(ratio, 50)
        ratio_rows.append(
            {
                "Ratio": name,
                "Last": last,
                "20D %": chg20,
                "Vs 50D": _above_below(last, ma50),
            }
        )
    ratios_df = pd.DataFrame(ratio_rows)

    # Sector participation (optional)
    sectors_df: Optional[pd.DataFrame] = None
    sector_participation_pct_50 = np.nan
    if include_sectors:
        sector_tickers = ["XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLU", "XLB", "XLRE"]
        rows = []
        above50 = 0
        above200 = 0
        n = 0
        for t in sector_tickers:
            if t not in wide.columns:
                continue
            s = wide[t]
            last = _last(s)
            ma50 = _ma(s, 50)
            ma200 = _ma(s, 200)
            vs50 = _above_below(last, ma50)
            vs200 = _above_below(last, ma200)
            rows.append(
                {
                    "Sector": t,
                    "Last": last,
                    "Vs 50D": vs50,
                    "Vs 200D": vs200,
                    "20D %": _pct_change(s, 20),
                }
            )
            n += 1
            if vs50 == "Above":
                above50 += 1
            if vs200 == "Above":
                above200 += 1

        if rows:
            sectors_df = pd.DataFrame(rows).sort_values(["Vs 50D", "20D %"], ascending=[False, False])
        if n > 0:
            sector_participation_pct_50 = (above50 / n) * 100.0

    # Regime classification (heuristic scorecard)
    def _is_above_50(ticker: str) -> bool:
        if ticker not in wide.columns:
            return False
        s = wide[ticker]
        last = _last(s)
        ma50 = _ma(s, 50)
        return bool((not np.isnan(last)) and (not np.isnan(ma50)) and last > ma50)

    score = 0.0

    # Trend (indices)
    score += 1.0 if _is_above_50(bench) else 0.0
    score += 1.0 if _is_above_50("QQQ") else 0.0
    score += 1.0 if _is_above_50("IWM") else 0.0

    # Risk appetite ratios
    def _ratio_above_50(num: str, den: str) -> bool:
        if num not in wide.columns or den not in wide.columns:
            return False
        ratio = (wide[num] / wide[den]).dropna()
        last = _last(ratio)
        ma50 = _ma(ratio, 50)
        return bool((not np.isnan(last)) and (not np.isnan(ma50)) and last > ma50)

    score += 1.0 if _ratio_above_50("QQQ", bench) else 0.0
    score += 1.0 if _ratio_above_50("HYG", "IEF") else 0.0
    score += 1.0 if _ratio_above_50("RSP", bench) else 0.0

    # Volatility penalty (VIX)
    vix_level = _last(wide["^VIX"]) if "^VIX" in wide.columns else np.nan
    vix_5d = _pct_change(wide["^VIX"], 5) if "^VIX" in wide.columns else np.nan
    if (not np.isnan(vix_level)) and vix_level >= 22:
        score -= 1.0
    if (not np.isnan(vix_5d)) and vix_5d >= 15:
        score -= 0.5

    # Sector participation boost (optional)
    if include_sectors and (not np.isnan(sector_participation_pct_50)):
        if sector_participation_pct_50 >= 60:
            score += 1.0
        elif sector_participation_pct_50 <= 40:
            score -= 1.0

    # Final regime label (bounded; aligns to Protocol regime buckets)
    regime = "Chop / Range (heuristic)"
    if score >= 4.0 and _is_above_50(bench):
        # Detect “Squeeze / Mania” flavor if VIX is rising hard while tape is strong.
        if (not np.isnan(vix_5d)) and vix_5d >= 25 and _pct_change(wide[bench], 5) >= 3:
            regime = "Squeeze / Mania (heuristic)"
        else:
            regime = "Risk-On Trend (heuristic)"
    elif score <= 1.0 or (not _is_above_50(bench) and (not np.isnan(vix_level)) and vix_level >= 18):
        regime = "Risk-Off / Defensive (heuristic)"

    # Posture mapping (advisory only)
    posture = "Balanced (advisory)"
    notes: List[str] = []
    if "Risk-On" in regime:
        posture = "Offense-leaning (advisory)"
        notes = [
            "Allow runners when structure holds (don’t choke winners early).",
            "TP1 can be less rushed; trail invalidation up after strength.",
            "Watch for volatility spikes (VIX) → protect gains faster.",
        ]
    elif "Risk-Off" in regime:
        posture = "Defense-leaning (advisory)"
        notes = [
            "Take profits faster (TP1 earlier) and reduce redeploy cadence.",
            "Prefer tighter invalidation and respect time stops.",
            "Favor cash buffer until tape stabilizes.",
        ]
    else:
        posture = "Speed / Mean-reversion (advisory)"
        notes = [
            "Be quicker to take profits; avoid adding in noise.",
            "Require confirmation triggers; tighten time stops.",
            "Keep exposure flexible (don’t force conviction).",
        ]

    debug = {
        "score": score,
        "vix_level": vix_level,
        "vix_5d_pct": vix_5d,
        "sector_participation_pct_50": sector_participation_pct_50,
    }

    return RegimePackResult(
        as_of=as_of,
        regime_label=regime,
        posture_label=posture,
        posture_notes=notes,
        core_table=core_df,
        ratios_table=ratios_df,
        sectors_table=sectors_df,
        debug=debug,
    )

