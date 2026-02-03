"""Ping console UI (canonical).

Release: v10.0.1 (2026-02-03)
Goal
----
Centralize ping generation in one place to prevent drift:
- UI panels call into this module
- This module calls `stockos_cockpit.pings` (single source of truth)

Hard rules
----------
- Do not change field names or ordering of ping blocks casually.
- Workbook is authoritative for state. Pings are communication helpers only.

Defensive hardening (v4.0.2)
----------------------------
- The v4.0 "Smart Assist" layer (trigger scanning + sizing hints) is optional.
- If it fails for any reason, the UI must *not* crash; it silently logs and falls back to the
  legacy/manual ping builder (no UI crash).
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import logging
import time
import math
import pandas as pd
import streamlit as st

from .constants import DEFAULT_BENCHMARK
from .pings import (
    make_start_of_day_block,
    make_resync_ping_skeleton,
    make_delta_ping_skeleton,
    make_trigger_ping,
    make_trigger_ping_skeleton,
    make_batch_trigger_ping,
    make_batch_trigger_ping_skeleton,
    make_pause_ping,
    make_pause_ping_skeleton,
    make_redeploy_ping_skeleton,
    make_funding_ping_skeleton,
    make_rotation_ping_skeleton,
)
from .utils import safe_float, infer_trigger_type, safe_int, norm_tier, pick_num, infer_trigger_px
from .sizing_engine import compute_recommended_size, extract_deployable_cash
from .sizing_text import build_size_text, cash_cap_str, plan_size_str
from .watchlist_validation import validate_watchlist_items, block_entry_triggers_needed
from .trigger_logic import scan_opportunities
from .near_scoring import DEFAULT_NEAR_STOP_PCT, DEFAULT_NEAR_TRIGGER_PCT, compute_vol20_ann


_TRIGGER_TYPES = ["Entry L1", "Entry L2", "TP1", "TP2", "Invalidation"]

_LOG = logging.getLogger(__name__)

def _log_smartassist_failure(ns: str, where: str, err: Exception) -> None:
    """Best-effort silent logging for Smart Assist safe-fail paths."""
    try:
        _LOG.exception("Smart Assist failure (ns=%s) at %s", ns, where)
    except Exception:
        pass
    try:
        # Keep a tiny breadcrumb for debugging without spamming the UI.
        st.session_state[f"smartassist__{ns}__last_error"] = {"ts": time.time(), "where": str(where), "err": repr(err)}
    except Exception:
        pass



def _extract_risk_unit_from_plan(plan: Optional[Dict]) -> Optional[float]:
    """Best-effort extraction of Risk Unit (R) from plan packet metadata.

    This is advisory only and exists to keep Discovery sizing functional even when
    the workbook template does not carry a Risk Unit cell yet.
    """
    if not isinstance(plan, dict):
        return None

    # Common top-level keys
    candidates = [
        "Risk Unit",
        "Risk Unit ($)",
        "RiskUnit",
        "RiskUnitUSD",
        "risk_unit",
        "risk_unit_usd",
        "risk_unit_$",
        "r",
        "R",
        "R ($)",
        "risk_budget_usd",
        "risk_budget",
    ]
    for k in candidates:
        if k in plan:
            v = safe_float(plan.get(k))
            if v is not None and v > 0:
                return float(v)

    # Nested meta containers (tolerant)
    for mk in ("meta", "metadata", "context", "sizing", "risk"):
        sub = plan.get(mk)
        if isinstance(sub, dict):
            for k in candidates:
                if k in sub:
                    v = safe_float(sub.get(k))
                    if v is not None and v > 0:
                        return float(v)
    return None


def _metrics_has_risk_unit(metrics: Dict[str, object]) -> bool:
    keys = [
        "Risk Unit",
        "Risk Unit ($)",
        "RiskUnit",
        "RiskUnitUSD",
        "Per-Trade Risk",
        "Per-Trade Risk ($)",
        "R",
        "R ($)",
    ]
    try:
        for k in keys:
            if k in metrics and safe_float(metrics.get(k)) is not None:
                return True
    except Exception:
        return False
    return False


def _augment_metrics_for_sizing(metrics: Optional[Dict[str, object]], plan: Optional[Dict]) -> Optional[Dict[str, object]]:
    """Prefer workbook metrics, but allow Plan Packet to supply Risk Unit (R) when absent."""
    if not metrics:
        return metrics

    out = dict(metrics)
    if _metrics_has_risk_unit(out):
        return out

    ru = _extract_risk_unit_from_plan(plan)
    if ru is not None:
        out["Risk Unit"] = ru
    return out

def _fmt_usd0(x: Optional[float]) -> str:
    try:
        if x is None:
            return ""
        v = float(x)
        return f"${v:,.0f}"
    except Exception:
        return ""


def _fmt_shares(x: Optional[float]) -> str:
    """Format shares/qty-like numbers compactly for ping text."""
    try:
        if x is None:
            return ""
        v = float(x)
        if abs(v - round(v)) < 1e-9:
            return f"{int(round(v)):,}"
        return f"{v:,.3f}"
    except Exception:
        return ""


def _cash_left(metrics: Optional[Dict[str, object]]) -> Optional[float]:
    """Best-effort cash left/deployable cash extraction from workbook metrics."""
    try:
        if not metrics:
            return None
        return safe_float(extract_deployable_cash(metrics))
    except Exception:
        return None


def _cash_cap_str(cash_left: Optional[float], px: Optional[float]) -> str:
    """Back-compat wrapper (canonicalized in sizing_text.py)."""
    try:
        return cash_cap_str(cash_left, px)
    except Exception:
        return ""



def _plan_size_str(alloc_usd: Optional[float], planned_shares: Optional[float], px: Optional[float]) -> str:
    """Best-effort plan sizing string (advisory-only)."""
    bits: List[str] = []
    a = safe_float(alloc_usd)
    sh = safe_float(planned_shares)
    p = safe_float(px)
    try:
        if a is not None:
            bits.append(f"Plan {_fmt_usd0(a)}")
    except Exception:
        pass
    try:
        if sh is not None:
            bits.append(f"Plan {_fmt_shares(sh)} sh")
        elif (a is not None) and (p is not None) and p > 0:
            bits.append(f"Plan ~{_fmt_shares(a / p)} sh est")
    except Exception:
        pass
    return " / ".join([b for b in bits if b]).strip()



def _norm_tier(x: object) -> str:
    """Back-compat wrapper (centralized in utils to prevent drift)."""
    return norm_tier(x)


def _safe_int(x: object) -> Optional[int]:
    """Back-compat wrapper (centralized in utils to prevent drift)."""
    return safe_int(x)


def _pick_num(d: Dict, keys: List[str]) -> Optional[float]:
    """Back-compat wrapper (centralized in utils to prevent drift)."""
    try:
        return pick_num(d, list(keys))
    except Exception:
        return None


def _infer_trigger_px(item: Dict) -> Optional[float]:
    """Strict trigger price extraction (Protocol-aligned).

    Protocol v4.3+ contract: `trigger_px` is REQUIRED for watchlist items.
    We intentionally do **not** fall back to entry_l1/entry_l2.
    """
    try:
        return infer_trigger_px(item, trigger_type=str(item.get("trigger_type") or "").strip() or None)
    except Exception:
        return None



def _infer_stop_px(item: Dict) -> Optional[float]:
    """Best-effort stop/invalidation level extraction (plan.json tolerant).

    Discovery sizing requires stops; we treat missing stops as non-sizeable (0 sh).
    """
    if not isinstance(item, dict):
        return None
    try:
        # Common keys
        stop = (
            safe_float(item.get("stop"))
            or safe_float(item.get("Stop"))
            or safe_float(item.get("stop_px"))
            or safe_float(item.get("stop_price"))
            or safe_float(item.get("invalidation"))
            or safe_float(item.get("invalidation_px"))
            or safe_float(item.get("invalidate"))
            or safe_float(item.get("invalidate_px"))
        )
        if stop is not None:
            return stop

        # Nested forms (non-authoritative)
        for nk in ("risk", "levels", "trade", "setup"):
            sub = item.get(nk)
            if isinstance(sub, dict):
                stop2 = (
                    safe_float(sub.get("stop"))
                    or safe_float(sub.get("Stop"))
                    or safe_float(sub.get("invalidation"))
                    or safe_float(sub.get("invalidation_px"))
                )
                if stop2 is not None:
                    return stop2
    except Exception:
        return None
    return None



def _lookup_plan_stop_px(plan: Dict, ticker: str, wl: List[Dict]) -> Optional[float]:
    """Lookup stop/invalidation for a ticker from plan watchlist/positions (best-effort)."""
    t = str(ticker or "").upper().strip()
    if not t:
        return None

    # 1) Watchlist items
    try:
        for it in (wl or []):
            if not isinstance(it, dict):
                continue
            if str(it.get("ticker") or "").upper().strip() == t:
                s = _infer_stop_px(it)
                if s is not None:
                    return s
    except Exception:
        pass

    # 2) Plan positions (fallback)
    try:
        pos_items = plan.get("positions", []) if isinstance(plan, dict) else []
        if isinstance(pos_items, list):
            for it in pos_items:
                if not isinstance(it, dict):
                    continue
                if str(it.get("ticker") or it.get("Ticker") or "").upper().strip() == t:
                    s = _infer_stop_px(it)
                    if s is not None:
                        return s
    except Exception:
        pass

    return None

def _watchlist_choices(watchlist: List[Dict]) -> List[Tuple[str, Dict]]:
    """Return (label, item) pairs for a watchlist selection UI."""
    out: List[Tuple[str, Dict]] = []
    for it in (watchlist or []):
        if not isinstance(it, dict):
            continue
        t = str(it.get("ticker") or "").upper().strip()
        if not t:
            continue
        trig_type = str(it.get("trigger_type") or "").strip() or infer_trigger_type(str(it.get("trigger") or ""))
        pri = _safe_int(it.get("priority") if "priority" in it else it.get("WL Pri"))
        tier = _norm_tier(it.get("tier") if "tier" in it else it.get("Tier"))
        label_bits = [t]
        if trig_type:
            label_bits.append(trig_type)
        if tier:
            label_bits.append(tier)
        if pri is not None:
            label_bits.append(f"Pri {pri}")
        out.append((" — ".join(label_bits), it))

    # stable sort by ticker then priority
    def _k(x):
        lbl, it = x
        t = str(it.get("ticker") or "").upper().strip()
        pri = _safe_int(it.get("priority") if "priority" in it else it.get("WL Pri"))
        return (t, pri if pri is not None else 9999, lbl)

    return sorted(out, key=_k)


def _default_meta(plan: Dict, key: str) -> str:
    v = plan.get(key) if isinstance(plan, dict) else None
    s = str(v or "").strip()
    return s if s else "AUTO"


def _render_trigger_manual(
    *,
    ns: str,
    key,
    wl: List[Dict],
    latest_prices: Dict[str, float],
    restricted_picks: List[str],
    vol20_map: Optional[Dict[str, float]] = None,
    account_mode: str,
    dashboard_mode: str,
    time_mode: str,
    rp: str,
    vb: str,
    pref: str,
    lat: str,
    qs: str,
    metrics: Optional[Dict[str, object]],
    regime_pack_result: Optional[object],
    wide_close: Optional[pd.DataFrame] = None,
    allow_sizing_hint: bool,
) -> None:
    """Legacy/manual trigger ping builder (safe-fail)."""
    restricted_set = set([str(x).upper().strip() for x in (restricted_picks or []) if str(x).strip()])

    choices = _watchlist_choices(wl)
    if choices:
        labels2 = [c[0] for c in choices]
        picked2 = st.selectbox("Watchlist item", labels2, index=0, key=key("wl_item"))
        item = choices[labels2.index(picked2)][1]
        t = str(item.get("ticker") or "").upper().strip()
    else:
        t = st.text_input("Ticker", value="", key=key("ticker")).upper().strip()
        item = {}

    # triggered type default:
    default_trig = str(item.get("trigger_type") or "").strip() or infer_trigger_type(str(item.get("trigger") or ""))
    if default_trig not in _TRIGGER_TYPES:
        default_trig = "Entry L1"
    trig_idx = _TRIGGER_TYPES.index(default_trig)
    triggered = st.selectbox("Triggered", _TRIGGER_TYPES, index=trig_idx, key=key("triggered"))

    # Extract item context
    tier = _norm_tier(item.get("tier") if "tier" in item else item.get("Tier"))
    pri = _safe_int(item.get("priority") if "priority" in item else item.get("WL Pri"))

    alloc_usd = _pick_num(item, ["alloc_usd", "allocation_usd", "notional_usd", "alloc_cash", "notional", "allocation"])
    planned_shares = _pick_num(item, ["planned_shares", "planned_qty", "target_shares", "target_qty", "shares", "qty"])

    px = latest_prices.get(t)
    lvl_plan = _infer_trigger_px(item)

    ctx = str(item.get("trigger") or "").strip()
    ctx = " ".join(ctx.split())[:160]

    op_note = str(item.get("operator_note") or item.get("operatorNote") or "").strip()
    op_note = " ".join(op_note.split())[:120]
    if op_note:
        ctx = f"{ctx} | Op: {op_note}".strip(" |") if ctx else f"Op: {op_note}"

    # Protocol integrity (v5.0): entry watchlist items require numeric trigger_px.
    lvl = lvl_plan
    if triggered in ("Entry L1", "Entry L2"):
        default_lvl = lvl_plan if lvl_plan is not None else (px if px is not None else 0.0)
        lvl_in = st.number_input(
            "Trigger Px (required for Entry triggers)",
            value=float(default_lvl),
            min_value=0.0,
            format="%.4f",
            key=key("trigger_px"),
        )
        lvl = float(lvl_in) if (lvl_in is not None and float(lvl_in) > 0) else None
        if lvl is None:
            st.error("Missing Trigger Px (numeric). Fix plan `trigger_px` or set manual override.")
    else:
        # Optional manual override (kept available for flexibility)
        default_lvl = lvl_plan if lvl_plan is not None else 0.0
        lvl_in = st.number_input(
            "Trigger Px (optional)",
            value=float(default_lvl),
            min_value=0.0,
            format="%.4f",
            key=key("trigger_px_opt"),
        )
        lvl = float(lvl_in) if (lvl_in is not None and float(lvl_in) > 0) else lvl_plan

    # Plan sizing string (advisory-only)
    plan_size = _plan_size_str(alloc_usd, planned_shares, (lvl if lvl is not None else px))

    # Assisted sizing hint (advisory; optional)
    size_hint = ""
    if allow_sizing_hint and metrics:
        try:
            rec = compute_recommended_size(
                regime_pack=regime_pack_result,
                metrics=metrics,
                current_price=px,
                entry_price=(lvl if lvl is not None else px),
                stop_price=_infer_stop_px(item),
                variance_budget=vb,
                risk_posture=rp,
            )
            size_hint = rec.one_liner()
        except Exception:
            size_hint = ""

    if allow_sizing_hint:
        if size_hint:
            st.caption(f"Assisted size hint: {size_hint}")
        else:
            st.caption("Assisted size hint: —")

    # Prefer plan size if present; otherwise fall back to assisted size hint.
    size_hint_for_ping = "" if str(size_hint or "").strip() == "No Rec" else str(size_hint or "").strip()

    # Canonical Size text (shared helper; reduces drift between Ping Console + legacy tiles)
    has_plan = bool(plan_size)
    rec_for_ping = "" if has_plan else size_hint_for_ping
    size = build_size_text(
        metrics=metrics,
        price_anchor=(px if px is not None else lvl),
        alloc_usd=alloc_usd,
        planned_shares=planned_shares,
        rec_text=rec_for_ping,
        include_cash_cap=bool(triggered in ("Entry L1", "Entry L2")),
    )

    # Enforce required numeric trigger_px for entry triggers (protocol integrity).
    if triggered in ("Entry L1", "Entry L2") and lvl is None:
        st.warning("Entry trigger requires numeric Trigger Px. Showing skeleton instead of a malformed ping.")
        st.code(make_trigger_ping_skeleton(account_mode=account_mode, dashboard_mode=dashboard_mode, time_mode=time_mode, latency_mode=lat, quote_scope=qs))
        return

    if t and t in restricted_set:
        st.warning(f"Restricted Picks: {t} is restricted by workbook (do not recommend).")

    # Protocol §9.2 regime ladder coupling (optional; advisory-only)
    entry_for_hint = None
    tp2_for_hint = None
    try:
        if triggered in ("Entry L1", "Entry L2"):
            entry_for_hint = lvl
        else:
            entry_for_hint = _pick_num(item, ["entry_price", "entry_px", "entry", "entry_l1", "entry_l2"])
        tp2_for_hint = _pick_num(item, ["tp2", "tp2_px", "tp2_price", "tp2_level"])
    except Exception:
        entry_for_hint = None
        tp2_for_hint = None

    out = make_trigger_ping(
        ticker=t,
        triggered=triggered,
        account_mode=account_mode,
        dashboard_mode=dashboard_mode,
        time_mode=time_mode,
        current_price=px,
        trigger_px=lvl,
        tier=tier,
        wl_priority=pri,
        size=size,
        context=ctx,
        risk_posture=rp,
        preference=pref,
        latency_mode=lat,
        quote_scope=qs,
        regime_context=regime_pack_result,
        entry_px=entry_for_hint,
        tp2_px=tp2_for_hint,
    )
    st.code(out, language="text")

    with st.expander("Skeleton (blank)", expanded=False):
        st.code(make_trigger_ping_skeleton(account_mode=account_mode, dashboard_mode=dashboard_mode, time_mode=time_mode, latency_mode=lat, quote_scope=qs))


def render_ping_console(
    *,
    ns: str,
    account_mode: str,
    dashboard_mode: str,
    plan: Dict,
    latest_prices: Dict[str, float],
    restricted_picks: List[str],
    open_positions: Optional[pd.DataFrame] = None,
    metrics: Optional[Dict[str, object]] = None,
    regime_pack_result: Optional[object] = None,
    wide_close: Optional[pd.DataFrame] = None,
    near_stop_pct: Optional[float] = None,
    near_trigger_pct: Optional[float] = None,
) -> None:
    """Render the ping console for one account panel.

    Parameters
    ----------
    ns:
        Stable namespace for Streamlit widget keys (e.g., "production", "sandbox").
    account_mode:
        "Production" or "Sandbox" (prefer workbook profile; plan metadata is tolerated).
    dashboard_mode:
        "ON" or "OFF" (Protocol expects ON/OFF).
    plan:
        Plan packet dict (may be empty). Used only for defaults and watchlist selection.
    latest_prices:
        dict[ticker] -> last close (visual-only).
    restricted_picks:
        list of restricted tickers from workbook (hard exclusion list).
    open_positions:
        Open positions DataFrame (optional). Used for ticker picker convenience only.
    """
    ns = str(ns or "").strip().lower()
    key = lambda k: f"ping__{ns}__{k}"

    wl = plan.get("watchlist", []) if isinstance(plan, dict) else []
    wl = wl if isinstance(wl, list) else []

    wl_val_df, wl_ok = validate_watchlist_items(wl)
    wl_has_trigger_px_errors = block_entry_triggers_needed(wl)

    rp = _default_meta(plan, "risk_posture")
    pref = _default_meta(plan, "preference")
    vb = _default_meta(plan, "variance_budget")
    lat = _default_meta(plan, "latency_mode")
    qs = _default_meta(plan, "quote_scope")
    bench_raw = str((plan.get("benchmark") if isinstance(plan, dict) else "") or "").strip()
    bench = bench_raw or "AUTO"  # AUTO defaults to DEFAULT_BENCHMARK

    # Time mode: AUTO (recommended) or NOW (stamps current time).
    time_mode = st.selectbox("Time", ["AUTO", "NOW"], index=0, key=key("time"))

    # Sensitivity (passed from parent UI when available)
    near_stop = float(near_stop_pct) if near_stop_pct is not None else float(DEFAULT_NEAR_STOP_PCT)
    near_trigger = float(near_trigger_pct) if near_trigger_pct is not None else float(DEFAULT_NEAR_TRIGGER_PCT)

    with st.expander("Ping Center cheat sheet", expanded=False):
        st.markdown(
            """
