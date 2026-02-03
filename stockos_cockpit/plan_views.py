"""Plan Packet normalizers (display-safe).

Release: v10.0.1 (2026-02-03)
Goal
----
Make the cockpit tolerant to *minor* plan.json schema drift without silently
changing meaning or mutating workbook state.

This module is intentionally conservative:
- It only normalizes *structure* (types, casing, common alias keys).
- It preserves unknown keys.
- It does not invent numeric levels.

Hard rule
---------
Workbook (.xlsx) remains the state machine (authoritative).
"""

from __future__ import annotations

from typing import Any, Dict, List

from .utils import safe_float


def _norm_ticker(x: Any) -> str:
    try:
        return str(x or "").strip().upper()
    except Exception:
        return ""


def normalize_plan_packet(plan: Any) -> Dict[str, Any]:
    """Return a normalized copy of the plan packet (best-effort).

    Normalizations (safe)
    ---------------------
    - Ensure `positions`, `watchlist`, `advisories` are lists (or empty lists).
    - Unify legacy alias key: `advisory` → `advisories`.
    - Uppercase ticker strings where present.
    - Best-effort numeric casting for `trigger_px` and `condition_numeric.value`.

    Non-goals
    ---------
    - No schema enforcement (that belongs in schema_map.validate_plan_packet).
    - No inference of missing fields.
    """
    if not isinstance(plan, dict):
        return {}

    out: Dict[str, Any] = dict(plan)  # shallow copy (preserve unknown keys)

    # Legacy alias keys
    if "advisories" not in out and "advisory" in out:
        out["advisories"] = out.get("advisory")

    # Ensure list types (best-effort)
    for k in ("positions", "watchlist", "advisories"):
        v = out.get(k)
        if v is None:
            out[k] = []
        elif isinstance(v, list):
            pass
        elif isinstance(v, dict):
            out[k] = [v]
        else:
            out[k] = []

    # Positions
    pos_norm: List[Dict[str, Any]] = []
    for p in (out.get("positions") or []):
        if isinstance(p, dict):
            p2 = dict(p)
            t = p2.get("ticker") or p2.get("symbol") or p2.get("Ticker") or p2.get("SYMBOL")
            if t and ("ticker" not in p2):
                p2["ticker"] = t
            if "ticker" in p2:
                p2["ticker"] = _norm_ticker(p2.get("ticker"))
            pos_norm.append(p2)
        elif isinstance(p, str) and p.strip():
            pos_norm.append({"ticker": _norm_ticker(p)})
    out["positions"] = pos_norm

    # Watchlist
    wl_norm: List[Dict[str, Any]] = []
    for w in (out.get("watchlist") or []):
        if isinstance(w, dict):
            w2 = dict(w)
            t = w2.get("ticker") or w2.get("symbol") or w2.get("Ticker") or w2.get("SYMBOL")
            if t and ("ticker" not in w2):
                w2["ticker"] = t
            if "ticker" in w2:
                w2["ticker"] = _norm_ticker(w2.get("ticker"))

            # Deterministic numeric anchors (best-effort casting)
            # NOTE: We do not invent levels. We only cast numerics that already exist in the plan,
            # and we may backfill `trigger_px` from an existing entry level when the generator
            # emitted `entry_l1/entry_l2` but omitted `trigger_px` (schema repair; UI-only).
            for k in ("trigger_px", "entry_l1", "entry_l2", "stop", "tp1", "tp2", "tp_1", "tp_2"):
                if k in w2 and w2.get(k) is not None and str(w2.get(k)).strip() != "":
                    fv = safe_float(w2.get(k))
                    if fv is not None:
                        w2[k] = float(fv)

            # Backfill missing trigger_px from existing entry levels (common generator omission)
            if safe_float(w2.get("trigger_px")) is None:
                trig_type = str(w2.get("trigger_type") or w2.get("triggerType") or "").strip()
                cand = None
                if trig_type == "Entry L2":
                    cand = w2.get("entry_l2") or w2.get("entryL2")
                elif trig_type == "Entry L1":
                    cand = w2.get("entry_l1") or w2.get("entryL1")
                else:
                    # If trigger_type is absent/unknown, prefer entry_l1 when present.
                    cand = w2.get("entry_l1") or w2.get("entryL1") or w2.get("entry_l2") or w2.get("entryL2")

                fv = safe_float(cand)
                if fv is not None:
                    w2["trigger_px"] = float(fv)

            # Cosmetic back-compat (some callers use 'Actionable' casing)
            if "actionable" not in w2 and "Actionable" in w2:
                w2["actionable"] = w2.get("Actionable")

            wl_norm.append(w2)
        elif isinstance(w, str) and w.strip():
            wl_norm.append({"ticker": _norm_ticker(w)})
    out["watchlist"] = wl_norm

    # Advisories
    adv_norm: List[Dict[str, Any]] = []
    for a in (out.get("advisories") or []):
        if not isinstance(a, dict):
            continue
        a2 = dict(a)
        t = a2.get("ticker") or a2.get("symbol") or a2.get("Ticker") or a2.get("SYMBOL")
        if t and ("ticker" not in a2):
            a2["ticker"] = t
        if "ticker" in a2:
            a2["ticker"] = _norm_ticker(a2.get("ticker"))

        # Normalize condition_numeric.value to float when possible (for cockpit evaluation)
        cn = a2.get("condition_numeric")
        if isinstance(cn, dict):
            cn2 = dict(cn)
            if "value" in cn2:
                fv = safe_float(cn2.get("value"))
                if fv is not None:
                    cn2["value"] = float(fv)
            a2["condition_numeric"] = cn2

        adv_norm.append(a2)
    out["advisories"] = adv_norm

    return out
