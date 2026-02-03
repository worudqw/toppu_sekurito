"""Watchlist schema validation helpers.

Release: v10.0.1 (2026-02-03)
Goal
----
Provide a deterministic, cockpit-friendly validation layer for `plan.json` watchlists:
- Show *what* is missing (ticker → missing fields) without guesswork.
- Optionally block Entry-trigger ping generation until fixed.

Hard rule
---------
Validation is **read-only** and must not mutate workbook or plan.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import pandas as pd

from .utils import safe_float


# Protocol v5.0+: trigger_px is REQUIRED for watchlist items.
WATCHLIST_REQUIRED_FIELDS = ["ticker", "trigger_px"]

# Helpful (not required) fields for cockpit UX.
WATCHLIST_RECOMMENDED_FIELDS = ["trigger", "action", "operator_note", "trigger_type", "tier", "priority", "alloc_usd", "planned_shares"]

_ALLOWED_TRIGGER_TYPES = {"Entry L1", "Entry L2", "TP1", "TP2", "Invalidation"}


def _norm_ticker(x: Any) -> str:
    t = str(x or "").upper().strip()
    return t


def validate_watchlist_items(watchlist: Any) -> Tuple[pd.DataFrame, bool]:
    """Return (validation_df, ok).

    validation_df columns
    ---------------------
    - Row: int
    - Ticker: str
    - Missing: comma-separated missing field names
    - Invalid: comma-separated invalid field notes
    """
    rows: List[Dict[str, Any]] = []
    wl = watchlist if isinstance(watchlist, list) else []

    for i, item in enumerate(wl):
        if not isinstance(item, dict):
            rows.append({"Row": i, "Ticker": "—", "Missing": "ticker, trigger_px", "Invalid": "row is not an object"})
            continue

        t = _norm_ticker(item.get("ticker"))
        missing: List[str] = []
        invalid: List[str] = []

        if not t:
            missing.append("ticker")

        # trigger_px required + numeric
        trig_px_raw = item.get("trigger_px")
        if trig_px_raw is None or str(trig_px_raw).strip() == "":
            missing.append("trigger_px")
        else:
            if safe_float(trig_px_raw) is None:
                invalid.append("trigger_px (not numeric)")

        # trigger_type optional but if present must be valid
        trig_type = str(item.get("trigger_type") or "").strip()
        if trig_type:
            if trig_type not in _ALLOWED_TRIGGER_TYPES:
                invalid.append("trigger_type (unexpected)")

        # Recommended fields (informational)
        for k in WATCHLIST_RECOMMENDED_FIELDS:
            if k in {"ticker", "trigger_px"}:
                continue
            if item.get(k) is None or str(item.get(k)).strip() == "":
                # Only flag as missing if it's one of the "readability" fields (trigger/action)
                if k in {"trigger", "action"}:
                    missing.append(k)

        if missing or invalid:
            rows.append(
                {
                    "Row": i,
                    "Ticker": t if t else f"(row {i})",
                    "Missing": ", ".join(sorted(set(missing))),
                    "Invalid": ", ".join(sorted(set(invalid))),
                }
            )

    df = pd.DataFrame(rows)
    ok = df.empty
    return df, ok


def block_entry_triggers_needed(watchlist: Any) -> bool:
    """Return True if the watchlist has schema errors severe enough to block Entry triggers."""
    df, ok = validate_watchlist_items(watchlist)
    if ok:
        return False
    # Block if ANY row missing/invalid trigger_px (protocol-critical).
    if not df.empty:
        bad = df[(df["Missing"].astype(str).str.contains("trigger_px")) | (df["Invalid"].astype(str).str.contains("trigger_px"))]
        return not bad.empty
    return False
