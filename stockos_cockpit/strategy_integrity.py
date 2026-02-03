"""Strategy Integrity pack (audit-driven advisories).

Release: v10.0.1 (2026-02-03)
Why this exists
---------------
The cockpit is a *read-only* UI and must not change trading logic. However, the
system can still surface deterministic *integrity* advisories that reduce common
failure modes:

- Watchlist overload (too many names; loses the power-law edge)
- Liquidity traps (avg dollar volume too small)
- Event-driven range inflation (vol-crush risk after catalysts)
- Correlation singularity (a "basket" that is actually one bet)

This module is best-effort:
- Uses LIVE price history when available (yfinance in the cockpit runtime)
- Degrades gracefully when volume/returns data is missing
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .utils import safe_float, safe_int


@dataclass
class StrategyIntegrityResult:
    status: str  # OK / WARN
    warnings: List[str]

    watchlist_audit: Optional[pd.DataFrame] = None
    corr_clusters: Optional[pd.DataFrame] = None
    half_life_flags: Optional[pd.DataFrame] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "warnings": list(self.warnings or []),
            "watchlist_audit": self.watchlist_audit,
            "corr_clusters": self.corr_clusters,
            "half_life_flags": self.half_life_flags,
        }


def _norm_ticker(x: Any) -> str:
    return str(x or "").upper().strip()


def _watchlist_items_to_meta(watchlist: Any) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    if not isinstance(watchlist, list):
        return pd.DataFrame()
    for i, it in enumerate(watchlist):
        if not isinstance(it, dict):
            continue
        t = _norm_ticker(it.get("ticker"))
        if not t:
            continue
        rows.append(
            {
                "Row": i,
                "Ticker": t,
                "Tier": str(it.get("tier") or it.get("Tier") or "").strip() or "—",
                "WL Pri": safe_int(it.get("priority") or it.get("WL Pri") or it.get("priority_num")),
                "Trigger Type": str(it.get("trigger_type") or it.get("Trigger Type") or "").strip() or "",
                "Trigger Px": safe_float(it.get("trigger_px") or it.get("Trigger Px")),
            }
        )
    return pd.DataFrame(rows)


def _compute_range10_pct(price_long: pd.DataFrame, ticker: str) -> Optional[float]:
    if price_long is None or price_long.empty:
        return None
    if "Ticker" not in price_long.columns or "Close" not in price_long.columns:
        return None
    df = price_long[price_long["Ticker"].astype(str).str.upper() == ticker].copy()
    if df.empty:
        return None
    try:
        df["Date"] = pd.to_datetime(df["Date"])
        df = df.sort_values("Date")
    except Exception:
        df = df
    closes = pd.to_numeric(df["Close"], errors="coerce").dropna()
    closes = closes.tail(10)
    if len(closes) < 2:
        return None
    lo = float(closes.min())
    hi = float(closes.max())
    if lo == 0:
        return None
    return (hi - lo) / lo


def _compute_volume_metrics(price_long: pd.DataFrame, ticker: str, *, interval: str) -> Tuple[Optional[float], Optional[float]]:
    """Return (avg_dollar_vol_20, vol_spike_ratio) when Volume is available + interval is daily."""
    if price_long is None or price_long.empty:
        return None, None
    if "Ticker" not in price_long.columns or "Close" not in price_long.columns or "Volume" not in price_long.columns:
        return None, None
    if str(interval).strip().lower() != "1d":
        return None, None

    df = price_long[price_long["Ticker"].astype(str).str.upper() == ticker].copy()
    if df.empty:
        return None, None
    try:
        df["Date"] = pd.to_datetime(df["Date"])
        df = df.sort_values("Date")
    except Exception:
        pass

    close = pd.to_numeric(df["Close"], errors="coerce")
    vol = pd.to_numeric(df["Volume"], errors="coerce")
    tmp = pd.DataFrame({"Close": close, "Volume": vol}).dropna()
    if tmp.empty:
        return None, None

    tmp20 = tmp.tail(20)
    if tmp20.empty:
        return None, None

    dollar = tmp20["Close"] * tmp20["Volume"]
    avg_dollar = float(dollar.mean()) if not dollar.empty else None

    # Last bar volume vs avg20
    last_vol = float(tmp20["Volume"].iloc[-1]) if len(tmp20) >= 1 else None
    avg_vol = float(tmp20["Volume"].mean()) if not tmp20["Volume"].empty else None
    spike = (last_vol / avg_vol) if (last_vol is not None and avg_vol not in (None, 0.0)) else None

    return avg_dollar, spike


def _compute_event_shock(rets: Optional[pd.DataFrame], ticker: str) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Return (max_abs_ret_10, sigma_20, shock_z)."""
    if rets is None or not isinstance(rets, pd.DataFrame) or rets.empty:
        return None, None, None
    if ticker not in rets.columns:
        return None, None, None

    s = pd.to_numeric(rets[ticker], errors="coerce").dropna()
    if s.empty:
        return None, None, None
    max_abs_10 = float(s.tail(10).abs().max()) if len(s) >= 1 else None
    sigma_20 = float(s.tail(20).std(ddof=0)) if len(s) >= 2 else None
    shock_z = None
    try:
        if max_abs_10 is not None and sigma_20 is not None and sigma_20 > 0:
            shock_z = float(max_abs_10 / sigma_20)
    except Exception:
        shock_z = None
    return max_abs_10, sigma_20, shock_z


