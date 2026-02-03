"""stockos_cockpit.delta_detector

Workbook delta detector (cockpit-side).

Purpose
-------
When a new workbook is uploaded, the cockpit can compare it to the previously
loaded workbook snapshot and generate a *best-effort* "Executed:" list for the
Delta Ping template.

This is advisory-only:
- Workbook remains the state machine (authoritative).
- This delta detector never writes to the workbook.
- If we cannot infer a fill price, we leave it blank for the operator.

Release: v10.0.1 (2026-02-03)
"""

from __future__ import annotations

from datetime import datetime
import hashlib
import os
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .utils import safe_float


def normalize_account_ns(s: str) -> str:
    """Normalize an account namespace string for st.session_state keys."""
    txt = str(s or "").strip().lower()
    if txt.startswith("prod"):
        return "production"
    if txt.startswith("sand"):
        return "sandbox"
    if not txt:
        return "single"
    return txt


def workbook_identity(*, raw_bytes: Optional[bytes], path: Optional[str]) -> Optional[str]:
    """Return a stable-ish identity string for a workbook load.

    Prefer file bytes (upload / persisted bytes). Fallback to disk path + mtime.
    """
    if raw_bytes:
        try:
            return hashlib.md5(raw_bytes).hexdigest()
        except Exception:
            return None
    p = str(path or "").strip()
    if not p:
        return None
    try:
        mtime = os.path.getmtime(p)
        return f"path:{p}:{mtime}"
    except Exception:
        return f"path:{p}"


def _iso_date(x: Any) -> str:
    try:
        if x is None:
            return ""
        if hasattr(x, "date"):
            # datetime / Timestamp
            d = x.date() if hasattr(x, "hour") else x
            return str(d)
        return str(x)
    except Exception:
        return ""


def _fmt_qty(x: Any) -> str:
    q = safe_float(x)
    if q is None:
        return ""
    # If it's basically an int, render as int.
    try:
        if abs(q - round(q)) < 1e-6:
            return str(int(round(q)))
    except Exception:
        pass
    # Otherwise, render compact without trailing zeros.
    try:
        s = f"{q:.4f}".rstrip("0").rstrip(".")
        return s
    except Exception:
        return str(q)


def _fmt_px(x: Any) -> str:
    px = safe_float(x)
    if px is None:
        return ""
    try:
        return f"{px:.2f}"
    except Exception:
        return str(px)


def _row_sig(r: pd.Series, *, kind: str) -> Tuple:
    """Signature for detecting 'new' rows between snapshots.

    Notes
    -----
    We intentionally use a small signature (ticker + key economics) so minor
    edits to Notes don't break detection.
    """
    t = str(r.get("Ticker") or "").upper().strip()
    sh = round(safe_float(r.get("Shares") or 0) or 0.0, 6)
    if kind == "closed":
        return (
            "CLOSED",
            t,
            _iso_date(r.get("ExitDate")),
            round(safe_float(r.get("ExitPrice") or 0) or 0.0, 6),
            sh,
        )
    return (
        "OPEN",
        t,
        _iso_date(r.get("EntryDate")),
        round(safe_float(r.get("EntryPrice") or 0) or 0.0, 6),
        sh,
    )


