"""Probability Hardening Scorecard (operator-facing, indicators-only).

Release: v10.0.1 (2026-02-03)
Goal
----
Surface a small set of measurable "confidence signals" so the operator can see:
- whether the deterministic process layer is intact
- where data integrity / drift might be degrading outcomes

Non-goals
---------
- This is NOT a trading recommendation engine.
- Does not mutate workbook/plan.
- Does not promise profits (market outcomes remain probabilistic).

Hard rules
----------
- Workbook (.xlsx) is the single source of truth (state machine).
- Plan Packet JSON is fallback only.
- Live prices are visual-only (never treated as state).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .constants import PROTOCOL_VERSION, COCKPIT_VERSION, TRADING_OS_TEMPLATE_VERSION
from .registry import WORKBOOK_CONFIG, artifact_filenames
from .schema_map import validate_plan_packet
from .workbook_io import validate_workbook_integrity


@dataclass(frozen=True)
class ScoreItem:
    name: str
    status: str  # OK | WARN | BAD | UNKNOWN
    why: str


def _status_from_warnings(warnings: List[str], *, bad_tokens: Tuple[str, ...]) -> Tuple[str, str]:
    if not warnings:
        return "OK", "OK"
    for w in warnings:
        if any(tok.lower() in str(w).lower() for tok in bad_tokens):
            return "BAD", str(w)
    return "WARN", f"{len(warnings)} warning(s)"


def build_probability_hardening_scorecard(
    *,
    workbook: Any,
    selected_sheet: str,
    positions_open: Optional[pd.DataFrame],
    pos_view: Optional[pd.DataFrame],
    plan: Dict[str, Any],
    alignment_df: Optional[pd.DataFrame],
    alignment_summary: Optional[Dict[str, Any]],
    data_health: Any,
    restricted_picks: List[str],
) -> List[ScoreItem]:
    """Build scorecard items (safe, deterministic, best-effort)."""
    items: List[ScoreItem] = []

    # 1) Workbook Integrity
    if workbook is None:
        items.append(ScoreItem("Workbook Integrity", "BAD", "No workbook loaded."))
    else:
        try:
            warnings = validate_workbook_integrity(workbook, selected_sheet)
        except Exception as e:
            warnings = [f"Validator failed: {e}"]

        st, why = _status_from_warnings(
            warnings,
            bad_tokens=("Selected trading sheet", "Could not locate trade table header", "Workbook is None"),
        )
        items.append(ScoreItem("Workbook Integrity", st, why))

    # 2) Plan Packet Validity
    if not plan:
        items.append(ScoreItem("Plan Packet Validity", "UNKNOWN", "No plan.json loaded (workbook-only mode)."))
    else:
        try:
            status, warnings = validate_plan_packet(plan)
        except Exception as e:
            status, warnings = "WARN", [f"Validator failed: {e}"]

        if status == "OK":
            items.append(ScoreItem("Plan Packet Validity", "OK", "OK"))
        else:
            why = warnings[0] if warnings else "Schema warnings"
            items.append(ScoreItem("Plan Packet Validity", "WARN", why))

    # 3) Provenance Drift (WB vs Plan)
    if (alignment_df is None) or getattr(alignment_df, "empty", True):
        if plan:
            items.append(ScoreItem("Provenance Drift", "UNKNOWN", "Alignment report unavailable (modular core degraded or report build failed)."))
        else:
            items.append(ScoreItem("Provenance Drift", "UNKNOWN", "Alignment report unavailable (modular core degraded or report build failed)."))
    else:
        try:
            drift_ct = int((alignment_df.get("Any Drift") == True).sum()) if "Any Drift" in alignment_df.columns else 0  # noqa: E712
        except Exception:
            drift_ct = 0

        if drift_ct <= 0:
            items.append(ScoreItem("Provenance Drift", "OK", "0 tickers drifted"))
        else:
            items.append(ScoreItem("Provenance Drift", "WARN", f"{drift_ct} ticker(s) drifted (WB vs Plan)"))

    # 4) Risk Envelope Coverage (Stops / Time Stops)
    if pos_view is None or getattr(pos_view, "empty", True):
        items.append(ScoreItem("Risk Envelope Coverage", "UNKNOWN", "No open positions view."))
    else:
        miss_stop = 0
        miss_ts = 0
        try:
            if "Stop" in pos_view.columns:
                miss_stop = int(pos_view["Stop"].isna().sum())
            if "Time Stop (days)" in pos_view.columns:
                miss_ts = int(pos_view["Time Stop (days)"].isna().sum())
        except Exception:
            miss_stop, miss_ts = 0, 0

        if miss_stop > 0:
            items.append(ScoreItem("Risk Envelope Coverage", "BAD", f"{miss_stop} open position(s) missing Stop"))
        elif miss_ts > 0:
            items.append(ScoreItem("Risk Envelope Coverage", "WARN", f"{miss_ts} open position(s) missing Time Stop"))
        else:
            items.append(ScoreItem("Risk Envelope Coverage", "OK", "Stops + Time Stops present"))

    # 5) Data Health (prices + freshness)
    if data_health is None:
        items.append(ScoreItem("Data Health", "UNKNOWN", "Data health pack unavailable (modular core degraded or compute failed)."))
    else:
        try:
            st = str(getattr(data_health, "status", "") or "").strip().upper() or "UNKNOWN"
            cov = getattr(data_health, "coverage_pct", None)
            age = getattr(data_health, "prices_age_min", None)
            why = "OK"
            if cov is not None:
                why = f"coverage {float(cov):.0f}%"
            if age is not None:
                why += f" | age {float(age):.0f}m"
            if st not in {"OK", "WARN", "BAD"}:
                st = "UNKNOWN"
        except Exception:
            st, why = "UNKNOWN", "Could not read health signals"
        items.append(ScoreItem("Data Health", st, why))

    # 6) Template / Version Sync (bundle hygiene)
    try:
        root = Path(__file__).resolve().parents[1]
        artifacts = artifact_filenames()
        must_exist = [artifacts.get(k) for k in ("protocol", "templates", "workflow", "manifest") if artifacts.get(k)]
        missing = [p for p in must_exist if p and (not (root / p).exists())]

        wb_v = None
        wb_b = None
        try:
            if workbook is not None and WORKBOOK_CONFIG.sheet_name in getattr(workbook, "sheetnames", []):
                ws = workbook[WORKBOOK_CONFIG.sheet_name]
                wb_v = ws[WORKBOOK_CONFIG.version_cell].value
                wb_b = ws[WORKBOOK_CONFIG.build_cell].value
        except Exception:
            wb_v, wb_b = None, None

        hard_mismatch = (PROTOCOL_VERSION != TRADING_OS_TEMPLATE_VERSION)
        wb_version_mismatch = (wb_v not in (None, "") and str(wb_v).strip() != PROTOCOL_VERSION)
        wb_build_mismatch = (wb_b not in (None, "") and str(wb_b).strip() != COCKPIT_VERSION)

        if hard_mismatch:
            items.append(ScoreItem("Template/Version Sync", "BAD", f"PROTOCOL_VERSION={PROTOCOL_VERSION} ≠ templates={TRADING_OS_TEMPLATE_VERSION}"))
        elif missing:
            items.append(ScoreItem("Template/Version Sync", "WARN", f"Missing {len(missing)} artifact(s)"))
        elif wb_version_mismatch or wb_build_mismatch:
            why_parts = []
            if wb_version_mismatch:
                why_parts.append(f"WB version={wb_v}")
            if wb_build_mismatch:
                why_parts.append(f"WB build={wb_b}")
            items.append(ScoreItem("Template/Version Sync", "WARN", " | ".join(why_parts)))
        else:
            items.append(ScoreItem("Template/Version Sync", "OK", "All synced"))
    except Exception as e:
        items.append(ScoreItem("Template/Version Sync", "UNKNOWN", f"Check failed: {e}"))

    # Optional: Restricted Picks Safety (open positions)
    if restricted_picks and pos_view is not None and (not getattr(pos_view, "empty", True)) and ("Ticker" in pos_view.columns):
        try:
            open_set = {str(x).upper().strip() for x in pos_view["Ticker"].tolist()}
            rp_set = {str(x).upper().strip() for x in restricted_picks}
            leaked = sorted([t for t in open_set if t in rp_set])
        except Exception:
            leaked = []
        if leaked:
            items.append(ScoreItem("Restricted Picks Safety", "WARN", "Open position(s) on restricted list: " + ", ".join(leaked)))
        else:
            items.append(ScoreItem("Restricted Picks Safety", "OK", "No open restricted tickers"))

    return items