def _corr_clusters(rets: Optional[pd.DataFrame], tickers: List[str], *, window: int = 60, thr: float = 0.80) -> pd.DataFrame:
    """Return a clusters table (connected components) for corr > thr (positive-only)."""
    if rets is None or not isinstance(rets, pd.DataFrame) or rets.empty:
        return pd.DataFrame()

    use = [t for t in tickers if t in rets.columns]
    if len(use) < 3:
        return pd.DataFrame()

    sub = rets[use].dropna(how="all")
    sub = sub.tail(int(window)) if len(sub) > window else sub
    if sub.shape[0] < 8:
        return pd.DataFrame()

    corr = sub.corr()
    # Build adjacency list
    adj: Dict[str, List[str]] = {t: [] for t in use}
    for i, a in enumerate(use):
        for b in use[i+1:]:
            try:
                v = corr.loc[a, b]
            except Exception:
                continue
            if v is None or (isinstance(v, float) and np.isnan(v)):
                continue
            if float(v) > float(thr):
                adj[a].append(b)
                adj[b].append(a)

    # Connected components
    seen = set()
    comps: List[List[str]] = []
    for t in use:
        if t in seen:
            continue
        stack = [t]
        comp = []
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x)
            comp.append(x)
            for nb in adj.get(x, []):
                if nb not in seen:
                    stack.append(nb)
        comps.append(sorted(comp))

    rows = []
    cid = 0
    for comp in sorted(comps, key=len, reverse=True):
        if len(comp) < 3:
            continue
        cid += 1
        rows.append({"Cluster": cid, "Size": len(comp), "Members": ", ".join(comp)})
    return pd.DataFrame(rows)


