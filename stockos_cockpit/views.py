"""View builders (positions, alerts, watchlist).

Release: v10.0.1 (2026-02-03)
These functions are intentionally UI-agnostic:
- They return DataFrames and primitive types for Streamlit to render.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .analytics import rolling_beta, rolling_corr
from .constants import DEFAULT_BENCHMARK
from .near_scoring import (
    DEFAULT_NEAR_STOP_PCT,
    DEFAULT_NEAR_TRIGGER_PCT,
    adjusted_near_pct,
    compute_level_proximity,
    compute_vol20_ann,
    is_actionable_distance,
    proximity_band,
)
from .utils import infer_trigger_type, safe_float, safe_int, norm_tier, pick_num, norm_sleeve, infer_trigger_px, trading_days_since
from .levels import parse_level_min, parse_level_range

# Protocol default: when TimeStopDays is missing (workbook + plan), assume 10 trading days.
# Advisory-only (UI); workbook remains authoritative.
DEFAULT_TIME_STOP_DAYS = 10





def _norm_sleeve(x: object) -> str:
    """Back-compat wrapper (centralized in utils to prevent drift)."""
    try:
        return norm_sleeve(x)
    except Exception:
        s = str(x or "").strip()
        return s.title() if s else ""


def _fmt_px(v: float) -> str:
    """Pretty price formatting for display columns."""
    try:
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return ""
        fv = float(v)
        if abs(fv - round(fv)) < 1e-6:
            return str(int(round(fv)))
        s = f"{fv:.2f}"
        return s.rstrip("0").rstrip(".")
    except Exception:
        return str(v)


def _range_bind(values: List[float]) -> object:
    """Return a float if single-valued, else a 'min-max' string for UI display."""
    vals = [float(x) for x in values if x is not None and not (isinstance(x, float) and pd.isna(x))]
    if not vals:
        return None
    lo = min(vals)
    hi = max(vals)
    if abs(lo - hi) < 1e-9:
        return lo
    return f"{_fmt_px(lo)}-{_fmt_px(hi)}"


def _parse_level_min(x: object) -> Optional[float]:
    """Back-compat wrapper around the canonical level parser (stockos_cockpit.levels)."""
    return parse_level_min(x)


def _parse_level_range(x: object) -> Tuple[Optional[float], Optional[float]]:
    """Back-compat wrapper around the canonical level parser (stockos_cockpit.levels)."""
    return parse_level_range(x)


def _parse_stop_tightest(x: object) -> Optional[float]:
    """Parse stop display values (numeric or multi-stop display) and return a numeric anchor.

    When stops are displayed as a split-row join (e.g., "100 | 105"), we use the **tightest**
    stop (max) for risk alerts.
    """
    if x is None:
        return None
    try:
        if isinstance(x, (int, float, np.number)):
            if pd.isna(x):
                return None
            return float(x)
    except Exception:
        pass

    s = str(x).strip()
    if not s:
        return None

    # Extract numeric tokens from strings like "100 | 105" or "100-105"
    try:
        nums = re.findall(r"([0-9]*\.?[0-9]+)", s)
        vals = []
        for n in nums:
            try:
                vals.append(float(n))
            except Exception:
                continue
        if vals:
            return max(vals)
    except Exception:
        pass

    return safe_float(s)





def build_positions_view(
    positions_open: pd.DataFrame,
    plan_by_ticker: Dict[str, Dict],
    latest_prices: Dict[str, float],
    spy_returns: pd.Series,
    all_returns: pd.DataFrame,
    corr_window: int = 20,
    beta_window: int = 60,
) -> pd.DataFrame:
    """Build a UI-friendly positions view.

    v4.2 change
    ---------
    Multiple Open rows for the same Ticker (common after split-row partials)
    are aggregated into a single visual row:
    - Shares are summed
    - Entry is a shares-weighted average (when shares are present)
    - TP1/TP2 are range-bound (e.g., "140-155") when multiple values exist
    """
    if positions_open is None or positions_open.empty:
        return pd.DataFrame()

    df = positions_open.copy()
    if "Ticker" not in df.columns:
        return pd.DataFrame()

    df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()

    rows: List[Dict] = []

    # Group by ticker to collapse split-row runners into one view row.
    for t, g in df.groupby("Ticker", sort=True):
        plan = plan_by_ticker.get(t, {}) if isinstance(plan_by_ticker, dict) else {}

        # --- TP progress (optional, from plan.json) ---
        # If TP1 / TP2 was already executed, suppress repeated TP alerts/pings by blanking the
        # corresponding levels in the cockpit view (visual-only; workbook remains authoritative).
        if not isinstance(plan, dict):
            plan = {}
        tp_stage = str(plan.get("tp_stage") or "").strip().upper()
        tp1_done = bool(plan.get("tp1_done") or plan.get("tp1_executed")) or (tp_stage in {"POST_TP1", "POST_TP2", "CLOSED"})
        tp2_done = bool(plan.get("tp2_done") or plan.get("tp2_executed")) or (tp_stage in {"POST_TP2", "CLOSED"})
        if not tp_stage:
            if tp2_done:
                tp_stage = "POST_TP2"
            elif tp1_done:
                tp_stage = "POST_TP1"
            else:
                tp_stage = "PRE_TP1"


        # Sleeve: workbook primary if present; plan fallback.
        wb_sleeves = []
        if "Sleeve" in g.columns:
            wb_sleeves = [_norm_sleeve(x) for x in g["Sleeve"].tolist() if str(x or "").strip() != ""]
        pl_sleeve = _norm_sleeve(plan.get("sleeve") or plan.get("Sleeve") or "")
        sleeve_vals = [x for x in wb_sleeves if x] or ([pl_sleeve] if pl_sleeve else [])
        sleeve_norm = sleeve_vals[0] if len(set(sleeve_vals)) == 1 else ("Mixed" if sleeve_vals else "")

        # Aggregate shares + entry
        share_vals = [safe_float(x) for x in g.get("Shares", pd.Series([None] * len(g))).tolist()]
        share_vals_clean = [x for x in share_vals if x is not None]
        shares = sum(share_vals_clean) if share_vals_clean else None

        entry_vals = [safe_float(x) for x in g.get("EntryPrice", pd.Series([None] * len(g))).tolist()]
        # Shares-weighted avg entry when possible
        entry = None
        try:
            if shares is not None and shares > 0:
                num = 0.0
                den = 0.0
                for e, sh in zip(entry_vals, share_vals):
                    if e is None or sh is None:
                        continue
                    num += float(e) * float(sh)
                    den += float(sh)
                if den > 0:
                    entry = num / den
            if entry is None:
                ev = [e for e in entry_vals if e is not None]
                entry = sum(ev) / len(ev) if ev else None
        except Exception:
            entry = None

        px = latest_prices.get(t)

        # Levels: workbook (if present) is treated as the state machine; plan fallback.
        wb_tp1_vals = [safe_float(x) for x in g.get("TP1", pd.Series([None] * len(g))).tolist()]
        wb_tp1_vals = [x for x in wb_tp1_vals if x is not None]
        pl_tp1 = safe_float(plan.get("tp1"))
        tp1 = _range_bind(wb_tp1_vals) if wb_tp1_vals else pl_tp1
        tp1_src = "WB" if wb_tp1_vals else ("PLAN" if pl_tp1 is not None else "—")

        wb_tp2_vals = [safe_float(x) for x in g.get("TP2", pd.Series([None] * len(g))).tolist()]
        wb_tp2_vals = [x for x in wb_tp2_vals if x is not None]
        pl_tp2 = safe_float(plan.get("tp2"))
        tp2 = _range_bind(wb_tp2_vals) if wb_tp2_vals else pl_tp2
        tp2_src = "WB" if wb_tp2_vals else ("PLAN" if pl_tp2 is not None else "—")

        def _parse_stop_val(x: object) -> Optional[float]:
            """Parse stop values, allowing common shorthand like BE/ENTRY (best-effort).

            Notes
            -----
            Operators commonly log break-even stops as text (e.g., "BE", "B/E", "ENTRY").
            For cockpit math + alerts, we interpret those as stop == entry (visual-only).
            """
            v = safe_float(x)
            if v is not None:
                return v

            if entry is None:
                return None

            s = str(x or "").strip()
            if not s:
                return None

            u = s.upper().replace(" ", "")
            if u in {"BE", "B/E", "BREAKEVEN", "BREAK-EVEN", "BREAKEVEN", "BREAKEVEN", "ENTRY", "ATENTRY", "ENTRYPRICE"}:
                return float(entry)

            # Offsets: "BE+1.0", "ENTRY-0.5"
            try:
                m = re.match(r"^(BE|B/E|ENTRY)([+\-])([0-9]*\.?[0-9]+)$", u)
            except Exception:
                m = None
            if m:
                sign = 1.0 if m.group(2) == "+" else -1.0
                try:
                    off = float(m.group(3))
                except Exception:
                    off = 0.0
                return float(entry) + sign * off

            return None

        wb_stop_vals: List[float] = []
        for _x in g.get("Stop", pd.Series([None] * len(g))).tolist():
            _v = _parse_stop_val(_x)
            if _v is not None:
                wb_stop_vals.append(float(_v))

        pl_stop = _parse_stop_val(plan.get("stop"))

        # Stop display (split-row aware):
        # - If multiple distinct stops exist across open rows, display them explicitly (e.g., "100 | 105").
        # - For risk math + alerts, use the tightest stop (max) as the numeric anchor.
        stop_vals = wb_stop_vals if wb_stop_vals else ([pl_stop] if pl_stop is not None else [])
        stop_vals = [float(x) for x in stop_vals if x is not None]

        stop_tight = None
        stop_display: object = None
        try:
            uniq = sorted(set([float(x) for x in stop_vals]))
            if not uniq:
                stop_display = None
                stop_tight = None
            elif len(uniq) == 1:
                stop_display = uniq[0]
                stop_tight = uniq[0]
            else:
                stop_display = " | ".join([_fmt_px(v) for v in uniq])
                stop_tight = max(uniq)
        except Exception:
            stop_display = stop_vals[0] if stop_vals else None
            stop_tight = stop_display if isinstance(stop_display, (int, float)) else None

        stop = stop_display
        stop_src = "WB" if wb_stop_vals else ("PLAN" if pl_stop is not None else "—")

        # Time stop: int days (workbook primary; plan fallback). When multiple, choose the shortest.
        wb_ts_vals = []
        if "TimeStopDays" in g.columns:
            for x in g["TimeStopDays"].tolist():
                if x is None or (isinstance(x, float) and pd.isna(x)):
                    continue
                try:
                    wb_ts_vals.append(int(float(x)))
                except Exception:
                    continue
        # Apply TP progress suppression (visual-only).
        # If TP1 is done, we blank TP1 so alerts/pings don't keep firing at the same level.
        # TP stage itself remains visible via the "TP Stage" column.
        if tp1_done:
            tp1 = None
            tp1_src = "DONE"
        if tp2_done:
            tp2 = None
            tp2_src = "DONE"

        pl_ts_raw = plan.get("time_stop_days")
        pl_ts = None
        if pl_ts_raw is not None and str(pl_ts_raw).strip() != "":
            try:
                pl_ts = int(float(pl_ts_raw))
            except Exception:
                pl_ts = None
        ts_days = (min(wb_ts_vals) if wb_ts_vals else pl_ts)
        ts_src = "WB" if wb_ts_vals else ("PLAN" if pl_ts is not None else "—")

        # Default time stop (Protocol default) when missing.
        # This prevents "operational handoff" leakage when neither workbook nor plan specifies TimeStopDays.
        if ts_days is None:
            ts_days = DEFAULT_TIME_STOP_DAYS
            ts_src = "DEFAULT"

        _short = lambda s: "W" if s == "WB" else ("P" if s == "PLAN" else ("D" if s in {"DEFAULT", "DEF"} else "—"))
        lvl_src = f"S:{_short(stop_src)} T1:{_short(tp1_src)} T2:{_short(tp2_src)} TS:{_short(ts_src)}"

        # pnl
        pnl_pct = None
        pnl_usd = None
        if entry is not None and px is not None:
            pnl_pct = (px / entry - 1.0) * 100.0
            if shares is not None:
                pnl_usd = (px - entry) * shares
        value = None
        if px is not None and shares is not None:
            value = px * shares

        # returns metrics
        corr_spy = np.nan
        beta_spy = np.nan
        if t in all_returns.columns and DEFAULT_BENCHMARK in all_returns.columns:
            corr_spy = rolling_corr(all_returns[t], spy_returns, window=corr_window)
            beta_spy = rolling_beta(all_returns[t], spy_returns, window=beta_window)
        # Rolling volatility (20d, annualized) — used by volatility-aware 'near' thresholds.
        vol20_ann = np.nan
        try:
            if t in all_returns.columns:
                v = compute_vol20_ann(all_returns[t])
                vol20_ann = v if v is not None else np.nan
        except Exception:
            vol20_ann = np.nan


        # time-in-trade (trading days): use the earliest entry date among grouped rows
        days_in_trade = None
        try:
            dates = []
            if "EntryDate" in g.columns:
                for x in g["EntryDate"].tolist():
                    if x is None or str(x).strip() == "":
                        continue
                    try:
                        dates.append(pd.to_datetime(x).date())
                    except Exception:
                        continue
            if dates:
                ed = min(dates)
                days_in_trade = trading_days_since(ed, as_of=date.today())
        except Exception:
            days_in_trade = None

        # distance metrics (operator-friendly)
        stop_buffer_pct = None
        if px is not None and stop_tight is not None and px != 0:
            stop_buffer_pct = (px / stop_tight - 1.0) * 100.0

        # For range-bound targets, use the min value for gap math (closest target).
        tp1_num = _parse_level_min(tp1)
        tp2_num = _parse_level_min(tp2)

        tp1_gap_pct = None
        if px is not None and tp1_num is not None and px != 0:
            tp1_gap_pct = (tp1_num / px - 1.0) * 100.0

        tp2_gap_pct = None
        if px is not None and tp2_num is not None and px != 0:
            tp2_gap_pct = (tp2_num / px - 1.0) * 100.0

        # Notes: collapse distinct non-empty notes
        notes = ""
        try:
            notes_vals = [str(x).strip() for x in g.get("Notes", pd.Series([""] * len(g))).tolist()]
            notes_vals = [x for x in notes_vals if x]
            if notes_vals:
                # Avoid extremely long cells in the UI
                uniq = []
                for n in notes_vals:
                    if n not in uniq:
                        uniq.append(n)
                notes = " | ".join(uniq)
                if len(notes) > 220:
                    notes = notes[:217] + "..."
        except Exception:
            notes = ""

        rows.append(
            {
                "Ticker": t,
                "Sleeve": sleeve_norm,
                "Price": px,
                "Entry": entry,
                "Shares": shares,
                "Value": value,
                "P/L %": pnl_pct,
                "P/L $": pnl_usd,
                "Stop": stop,
                "Stop Src": stop_src,
                "Free Roll": ("FREE ROLL" if (px is not None and entry is not None and stop_tight is not None and float(px) > float(entry) and float(stop_tight) >= float(entry)) else ""),
                "Stop Buffer %": stop_buffer_pct,
                "TP1": tp1,
                "TP1 Src": tp1_src,
                "TP1 Gap %": tp1_gap_pct,
                "TP2": tp2,
                "TP2 Src": tp2_src,
                "TP Stage": tp_stage,
                "TP2 Gap %": tp2_gap_pct,
                "Days In Trade": days_in_trade,
                "Time Stop (days)": ts_days,
                "TimeStop Src": ts_src,
                "Lvl Src": lvl_src,
                "Vol20 (ann)": vol20_ann,
                f"SPY Corr ({corr_window}d)": corr_spy,
                f"SPY Beta ({beta_window}d)": beta_spy,
                "Notes": notes,
            }
        )

    return pd.DataFrame(rows)


def build_alerts(
    pos_view: pd.DataFrame,
    near_pct: float = DEFAULT_NEAR_STOP_PCT,
    near_tp_pct: Optional[float] = None,
) -> pd.DataFrame:
    """Build an Alerts table from the aggregated Positions view.

    Notes
    -----
    - `near_pct` is the *base* near-stop threshold (% distance).
    - `near_tp_pct` is the *base* near-TP threshold (% distance). If None, falls back to
      DEFAULT_NEAR_TRIGGER_PCT (not the stop threshold).
    - If `Vol20 (ann)` is present on the row, the threshold becomes volatility-aware via
      `adjusted_near_pct()` (deterministic; advisory-only).
    - Alerts are advisory-only (display + ping convenience). Workbook remains authoritative.
    """
    near_tp_base = float(near_tp_pct) if (near_tp_pct is not None) else float(DEFAULT_NEAR_TRIGGER_PCT)

    alerts: List[Dict[str, object]] = []
    for _, r in pos_view.iterrows():
        t = str(r.get("Ticker") or "").upper().strip()
        px = safe_float(r.get("Price"))
        vol20 = safe_float(r.get("Vol20 (ann)"))  # optional; used for volatility-aware thresholds

        stop_raw = r.get("Stop")
        stop = _parse_stop_tightest(stop_raw)
        tp1 = r.get("TP1")
        tp2 = r.get("TP2")
        days_in_trade = r.get("Days In Trade")
        ts_days = r.get("Time Stop (days)")

        if px is None or (isinstance(px, float) and pd.isna(px)):
            alerts.append({"Priority": "MED", "Ticker": t, "Alert": "NO PRICE", "Detail": "No latest price available"})
            continue

        # ----------------------
        # Stop / invalidation
        # ----------------------
        if stop is None:
            alerts.append(
                {
                    "Priority": "HIGH",
                    "Ticker": t,
                    "Alert": "MISSING STOP",
                    "Detail": "No invalidation/stop found (workbook + plan)",
                }
            )
        else:
            dist_stop, side_stop = compute_level_proximity(px, stop)
            thr_stop = adjusted_near_pct(near_pct, vol20, kind="stop")

            if px <= stop:
                alerts.append(
                    {
                        "Priority": "HIGH",
                        "Ticker": t,
                        "Alert": "STOP BROKEN",
                        "Detail": f"Price {px:.2f} <= stop {stop:.2f} ({stop_raw})",
                        "Distance %": dist_stop,
                        "Near Thresh %": thr_stop,
                        "Band": "HIT",
                        "Vol20 (ann)": vol20,
                    }
                )
            elif is_actionable_distance(dist_stop, thr_stop):
                band = proximity_band(dist_stop, thr_stop)
                alerts.append(
                    {
                        "Priority": "HIGH",
                        "Ticker": t,
                        "Alert": "NEAR STOP",
                        "Detail": f"{band} {dist_stop:.2f}% {side_stop} stop {stop:.2f} (≤{thr_stop:.2f}%) ({stop_raw})",
                        "Distance %": dist_stop,
                        "Near Thresh %": thr_stop,
                        "Band": band,
                        "Vol20 (ann)": vol20,
                    }
                )

        # ----------------------
        # Profit targets (zone-aware when ranges are provided, e.g., "140-155")
        # ----------------------
        tp1_lo, tp1_hi = _parse_level_range(tp1)
        tp2_lo, tp2_hi = _parse_level_range(tp2)
        thr_tp = adjusted_near_pct(near_tp_base, vol20, kind="tp")

        def _lvl_str(x: object) -> str:
            try:
                if x is None or (isinstance(x, float) and pd.isna(x)):
                    return "—"
                if isinstance(x, (int, float, np.number)):
                    return f"{float(x):.2f}"
            except Exception:
                pass
            s = str(x).strip()
            return s if s else "—"

        # ---- TP1 ----
        if tp1_lo is not None:
            if tp1_hi is not None:
                if px >= tp1_hi:
                    alerts.append({"Priority": "MED", "Ticker": t, "Alert": "TP1 CLEARED (EXIT)", "Detail": f"Price {px:.2f} >= TP1 max {_lvl_str(tp1)}"})
                elif px >= tp1_lo:
                    alerts.append({"Priority": "MED", "Ticker": t, "Alert": "TP1 ZONE (TRIM)", "Detail": f"Price {px:.2f} in TP1 zone {_lvl_str(tp1)}"})
                else:
                    dist, side = compute_level_proximity(px, tp1_lo)
                    if is_actionable_distance(dist, thr_tp):
                        band = proximity_band(dist, thr_tp)
                        alerts.append(
                            {
                                "Priority": "LOW",
                                "Ticker": t,
                                "Alert": "TP1 NEAR (TRIM)",
                                "Detail": f"{band} {dist:.2f}% {side} TP1 zone entry {tp1_lo:.2f} (≤{thr_tp:.2f}%) (zone {_lvl_str(tp1)})",
                                "Distance %": dist,
                                "Near Thresh %": thr_tp,
                                "Band": band,
                                "Vol20 (ann)": vol20,
                            }
                        )
            else:
                if px >= tp1_lo:
                    alerts.append({"Priority": "MED", "Ticker": t, "Alert": "TP1 HIT", "Detail": f"Price {px:.2f} >= TP1 {_lvl_str(tp1)}"})
                else:
                    dist, side = compute_level_proximity(px, tp1_lo)
                    if is_actionable_distance(dist, thr_tp):
                        band = proximity_band(dist, thr_tp)
                        alerts.append(
                            {
                                "Priority": "LOW",
                                "Ticker": t,
                                "Alert": "TP1 NEAR (TRIM)",
                                "Detail": f"{band} {dist:.2f}% {side} TP1 {tp1_lo:.2f} (≤{thr_tp:.2f}%)",
                                "Distance %": dist,
                                "Near Thresh %": thr_tp,
                                "Band": band,
                                "Vol20 (ann)": vol20,
                            }
                        )

        # ---- TP2 ----
        if tp2_lo is not None:
            if tp2_hi is not None:
                if px >= tp2_hi:
                    alerts.append({"Priority": "MED", "Ticker": t, "Alert": "TP2 CLEARED (EXIT)", "Detail": f"Price {px:.2f} >= TP2 max {_lvl_str(tp2)}"})
                elif px >= tp2_lo:
                    alerts.append({"Priority": "MED", "Ticker": t, "Alert": "TP2 ZONE (TRIM)", "Detail": f"Price {px:.2f} in TP2 zone {_lvl_str(tp2)}"})
                else:
                    dist, side = compute_level_proximity(px, tp2_lo)
                    if is_actionable_distance(dist, thr_tp):
                        band = proximity_band(dist, thr_tp)
                        alerts.append(
                            {
                                "Priority": "LOW",
                                "Ticker": t,
                                "Alert": "TP2 NEAR (EXIT)",
                                "Detail": f"{band} {dist:.2f}% {side} TP2 zone entry {tp2_lo:.2f} (≤{thr_tp:.2f}%) (zone {_lvl_str(tp2)})",
                                "Distance %": dist,
                                "Near Thresh %": thr_tp,
                                "Band": band,
                                "Vol20 (ann)": vol20,
                            }
                        )
            else:
                if px >= tp2_lo:
                    alerts.append({"Priority": "MED", "Ticker": t, "Alert": "TP2 HIT", "Detail": f"Price {px:.2f} >= TP2 {_lvl_str(tp2)}"})
                else:
                    dist, side = compute_level_proximity(px, tp2_lo)
                    if is_actionable_distance(dist, thr_tp):
                        band = proximity_band(dist, thr_tp)
                        alerts.append(
                            {
                                "Priority": "LOW",
                                "Ticker": t,
                                "Alert": "TP2 NEAR (EXIT)",
                                "Detail": f"{band} {dist:.2f}% {side} TP2 {tp2_lo:.2f} (≤{thr_tp:.2f}%)",
                                "Distance %": dist,
                                "Near Thresh %": thr_tp,
                                "Band": band,
                                "Vol20 (ann)": vol20,
                            }
                        )

        # ----------------------
        # Time stop (rotation)
        # ----------------------
        try:
            if (ts_days is not None) and (not pd.isna(ts_days)) and (days_in_trade is not None) and (not pd.isna(days_in_trade)):
                ts_days_i = int(ts_days)
                dit_i = int(days_in_trade)
                if ts_days_i > 0:
                    if dit_i >= ts_days_i:
                        alerts.append({"Priority": "MED", "Ticker": t, "Alert": "TIME STOP DUE", "Detail": f"Days in trade {dit_i} >= time stop {ts_days_i}"})
                    elif dit_i == ts_days_i - 1:
                        alerts.append({"Priority": "LOW", "Ticker": t, "Alert": "TIME STOP SOON", "Detail": f"Days in trade {dit_i} (time stop {ts_days_i})"})
        except Exception:
            pass

    if not alerts:
        return pd.DataFrame(columns=["Priority", "Act", "Ticker", "Alert", "Detail"])

    out = pd.DataFrame(alerts)

    # Micro "intent" tag (UI-only): makes alert rows easier to scan without relying on color.
    def _infer_act(label: object) -> str:
        s = str(label or "").upper()
        if "NO PRICE" in s:
            return "DATA"
        if "MISSING STOP" in s:
            return "FIX"
        if "STOP" in s:
            if "BROKEN" in s or "HIT" in s:
                return "SELL"
            return "RISK"
        if "TP" in s:
            if "EXIT" in s or "CLEARED" in s:
                return "EXIT"
            if "TRIM" in s or "ZONE" in s or "HIT" in s:
                return "TRIM"
            return "PROFIT"
        if "TIME STOP" in s:
            return "ROTATE"
        return "INFO"

    out["Act"] = out["Alert"].apply(_infer_act)

    priority_order = {"HIGH": 0, "MED": 1, "LOW": 2}
    out["__p"] = out["Priority"].map(priority_order).fillna(9)
    out = out.sort_values(["__p", "Ticker"]).drop(columns=["__p"])

    # Column order (stable for operator scanning)
    cols = ["Priority", "Act", "Ticker", "Alert", "Detail"]
    out = out[[c for c in cols if c in out.columns] + [c for c in out.columns if c not in cols]]
    return out
def build_watchlist_view(
    watchlist_items: List[Dict],
    latest_prices: Dict[str, float],
    open_tickers: List[str],
    restricted_picks: Optional[List[str]] = None,
    near_pct: float = DEFAULT_NEAR_TRIGGER_PCT,
    all_returns: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Normalize watchlist items and compute proximity to numeric trigger levels.

    Enhancements (v3.2+)
    - Supports optional prioritization fields:
      - tier: PRIMARY / RESERVE
      - priority: integer (1 = highest)
    - Adds deterministic proximity bands + volatility-aware near threshold (advisory-only).
    """
    restricted_set = set([str(x).upper().strip() for x in (restricted_picks or []) if str(x).strip()])
    open_set = set([str(x).upper().strip() for x in (open_tickers or []) if str(x).strip()])

    rows: List[Dict[str, object]] = []
    for item in (watchlist_items or []):
        if not isinstance(item, dict):
            continue
        t = str(item.get("ticker", "") or "").upper().strip()
        if not t:
            continue

        # Optional prioritization fields (plan.json tolerant of extras)
        tier = norm_tier(item.get("tier") if "tier" in item else item.get("Tier")) or "—"
        pri = safe_int(item.get("priority") if "priority" in item else item.get("WL Pri"))

        trigger = str(item.get("trigger", "") or "").strip()
        action = str(item.get("action", "") or "").strip()
        op_note = str(item.get("operator_note", "") or item.get("operatorNote", "") or item.get("op_note", "") or "").strip()

        # Optional sizing fields (plan.json tolerant; advisory-only)
        alloc_usd = pick_num(item, ["alloc_usd", "allocation_usd", "notional_usd", "alloc_cash", "notional", "allocation"])
        planned_shares = pick_num(item, ["planned_shares", "planned_qty", "target_shares", "target_qty", "shares", "qty"])

        # Structured trigger type
        trigger_type = str(item.get("trigger_type", "") or "").strip() or infer_trigger_type(trigger)

        # Prefer explicit numeric levels; no text scraping fallback (Protocol-aligned)
        lvl = infer_trigger_px(item, trigger_type=trigger_type)

        px = safe_float(latest_prices.get(t))

        # Vol20 (ann) best-effort (optional; used for volatility-aware near threshold)
        vol20 = None
        try:
            if isinstance(all_returns, pd.DataFrame) and (t in all_returns.columns):
                vol20 = compute_vol20_ann(all_returns[t])
        except Exception:
            vol20 = None

        thr = adjusted_near_pct(near_pct, vol20, kind="watchlist")
        dist_pct, side = compute_level_proximity(px, lvl)
        actionable = is_actionable_distance(dist_pct, thr)
        band = proximity_band(dist_pct, thr) if dist_pct is not None else "—"

        bucket = "OPEN" if t in open_set else "CANDIDATE"
        is_restricted = t in restricted_set

        rows.append(
            {
                "Bucket": bucket,
                "Tier": tier,
                "WL Pri": pri,
                "Ticker": t,
                "Alloc $": alloc_usd,
                "Planned Shares": planned_shares,
                "Price": px,
                "Vol20 (ann)": vol20,
                "Trigger Type": trigger_type,
                "Trigger Px": lvl,
                "Trigger Px Missing": (lvl is None),
                "Distance %": dist_pct,
                "Near Thresh %": (thr if (dist_pct is not None) else None),
                "Prox Band": band,
                "Side": side,
                "Trigger": trigger,
                "Action": action,
                "Op Note": op_note,
                "Actionable": bool(actionable),
                "Restricted?": "YES" if is_restricted else "NO",
            }
        )

    if not rows:
        return pd.DataFrame(
            columns=[
                "Bucket",
                "Tier",
                "WL Pri",
                "Ticker",
                "Alloc $",
                "Planned Shares",
                "Price",
                "Vol20 (ann)",
                "Trigger Type",
                "Trigger Px",
                "Distance %",
                "Near Thresh %",
                "Prox Band",
                "Side",
                "Trigger",
                "Action",
                "Op Note",
                "Actionable",
                "Restricted?",
            ]
        )

    df = pd.DataFrame(rows)

    # Sort:
    # 1) actionable first
    # 2) tier (PRIMARY before RESERVE)
    # 3) WL Pri ascending (1 = highest)
    # 4) band (IMMINENT first)
    # 5) closest distance
    tier_order = {"PRIMARY": 0, "RESERVE": 1, "—": 9}
    band_order = {"IMMINENT": 0, "NEAR": 1, "WATCH": 2, "FAR": 3, "—": 9, None: 9}

    df["__a"] = df["Actionable"].astype(int) * -1
    df["__tier"] = df["Tier"].map(tier_order).fillna(9)
    df["__pri"] = df["WL Pri"].fillna(9999).astype(float)
    df["__band"] = df["Prox Band"].map(band_order).fillna(9)
    df["__d"] = df["Distance %"].fillna(9999.0)

    df = df.sort_values(["__a", "__tier", "__pri", "__band", "__d", "Ticker"]).drop(columns=["__a", "__tier", "__pri", "__band", "__d"])
    return df