def compute_trade_table_delta(prev: pd.DataFrame, curr: pd.DataFrame) -> Dict[str, Any]:
    """Compute a best-effort delta between two *normalized* trade tables.

    Inputs are expected to look like the output of normalize_positions_df():
    columns include Status, Ticker, Shares, EntryDate, EntryPrice, ExitDate, ExitPrice.

    Notes
    -----
    This detector is intentionally conservative. It is meant to infer *executed* trades,
    not bookkeeping edits.

    Common workbook workflows that are NOT executions (and should not produce BOUGHT lines):
    - Filling missing EntryPrice/EntryDate after the fact
    - Split-row partials: closing one row and creating a new OPEN "runner" row with remaining shares

    Therefore, we gate OPEN-row "BOUGHT" detections by **net open-share increases** per ticker,
    with one exception: a "full close + re-open" (same ticker) can emit both SOLD + BOUGHT.
    """
    out: Dict[str, Any] = {
        "generated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
        "events": [],
        "summary": "",
    }

    if prev is None or curr is None or not isinstance(prev, pd.DataFrame) or not isinstance(curr, pd.DataFrame):
        out["summary"] = "Delta unavailable (missing snapshots)."
        return out

    if prev.empty or curr.empty:
        out["summary"] = "Delta unavailable (empty snapshots)."
        return out

    for df in (prev, curr):
        if "Ticker" in df.columns:
            df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()
        if "Status" in df.columns:
            df["Status"] = df["Status"].astype(str).str.upper().str.strip()

    prev_open = prev[prev["Status"].astype(str).str.upper().str.strip() == "OPEN"].copy()
    curr_open = curr[curr["Status"].astype(str).str.upper().str.strip() == "OPEN"].copy()
    prev_closed = prev[prev["Status"].astype(str).str.upper().str.strip() == "CLOSED"].copy()
    curr_closed = curr[curr["Status"].astype(str).str.upper().str.strip() == "CLOSED"].copy()

    # ------------------------------------------------------------------
    # New CLOSED / OPEN rows (row-level diffs)
    # ------------------------------------------------------------------
    prev_closed_sigs: set = set()
    try:
        prev_closed_sigs = set([_row_sig(r, kind="closed") for _, r in prev_closed.iterrows()])
    except Exception:
        prev_closed_sigs = set()

    new_closed_rows: List[pd.Series] = []
    try:
        for _, r in curr_closed.iterrows():
            sig = _row_sig(r, kind="closed")
            if sig not in prev_closed_sigs:
                new_closed_rows.append(r)
    except Exception:
        new_closed_rows = []

    prev_open_sigs: set = set()
    try:
        prev_open_sigs = set([_row_sig(r, kind="open") for _, r in prev_open.iterrows()])
    except Exception:
        prev_open_sigs = set()

    new_open_rows: List[pd.Series] = []
    try:
        for _, r in curr_open.iterrows():
            sig = _row_sig(r, kind="open")
            if sig not in prev_open_sigs:
                new_open_rows.append(r)
    except Exception:
        new_open_rows = []

    # ------------------------------------------------------------------
    # Aggregate open shares per ticker (for trims/adds + gating)
    # ------------------------------------------------------------------
    def _agg_open_shares(df: pd.DataFrame) -> Dict[str, float]:
        outm: Dict[str, float] = {}
        try:
            for t, g in df.groupby("Ticker"):
                s = 0.0
                for x in g.get("Shares", pd.Series([None] * len(g))).tolist():
                    v = safe_float(x)
                    if v is None:
                        continue
                    s += float(v)
                outm[str(t).upper().strip()] = s
        except Exception:
            pass
        return outm

    prev_open_sh = _agg_open_shares(prev_open)
    curr_open_sh = _agg_open_shares(curr_open)

    # Raw totals from row-level diffs (used for "full close + re-open" heuristic)
    sold_total: Dict[str, float] = {}
    for r in new_closed_rows:
        t = str(r.get("Ticker") or "").upper().strip()
        q = safe_float(r.get("Shares"))
        if not t or q is None:
            continue
        sold_total[t] = sold_total.get(t, 0.0) + float(q)

    bought_total: Dict[str, float] = {}
    for r in new_open_rows:
        t = str(r.get("Ticker") or "").upper().strip()
        q = safe_float(r.get("Shares"))
        if not t or q is None:
            continue
        bought_total[t] = bought_total.get(t, 0.0) + float(q)

    tol = 1e-6

    def _full_close_and_reopen(t: str) -> bool:
        """Heuristic: baseline shares were fully sold, but the ticker is still OPEN now (re-entry)."""
        try:
            prev_q = float(prev_open_sh.get(t, 0.0) or 0.0)
            curr_q = float(curr_open_sh.get(t, 0.0) or 0.0)
            sold_q = float(sold_total.get(t, 0.0) or 0.0)
            return (prev_q > tol) and (curr_q > tol) and (sold_q >= (prev_q - tol))
        except Exception:
            return False

    events: List[Dict[str, Any]] = []
    sold_included: Dict[str, float] = {}
    bought_included: Dict[str, float] = {}

    # ------------------------------------------------------------------
    # Record explicit row-based executions first (best quality),
    # but gate them to avoid false positives from bookkeeping edits.
    # ------------------------------------------------------------------
    for r in new_closed_rows:
        t = str(r.get("Ticker") or "").upper().strip()
        q = safe_float(r.get("Shares"))
        px = safe_float(r.get("ExitPrice"))
        dt = _iso_date(r.get("ExitDate"))
        if not t or q is None:
            continue

        prev_q = float(prev_open_sh.get(t, 0.0) or 0.0)
        curr_q = float(curr_open_sh.get(t, 0.0) or 0.0)
        delta_open = curr_q - prev_q

        # Only treat this CLOSED row as an executed sell if:
        # - the ticker was open in the previous snapshot, AND
        # - either open shares declined (trim/exit) OR this is a full close + re-open.
        if not (prev_q > tol):
            continue
        if not (delta_open < -tol or _full_close_and_reopen(t)):
            continue

        events.append(
            {
                "action": "SOLD",
                "ticker": t,
                "qty": float(q),
                "price": float(px) if px is not None else None,
                "date": dt,
                "source": "workbook_row:CLOSED",
            }
        )
        sold_included[t] = sold_included.get(t, 0.0) + float(q)

    for r in new_open_rows:
        t = str(r.get("Ticker") or "").upper().strip()
        q = safe_float(r.get("Shares"))
        px = safe_float(r.get("EntryPrice"))
        dt = _iso_date(r.get("EntryDate"))
        if not t or q is None:
            continue

        prev_q = float(prev_open_sh.get(t, 0.0) or 0.0)
        curr_q = float(curr_open_sh.get(t, 0.0) or 0.0)
        delta_open = curr_q - prev_q

        # Treat OPEN rows as buys ONLY when there is a net open-share increase,
        # OR when we have a full close + re-open heuristic (re-entry).
        if not (delta_open > tol or _full_close_and_reopen(t)):
            continue

        events.append(
            {
                "action": "BOUGHT",
                "ticker": t,
                "qty": float(q),
                "price": float(px) if px is not None else None,
                "date": dt,
                "source": "workbook_row:OPEN",
            }
        )
        bought_included[t] = bought_included.get(t, 0.0) + float(q)

    # ------------------------------------------------------------------
    # Residual trims/adds inferred from open-share deltas (lower quality, but useful)
    # ------------------------------------------------------------------
    tickers = sorted(set(list(prev_open_sh.keys()) + list(curr_open_sh.keys())))
    for t in tickers:
        prev_q = float(prev_open_sh.get(t, 0.0) or 0.0)
        curr_q = float(curr_open_sh.get(t, 0.0) or 0.0)
        delta = curr_q - prev_q

        # delta < 0 => sold/trimmed
        if delta < -tol:
            implied = abs(delta)
            already = float(sold_included.get(t, 0.0) or 0.0)
            residual = implied - already
            if residual > tol:
                events.append(
                    {
                        "action": "SOLD",
                        "ticker": t,
                        "qty": float(residual),
                        "price": None,
                        "date": "",
                        "source": "inferred_open_shares",
                    }
                )

        # delta > 0 => bought/added
        if delta > tol:
            implied = delta
            already = float(bought_included.get(t, 0.0) or 0.0)
            residual = implied - already
            if residual > tol:
                events.append(
                    {
                        "action": "BOUGHT",
                        "ticker": t,
                        "qty": float(residual),
                        "price": None,
                        "date": "",
                        "source": "inferred_open_shares",
                    }
                )

    # Sort: sells first, then buys, then ticker
    def _sort_key(e: Dict[str, Any]) -> Tuple:
        return (0 if e.get("action") == "SOLD" else 1, str(e.get("ticker") or ""), -float(e.get("qty") or 0.0))

    events = sorted(events, key=_sort_key)
    out["events"] = events

    if not events:
        out["summary"] = "No executed deltas detected between workbook snapshots."
        return out

    sells = sum(1 for e in events if e.get("action") == "SOLD")
    buys = sum(1 for e in events if e.get("action") == "BOUGHT")
    out["summary"] = f"Detected {len(events)} executed delta(s): {sells} sell/trim, {buys} buy/add."
    return out

def format_executed_lines(events: List[Dict[str, Any]]) -> List[str]:
    """Format a list of executed lines for the Delta Ping template."""
    lines: List[str] = []
    for e in events or []:
        a = str(e.get("action") or "").upper().strip()
        t = str(e.get("ticker") or "").upper().strip()
        qty = _fmt_qty(e.get("qty"))
        px = _fmt_px(e.get("price"))
        src = str(e.get("source") or "").strip()

        if not t or not a:
            continue

        if a == "SOLD":
            if px:
                lines.append(f"- SOLD: {t} {qty} @ {px} (reason: TP / stop / discretion)  # {src}")
            else:
                lines.append(f"- SOLD: {t} {qty} @ {{fill}} (reason: TP / stop / discretion)  # {src}")
        elif a == "BOUGHT":
            if px:
                lines.append(f"- BOUGHT: {t} {qty} @ {px}  # {src}")
            else:
                lines.append(f"- BOUGHT: {t} {qty} @ {{fill}}  # {src}")
        else:
            lines.append(f"- {a}: {t} {qty} @ {px}  # {src}")
    return lines