def _half_life_flags(pos_view: Optional[pd.DataFrame], latest_prices: Dict[str, float], *, max_days: int = 3, progress_thr: float = 0.50) -> pd.DataFrame:
    """Half-life rule (audit): fast move early → consider scaling out / tightening.

    NOTE: Advisory-only. Uses Entry/TP2 from the *view* (workbook/plan) and LIVE price.
    """
    if pos_view is None or not isinstance(pos_view, pd.DataFrame) or pos_view.empty:
        return pd.DataFrame()
    if "Ticker" not in pos_view.columns:
        return pd.DataFrame()

    rows: List[Dict[str, Any]] = []
    for _, r in pos_view.iterrows():
        t = _norm_ticker(r.get("Ticker"))
        if not t:
            continue
        d = safe_int(r.get("Days In Trade"))
        if d is None or d > int(max_days):
            continue

        entry = safe_float(r.get("Entry"))
        tp2 = safe_float(r.get("TP2"))
        px = safe_float(latest_prices.get(t)) or safe_float(r.get("Price"))

        if entry is None or tp2 is None or px is None:
            continue
        if entry == tp2:
            continue

        # Long vs short inferred from TP2 relative to entry
        if tp2 > entry:
            denom = (tp2 - entry)
            prog = (px - entry) / denom if denom != 0 else None
        else:
            denom = (entry - tp2)
            prog = (entry - px) / denom if denom != 0 else None

        if prog is None:
            continue

        if prog >= float(progress_thr):
            rows.append(
                {
                    "Ticker": t,
                    "Days In Trade": d,
                    "Entry": entry,
                    "TP2": tp2,
                    "Price": px,
                    "Progress→TP2": float(prog),
                    "Note": f"Fast move: ≥{int(progress_thr*100)}% of TP2 in ≤{max_days}d (advisory).",
                }
            )

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    try:
        df["Progress→TP2"] = pd.to_numeric(df["Progress→TP2"], errors="coerce")
        df = df.sort_values(["Progress→TP2"], ascending=False)
    except Exception:
        pass
    return df


