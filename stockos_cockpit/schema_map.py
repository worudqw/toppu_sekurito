"""Central schema + source map.

Release: v10.0.1 (2026-02-03)
Why this exists
---------------
St0ckOS has a rigid data contract:
- Workbook (.xlsx) is the state machine (authoritative).
- Plan Packet JSON (plan.json) is a derived bridge.
- Cockpit only visualizes deltas and generates copy/paste pings.

This module is the single place to answer:
"Where does this field come from?" and "What breaks if it changes?"

Hard rule
---------
Do not invent prices or positions.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import re

import pandas as pd

from .constants import PROTOCOL_VERSION
from .utils import safe_float


# ============================================================================
# Plan Packet (plan.json) schema (minimal contract, tolerant of extras)
# ============================================================================

PLAN_TOP_LEVEL_KEYS: List[str] = [
    "protocol_version",
    "as_of",
    "rev",
    "account_mode",
    "dashboard_mode",
    "risk_posture",
    "preference",
    "variance_budget",
    "latency_mode",
    "quote_scope",
    "benchmark",
    "advisories",
    "rotation_candidates",
    "positions",
    "watchlist",
    "plan_hash",
]

PLAN_POSITION_KEYS: List[str] = [
    "ticker",
    "side",
    "qty",
    "avg_cost",
    "entry",
    "stop",
    "tp1",
    "tp2",
    # Optional TP progress/state (v6.1.0+)
    "tp_stage",
    "tp1_done",
    "tp2_done",
    "time_stop_days",
    "notes",
    "operator_note",
]

PLAN_WATCHLIST_KEYS: List[str] = [
    "ticker",
    "side",
    "trigger_type",
    "trigger_px",
    "tier",
    "priority",
    "alloc_usd",
    "planned_shares",
    "context",
    "notes",
    "operator_note",
]


# ============================================================================
# Cockpit execution fields (what the operator sees)
# ============================================================================

EXECUTION_FIELD_SOURCES: List[Dict[str, str]] = [
    {
        "Field": "Price",
        "Source (primary)": "LIVE price feed",
        "Fallback": "(none; provider fallback only)",
        "Workbook column": "—",
        "Plan key": "—",
    },
    {
        "Field": "Sleeve",
        "Source (primary)": "Workbook (Ledger_Events)",
        "Fallback": "Plan Packet",
        "Workbook column": "Ledger_Events.Sleeve",
        "Plan key": "sleeve",
    },
    {
        "Field": "Free Roll",
        "Source (primary)": "Computed (Price vs Entry vs Stop)",
        "Fallback": "—",
        "Workbook column": "—",
        "Plan key": "—",
    },
    {
        "Field": "Stop",
        "Source (primary)": "Workbook",
        "Fallback": "Plan Packet",
        "Workbook column": "Stop",
        "Plan key": "stop",
    },
    {
        "Field": "TP1",
        "Source (primary)": "Workbook",
        "Fallback": "Plan Packet",
        "Workbook column": "TP1",
        "Plan key": "tp1",
    },
    {
        "Field": "TP2",
        "Source (primary)": "Workbook",
        "Fallback": "Plan Packet",
        "Workbook column": "TP2",
        "Plan key": "tp2",
    },
    {
        "Field": "Time Stop (days)",
        "Source (primary)": "Workbook",
        "Fallback": "Plan Packet",
        "Workbook column": "TimeStopDays",
        "Plan key": "time_stop_days",
    },
]


def schema_table() -> pd.DataFrame:
    """Human-readable mapping table used by the cockpit (Data Health panel)."""
    df = pd.DataFrame(EXECUTION_FIELD_SOURCES)
    df.insert(0, "Protocol", PROTOCOL_VERSION)
    return df


def validate_plan_packet(plan: Dict[str, Any]) -> Tuple[str, List[str]]:
    """Validate plan packet *shape* (not market values). Returns (status, warnings).

    Scope:
    - required top-level keys + types
    - common enum fields (account_mode / latency_mode / quote_scope)
    - basic watchlist item shape (ticker/trigger/action)
    """
    warnings: List[str] = []


    def _looks_numeric_guardrail(s: object) -> bool:
        """Heuristic: detect numeric-looking guardrails in freeform advisory text.

        We treat `condition_numeric` as required *when* the advisory expresses a
        numeric comparator (<=, >=, <, >, ==, !=) with a number.
        """
        try:
            txt = str(s or "").strip()
        except Exception:
            return False
        if not txt:
            return False
        # Comparator present...
        if not re.search(r"(<=|>=|==|!=|<|>)", txt):
            return False
        # ...and a number present.
        if not re.search(r"[-+]?\d+(?:\.\d+)?", txt):
            return False
        return True


    if not isinstance(plan, dict) or not plan:
        warnings.append("Plan packet is empty (workbook-only mode).")
        return "WARN", warnings

    # ---- Top-level required keys ----
    pv = str(plan.get("protocol_version") or "").strip()
    if not pv:
        warnings.append("Plan packet missing 'protocol_version'.")
    elif pv != PROTOCOL_VERSION:
        warnings.append(f"Plan protocol_version={pv} does not match cockpit/protocol {PROTOCOL_VERSION}.")

    as_of = plan.get("as_of")
    if as_of is None:
        warnings.append("Plan packet missing 'as_of' (YYYY-MM-DD).")
    elif not isinstance(as_of, str) or not re.match(r"^\d{4}-\d{2}-\d{2}$", as_of.strip()):
        warnings.append("Plan packet 'as_of' should be YYYY-MM-DD string.")

    am = str(plan.get("account_mode") or "").strip()
    if not am:
        warnings.append("Plan packet missing 'account_mode' (Production/Sandbox).")
    elif am.lower() not in {"production", "sandbox"}:
        warnings.append("Plan packet 'account_mode' should be Production or Sandbox.")

    # ---- Recommended metadata (warn only) ----
    if "workbook_tab" in plan and not isinstance(plan.get("workbook_tab"), str):
        warnings.append("Plan packet 'workbook_tab' should be a string if present.")

    for k, allowed in [
        ("latency_mode", {"FAST", "STANDARD", "DEEP"}),
        ("quote_scope", {"MINIMAL", "FULL"}),
        ("risk_posture", {"AGGRESSIVE", "NORMAL", "DEFENSIVE"}),
    ]:
        if k in plan and plan.get(k) is not None:
            v = str(plan.get(k)).strip().upper()
            if v and v not in allowed:
                warnings.append(f"Plan packet '{k}' should be one of: {sorted(allowed)}.")


    # ---- Variance Budget (Discovery control knob; v5.0.1+) ----
    if "variance_budget" in plan and plan.get("variance_budget") is not None:
        vb = plan.get("variance_budget")
        if isinstance(vb, str):
            s = vb.strip().upper()
            if s:
                allowed_vb = {"AUTO", "LOCKED", "TIGHT", "NORMAL", "WIDE"}
                if s not in allowed_vb:
                    # Allow numeric strings (either R-multiplier like 0.5 or USD like 250)
                    try:
                        float(s)
                    except Exception:
                        warnings.append(f"Plan packet 'variance_budget' should be one of: {sorted(allowed_vb)} or a number.")
        else:
            try:
                float(vb)
            except Exception:
                warnings.append("Plan packet 'variance_budget' should be string enum or numeric.")

    if "plan_rev" in plan and plan.get("plan_rev") is not None and not isinstance(plan.get("plan_rev"), int):
        warnings.append("Plan packet 'plan_rev' should be int if present.")

    if "plan_hash" in plan and plan.get("plan_hash") is not None and not isinstance(plan.get("plan_hash"), str):
        warnings.append("Plan packet 'plan_hash' should be string if present.")

    # ---- Arrays ----
    pos = plan.get("positions")
    if pos is None:
        warnings.append("Plan packet missing 'positions' array.")
    elif not isinstance(pos, list):
        warnings.append("Plan packet 'positions' must be a list.")

    wl = plan.get("watchlist")
    if wl is None:
        warnings.append("Plan packet missing 'watchlist' array.")
    elif not isinstance(wl, list):
        warnings.append("Plan packet 'watchlist' must be a list.")
    else:
        # Validate a few watchlist items without being strict about optional fields
        for i, item in enumerate(wl[:50]):
            if not isinstance(item, dict):
                warnings.append(f"watchlist[{i}] should be an object/dict.")
                continue
            t = str(item.get("ticker") or "").strip()
            if not t:
                warnings.append(f"watchlist[{i}] missing 'ticker'.")
            if "trigger" in item and item.get("trigger") is not None and not isinstance(item.get("trigger"), str):
                warnings.append(f"watchlist[{i}] 'trigger' should be string if present.")
            if "action" in item and item.get("action") is not None and not isinstance(item.get("action"), str):
                warnings.append(f"watchlist[{i}] 'action' should be string if present.")
            op_note = item.get("operator_note", item.get("operatorNote", None))
            if op_note is not None and str(op_note).strip() != "" and not isinstance(op_note, str):
                warnings.append(f"watchlist[{i}] 'operator_note' should be a string (UI-only) if present.")
            trig = item.get("trigger_px", None)
            if trig is None or str(trig).strip() == "":
                warnings.append(f"watchlist[{i}] missing 'trigger_px' (REQUIRED).")
            elif safe_float(trig) is None:
                warnings.append(f"watchlist[{i}] 'trigger_px' should be numeric (REQUIRED).")

    # Optional: advisories[] (operator actions; UI-only; non-authoritative)
    advisories = plan.get("advisories", None)
    if advisories is not None:
        if not isinstance(advisories, list):
            warnings.append("'advisories' should be a list if present (UI-only).")
        else:
            for i, adv in enumerate(advisories):
                if not isinstance(adv, dict):
                    warnings.append(f"advisories[{i}] should be an object if present.")
                    continue

                pr = adv.get("priority", None)
                if pr in (None, ""):
                    warnings.append(f"advisories[{i}] missing 'priority' (recommended).")
                elif not isinstance(pr, (int, float, str)):
                    warnings.append(f"advisories[{i}] 'priority' should be int/float/str if present.")

                tag = adv.get("tag", None)
                if tag in (None, ""):
                    warnings.append(f"advisories[{i}] missing 'tag' (recommended).")
                elif not isinstance(tag, str):
                    warnings.append(f"advisories[{i}] 'tag' should be string if present.")

                txt = adv.get("text", None)
                if txt in (None, ""):
                    warnings.append(f"advisories[{i}] missing 'text' (recommended).")
                elif not isinstance(txt, str):
                    warnings.append(f"advisories[{i}] 'text' should be string if present.")

                tkr = adv.get("ticker", None)
                if tkr is not None and str(tkr).strip() != "" and not isinstance(tkr, str):
                    warnings.append(f"advisories[{i}] 'ticker' should be string if present.")

                due = adv.get("due", None)
                if due is not None and str(due).strip() != "" and not isinstance(due, str):
                    warnings.append(f"advisories[{i}] 'due' should be string (ISO date/time) if present.")

                cond = adv.get("condition_numeric", None)
                if cond is not None:
                    if not isinstance(cond, dict):
                        warnings.append(f"advisories[{i}] 'condition_numeric' should be an object if present.")
                    else:
                        # Minimal numeric condition contract (UI-only): metric/op/value
                        metric = cond.get("metric", None)
                        op = cond.get("op", None)
                        val = cond.get("value", None)
                        if metric in (None, ""):
                            warnings.append(f"advisories[{i}].condition_numeric missing 'metric'.")
                        if op in (None, ""):
                            warnings.append(f"advisories[{i}].condition_numeric missing 'op'.")
                        if val in (None, ""):
                            warnings.append(f"advisories[{i}].condition_numeric missing 'value'.")
                        if val not in (None, "") and safe_float(val) is None:
                            warnings.append(f"advisories[{i}].condition_numeric 'value' should be numeric.")

                # If the advisory is expressing a numeric condition in freeform text,
                # warn so the plan generator can emit a machine-checkable `condition_numeric`.
                if cond is None:
                    cond_text = adv.get("condition_text") or adv.get("condition") or adv.get("when") or ""
                    if _looks_numeric_guardrail(cond_text):
                        warnings.append(
                            f"advisories[{i}] appears to contain a numeric condition in 'condition_text' but is missing 'condition_numeric'."
                        )
                    elif (not str(cond_text or "").strip()) and _looks_numeric_guardrail(txt):
                        warnings.append(
                            f"advisories[{i}] appears to contain a numeric condition in 'text' but is missing 'condition_numeric'."
                        )


    # Optional: rotation_candidates (UI-only; non-authoritative)
    rotation = plan.get("rotation_candidates", None)
    if rotation is not None:
        if not isinstance(rotation, dict):
            warnings.append("'rotation_candidates' should be an object if present (UI-only).")
        else:
            for bucket in ("weak", "strong"):
                items = rotation.get(bucket, None)
                if items is None:
                    continue
                if not isinstance(items, list):
                    warnings.append(f"rotation_candidates.{bucket} should be a list if present.")
                    continue
                for j, it in enumerate(items):
                    if isinstance(it, str):
                        if not it.strip():
                            warnings.append(f"rotation_candidates.{bucket}[{j}] is an empty ticker string.")
                        continue
                    if isinstance(it, dict):
                        t = it.get("ticker", it.get("symbol", None))
                        if t is None or str(t).strip() == "":
                            warnings.append(f"rotation_candidates.{bucket}[{j}] missing 'ticker'.")
                        continue
                    warnings.append(f"rotation_candidates.{bucket}[{j}] should be string or object.")

    status = "OK" if not warnings else "WARN"
    return status, warnings