**Pick the ping that matches your current state change:**

- **Start of Day** — kickoff / daily context → generate or review today’s plan.
- **Resync** — *metadata-only* regen of PLAN_PACKET_JSON (no sizing/stop/TP changes).
- **Trigger** — a ticker is at/near Entry/TP/Invalidation → ask “act or wait?”
- **Pause** — last-second order sanity check (right before you click BUY/SELL).
- **Delta** — you executed trades or changed risk/cash → update the plan to the new state.
- **Redeploy** — you have deployable cash → find next best entries/add-ons.
- **Rotation** — time-stops / pruning / sleeve rotation decisions.
- **Funding** — deposit/withdrawal/sweep → realign allocation math.

**Rule of thumb:** If you *changed the workbook state*, use **Delta** (not Resync).
            """
        )

    tabs = st.tabs(["Start of Day", "Resync", "Trigger", "Pause", "Delta", "Redeploy", "Rotation", "Funding"])

    # ---- Start of Day ----
    with tabs[0]:
        st.markdown("**When to use:** start of session (or after a long gap). **Output:** full SOD context block for the core St0ckOS GPT.")
        st.caption("Attach workbook. Copy/paste this block into the core St0ckOS GPT.")
        out = make_start_of_day_block(account_mode=account_mode, dashboard_mode=dashboard_mode, benchmark=bench)
        st.code(out, language="text")
    # ---- Resync ----
    with tabs[1]:
        st.markdown("**When to use:** after workbook edits, after a protocol/template bump, or when plan.json feels stale. **Goal:** regenerate PLAN_PACKET_JSON without changing risk/positions.")
        st.code(make_resync_ping_skeleton(account_mode=account_mode, dashboard_mode=dashboard_mode, time_mode=time_mode, benchmark=bench))

    # ---- Trigger ----
    with tabs[2]:
        st.markdown("**When to use:** price is at/near a level (Entry / TP / Invalidation) and you want a go/no-go + execution notes. Smart Scan can auto-fill when data is available.")
        st.caption("Inputs: Workbook required. plan.json required only for watchlist Smart Scan (Entry triggers).")

        # Watchlist schema validation (deterministic; drift-resistant)
        # Hard gate (protocol-critical): Entry triggers require numeric trigger_px.
        st.caption("Schema gate enforced: Entry triggers require numeric trigger_px.")

        wl_for_scan = wl
        if not wl_ok:
            st.warning("Watchlist schema issues detected (plan.json). Fix these to avoid malformed Entry triggers.")
            try:
                st.dataframe(wl_val_df, hide_index=True, use_container_width=True)
            except Exception:
                st.write(wl_val_df)

        if bool(wl_has_trigger_px_errors):
            st.error("Entry triggers are blocked: one or more watchlist items are missing/invalid trigger_px (protocol-critical).")
            wl_for_scan = []

        # ------------------------------------------------------------------
        # Smart Assist (v4.0+; advisory) — Trigger scanning + sizing hints
        # Safe-fail guarantee: any failure silently logs and degrades to the
        # manual/legacy fields (no cockpit crash).
        # ------------------------------------------------------------------
        active_event = None

        smart_scan_ok = True
        event_pairs: List[Tuple[str, object]] = []

        # 1) Smart trigger scan (optional)
        try:
            # open tickers for scan (workbook-authoritative if present)
            open_ticks_for_scan: List[str] = []
            try:
                if open_positions is not None and (not open_positions.empty) and ("Ticker" in open_positions.columns):
                    open_ticks_for_scan = [str(x).upper().strip() for x in open_positions["Ticker"].tolist() if str(x).strip()]
            except Exception:
                open_ticks_for_scan = []

            pos_items = plan.get("positions", []) if isinstance(plan, dict) else []
            pos_items = pos_items if isinstance(pos_items, list) else []

            # Levels source: prefer workbook-open positions (authoritative) when present; fall back to plan.json.
            pos_for_scan = pos_items
            try:
                if open_positions is not None and (not open_positions.empty) and ("Ticker" in open_positions.columns):
                    dfp = open_positions.copy()
                    dfp["Ticker"] = dfp["Ticker"].astype(str).str.upper().str.strip()
                    pos_levels: List[Dict[str, object]] = []
                    for tt, gg in dfp.groupby("Ticker"):
                        stop_vals = [safe_float(x) for x in (gg["Stop"].tolist() if "Stop" in gg.columns else [])]
                        tp1_vals = [safe_float(x) for x in (gg["TP1"].tolist() if "TP1" in gg.columns else [])]
                        tp2_vals = [safe_float(x) for x in (gg["TP2"].tolist() if "TP2" in gg.columns else [])]

                        stop_num = max([v for v in stop_vals if v is not None], default=None)
                        tp1_num = min([v for v in tp1_vals if v is not None], default=None)
                        tp2_num = min([v for v in tp2_vals if v is not None], default=None)

                        if (stop_num is None) and (tp1_num is None) and (tp2_num is None):
                            continue
                        pos_levels.append({"ticker": tt, "stop": stop_num, "tp1": tp1_num, "tp2": tp2_num})

                    if pos_levels:
                        pos_for_scan = pos_levels
            except Exception:
                pos_for_scan = pos_items

            # Volatility-aware trigger scanning (advisory-only): best-effort vol20 map from wide_close.
            vol20_map: Dict[str, float] = {}
            try:
                if isinstance(wide_close, pd.DataFrame) and (not wide_close.empty):
                    rets = wide_close.pct_change().dropna(how='all')
                    for col in rets.columns:
                        try:
                            v = compute_vol20_ann(rets[col])
                            if v is not None:
                                vol20_map[str(col).upper().strip()] = float(v)
                        except Exception:
                            continue
            except Exception:
                vol20_map = {}
            events = scan_opportunities(
                positions=pos_for_scan,
                watchlist=wl_for_scan,
                prices=latest_prices,
                open_tickers=open_ticks_for_scan,
                restricted_picks=restricted_picks,
                vol20_map=vol20_map,
                near_pct_watchlist=near_trigger,
                near_pct_stop=near_stop,
                near_pct_tp=near_trigger,
            )

            # Build dropdown labels (stable + compact)
            for e in (events or []):
                try:
                    lbl = e.label()  # ActionableEvent method
                except Exception:
                    lbl = f"{getattr(e, 'ticker', '')} — {getattr(e, 'triggered', '')}"
                event_pairs.append((lbl, e))

        except Exception as e:
            smart_scan_ok = False
            _log_smartassist_failure(ns, "scan_opportunities", e)
            event_pairs = []

        # 2) If Smart Scan produced events, offer auto-fill dropdown
        if event_pairs:
            labels = ["—"] + [p[0] for p in event_pairs]
            picked = st.selectbox("Select Active Trigger (auto-fill)", labels, index=0, key=key("active_trigger"))
            if picked != "—":
                try:
                    active_event = dict(event_pairs).get(picked)
                except Exception:
                    active_event = None
        else:
            # Keep the widget key stable across reruns even if Smart Scan is empty/offline.
            st.selectbox("Select Active Trigger (auto-fill)", ["—"], index=0, key=key("active_trigger"))

        
        # 2B) Batch Trigger (multi-alert) — additive protocol (one call for clustered alerts)
        batch_events: List[object] = []
        if event_pairs:
            st.divider()
            st.markdown("**Batch Trigger (multi-alert)** — one ping for multiple tickers (clustered alerts).")

            batch_labels = [p[0] for p in event_pairs]

            default_batch: List[str] = []
            try:
                for lbl, ev in (event_pairs or []):
                    if bool(getattr(ev, "actionable", False)):
                        default_batch.append(lbl)
                default_batch = default_batch[: min(4, len(default_batch))]
            except Exception:
                default_batch = []

            picked_many = st.multiselect(
                "Select triggers to batch",
                batch_labels,
                default=default_batch,
                key=key("batch_trigger_multi"),
                help="Generates an additive [BATCH TRIGGER PING] block so clustered triggers can be handled in one call.",
            )

            if picked_many:
                try:
                    e_map = dict(event_pairs)
                except Exception:
                    e_map = {}

                for lbl in (picked_many or []):
                    ev = e_map.get(lbl)
                    if ev is not None:
                        batch_events.append(ev)

                # Regime posture hint (optional; keeps execution-first without creating new alerts)
                posture_hint = ""
                try:
                    pl = str(getattr(regime_pack_result, "posture_label", "") or "").strip()
                    if pl:
                        posture_hint = f"Regime (adv): {pl}"
                except Exception:
                    posture_hint = ""

                items: List[Dict[str, object]] = []
                for ev in (batch_events or []):
                    try:
                        t = str(getattr(ev, "ticker", "") or "").upper().strip()
                        triggered = str(getattr(ev, "triggered", "") or "").strip() or "Entry L1"
                        tier = str(getattr(ev, "tier", "") or "").strip()
                        pri = getattr(ev, "wl_priority", None)
                        px = safe_float(getattr(ev, "current_price", None) or latest_prices.get(t))
                        lvl = safe_float(getattr(ev, "trigger_px", None))
                        ctx = str(getattr(ev, "context", "") or "").strip()
                        ctx = " ".join(ctx.split())[:160]

                        # Append posture hint into Context (optional)
                        if posture_hint:
                            if ctx and posture_hint not in ctx:
                                ctx = f"{ctx} | {posture_hint}"[:160]
                            elif not ctx:
                                ctx = posture_hint[:160]

                        # Planned sizing from matching watchlist item (if available)
                        wl_item = None
                        try:
                            for it in (wl or []):
                                if isinstance(it, dict) and str(it.get("ticker") or "").upper().strip() == t:
                                    wl_item = it
                                    break
                        except Exception:
                            wl_item = None

                        alloc_usd = _pick_num(wl_item or {}, ["alloc_usd", "allocation_usd", "notional_usd", "alloc_cash", "notional", "allocation"]) if wl_item else None
                        planned_shares = _pick_num(wl_item or {}, ["planned_shares", "planned_qty", "target_shares", "target_qty", "shares", "qty"]) if wl_item else None
                        plan_size = _plan_size_str(alloc_usd, planned_shares, (lvl if lvl is not None else px))

                        # Assisted sizing (advisory) — only for Entries (safe-fail)
                        size_hint_for_ping = ""
                        if triggered in ("Entry L1", "Entry L2") and metrics:
                            try:
                                rec = compute_recommended_size(
                                    regime_pack=regime_pack_result,
                                    metrics=_augment_metrics_for_sizing(metrics, plan),
                                    current_price=px,
                                    entry_price=(lvl if lvl is not None else px),
                                    stop_price=_lookup_plan_stop_px(plan, t, wl),
                                    variance_budget=vb,
                                    risk_posture=rp,
                                )
                                size_hint = rec.one_liner()
                                size_hint_for_ping = "" if str(size_hint or "").strip() in ("", "No Rec") else str(size_hint or "").strip()
                            except Exception as e:
                                _log_smartassist_failure(ns, "compute_recommended_size(batch)", e)
                                size_hint_for_ping = ""

                        cash_str = ""
                        if triggered in ("Entry L1", "Entry L2"):
                            cash_str = _cash_cap_str(_cash_left(metrics), (px if px is not None else lvl))

                        size_parts: List[str] = []
                        if cash_str:
                            size_parts.append(cash_str)
                        if plan_size:
                            size_parts.append(plan_size)
                        if size_hint_for_ping:
                            size_parts.append(f"Rec {size_hint_for_ping}")
                        size_for_ping = " | ".join([p for p in size_parts if p]).strip()

                        items.append(
                            {
                                "ticker": t,
                                "triggered": triggered,
                                "current_price": px,
                                "trigger_px": lvl,
                                "tier": tier,
                                "wl_priority": pri,
                                "size": size_for_ping,
                                "context": ctx,
                            }
                        )
                    except Exception:
                        continue

                st.code(
                    make_batch_trigger_ping(
                        items=items,
                        account_mode=account_mode,
                        dashboard_mode=dashboard_mode,
                        time_mode=time_mode,
                        risk_posture=rp,
                        preference=pref,
                        latency_mode=lat,
                        quote_scope=qs,
                    ),
                    language="text",
                )
                with st.expander("Batch skeleton (blank)", expanded=False):
                    st.code(
                        make_batch_trigger_ping_skeleton(
                            account_mode=account_mode,
                            dashboard_mode=dashboard_mode,
                            time_mode=time_mode,
                            risk_posture=rp,
                            preference=pref,
                            latency_mode=lat,
                            quote_scope=qs,
                        ),
                        language="text",
                    )
# 3) Render either auto-filled event ping or manual builder
        if active_event is not None:
            try:
                t = str(getattr(active_event, "ticker", "") or "").upper().strip()
                triggered = str(getattr(active_event, "triggered", "") or "").strip() or "Entry L1"
                tier = str(getattr(active_event, "tier", "") or "").strip()
                pri = getattr(active_event, "wl_priority", None)
                px = safe_float(getattr(active_event, "current_price", None) or latest_prices.get(t))
                lvl = safe_float(getattr(active_event, "trigger_px", None))
                ctx = str(getattr(active_event, "context", "") or "").strip()
                ctx = " ".join(ctx.split())[:160]

                # Regime posture hint (optional; appended into Context)
                posture_hint_active = ""
                try:
                    pl = str(getattr(regime_pack_result, "posture_label", "") or "").strip()
                    if pl:
                        posture_hint_active = f"Posture: {pl}"
                except Exception:
                    posture_hint_active = ""

                if posture_hint_active:
                    if ctx and posture_hint_active not in ctx:
                        ctx = f"{ctx} | {posture_hint_active}"[:160]
                    elif not ctx:
                        ctx = posture_hint_active[:160]

                # Assisted sizing (advisory) — safe-fail
                size_hint = ""
                if metrics:
                    try:
                        rec = compute_recommended_size(
                            regime_pack=regime_pack_result,
                            metrics=_augment_metrics_for_sizing(metrics, plan),
                            current_price=px,
                            entry_price=(lvl if lvl is not None else px),
                            stop_price=_lookup_plan_stop_px(plan, t, wl),
                            variance_budget=vb,
                            risk_posture=rp,
                        )
                        size_hint = rec.one_liner()
                    except Exception as e:
                        _log_smartassist_failure(ns, "compute_recommended_size", e)
                        size_hint = ""

                if size_hint:
                    st.caption(f"Assisted size hint: {size_hint}")
                else:
                    st.caption("Assisted size hint: —")

                size_hint_for_ping = "" if str(size_hint or "").strip() == "No Rec" else str(size_hint or "").strip()
                
                # Pull planned sizing from matching watchlist item (if available)
                wl_item = None
                try:
                    for it in (wl or []):
                        if isinstance(it, dict) and str(it.get("ticker") or "").upper().strip() == t:
                            wl_item = it
                            break
                except Exception:
                    wl_item = None
                
                alloc_usd = _pick_num(wl_item or {}, ["alloc_usd", "allocation_usd", "notional_usd", "alloc_cash", "notional", "allocation"]) if wl_item else None
                planned_shares = _pick_num(wl_item or {}, ["planned_shares", "planned_qty", "target_shares", "target_qty", "shares", "qty"]) if wl_item else None
                plan_size = _plan_size_str(alloc_usd, planned_shares, (lvl if lvl is not None else px))
                
                cash_str = ""
                if triggered in ("Entry L1", "Entry L2"):
                    cash_str = _cash_cap_str(_cash_left(metrics), (px if px is not None else lvl))
                
                size_parts = []
                if cash_str:
                    size_parts.append(cash_str)
                if plan_size:
                    size_parts.append(plan_size)
                if size_hint_for_ping:
                    size_parts.append(f"Rec {size_hint_for_ping}")
                size_for_ping = " | ".join([p for p in size_parts if p]).strip()

                if t and t in set([str(x).upper().strip() for x in (restricted_picks or [])]):
                    st.warning(f"Restricted Picks: {t} is restricted by workbook (do not recommend).")

                # Protocol §9.2 regime ladder coupling (best-effort; advisory-only)
                entry_for_hint = None
                tp2_for_hint = None
                try:
                    if open_positions is not None and (not open_positions.empty) and ("Ticker" in open_positions.columns):
                        dfp = open_positions.copy()
                        dfp["Ticker"] = dfp["Ticker"].astype(str).str.upper().str.strip()
                        subp = dfp[dfp["Ticker"] == t]
                        if not subp.empty:
                            if "EntryPrice" in subp.columns:
                                vals = [safe_float(x) for x in subp["EntryPrice"].tolist()]
                                entry_for_hint = next((v for v in vals if v is not None), None)
                            if "TP2" in subp.columns:
                                vals = [safe_float(x) for x in subp["TP2"].tolist()]
                                tp2_for_hint = next((v for v in vals if v is not None), None)
                except Exception:
                    entry_for_hint = None
                    tp2_for_hint = None
                # Watchlist fallback (if not a position row)
                if entry_for_hint is None and triggered in ("Entry L1", "Entry L2") and (lvl is not None):
                    entry_for_hint = lvl
                if tp2_for_hint is None and wl_item:
                    tp2_for_hint = _pick_num(wl_item, ["tp2", "tp2_px", "tp2_price", "tp2_level"])

                out = make_trigger_ping(
                    ticker=t,
                    triggered=triggered,
                    account_mode=account_mode,
                    dashboard_mode=dashboard_mode,
                    time_mode=time_mode,
                    current_price=px,
                    trigger_px=lvl,
                    tier=tier,
                    wl_priority=pri,
                    size=size_for_ping,
                    context=ctx,
                    risk_posture=rp,
                    preference=pref,
                    latency_mode=lat,
                    quote_scope=qs,
                    regime_context=regime_pack_result,
                    entry_px=entry_for_hint,
                    tp2_px=tp2_for_hint,
                )
                st.code(out, language="text")

                with st.expander("Skeleton (blank)", expanded=False):
                    st.code(make_trigger_ping_skeleton(account_mode=account_mode, dashboard_mode=dashboard_mode, time_mode=time_mode, latency_mode=lat, quote_scope=qs))

            except Exception as e:
                # Hard fallback (safe-fail): if anything in Smart Layer breaks, render manual fields.
                _log_smartassist_failure(ns, "smart_trigger_render", e)
                _render_trigger_manual(
                    ns=ns,
                    key=key,
                    wl=wl_for_scan,
                    latest_prices=latest_prices,
                    restricted_picks=restricted_picks,
                vol20_map=vol20_map,
                    account_mode=account_mode,
                    dashboard_mode=dashboard_mode,
                    time_mode=time_mode,
                    rp=rp,
            vb=vb,
                    pref=pref,
                    lat=lat,
                    qs=qs,
                    metrics=metrics,
                    regime_pack_result=regime_pack_result,
                    allow_sizing_hint=True,
                )

        else:
            # Manual builder is always available (even when Smart Scan is online).
            _render_trigger_manual(
                ns=ns,
                key=key,
                wl=wl_for_scan,
                latest_prices=latest_prices,
                restricted_picks=restricted_picks,
                vol20_map=vol20_map,
                account_mode=account_mode,
                dashboard_mode=dashboard_mode,
                time_mode=time_mode,
                rp=rp,
            vb=vb,
                pref=pref,
                lat=lat,
                qs=qs,
                metrics=metrics,
                regime_pack_result=regime_pack_result,
                allow_sizing_hint=True,
            )

    # ---- Pause ----
    with tabs[3]:
        st.markdown("**When to use:** right before placing an order (BUY/ADD/TRIM/EXIT). This is a last-second sanity check ping.")

        # ticker picker from open positions if present
        ticker_pool: List[str] = []
        try:
            if open_positions is not None and not open_positions.empty and "Ticker" in open_positions.columns:
                ticker_pool += [str(x).upper().strip() for x in open_positions["Ticker"].tolist() if str(x).strip()]
        except Exception:
            pass
        try:
            ticker_pool += [str(it.get("ticker") or "").upper().strip() for it in wl if isinstance(it, dict)]
        except Exception:
            pass
        ticker_pool = [t for t in ticker_pool if t]

        # uniq
        seen = set()
        ticker_pool_u = []
        for t in ticker_pool:
            if t not in seen:
                seen.add(t)
                ticker_pool_u.append(t)

        if ticker_pool_u:
            t = st.selectbox("Ticker", ticker_pool_u, index=0, key=key("pause_ticker"))
        else:
            t = st.text_input("Ticker", value="", key=key("pause_ticker_text")).upper().strip()

        px = safe_float(latest_prices.get(str(t).upper().strip()))
        intent = st.selectbox("I am about to", ["BUY", "ADD", "TRIM", "EXIT", "HOLD"], index=0, key=key("pause_intent"))
        reason = st.text_input("Reason (1 line)", value="", key=key("pause_reason"))
        seeing = st.text_input("What I’m seeing", value="", key=key("pause_seeing"))
        question = st.text_input("Question", value="Proceed or stand down?", key=key("pause_q"))

        # Assisted sizing hint (advisory; safe-fail)
        size_hint = ""
        try:
            if metrics:
                rec = compute_recommended_size(
                    regime_pack=regime_pack_result,
                    metrics=_augment_metrics_for_sizing(metrics, plan),
                    current_price=px,
                    entry_price=px,
                    stop_price=_lookup_plan_stop_px(plan, t, wl),
                    variance_budget=vb,
                    risk_posture=rp,
                )
                size_hint = rec.one_liner()
        except Exception:
            size_hint = ""

        c1, c2 = st.columns([2, 1])
        with c1:
            size_in = st.text_input("Size (optional)", value="", key=key("pause_size"))
        with c2:
            st.caption(f"Recommended: {size_hint}" if size_hint else "Recommended: —")

        out = make_pause_ping(
            ticker=str(t).upper().strip(),
            current_price=px,
            intent=intent,
            reason=reason,
            what_seeing=seeing,
            question=question,
            account_mode=account_mode,
            dashboard_mode=dashboard_mode,
            time_mode=time_mode,
            size=size_in,
            risk_posture=rp,
            preference=pref,
            latency_mode=lat,
            quote_scope=qs,
        )
        st.code(out, language="text")

        with st.expander("Skeleton (blank)", expanded=False):
            st.code(make_pause_ping_skeleton(account_mode=account_mode, dashboard_mode=dashboard_mode, time_mode=time_mode, latency_mode=lat, quote_scope=qs))

    # ---- Delta ----
    with tabs[4]:
        st.caption("Delta ping is a lightweight 'what changed' update block.")
        st.code(
            make_delta_ping_skeleton(
                account_mode=account_mode,
                dashboard_mode=dashboard_mode,
                time_mode=time_mode,
                latency_mode=lat,
                quote_scope=qs,
            )
        )

        # Best-effort auto-fill from workbook deltas (advisory-only).
        st.divider()
        st.markdown("**Delta Builder (auto-fill; advisory-only)**")
        st.caption("Workflow: upload workbook baseline → execute + update workbook → upload updated workbook → review and copy Delta Ping below.")

        delta_prefix = ""
        delta = None
        baseline_at = None
        baseline_sheet = None
        try:
            from stockos_cockpit.delta_detector import normalize_account_ns

            delta_ns = normalize_account_ns(str(ns or "single"))
            delta_prefix = f"delta__{delta_ns}"
            delta = st.session_state.get(f"{delta_prefix}__last")
            baseline_at = st.session_state.get(f"{delta_prefix}__baseline_set_at")
            baseline_sheet = st.session_state.get(f"{delta_prefix}__sheet")
        except Exception:
            pass

        c_meta, c_btn = st.columns([2, 1])
        with c_meta:
            if baseline_sheet or baseline_at:
                st.caption(f"Baseline: {baseline_sheet or '—'} @ {baseline_at or '—'}")
            else:
                st.caption("Baseline: (none yet) — upload a workbook to set the baseline.")
        with c_btn:
            if st.button("Clear detected deltas", key=key("delta_clear")):
                try:
                    if delta_prefix:
                        st.session_state[f"{delta_prefix}__last"] = None
                    st.success("Cleared last detected delta (baseline stays as the most recent workbook upload).")
                except Exception:
                    pass

        # ------------------------------------------------------------------
        # Candidate events
        #   1) Prefer workbook-to-workbook delta detector (highest fidelity).
        #   2) Fallback: infer from plan ↔ current workbook open positions.
        #      (Useful if cockpit restarted after execution and no baseline is loaded.)
        # ------------------------------------------------------------------
        events_raw: List[Dict[str, object]] = []
        events_source = ""

        if isinstance(delta, dict) and delta.get("events"):
            events_source = "workbook_delta"
            try:
                for e in (delta.get("events") or []):
                    if isinstance(e, dict):
                        events_raw.append(dict(e))
            except Exception:
                events_raw = []

        if not events_raw:
            # Fallback inference from plan vs current workbook state (best-effort).
            plan_ticks = set()
            try:
                for it in (plan.get("positions") or []):
                    if isinstance(it, dict) and str(it.get("ticker") or "").strip():
                        plan_ticks.add(str(it.get("ticker")).upper().strip())
            except Exception:
                plan_ticks = set()

            wb_open_ticks = set()
            try:
                if open_positions is not None and (not open_positions.empty) and ("Ticker" in open_positions.columns):
                    wb_open_ticks = set([str(x).upper().strip() for x in open_positions["Ticker"].tolist() if str(x).strip()])
            except Exception:
                wb_open_ticks = set()

            sold = sorted(list(plan_ticks - wb_open_ticks))
            bought = sorted(list(wb_open_ticks - plan_ticks))

            if sold or bought:
                events_source = "plan_vs_workbook_inference"

                # Plan qty hints (if present)
                plan_by_ticker: Dict[str, Dict[str, object]] = {}
                try:
                    for it in (plan.get("positions") or []):
                        if isinstance(it, dict) and str(it.get("ticker") or "").strip():
                            plan_by_ticker[str(it.get("ticker")).upper().strip()] = it
                except Exception:
                    plan_by_ticker = {}

                # Workbook qty/price hints (if present)
                wb_by_ticker: Dict[str, Dict[str, object]] = {}
                try:
                    dfp = open_positions.copy() if open_positions is not None else None
                    if dfp is not None and (not dfp.empty) and ("Ticker" in dfp.columns):
                        dfp["Ticker"] = dfp["Ticker"].astype(str).str.upper().str.strip()
                        for tt, gg in dfp.groupby("Ticker"):
                            q = None
                            try:
                                q = float(pd.to_numeric(gg.get("Shares"), errors="coerce").fillna(0).sum())
                            except Exception:
                                q = None
                            px = None
                            try:
                                if "EntryPrice" in gg.columns:
                                    px = safe_float(pd.to_numeric(gg.get("EntryPrice"), errors="coerce").dropna().iloc[-1])
                            except Exception:
                                px = None
                            wb_by_ticker[str(tt)] = {"qty": q, "price": px}
                except Exception:
                    wb_by_ticker = {}

                for t in sold:
                    it = plan_by_ticker.get(t, {}) or {}
                    q = safe_float(it.get("shares") or it.get("qty") or it.get("position_shares") or it.get("held_shares"))
                    events_raw.append({"action": "SOLD", "ticker": t, "qty": q, "price": None, "date": "", "source": "inferred_plan_vs_workbook"})
                for t in bought:
                    hint = wb_by_ticker.get(t, {}) or {}
                    events_raw.append({"action": "BOUGHT", "ticker": t, "qty": hint.get("qty"), "price": hint.get("price"), "date": "", "source": "inferred_plan_vs_workbook"})

        if events_source == "workbook_delta":
            try:
                st.info(str(delta.get("summary") or "Detected workbook delta(s)."))
            except Exception:
                pass
        elif events_source == "plan_vs_workbook_inference":
            st.warning("No workbook-to-workbook delta detected yet. Showing best-effort inference from plan ↔ current workbook state. Verify before sending.")

        if events_raw:
            # Reasons are inferred *only* when a fill price exists and the plan has TP/Stop levels.
            plan_by_ticker2: Dict[str, Dict[str, object]] = {}
            try:
                for it in (plan.get("positions") or []):
                    if isinstance(it, dict) and str(it.get("ticker") or "").strip():
                        plan_by_ticker2[str(it.get("ticker")).upper().strip()] = it
            except Exception:
                plan_by_ticker2 = {}

            def _fmt_qty(q: object) -> str:
                qf = safe_float(q)
                if qf is None:
                    return ""
                try:
                    if abs(qf - round(qf)) < 1e-6:
                        return str(int(round(qf)))
                except Exception:
                    pass
                try:
                    return f"{qf:.4f}".rstrip("0").rstrip(".")
                except Exception:
                    return str(qf)

            def _fmt_px(px: object) -> str:
                pf = safe_float(px)
                if pf is None:
                    return ""
                try:
                    return f"{pf:.2f}"
                except Exception:
                    return str(pf)

            def _infer_sell_reason(ticker: str, px: Optional[float]) -> str:
                if px is None:
                    return "TP / stop / discretion"
                it = plan_by_ticker2.get(str(ticker).upper().strip(), {}) or {}
                tp1 = safe_float(it.get("tp1"))
                tp2 = safe_float(it.get("tp2"))
                stop = safe_float(it.get("stop"))
                try:
                    if tp2 is not None and px >= float(tp2):
                        return "TP2"
                except Exception:
                    pass
                try:
                    if tp1 is not None and px >= float(tp1):
                        return "TP1"
                except Exception:
                    pass
                try:
                    if stop is not None and px <= float(stop):
                        return "STOP"
                except Exception:
                    pass
                return "TP / stop / discretion"

            # Build editable rows
            rows: List[Dict[str, object]] = []
            for e in (events_raw or []):
                try:
                    action = str(e.get("action") or "").upper().strip()
                    t = str(e.get("ticker") or "").upper().strip()
                    if action not in ("SOLD", "BOUGHT") or not t:
                        continue
                    q = safe_float(e.get("qty"))
                    px = safe_float(e.get("price"))
                    reason = _infer_sell_reason(t, px) if action == "SOLD" else ""
                    rows.append(
                        {
                            "Include": True,
                            "Action": action,
                            "Ticker": t,
                            "Qty": q,
                            "Price": px,
                            "Reason": reason,
                            "Source": str(e.get("source") or "").strip(),
                        }
                    )
                except Exception:
                    continue

            df_events = pd.DataFrame(rows)
            if df_events.empty:
                st.caption("No actionable SOLD/BOUGHT events found.")
            else:
                st.markdown("**Select / adjust executed lines:**")
                show_src = st.toggle(
                    "Show debug source tags",
                    value=False,
                    key=key("delta_show_src"),
                    help="If ON, appends a small #source hint to each executed line (visual-only).",
                )

                try:
                    edited = st.data_editor(
                        df_events,
                        hide_index=True,
                        use_container_width=True,
                        num_rows="fixed",
                        key=key("delta_editor"),
                    )
                except Exception:
                    st.dataframe(df_events, hide_index=True, use_container_width=True)
                    edited = df_events

                c1, c2, c3 = st.columns([1, 1, 1])
                with c1:
                    wb_updated = st.selectbox("Workbook updated", ["Yes", "No"], index=0, key=key("delta_wb_updated"))
                with c2:
                    need_plan = st.selectbox("Need new plan?", ["Yes", "No"], index=0, key=key("delta_need_plan"))
                with c3:
                    cash_now = st.text_input(
                        "Cash now (optional)",
                        value="",
                        key=key("delta_cash_now"),
                        help="Leave blank if unknown or unchanged.",
                    )

                # Normalize edited output into a dataframe
                try:
                    ed_df = edited if isinstance(edited, pd.DataFrame) else pd.DataFrame(edited)
                except Exception:
                    ed_df = df_events

                executed_lines: List[str] = []
                for _, r in ed_df.iterrows():
                    try:
                        if not bool(r.get("Include", True)):
                            continue
                    except Exception:
                        pass

                    action = str(r.get("Action") or "").upper().strip()
                    t = str(r.get("Ticker") or "").upper().strip()
                    qty_s = _fmt_qty(r.get("Qty"))
                    px_s = _fmt_px(r.get("Price"))
                    src = str(r.get("Source") or "").strip()

                    if not qty_s:
                        qty_s = "{shares or %}"
                    if not px_s:
                        px_s = "{fill}"

                    if action == "SOLD":
                        reason = str(r.get("Reason") or "").strip() or "TP / stop / discretion"
                        line = f"- SOLD: {t} {qty_s} @ {px_s} (reason: {reason})"
                    elif action == "BOUGHT":
                        line = f"- BOUGHT: {t} {qty_s} @ {px_s}"
                    else:
                        continue

                    if show_src and src:
                        line = f"{line}  # {src}"
                    executed_lines.append(line)

                if not executed_lines:
                    executed_lines = ["- {none}"]

                # Fill into the canonical skeleton (keeps field ordering stable).
                sk = make_delta_ping_skeleton(
                    account_mode=account_mode,
                    dashboard_mode=dashboard_mode,
                    time_mode=time_mode,
                    latency_mode=lat,
                    quote_scope=qs,
                )
                sk_lines = sk.splitlines()

                # Replace a few high-friction fields (operator can still edit).
                sk_lines = [ln.replace("Workbook updated: Yes / No", f"Workbook updated: {wb_updated}") for ln in sk_lines]
                sk_lines = [ln.replace("Need new plan? {yes/no}", f"Need new plan? {need_plan}") for ln in sk_lines]
                if str(cash_now or "").strip():
                    sk_lines = [ln.replace("Cash now: {optional}", f"Cash now: {str(cash_now).strip()}") for ln in sk_lines]

                # Insert executed lines in the proper slot.
                try:
                    i_exec = sk_lines.index("Executed:")
                except Exception:
                    i_exec = None
                i_cash = None
                for i, ln in enumerate(sk_lines):
                    if str(ln).startswith("Cash now:"):
                        i_cash = i
                        break

                if i_exec is not None and i_cash is not None and i_cash > i_exec:
                    sk_lines = sk_lines[: i_exec + 1] + executed_lines + sk_lines[i_cash:]

                st.divider()
                st.markdown("**Copy-ready Delta Ping (filled):**")
                st.code("\n".join(sk_lines), language="text")
                st.caption("Auto-filled. Verify quantities/fills/reasons before sending.")
        else:
            st.caption("No detected deltas yet. Upload workbook → make edits/executions → upload updated workbook to auto-fill 'Executed:' here.")
    # ---- Redeploy ----
    with tabs[5]:
        open_ticks: List[str] = []
        try:
            if open_positions is not None and not open_positions.empty and "Ticker" in open_positions.columns:
                open_ticks = [str(x).upper().strip() for x in open_positions["Ticker"].tolist() if str(x).strip()]
        except Exception:
            open_ticks = []
        # Cash to deploy is operator-provided (Workbook authoritative); we keep it optional here.
        default_cash = ""
        try:
            c = _cash_left(metrics)
            if c is not None:
                default_cash = f"{c:.0f}"
        except Exception:
            default_cash = ""
        cash_str = st.text_input("Cash to deploy (optional)", value=default_cash, key=key("redeploy_cash"))
        cash_val = safe_float(cash_str)
        st.code(
            make_redeploy_ping_skeleton(
                cash_to_deploy=cash_val,
                open_tickers=open_ticks,
                restricted_picks=restricted_picks,
                vol20_map=vol20_map,
                account_mode=account_mode,
                dashboard_mode=dashboard_mode,
                time_mode=time_mode,
                latency_mode=lat,
                quote_scope=qs,
            )
        )

    
    # ---- Rotation ----
    with tabs[6]:
        st.caption("Read-only candidates from plan.json (if provided) + a safe rotation ping template.")
        rot = plan.get("rotation_candidates") if isinstance(plan, dict) else None

        def _extract_bucket(obj, key_name: str):
            out = []
            if not isinstance(obj, dict):
                return out
            items = obj.get(key_name, None)
            if not isinstance(items, list):
                return out
            for it in items:
                if isinstance(it, str) and it.strip():
                    out.append({"ticker": it.strip().upper(), "note": ""})
                elif isinstance(it, dict):
                    t = it.get("ticker", it.get("symbol", "")) or ""
                    if str(t).strip():
                        out.append({"ticker": str(t).strip().upper(), "note": str(it.get("note", it.get("notes", "")) or "")})
            return out

        weak_rows = _extract_bucket(rot, "weak")
        strong_rows = _extract_bucket(rot, "strong")

        colw, cols = st.columns(2)
        with colw:
            st.markdown("**Weak (trim/exit candidates)**")
            if weak_rows:
                st.dataframe(pd.DataFrame(weak_rows), use_container_width=True, hide_index=True)
            else:
                st.caption("No weak candidates provided (optional).")
        with cols:
            st.markdown("**Strong (potential replaces)**")
            if strong_rows:
                st.dataframe(pd.DataFrame(strong_rows), use_container_width=True, hide_index=True)
            else:
                st.caption("No strong candidates provided (optional).")

        weak_ticks = [r.get("ticker", "") for r in weak_rows if r.get("ticker")]
        strong_ticks = [r.get("ticker", "") for r in strong_rows if r.get("ticker")]

        # Guardrail: warn if plan includes restricted picks in candidates
        restricted_set = {str(t).upper().strip() for t in (restricted_picks or []) if str(t).strip()}
        bad = sorted(set([t for t in (weak_ticks + strong_ticks) if t in restricted_set]))
        if bad:
            st.warning("Rotation candidates include Restricted Picks (hard exclude): " + ", ".join(bad))

        # Regime/context summary (compact) — included in the ping as a single line to stay readable.
        regime_summary = ""
        try:
            if regime_pack_result is not None:
                reg = str(getattr(regime_pack_result, "regime_label", "") or "").strip()
                post = str(getattr(regime_pack_result, "posture_label", "") or "").strip()
                notes = getattr(regime_pack_result, "posture_notes", None) or []
                notes_txt = "; ".join([str(n).strip() for n in notes[:3] if str(n).strip()])
                headline = " | ".join([b for b in [reg, post] if b]).strip()
                regime_summary = headline
                if notes_txt:
                    regime_summary = (regime_summary + (" — " if regime_summary else "") + notes_txt).strip()
        except Exception:
            regime_summary = ""

        rot_ping = make_rotation_ping_skeleton(
            weak_candidates=weak_ticks,
            strong_candidates=strong_ticks,
            open_tickers=open_ticks,
            restricted_picks=restricted_picks,
                vol20_map=vol20_map,
            account_mode=account_mode,
            dashboard_mode=dashboard_mode,
            time_mode=time_mode,
            benchmark=bench,
            latency_mode=lat,
            quote_scope=qs,
        )
        if regime_summary:
            rot_ping = rot_ping.replace(
                "Context pack: {paste cockpit Regime/Context summary if relevant}",
                f"Context pack: {regime_summary}",
            )

        with st.expander("Regime / Context (cockpit)", expanded=False):
            if regime_pack_result is None:
                st.caption("No regime pack computed yet.")
            else:
                st.caption(f"Regime: {getattr(regime_pack_result, 'regime_label', '')} | Posture: {getattr(regime_pack_result, 'posture_label', '')}")
                ct = getattr(regime_pack_result, "core_table", None)
                if isinstance(ct, pd.DataFrame) and not ct.empty:
                    st.dataframe(ct, use_container_width=True, hide_index=True)
                else:
                    st.caption("No core table available.")

        st.code(rot_ping)

# ---- Funding ----
    with tabs[7]:
        st.code(make_funding_ping_skeleton(account_mode=account_mode, dashboard_mode=dashboard_mode, time_mode=time_mode, latency_mode=lat, quote_scope=qs))