def compute_strategy_integrity(
    *,
    watchlist: Any,
    price_long: Optional[pd.DataFrame],
    rets: Optional[pd.DataFrame],
    pos_view: Optional[pd.DataFrame],
    latest_prices: Dict[str, float],
    interval: str,
    watchlist_cap: int = 15,
    liquidity_min_dollar_vol: float = 50_000_000.0,
) -> StrategyIntegrityResult:
    """Compute audit-driven strategy integrity advisories (best-effort)."""
    warnings: List[str] = []

    wl_meta = _watchlist_items_to_meta(watchlist)
    wl_tickers = wl_meta["Ticker"].tolist() if (isinstance(wl_meta, pd.DataFrame) and not wl_meta.empty) else []
    wl_count = len(wl_tickers)

    # 1) Watchlist overload (Audit1/Audit2)
    if wl_count > int(watchlist_cap):
        warnings.append(
            f"Watchlist has {wl_count} items (> {watchlist_cap}). Consider trimming to the top {watchlist_cap} (power-law discipline)."
        )
    elif wl_count > 12:
        # Reconcile Audit1 vs Audit2: UI cap 15, but deploy basket discipline ~10–12.
        warnings.append(
            f"Watchlist has {wl_count} items. Consider a deploy basket of ~10–12 and keep the rest as reserve (power-law discipline)."
        )

    # Build audit table
    audit_rows: List[Dict[str, Any]] = []
    low_liq = 0
    eventish = 0
    no_vol = 0

    for t in wl_tickers:
        range10 = _compute_range10_pct(price_long, t)
        avg_dollar, spike = _compute_volume_metrics(price_long, t, interval=str(interval))
        max_abs_10, sigma_20, shock_z = _compute_event_shock(rets, t)

        flags: List[str] = []

        if avg_dollar is None:
            flags.append("NOVOL")
            no_vol += 1

        if avg_dollar is not None and avg_dollar < float(liquidity_min_dollar_vol):
            flags.append("ILLQ")
            low_liq += 1

        # Event-driven shock heuristic
        if shock_z is not None and shock_z >= 4.0:
            flags.append("EVENT")
            eventish += 1
        else:
            # fallback absolute threshold if sigma missing
            if (shock_z is None) and (max_abs_10 is not None) and max_abs_10 >= 0.15:
                flags.append("EVENT")
                eventish += 1

        # Compression+spike heuristic (optional signal; not a 'pick')
        if (range10 is not None and range10 <= 0.08) and (spike is not None and spike >= 1.5):
            flags.append("ACCEL")

        audit_rows.append(
            {
                "Ticker": t,
                "Range10 %": range10,
                "Max|1d| (10)": max_abs_10,
                "ShockZ": shock_z,
                "Avg$Vol20": avg_dollar,
                "VolSpike": spike,
                "Flags": ",".join(flags) if flags else "OK",
            }
        )

    wl_audit_df = pd.DataFrame(audit_rows)

    # Data quality: missing Volume suppresses liquidity flags.
    if no_vol > 0:
        warnings.append(f"Volume missing for {no_vol}/{wl_count} watchlist tickers; liquidity flags may be incomplete (needs daily Volume).")

    # Liquidity warning (Audit2)
    if low_liq > 0:
        warnings.append(f"Liquidity filter: {low_liq} watchlist tickers show Avg$Vol20 < ${liquidity_min_dollar_vol/1e6:.0f}M (daily).")

    # Event expiry warning (Audit2)
    if eventish > 0:
        warnings.append(f"Event risk: {eventish} watchlist tickers show an event-like shock (vol-crush risk).")

    # Correlation singularity (Audit2)
    clusters = _corr_clusters(rets, wl_tickers[: max(30, watchlist_cap)], window=60, thr=0.80)
    if clusters is not None and not clusters.empty:
        try:
            max_size = int(pd.to_numeric(clusters["Size"], errors="coerce").max())
        except Exception:
            max_size = 0
        if max_size >= 6:
            warnings.append(f"Correlation singularity: largest corr-cluster size is {max_size} (corr>0.80). Treat as a single bet.")

    

    # Annotate watchlist audit rows with correlation cluster membership (per-row visibility).
    # This makes the "Flags" column actionable without requiring a separate clusters table scan.
    try:
        if wl_audit_df is not None and not wl_audit_df.empty:
            cluster_map: Dict[str, int] = {}
            cluster_size_map: Dict[str, int] = {}

            if clusters is not None and not clusters.empty:
                for _, cr in clusters.iterrows():
                    cid = safe_int(cr.get("Cluster"))
                    members = str(cr.get("Members") or "")
                    mem_list = [m.strip().upper() for m in members.split(",") if m.strip()]
                    sz = safe_int(cr.get("Size")) or (len(mem_list) if mem_list else None)
                    if cid is None:
                        continue
                    for m in mem_list:
                        cluster_map[m] = int(cid)
                        if sz is not None:
                            cluster_size_map[m] = int(sz)

            # Add columns (NaN when not clustered)
            try:
                wl_audit_df["Corr Cluster"] = wl_audit_df["Ticker"].astype(str).str.upper().map(cluster_map)
                wl_audit_df["Cluster Size"] = wl_audit_df["Ticker"].astype(str).str.upper().map(cluster_size_map)
            except Exception:
                pass

            # Merge CORR flag into existing Flags (and normalize OK).
            def _merge_corr_flag(row: pd.Series) -> str:
                base = str(row.get("Flags") or "").strip() or "OK"
                parts = [p.strip() for p in base.split(",") if p.strip()]
                if parts == ["OK"]:
                    parts = []

                cid = row.get("Corr Cluster")
                sz = row.get("Cluster Size")
                try:
                    cid_ok = cid is not None and not (isinstance(cid, float) and np.isnan(cid))
                except Exception:
                    cid_ok = False
                if not cid_ok:
                    return ",".join(parts) if parts else "OK"

                try:
                    sz_int = int(sz) if (sz is not None and not (isinstance(sz, float) and np.isnan(sz))) else 0
                except Exception:
                    sz_int = 0

                if sz_int >= 3 and "CORR" not in parts:
                    parts.append("CORR")
                return ",".join(parts) if parts else "OK"

            try:
                wl_audit_df["Flags"] = wl_audit_df.apply(_merge_corr_flag, axis=1)
            except Exception:
                pass
    except Exception:
        # Best-effort only; never crash the pack.
        pass

# Half-life rule (Audit2) — open positions only
    half_df = _half_life_flags(pos_view, latest_prices, max_days=3, progress_thr=0.50)
    if half_df is not None and not half_df.empty:
        warnings.append(f"Half-life: {len(half_df)} open position(s) moved ≥50% to TP2 within 3 days (advisory).")

    status = "OK" if not warnings else "WARN"

    # Light formatting (keep raw numeric for downstream UI formatting)
    return StrategyIntegrityResult(
        status=status,
        warnings=warnings,
        watchlist_audit=wl_audit_df,
        corr_clusters=clusters,
        half_life_flags=half_df,
    )
