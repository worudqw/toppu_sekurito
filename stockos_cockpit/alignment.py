"""Plan ↔ Workbook alignment helpers (indicators-only).

Release: v10.0.1 (2026-02-03)
Purpose
-------
Give the operator high-confidence visibility into where each level shown on the
dashboard came from:

- Workbook (.xlsx) is authoritative (state machine).
- Plan Packet (plan.json) is a derived bridge (fallback only).
- If workbook and plan disagree, the cockpit must surface the drift and treat
  workbook as the source of truth.

Non-goals
---------
- Never mutates workbook, plan, or pings.
- Does not "fix" drift — it only reports it.
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

import pandas as pd

from .utils import safe_float


def _safe_int(x) -> Optional[int]:
    try:
        if x is None:
            return None
        fx = safe_float(x)
        if fx is None:
            return None
        return int(round(float(fx)))
    except Exception:
        return None


def _drift(a: Optional[float], b: Optional[float], tol: float) -> bool:
    if a is None or b is None:
        return False
    try:
        return abs(float(a) - float(b)) > float(tol)
    except Exception:
        return False


def build_level_alignment_report(
    positions_open: pd.DataFrame,
    plan_by_ticker: Dict[str, Dict],
    *,
    tol: float = 0.01,
) -> pd.DataFrame:
    """Return a per-ticker alignment table for level sources + drift."""
    if positions_open is None or positions_open.empty:
        return pd.DataFrame(
            columns=[
                "Ticker",
                "Stop (WB)",
                "Stop (Plan)",
                "Stop Used",
                "Stop Src",
                "TP1 (WB)",
                "TP1 (Plan)",
                "TP1 Used",
                "TP1 Src",
                "TP2 (WB)",
                "TP2 (Plan)",
                "TP2 Used",
                "TP2 Src",
                "TimeStop (WB)",
                "TimeStop (Plan)",
                "TimeStop Used",
                "TimeStop Src",
                "Any Drift",
            ]
        )

    rows = []
    for _, r in positions_open.iterrows():
        t = str(r.get("Ticker") or "").upper().strip()
        if not t:
            continue
        p = plan_by_ticker.get(t, {}) or {}

        # Workbook values (authoritative if present)
        wb_stop = safe_float(r.get("Stop"))
        wb_tp1 = safe_float(r.get("TP1"))
        wb_tp2 = safe_float(r.get("TP2"))
        wb_ts = _safe_int(r.get("TimeStopDays"))

        # Plan values (fallback)
        pl_stop = safe_float(p.get("stop"))
        pl_tp1 = safe_float(p.get("tp1"))
        pl_tp2 = safe_float(p.get("tp2"))
        pl_ts = _safe_int(p.get("time_stop_days"))

        # Used values (workbook wins if present)
        used_stop = wb_stop if wb_stop is not None else pl_stop
        used_tp1 = wb_tp1 if wb_tp1 is not None else pl_tp1
        used_tp2 = wb_tp2 if wb_tp2 is not None else pl_tp2
        used_ts = wb_ts if wb_ts is not None else pl_ts

        stop_src = "Workbook" if wb_stop is not None else ("Plan" if pl_stop is not None else "Missing")
        tp1_src = "Workbook" if wb_tp1 is not None else ("Plan" if pl_tp1 is not None else "Missing")
        tp2_src = "Workbook" if wb_tp2 is not None else ("Plan" if pl_tp2 is not None else "Missing")
        ts_src = "Workbook" if wb_ts is not None else ("Plan" if pl_ts is not None else "Missing")

        drift_stop = _drift(wb_stop, pl_stop, tol)
        drift_tp1 = _drift(wb_tp1, pl_tp1, tol)
        drift_tp2 = _drift(wb_tp2, pl_tp2, tol)
        drift_ts = False
        if wb_ts is not None and pl_ts is not None and wb_ts != pl_ts:
            drift_ts = True

        any_drift = bool(drift_stop or drift_tp1 or drift_tp2 or drift_ts)

        rows.append(
            {
                "Ticker": t,
                "Stop (WB)": wb_stop,
                "Stop (Plan)": pl_stop,
                "Stop Used": used_stop,
                "Stop Src": stop_src,
                "TP1 (WB)": wb_tp1,
                "TP1 (Plan)": pl_tp1,
                "TP1 Used": used_tp1,
                "TP1 Src": tp1_src,
                "TP2 (WB)": wb_tp2,
                "TP2 (Plan)": pl_tp2,
                "TP2 Used": used_tp2,
                "TP2 Src": tp2_src,
                "TimeStop (WB)": wb_ts,
                "TimeStop (Plan)": pl_ts,
                "TimeStop Used": used_ts,
                "TimeStop Src": ts_src,
                "Any Drift": any_drift,
            }
        )

    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out = out.sort_values(["Any Drift", "Ticker"], ascending=[False, True])
    return out


def summarize_alignment(alignment_df: pd.DataFrame) -> Dict[str, int]:
    """Return a compact summary dict for UI chips/notes."""
    if alignment_df is None or alignment_df.empty:
        return {
            "tickers": 0,
            "drift_tickers": 0,
            "missing_stop": 0,
            "missing_tp1": 0,
            "missing_tp2": 0,
        }

    drift_tickers = int(alignment_df["Any Drift"].sum()) if "Any Drift" in alignment_df.columns else 0
    missing_stop = int((alignment_df.get("Stop Src") == "Missing").sum()) if "Stop Src" in alignment_df.columns else 0
    missing_tp1 = int((alignment_df.get("TP1 Src") == "Missing").sum()) if "TP1 Src" in alignment_df.columns else 0
    missing_tp2 = int((alignment_df.get("TP2 Src") == "Missing").sum()) if "TP2 Src" in alignment_df.columns else 0

    return {
        "tickers": int(len(alignment_df)),
        "drift_tickers": drift_tickers,
        "missing_stop": missing_stop,
        "missing_tp1": missing_tp1,
        "missing_tp2": missing_tp2,
    }