def build_advisories_view(
    advisories: List[Dict[str, Any]],
    *,
    pos_view: Optional[pd.DataFrame] = None,
    wl_view: Optional[pd.DataFrame] = None,
    price_map: Optional[Dict[str, float]] = None,
) -> pd.DataFrame:
    """Build an operator-facing Advisories table (best-effort).

    Notes
    -----
    - Advisories are *guidance*, not state. Workbook remains authoritative.
    - This builder is intentionally permissive: it supports both the canonical
      Protocol shape (`condition_numeric`) and common legacy/freeform fields
      (`condition`, `when`, `condition_text`).
    - Reactive evaluation is best-effort and depends on what views are provided.

    Returns
    -------
    DataFrame with columns:
    Priority | Scope | Ticker | Tag | Status | Condition | MetricValue | Text
    """

    def _norm_op(op: str) -> str:
        return str(op or "").strip()

    def _eval_op(lhs: float, op: str, rhs: float) -> Optional[bool]:
        opn = _norm_op(op)
        try:
            if opn in (">", "gt"):
                return lhs > rhs
            if opn in (">=", "gte"):
                return lhs >= rhs
            if opn in ("<", "lt"):
                return lhs < rhs
            if opn in ("<=", "lte"):
                return lhs <= rhs
            if opn in ("==", "=", "eq"):
                return lhs == rhs
            if opn in ("!=", "ne"):
                return lhs != rhs
        except Exception:
            return None
        return None

    # Fast index helpers (best-effort)
    pos_idx = None
    try:
        if isinstance(pos_view, pd.DataFrame) and ("Ticker" in pos_view.columns):
            pos_idx = pos_view.set_index("Ticker", drop=False)
    except Exception:
        pos_idx = None

    wl_idx = None
    try:
        if isinstance(wl_view, pd.DataFrame) and ("Ticker" in wl_view.columns):
            wl_idx = wl_view.set_index("Ticker", drop=False)
    except Exception:
        wl_idx = None

    px_map: Dict[str, float] = {}
    if isinstance(price_map, dict):
        for k, v in price_map.items():
            fv = safe_float(v)
            if fv is not None:
                px_map[str(k).strip().upper()] = float(fv)

    def _resolve_metric_value(metric: str, ticker: str) -> Optional[float]:
        """Resolve a numeric metric value for a (metric, ticker) pair."""
        m = str(metric or "").strip()
        t = str(ticker or "").strip().upper()

        # Allow "SPY:price" or "SPY.price" style metrics even if ticker not supplied separately.
        if (":" in m) and (not t):
            t_part, m_part = m.split(":", 1)
            t = t_part.strip().upper()
            m = m_part.strip()
        elif ("." in m) and (not t):
            t_part, m_part = m.split(".", 1)
            t = t_part.strip().upper()
            m = m_part.strip()

        key = re.sub(r"[^a-z0-9]+", "", m.lower())

        # Price
        if key in ("price", "last", "lastprice", "lastpx"):
            if t and t in px_map:
                return px_map[t]
            if pos_idx is not None and t in pos_idx.index:
                return safe_float(pos_idx.loc[t].get("Price"))
            if wl_idx is not None and t in wl_idx.index:
                return safe_float(wl_idx.loc[t].get("Price"))
            return None

        # Watchlist proximity
        if wl_idx is not None and t in wl_idx.index:
            wl_row = wl_idx.loc[t]
            if key in ("distance", "distancepct", "distpct"):
                return safe_float(wl_row.get("Distance %"))  # already percent
            if key in ("triggerdistancepct", "triggerdistpct", "triggerdistance"):
                # Canonical metric key: TRIGGER_DISTANCE_PCT
                return safe_float(wl_row.get("Distance %"))  # already percent
            if key in ("triggerpx", "trigger", "triggerprice", "triggerpx"):
                return safe_float(wl_row.get("Trigger Px"))

        # Position metrics
        if pos_idx is not None and t in pos_idx.index:
            p_row = pos_idx.loc[t]
            if key in ("stopbuffer", "stopbufferpct", "stopbuf", "stopbufpct"):
                return safe_float(p_row.get("Stop Buffer %"))
            if key in ("pl", "plpct", "pnl", "pnlpct"):
                # Column name varies a bit across versions
                return safe_float(p_row.get("P/L %")) if ("P/L %" in p_row) else safe_float(p_row.get("PL %"))
            if key in ("tp1gap", "tp1gappct"):
                return safe_float(p_row.get("TP1 Gap %"))
            if key in ("tp2gap", "tp2gappct"):
                return safe_float(p_row.get("TP2 Gap %"))
            if key in ("daysintrade", "daysintrd"):
                # Canonical metric key: DAYS_IN_TRADE
                return safe_float(p_row.get("Days In Trade"))

        return None

    rows: List[Dict[str, Any]] = []
    for a in (advisories or []):
        if not isinstance(a, dict):
            continue

        priority = str(a.get("priority") or "").strip().upper() or "MED"
        scope = str(a.get("scope") or "").strip() or "General"
        ticker = str(a.get("ticker") or a.get("symbol") or "").strip().upper()
        tag = str(a.get("tag") or "").strip()
        due = str(a.get("due") or "").strip()
        text = str(a.get("text") or "").strip()

        cond_disp = ""
        status = "STATIC"
        metric_val: Optional[float] = None

        cond_num = a.get("condition_numeric") if isinstance(a.get("condition_numeric"), dict) else None
        cond_text = str(a.get("condition_text") or a.get("condition") or a.get("when") or "").strip()

        if isinstance(cond_num, dict):
            metric = str(cond_num.get("metric") or "").strip()
            op = str(cond_num.get("op") or "").strip()
            target = safe_float(cond_num.get("value"))

            if metric and op and target is not None:
                base = f"{metric} {op} {cond_num.get('value')}"
                cond_disp = f"{ticker}: {base}" if ticker else base
                status = "PENDING"

                # Best-effort reactive evaluation
                metric_val = _resolve_metric_value(metric, ticker)
                if metric_val is None:
                    status = "UNKNOWN"
                else:
                    verdict = _eval_op(float(metric_val), op, float(target))
                    status = "TRIGGERED" if verdict else "PENDING"
            elif cond_text:
                cond_disp = cond_text
        elif cond_text:
            cond_disp = cond_text

        rows.append(
            {
                "Priority": priority,
                "Due": due,
                "Scope": scope,
                "Ticker": ticker,
                "Tag": tag,
                "Status": status,
                "Condition": cond_disp,
                "MetricValue": metric_val,
                "Text": text,
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    # Sort: triggered first, then priority.
    status_rank = {"TRIGGERED": 0, "PENDING": 1, "UNKNOWN": 2, "STATIC": 3}
    pri_rank = {"HIGH": 0, "MED": 1, "LOW": 2}
    df["__sr"] = df["Status"].map(status_rank).fillna(9)
    df["__pr"] = df["Priority"].map(pri_rank).fillna(9)
    df = df.sort_values(["__sr", "__pr", "Due", "Scope", "Ticker"], na_position="last").drop(columns=["__sr", "__pr"])

    # Column order (stable)
    cols = ["Priority", "Due", "Scope", "Ticker", "Tag", "Status", "Condition", "MetricValue", "Text"]
    return df[cols]

def style_watchlist(df: pd.DataFrame) -> "pd.io.formats.style.Styler":
    """Return a Pandas Styler for the Watchlist with soft proximity tints.

    Styling rules (v4.0.3):
    - Only tint the **Distance %** column (avoid high-contrast full-row blocks).
    - Actionable (<0.5%): soft tint (alpha=0.15)
    - Radar (<1.5%): very faint tint (alpha=0.05)
    - Far: transparent
    - Color: green if Side == Above, red if Side == Below (best-effort).
    """
    try:
        if df is None:
            return pd.DataFrame().style
        if "Distance %" not in df.columns:
            return df.style
    except Exception:
        try:
            return df.style
        except Exception:
            return pd.DataFrame().style

    sides = df["Side"] if "Side" in df.columns else None

    def _style_distance(col: pd.Series):
        out = []
        for idx, val in col.items():
            d = safe_float(val)
            if d is None:
                out.append("")
                continue

            alpha = 0.0
            if d < 0.5:
                alpha = 0.15
            elif d < 1.5:
                alpha = 0.05

            if alpha <= 0:
                out.append("")
                continue

            side = ""
            try:
                side = str(sides.loc[idx]) if sides is not None else ""
            except Exception:
                side = ""

            is_below = side.strip().lower().startswith("below")
            rgba = f"rgba(255, 0, 0, {alpha})" if is_below else f"rgba(0, 255, 0, {alpha})"
            out.append(f"background-color: {rgba};")
        return out

    try:
        return df.style.apply(_style_distance, axis=0, subset=["Distance %"])
    except Exception:
        # Safe-fail: never crash the cockpit because styling failed.
        return df.style


# =========================
# UI helpers (optional)
# =========================

def style_holdings_sleeve(df: pd.DataFrame) -> "pd.io.formats.style.Styler":
    """Soft sleeve coding for Holdings/Open Positions tables.

    - Conviction: gold/yellow tint + left accent
    - Core: blue/neutral tint + left accent

    Returned as a Pandas Styler so call sites can use `st.dataframe(styler, ...)`.
    """
    try:
        if df is None or df.empty:
            return pd.DataFrame().style
        if "Sleeve" not in df.columns:
            return df.style
    except Exception:
        try:
            return df.style
        except Exception:
            return pd.DataFrame().style

    def _row_style(row: pd.Series):
        sleeve = _norm_sleeve(row.get("Sleeve"))
        free_roll = str(row.get("Free Roll") or "").upper().strip() == "FREE ROLL"
        if sleeve == "Conviction":
            css = "background-color: rgba(219, 147, 52, 0.12); border-left: 6px solid rgba(219, 147, 52, 0.65);"
        elif sleeve == "Core":
            css = "background-color: rgba(56, 139, 253, 0.10); border-left: 6px solid rgba(56, 139, 253, 0.55);"
        else:
            css = "border-left: 6px solid rgba(0,0,0,0);"
        if free_roll:
            css = css + " box-shadow: inset 0 0 0 2px rgba(34, 197, 94, 0.65), inset 0 0 0 4px rgba(234, 179, 8, 0.45);"
        return [css] * len(row)

    try:
        return df.style.apply(_row_style, axis=1)
    except Exception:
        return df.style


_ASSET_FRAME_INSTALLED = False


def install_asset_frame() -> None:
    """Install a lightweight 'Asset Frame' wrapper around Streamlit dataframes.

    Why:
    - We want a visual frame (border) around the Holdings/Open Positions table.
    - We want sleeve coding (Core vs Conviction) without threading new UI code through
      every call site.

    Behavior:
    - Only intercepts `st.dataframe(...)` calls when the underlying DataFrame has a
      `Sleeve` column AND the canonical Holdings columns (`Ticker`, `Price`).
    - Wraps the table in `st.container(border=True)`.
    - Applies `style_holdings_sleeve(...)` if a plain DataFrame is provided.

    Safety:
    - Best-effort only. Any failure falls back to the original Streamlit render.
    """
    global _ASSET_FRAME_INSTALLED
    if _ASSET_FRAME_INSTALLED:
        return

    try:
        import streamlit as st  # type: ignore
    except Exception:  # pragma: no cover
        return

    # Guard: if Streamlit already patched (hot-reload), do nothing.
    if getattr(st, "_stockos_asset_frame_installed", False):
        _ASSET_FRAME_INSTALLED = True
        return

    orig_df = st.dataframe

    def _wrapped_dataframe(data=None, *args, **kwargs):
        try:
            # Detect underlying DF (DataFrame or Styler)
            df0 = None
            if isinstance(data, pd.DataFrame):
                df0 = data
            else:
                # Pandas Styler exposes `.data` in most versions
                df0 = getattr(data, "data", None)
                if not isinstance(df0, pd.DataFrame):
                    df0 = None

            if df0 is not None:
                cols = set(str(c) for c in df0.columns)
                if {"Ticker", "Price", "Sleeve"}.issubset(cols):
                    render_obj = data
                    if isinstance(data, pd.DataFrame):
                        render_obj = style_holdings_sleeve(data)
                    with st.container(border=True):
                        return orig_df(render_obj, *args, **kwargs)
        except Exception:
            # Hard safety: never break the cockpit for a styling feature.
            pass
        return orig_df(data, *args, **kwargs)

    st.dataframe = _wrapped_dataframe  # type: ignore
    st._stockos_asset_frame_installed = True  # type: ignore
    _ASSET_FRAME_INSTALLED = True
