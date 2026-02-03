"""Profit capture indicators (operator-facing; advisory).

Release: v10.0.1 (2026-02-03)
Goal
----
Help the operator see when profit-taking / rotation pressure is building, without
adding friction or introducing new state.

Non-goals
---------
- Not a P&L predictor.
- Does not mutate workbook/plan.
- Does not create trade recommendations; it only summarizes existing alerts.

Hard rules
----------
- Workbook is authoritative state machine.
- Live prices are visual-only.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .workbook_io import find_trade_table_header, read_table
from .utils import safe_float


_PROFIT_NOW = (
    "TP2 HIT",
    "TP2 ZONE",
    "TP2 CLEARED",
    "TP1 HIT",
    "TP1 ZONE",
    "TP1 CLEARED",
)

_PROFIT_NEAR = (
    "TP2 NEAR",
    "TP1 NEAR",
)

_ROTATION = (
    "TIME STOP DUE",
    "TIME STOP SOON",
)

# Deterministic sort order for profit table
_ORDER: List[Tuple[str, int]] = [
    ("TP2 CLEARED", 10),
    ("TP2 HIT", 20),
    ("TP2 ZONE", 30),
    ("TP1 CLEARED", 40),
    ("TP1 HIT", 50),
    ("TP1 ZONE", 60),
    ("TP2 NEAR", 70),
    ("TP1 NEAR", 80),
    ("TIME STOP DUE", 90),
    ("TIME STOP SOON", 100),
]


def _profit_rank(alert: str) -> int:
    a = str(alert or "").upper()
    for sub, r in _ORDER:
        if sub in a:
            return int(r)
    return 999


def compute_profit_capture_headline(
    *,
    alerts: Any,
    pos_view: Optional[pd.DataFrame],
    near_stop_pct: Optional[float],
) -> Dict[str, Any]:
    """Return compact counts for the profit capture scorecard."""
    out: Dict[str, Any] = {
        "profit_actions_now": 0,
        "profit_near": 0,
        "rotation_due": 0,
        "giveback_risk_proxy": 0,
    }

    if alerts is not None and not getattr(alerts, "empty", True):
        try:
            a_ser = alerts.get("Alert") if isinstance(alerts, pd.DataFrame) else None
            if a_ser is not None:
                s = a_ser.astype(str).str.upper()
                out["profit_actions_now"] = int(s.apply(lambda x: any(k in x for k in _PROFIT_NOW)).sum())
                out["profit_near"] = int(s.apply(lambda x: any(k in x for k in _PROFIT_NEAR)).sum())
                out["rotation_due"] = int(s.apply(lambda x: any(k in x for k in _ROTATION)).sum())
        except Exception:
            pass

    # Giveback risk proxy: profitable positions that are also close to stop
    if pos_view is not None and (not getattr(pos_view, "empty", True)):
        try:
            near = float(near_stop_pct) if near_stop_pct is not None else None
        except Exception:
            near = None

        try:
            if (near is not None) and ("P/L %" in pos_view.columns) and ("Stop Buffer %" in pos_view.columns):
                pnl = pd.to_numeric(pos_view["P/L %"], errors="coerce")
                buf = pd.to_numeric(pos_view["Stop Buffer %"], errors="coerce")
                out["giveback_risk_proxy"] = int(((pnl > 0) & (buf <= near)).sum())
        except Exception:
            pass

    return out


def build_profit_capture_table(
    *,
    alerts: Any,
    pos_view: Optional[pd.DataFrame],
    limit: int = 10,
) -> pd.DataFrame:
    """Return a compact table of profit/rotation-related alerts enriched with position fields."""
    if alerts is None or getattr(alerts, "empty", True):
        return pd.DataFrame()

    df = alerts.copy()
    if "Alert" not in df.columns or "Ticker" not in df.columns:
        return pd.DataFrame()

    # Keep only profit/rotation alerts
    try:
        df["_a"] = df["Alert"].astype(str).str.upper()
        keep = df["_a"].apply(lambda x: any(k in x for k in _PROFIT_NOW + _PROFIT_NEAR + _ROTATION))
        df = df[keep].copy()
    except Exception:
        return pd.DataFrame()

    if df.empty:
        return pd.DataFrame()

    df["_rank"] = df["Alert"].astype(str).apply(_profit_rank)

    # Enrich with pos_view
    if pos_view is not None and (not getattr(pos_view, "empty", True)) and ("Ticker" in pos_view.columns):
        try:
            cols = [
                c
                for c in [
                    "Ticker",
                    "Sleeve",
                    "Price",
                    "TP1",
                    "TP2",
                    "TP1 Gap %",
                    "TP2 Gap %",
                    "Days In Trade",
                    "Time Stop (days)",
                    "Stop Buffer %",
                    "Lvl Src",
                ]
                if c in pos_view.columns
            ]
            pv = pos_view[cols].copy()
            df = df.merge(pv, on="Ticker", how="left")
        except Exception:
            pass

    # TP Gap % = whichever target is relevant for the alert
    if ("TP1 Gap %" in df.columns) or ("TP2 Gap %" in df.columns):
        def _tp_gap(row) -> object:
            a = str(row.get("Alert") or "").upper()
            if "TP2" in a:
                return row.get("TP2 Gap %")
            if "TP1" in a:
                return row.get("TP1 Gap %")
            return None
        try:
            df["TP Gap %"] = df.apply(_tp_gap, axis=1)
        except Exception:
            pass

    # Sort
    try:
        df = df.sort_values(["_rank", "Ticker"], ascending=[True, True])
    except Exception:
        pass

    # Column order (best-effort)
    show_cols = [c for c in [
        "Priority",
        "Ticker",
        "Alert",
        "Price",
        "TP1",
        "TP2",
        "TP Gap %",
        "Days In Trade",
        "Time Stop (days)",
        "Stop Buffer %",
        "Sleeve",
        "Lvl Src",
        "Detail",
    ] if c in df.columns]

    try:
        df_out = df[show_cols].copy()
    except Exception:
        df_out = df.copy()

    try:
        return df_out.head(int(limit))
    except Exception:
        return df_out


@dataclass(frozen=True)
class RealizedPerf:
    closed_trades: int
    realized_pl: float
    win_rate: Optional[float]
    avg_win: Optional[float]
    avg_loss: Optional[float]
    payoff: Optional[float]


def compute_realized_perf_from_week_sheet(workbook: Any, sheet_name: str) -> Optional[RealizedPerf]:
    """Compute deterministic realized performance from the current week sheet trade table (Status=Closed).

    This intentionally does NOT rely on cached formula outputs.
    """
    if workbook is None:
        return None
    if not sheet_name or sheet_name not in getattr(workbook, "sheetnames", []):
        return None

    try:
        ws = workbook[sheet_name]
        header_row = find_trade_table_header(ws)
        df = read_table(ws, header_row=header_row)
    except Exception:
        return None

    if df is None or df.empty:
        return None

    # Normalize columns (best effort)
    cols = {c: str(c).strip() for c in df.columns}
    df = df.rename(columns=cols)

    def _col(name: str) -> Optional[str]:
        for c in df.columns:
            if str(c).strip().lower() == name.lower():
                return c
        return None

    c_status = _col("Status")
    c_entry = _col("Entry Price")
    c_exit = _col("Exit Price")
    c_sh = _col("Shares")
    if not (c_status and c_entry and c_exit and c_sh):
        return None

    try:
        st = df[c_status].astype(str).str.upper().str.strip()
        closed = df[st == "CLOSED"].copy()
    except Exception:
        return None

    if closed.empty:
        return RealizedPerf(closed_trades=0, realized_pl=0.0, win_rate=None, avg_win=None, avg_loss=None, payoff=None)

    entry = pd.to_numeric(closed[c_entry], errors="coerce")
    exit_ = pd.to_numeric(closed[c_exit], errors="coerce")
    sh = pd.to_numeric(closed[c_sh], errors="coerce")

    pnl = (exit_ - entry) * sh
    pnl = pnl.dropna()

    if pnl.empty:
        return RealizedPerf(closed_trades=int(len(closed)), realized_pl=0.0, win_rate=None, avg_win=None, avg_loss=None, payoff=None)

    realized_pl = float(pnl.sum())
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]

    win_rate = float(len(wins)) / float(len(pnl)) if len(pnl) > 0 else None
    avg_win = float(wins.mean()) if len(wins) > 0 else None
    avg_loss = float(losses.mean()) if len(losses) > 0 else None
    payoff = None
    try:
        if (avg_win is not None) and (avg_loss is not None) and (avg_loss != 0):
            payoff = float(avg_win) / abs(float(avg_loss))
    except Exception:
        payoff = None

    return RealizedPerf(
        closed_trades=int(len(pnl)),
        realized_pl=realized_pl,
        win_rate=win_rate,
        avg_win=avg_win,
        avg_loss=avg_loss,
        payoff=payoff,
    )
