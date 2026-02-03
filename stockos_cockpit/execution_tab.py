"""Execution tab renderer (Single Account Cockpit).

Release: v10.0.1 (2026-02-03)
Scope
-----
- UI rendering only (no trading logic, no workbook mutation).
- Extracted from `single_account_cockpit.py` to start decontamination.
- Keeps the operator surface stable while making the legacy file smaller.

Hard rule
---------
Workbook (.xlsx) is the state machine (authoritative).
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

import numpy as np
import pandas as pd
import streamlit as st

from .utils import safe_float
from .tables import render_table


def _fmt0(x: object) -> str:
    """Safe 0-decimal numeric formatter for metrics."""
    try:
        if x is None:
            return "—"
        if isinstance(x, float) and np.isnan(x):
            return "—"
        v = float(x)  # type: ignore[arg-type]
        if isinstance(v, float) and np.isnan(v):
            return "—"
        return f"{v:,.0f}"
    except Exception:
        try:
            s = str(x).strip()
            return s if s else "—"
        except Exception:
            return "—"


def _coerce_df(obj: Any) -> pd.DataFrame:
    return obj if isinstance(obj, pd.DataFrame) else pd.DataFrame()


def render_execution_tab(ctx: Dict[str, Any]) -> None:
    """Render the EXECUTION tab.

    Parameters
    ----------
    ctx:
        Typically `locals()` from the caller (legacy_single_app.run_single_account).
        This keeps the call-site tiny during modularization.

    Notes
    -----
    This function is intentionally defensive:
    - Missing keys should degrade gracefully and never crash the cockpit.
    - Any UI-only computation is best-effort.
    """
    tab_exec = ctx.get("tab_exec")
    if tab_exec is None or (not hasattr(tab_exec, "__enter__")):
        # Fallback: render directly in the main page.
        tab_exec = st.container()

    positions_open = _coerce_df(ctx.get("positions_open"))
    pos_view = _coerce_df(ctx.get("pos_view"))
    wl_view = _coerce_df(ctx.get("wl_view"))
    alerts = _coerce_df(ctx.get("alerts"))

    watchlist = ctx.get("watchlist") or []
    restricted_picks = ctx.get("restricted_picks") or []
    missing_in_plan = ctx.get("missing_in_plan") or []

    plan = ctx.get("plan") if isinstance(ctx.get("plan"), dict) else {}
    wb_metrics = ctx.get("wb_metrics") if isinstance(ctx.get("wb_metrics"), dict) else {}

    
    # -------------------------
    # Streamlit key namespace (account hygiene)
    # -------------------------
    ns = str(ctx.get("account_mode_for_pings") or ctx.get("account_mode") or ctx.get("fallback_account") or "single").strip()
    ns = ns.lower().replace(" ", "_") if ns else "single"

    # Ping context (used by copy-ready ping blocks)
    account_mode_for_pings = ctx.get("account_mode_for_pings") or ctx.get("account_mode") or "Single"
    dashboard_mode = ctx.get("dashboard_mode") or "SINGLE"
    time_mode = ctx.get("time_mode") or "AUTO"
    plan_risk_posture = ctx.get("plan_risk_posture") or (plan.get("risk_posture") if isinstance(plan, dict) else None)
    alignment_summary = ctx.get("alignment_summary") if isinstance(ctx.get("alignment_summary"), dict) else None

    exec_layout = ctx.get("exec_layout") or "Panels (side-by-side)"
    focus_non_ok = bool(ctx.get("focus_non_ok", False))

    alerts_card_view = bool(ctx.get("alerts_card_view", False))
    queue_sparklines = bool(ctx.get("queue_sparklines", False))
    wide_close = ctx.get("wide_close")

    # Optional render helpers (ctx overrides)
    render_alert_cards = ctx.get("render_alert_cards")
    render_actionable_watchlist_tiles = ctx.get("render_actionable_watchlist_tiles")
    render_position_cards = ctx.get("render_position_cards")
    _priority_badge = ctx.get("_priority_badge")

    def _render_table_fallback(df: pd.DataFrame, **kwargs: Any) -> None:
        if df is None or df.empty:
            st.caption("No items right now.")
            return
        st.dataframe(df, use_container_width=True, hide_index=True)

    # Use cockpit table renderer when available; otherwise fall back to a simple dataframe view.
    render_table_fn = render_table if callable(render_table) else _render_table_fallback

    if not callable(_priority_badge):
        def _priority_badge(priority: str) -> str:  # type: ignore[no-redef]
            p = str(priority or "").strip().upper()
            return {"HIGH": "🔴", "MED": "🟠", "LOW": "🟡"}.get(p, "⚪")

    # Advisories view builder (module-backed; ctx override allowed)
    build_advisories_view = ctx.get("build_advisories_view")
    if not callable(build_advisories_view):
        try:
            from .views import build_advisories_view as _bav  # type: ignore
            build_advisories_view = _bav
        except Exception:
            build_advisories_view = None  # type: ignore

    # Price map (best-effort) for advisory evaluation
    latest_prices = ctx.get("latest_prices") if isinstance(ctx.get("latest_prices"), dict) else None

    with tab_exec:
        # Quick operator metrics
        open_ct = int(len(positions_open))
        port_val_live: Optional[float] = None
        try:
            if (not pos_view.empty) and ("Value" in pos_view.columns):
                port_val_live = float(pd.to_numeric(pos_view["Value"], errors="coerce").sum(skipna=True))
        except Exception:
            port_val_live = None

        # Workbook-derived cost basis (does not require live prices)
        invested_open_wb: Optional[float] = None
        try:
            if isinstance(wb_metrics, dict):
                invested_open_wb = safe_float(wb_metrics.get("Invested (Open)"))
        except Exception:
            invested_open_wb = None

        # Cash left (workbook metric)
        cash_left = None
        try:
            if isinstance(wb_metrics, dict):
                cash_left = safe_float(wb_metrics.get("Cash Left"))
        except Exception:
            cash_left = None

        high_ct = int((alerts["Priority"] == "HIGH").sum()) if (not alerts.empty and "Priority" in alerts.columns) else 0
        tp_ct = int(alerts["Alert"].isin(["TP1 HIT", "TP2 HIT"]).sum()) if (not alerts.empty and "Alert" in alerts.columns) else 0
        missing_plan_ct = len(missing_in_plan) if missing_in_plan else 0

        # Execution metrics (portfolio + action context)
        mA, mB, mC, mD = st.columns(4)
        mA.metric("Open Positions", open_ct)
        mB.metric("Cash Left (wb)", _fmt0(cash_left))
        mC.metric("Invested (Open, wb)", _fmt0(invested_open_wb))
        mD.metric("Total Account Value (live)", _fmt0(port_val_live))

        # Action context: alerts, watchlist, advisories, posture
        med_ct = int((alerts["Priority"] == "MED").sum()) if (not alerts.empty and "Priority" in alerts.columns) else 0
        low_ct = int((alerts["Priority"] == "LOW").sum()) if (not alerts.empty and "Priority" in alerts.columns) else 0

        actionable_wl_ct = 0
        try:
            actionable_wl_ct = sum(
                1
                for _w in (watchlist or [])
                if isinstance(_w, dict) and bool(_w.get("actionable") or _w.get("Actionable"))
            )
        except Exception:
            actionable_wl_ct = 0

        # Advisories (normalized in plan_views; still best-effort here)
        advisories = None
        try:
            adv = (plan.get("advisories") or plan.get("advisory") or []) if isinstance(plan, dict) else []
            advisories = adv if isinstance(adv, list) else []
        except Exception:
            advisories = []
        adv_ct = len(advisories or [])

        total_alerts = int(high_ct + med_ct + low_ct)

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Alerts", total_alerts)
        c2.metric("High", high_ct)
        c3.metric("Med", med_ct)
        c4.metric("Low", low_ct)
        c5.metric("Actionable WL", actionable_wl_ct)

        c6, c7, c8 = st.columns(3)
        c6.metric("TP Hits", tp_ct)
        c7.metric("Advisories", adv_ct)
        c8.metric("Risk Posture", plan_risk_posture or "—")

        if missing_plan_ct:
            st.warning(f"Plan Packet missing {missing_plan_ct} open ticker(s). Update PLAN_PACKET_JSON to avoid drift.")

        # Plan ↔ Workbook drift (levels)
        try:
            if isinstance(alignment_summary, dict):
                drift_ct = int(alignment_summary.get("drift_tickers", 0) or 0)
                if drift_ct:
                    st.warning(
                        f"Plan/workbook drift detected for {drift_ct} ticker(s). "
                        "Cockpit uses workbook levels (authoritative). Regenerate plan.json to re-sync."
                    )
        except Exception:
            pass

        # Workbook-only mode guidance
        if not (isinstance(plan, dict) and plan):
            st.info(
                "No Plan Packet loaded yet. Upload plan.json (or paste PLAN_PACKET_JSON in the Data tab) "
                "to populate Stop/TP levels and execution buffers. Workbook-only view is still available."
            )

        # -------- Precompute display views (no logic changes) --------
        view_df = pos_view.copy()

        if "Attention" in view_df.columns:
            _rank = {"HIGH": 0, "MED": 1, "LOW": 2, "OK": 3}
            view_df["__attn"] = view_df["Attention"].map(_rank).fillna(9)
        else:
            view_df["__attn"] = 9

        if "Stop Buffer %" in view_df.columns:
            view_df["__abs_stop"] = pd.to_numeric(view_df["Stop Buffer %"], errors="coerce").abs()
        else:
            view_df["__abs_stop"] = np.nan

        if "Weight %" in view_df.columns:
            view_df["__w"] = pd.to_numeric(view_df["Weight %"], errors="coerce").fillna(0)
        else:
            view_df["__w"] = 0

        try:
            view_df = view_df.sort_values(["__attn", "__abs_stop", "__w"], ascending=[True, True, False]).drop(
                columns=["__attn", "__abs_stop", "__w"]
            )
        except Exception:
            view_df = view_df.drop(columns=["__attn", "__abs_stop", "__w"], errors="ignore")

        # Optional display-only focus filter
        try:
            if focus_non_ok and ("Attention" in view_df.columns):
                view_df = view_df[view_df["Attention"].astype(str).str.upper().str.strip() != "OK"].copy()
        except Exception:
            pass

        _use_panels = str(exec_layout).startswith("Panels")

        if _use_panels:
            col_action, col_holdings = st.columns([1.05, 1.45], gap="large")

            # =============== ACTION PANEL ===============
            with col_action:
                st.subheader("Action Panel")
                st.markdown("**Alerts (what demands attention)**")
                if alerts.empty:
                    st.success("No alerts right now (numeric stops/TPs/time-stops only; advisory/event notes are not auto-scanned).")
                else:
                    alerts_disp = alerts.copy()
                    try:
                        alerts_disp.insert(0, "⚑", alerts_disp["Priority"].apply(_priority_badge))  # type: ignore[misc]
                    except Exception:
                        pass

                    a_hi = alerts_disp[alerts_disp["Priority"] == "HIGH"] if "Priority" in alerts_disp.columns else alerts_disp.iloc[0:0]
                    a_tp = alerts_disp[alerts_disp["Alert"].isin(["TP1 HIT", "TP2 HIT"])] if "Alert" in alerts_disp.columns else alerts_disp.iloc[0:0]
                    a_rot = alerts_disp[alerts_disp["Alert"].isin(["TIME STOP DUE", "TIME STOP SOON"])] if "Alert" in alerts_disp.columns else alerts_disp.iloc[0:0]

                    t_hi, t_tp, t_rot, t_all = st.tabs(
                        [
                            f"High ({len(a_hi)})",
                            f"Profit ({len(a_tp)})",
                            f"Rotation ({len(a_rot)})",
                            f"All ({len(alerts_disp)})",
                        ]
                    )

                    def _render_alert_tab(df: pd.DataFrame, key_suffix: str) -> None:
                        # UX guard: if the toggle is ON but the renderer isn't wired in this cockpit mode,
                        # say so explicitly so the operator doesn't think the toggle is broken.
                        if bool(alerts_card_view) and (not callable(render_alert_cards)) and key_suffix == "all":
                            st.info("Alerts card view is ON, but the card renderer is unavailable here — falling back to table view.")

                        table_key = f"{ns}__alerts_table" if key_suffix == "all" else f"{ns}__alerts_table__{key_suffix}"
                        if bool(alerts_card_view) and callable(render_alert_cards):
                            render_alert_cards(
                                df,
                                cols_per_row=2,
                                wide_close=wide_close,
                                show_sparklines=bool(queue_sparklines),
                                max_items=18,
                            )
                            with st.expander("Table view", expanded=False):
                                render_table_fn(df, kind="alerts", key=table_key)
                        else:
                            render_table_fn(df, kind="alerts", key=table_key)

                    with t_hi:
                        _render_alert_tab(a_hi, "high")
                    with t_tp:
                        _render_alert_tab(a_tp, "tp")
                    with t_rot:
                        _render_alert_tab(a_rot, "rot")
                    with t_all:
                        _render_alert_tab(alerts_disp, "all")

                
                # -------------------------
                # Actionable profit alerts (TP hits) — bubble tiles + copy-ready pings
                # -------------------------
                try:
                    from stockos_cockpit.ui_components import bubble, code_with_copy
                    from stockos_cockpit.pings import make_trigger_ping
                    import html as _html
                    import re as _re

                    def _parse_level_min(x: object) -> Optional[float]:
                        """Back-compat wrapper around the canonical level parser (stockos_cockpit.levels)."""
                        from stockos_cockpit.levels import parse_level_min as _plm
                        return _plm(x)

                    def _held_size_str_from_posrow(prow: Dict[str, Any]) -> str:
                        parts = []
                        try:
                            sh = safe_float(prow.get("Shares"))
                            if sh is not None:
                                parts.append(f"Held {float(sh):.0f} sh")
                        except Exception:
                            pass
                        try:
                            val = safe_float(prow.get("Value"))
                            if val is not None:
                                parts.append(f"Value ~${float(val):,.0f}")
                        except Exception:
                            pass
                        return " | ".join([p for p in parts if str(p).strip()])

                    if alerts is not None and (not getattr(alerts, "empty", True)) and isinstance(pos_view, pd.DataFrame) and (not pos_view.empty):
                        tp_labels = [
                            "TP1 HIT",
                            "TP2 HIT",
                            "TP1 ZONE (TRIM)",
                            "TP2 ZONE (TRIM)",
                            "TP1 CLEARED (EXIT)",
                            "TP2 CLEARED (EXIT)",
                        ]
                        tp_df = alerts[alerts["Alert"].isin(tp_labels)].copy() if "Alert" in alerts.columns else pd.DataFrame()

                        if tp_df is not None and (not tp_df.empty):
                            with st.expander(f"Actionable profit alerts (TP hits) — {len(tp_df)}", expanded=True):
                                for j, rr in tp_df.reset_index(drop=True).iterrows():
                                    t = str(rr.get("Ticker") or "").upper().strip()
                                    al = str(rr.get("Alert") or "").strip()
                                    det = str(rr.get("Detail") or "").strip()
                                    act = str(rr.get("Act") or "").strip()

                                    prow = None
                                    try:
                                        prow = pos_view[pos_view["Ticker"].astype(str).str.upper().str.strip() == t]
                                    except Exception:
                                        prow = None
                                    prow_d = prow.iloc[0].to_dict() if (prow is not None and (not prow.empty)) else {}

                                    cur_px = safe_float(prow_d.get("Price"))
                                    trig_type = "TP2" if ("TP2" in al.upper()) else "TP1"
                                    trig_px = _parse_level_min(prow_d.get("TP2" if trig_type == "TP2" else "TP1"))

                                    size = _held_size_str_from_posrow(prow_d)

                                    rp = str(plan_risk_posture or "AUTO").strip() or "AUTO"
                                    pref = str((plan.get("preference") if isinstance(plan, dict) else "AUTO") or "AUTO").strip() or "AUTO"
                                    lat = str((plan.get("latency_mode") if isinstance(plan, dict) else "AUTO") or "AUTO").strip() or "AUTO"
                                    qs = str((plan.get("quote_scope") if isinstance(plan, dict) else "AUTO") or "AUTO").strip() or "AUTO"

                                    ping_ctx = f"{al} | {det}" if det else al
                                    ping_ctx = " ".join(str(ping_ctx).split())[:160]

                                    title = f"💰 {t} — {al}".strip()

                                    body_bits = []
                                    if det:
                                        body_bits.append(f"<b>Why:</b> {_html.escape(det)}")
                                    if act:
                                        body_bits.append(f"<b>Action:</b> {_html.escape(act)}")
                                    if size:
                                        body_bits.append(f"<span class='stockos-muted'>Size:</span> {_html.escape(size)}")

                                    body = "<br/>".join([b for b in body_bits if str(b).strip()])
                                    bubble(title, body, tone="info")

                                    try:
                                        ping = make_trigger_ping(
                                            ticker=t,
                                            triggered=trig_type,
                                            account_mode=str(account_mode_for_pings),
                                            dashboard_mode=str(dashboard_mode),
                                            time_mode=str(time_mode),
                                            current_price=cur_px,
                                            trigger_px=trig_px,
                                            tier=None,
                                            wl_priority=None,
                                            size=size,
                                            context=ping_ctx,
                                            risk_posture=rp,
                                            preference=pref,
                                            latency_mode=lat,
                                            quote_scope=qs,
                                        )
                                        code_with_copy(ping, label="Copy ping", key=f"{ns}__tp_ping_{j}", language="text")
                                    except Exception:
                                        st.caption("Ping unavailable (unexpected render error).")
                except Exception:
                    pass

# Probability Hardening Scorecard
                # -------------------------
                try:
                    from stockos_cockpit.scorecard import build_probability_hardening_scorecard
                except Exception:
                    build_probability_hardening_scorecard = None

                score_items = []
                if callable(build_probability_hardening_scorecard):
                    try:
                        score_items = build_probability_hardening_scorecard(
                            workbook=ctx.get("workbook"),
                            selected_sheet=str(ctx.get("selected_sheet") or ctx.get("sheet_name") or ""),
                            positions_open=positions_open,
                            pos_view=pos_view,
                            plan=plan or {},
                            alignment_df=_coerce_df(ctx.get("alignment_df")),
                            alignment_summary=ctx.get("alignment_summary") if isinstance(ctx.get("alignment_summary"), dict) else None,
                            data_health=ctx.get("data_health"),
                            restricted_picks=restricted_picks or [],
                        )
                    except Exception:
                        score_items = []

                if score_items:
                    any_bad = any(getattr(x, "status", "") in {"BAD", "WARN"} for x in score_items)
                    with st.expander("Probability Hardening Scorecard", expanded=bool(any_bad)):
                        st.caption("Provenance Drift = plan/workbook level alignment confidence (workbook always wins).")
                        st.caption("Data Health = workbook/plan/prices freshness + coverage sanity.")
                        st.caption("UNKNOWN usually means a required pack couldn't be computed (e.g., modular core degraded or missing inputs).")
                        try:
                            rows = []
                            icon = {"OK": "✅", "WARN": "⚠️", "BAD": "❌", "UNKNOWN": "❔"}
                            for it in score_items:
                                stt = str(getattr(it, "status", "UNKNOWN") or "UNKNOWN").upper()
                                rows.append(
                                    {
                                        "Status": f"{icon.get(stt, '❔')} {stt}",
                                        "Signal": getattr(it, "name", ""),
                                        "Why": getattr(it, "why", ""),
                                    }
                                )
                            sdf = pd.DataFrame(rows)
                            st.dataframe(sdf, hide_index=True, use_container_width=True)
                        except Exception:
                            pass

                # -------------------------
                
                # Profit Capture Scorecard
                # -------------------------
                try:
                    from stockos_cockpit.profit_capture import (
                        compute_profit_capture_headline,
                        build_profit_capture_table,
                        compute_realized_perf_from_week_sheet,
                    )
                except Exception:
                    compute_profit_capture_headline = None
                    build_profit_capture_table = None
                    compute_realized_perf_from_week_sheet = None

                if callable(compute_profit_capture_headline):
                    head = compute_profit_capture_headline(
                        alerts=alerts,
                        pos_view=pos_view,
                        near_stop_pct=ctx.get("near_pct"),
                    )
                    show_profit = any([
                        (head.get("profit_actions_now") or 0) > 0,
                        (head.get("profit_near") or 0) > 0,
                        (head.get("rotation_due") or 0) > 0,
                    ])
                else:
                    head = {}
                    show_profit = False

                with st.expander("Targets & Rotation Scorecard", expanded=bool(show_profit)):
                    try:
                        c1, c2, c3, c4 = st.columns(4)
                        c1.metric("Target Actions Now", int(head.get("profit_actions_now") or 0))
                        c2.metric("Targets Near", int(head.get("profit_near") or 0))
                        c3.metric("Rotation Due/Soon", int(head.get("rotation_due") or 0))
                        c4.metric("Giveback Risk (proxy)", int(head.get("giveback_risk_proxy") or 0))
                    except Exception:
                        pass

                    # Recent realized performance (current week sheet)
                    if callable(compute_realized_perf_from_week_sheet):
                        rp = compute_realized_perf_from_week_sheet(ctx.get("workbook"), str(ctx.get("selected_sheet") or ctx.get("sheet_name") or ""))
                    else:
                        rp = None

                    if rp is not None and getattr(rp, "closed_trades", 0) > 0:
                        try:
                            st.markdown("**Recent realized performance (current week sheet)**")
                            c1, c2, c3, c4 = st.columns(4)
                            c1.metric("Closed trades", int(rp.closed_trades))
                            c2.metric("Realized P/L", f"${rp.realized_pl:,.0f}")
                            wr = (rp.win_rate * 100.0) if (rp.win_rate is not None) else None
                            c3.metric("Win rate", f"{wr:.0f}%" if wr is not None else "—")
                            c4.metric("Payoff (avg win / |avg loss|)", f"{rp.payoff:.2f}" if rp.payoff is not None else "—")
                        except Exception:
                            pass

                    # Profit table
                    if callable(build_profit_capture_table):
                        tbl = build_profit_capture_table(alerts=alerts, pos_view=pos_view, limit=10)
                        if tbl is not None and not getattr(tbl, "empty", True):
                            st.markdown("**Profit / rotation items (top 10)**")
                            render_table_fn(tbl, kind="generic", key=f"{ns}__profit_capture")
                        else:
                            st.caption("No profit/rotation alerts.")


                # Advisories (optional; from plan.json)
                if isinstance(advisories, list) and advisories:
                    with st.expander(f"Advisories (plan.json) — {len(advisories)}", expanded=True):
                        try:
                            price_map = {}
                            if isinstance(latest_prices, dict):
                                for _k, _v in latest_prices.items():
                                    fv = safe_float(_v)
                                    if fv is not None:
                                        price_map[str(_k).strip().upper()] = float(fv)

                            df_adv = pd.DataFrame()
                            if callable(build_advisories_view):
                                try:
                                    df_adv = build_advisories_view(
                                        advisories,
                                        pos_view=pos_view if not pos_view.empty else None,
                                        wl_view=wl_view if not wl_view.empty else None,
                                        price_map=price_map,
                                    )
                                except Exception:
                                    df_adv = pd.DataFrame()

                            if df_adv is None or df_adv.empty:
                                st.caption("Advisories present but could not be rendered (unexpected format).")
                            else:
                                triggered_ct = int((df_adv["Status"] == "TRIGGERED").sum()) if "Status" in df_adv.columns else 0
                                if triggered_ct:
                                    st.info(f"🔔 {triggered_ct} advisory(ies) TRIGGERED (best-effort evaluation).", icon="🔔")
                                st.dataframe(
                                    df_adv,
                                    use_container_width=True,
                                    hide_index=True,
                                    column_config={
                                        "Text": st.column_config.TextColumn(width="large"),
                                        "Condition": st.column_config.TextColumn(width="medium"),
                                    },
                                )
                        except Exception:
                            st.caption("Advisories present but failed to render.")
                else:
                    st.caption("No advisories in plan.json (optional).")

                # Watchlist highlight (actionable near trigger)
                try:
                    if (not wl_view.empty) and ("Bucket" in wl_view.columns):
                        cand = wl_view[wl_view["Bucket"] == "CANDIDATE"].copy()
                        actionable = cand[cand.get("Actionable") == True].copy() if not cand.empty else cand.iloc[0:0]
                        if not actionable.empty and callable(render_actionable_watchlist_tiles):
                            with st.expander(f"Actionable watchlist (near trigger) — {len(actionable)}", expanded=True):
                                try:
                                    a = actionable.copy()
                                    if "Tier" in a.columns:
                                        a["__tier"] = a["Tier"].astype(str).str.upper().str.strip().map({"PRIMARY": 0, "": 1, "RESERVE": 2}).fillna(1)
                                    else:
                                        a["__tier"] = 1
                                    if "WL Pri" in a.columns:
                                        a["__pri"] = pd.to_numeric(a["WL Pri"], errors="coerce").fillna(9999)
                                    else:
                                        a["__pri"] = 9999
                                    if "Distance %" in a.columns:
                                        a["__dist"] = pd.to_numeric(a["Distance %"], errors="coerce").fillna(9999)
                                    else:
                                        a["__dist"] = 9999
                                    a = a.sort_values(["__tier", "__pri", "__dist"]).drop(columns=["__tier", "__pri", "__dist"], errors="ignore")
                                except Exception:
                                    a = actionable
                                render_actionable_watchlist_tiles(
                                    a,
                                    max_items=10,
                                    wide_close=wide_close,
                                    show_sparklines=bool(queue_sparklines),
                                )
                                st.caption("Copy pings in **PINGS → Priority Queue** (unified).")
                                st.caption("Full Watchlist table lives below in **Watchlist → Potential Entries**.")
                except Exception:
                    pass

                with st.expander("Restricted Picks (from workbook)", expanded=False):
                    if restricted_picks:
                        st.write(", ".join([str(x) for x in restricted_picks]))
                    else:
                        st.caption("None parsed.")

                # --- Strategy Integrity (Audit Pack; advisory-only) ---
                with st.expander("Strategy Integrity (Audit) — Mu Cephei", expanded=False):
                    try:
                        from stockos_cockpit.strategy_integrity import compute_strategy_integrity

                        # Prefer daily bars for integrity checks (liquidity + event windows are day-based).
                        _pl_main = _coerce_df(ctx.get("price_long"))
                        _rets_main = _coerce_df(ctx.get("rets"))
                        _interval_main = str(ctx.get("interval") or "").strip().lower()

                        _pl_si = _pl_main
                        _rets_si = _rets_main
                        _interval_si = _interval_main or "1d"

                        try:
                            wl_tickers = []
                            for w in (watchlist or []):
                                if isinstance(w, dict):
                                    t = w.get("ticker")
                                else:
                                    t = w
                                if t:
                                    wl_tickers.append(str(t).upper().strip())
                            wl_tickers = sorted(set([t for t in wl_tickers if t]))

                            if wl_tickers and _interval_main != "1d":
                                from stockos_cockpit.live_refresh import compute_ttl_s
                                from stockos_cockpit.prices import fetch_prices_auto_throttled, compute_returns

                                ttl_s = compute_ttl_s(
                                    interval="1d",
                                    auto_refresh=bool(ctx.get("auto_refresh")),
                                    refresh_seconds=ctx.get("refresh_seconds"),
                                )
                                _pl_1d, _, _ = fetch_prices_auto_throttled(
                                    wl_tickers,
                                    period="6mo",
                                    interval="1d",
                                    ttl_s=ttl_s,
                                    cache_ns="integrity",
                                    allow_stooq_fallback=True,
                                )
                                _, _rets_1d = compute_returns(_pl_1d)
                                _pl_si = _pl_1d
                                _rets_si = _rets_1d
                                _interval_si = "1d"
                        except Exception:
                            # Best-effort only; fall back to current interval.
                            pass

                        integrity = compute_strategy_integrity(
                            watchlist=watchlist,
                            price_long=_pl_si,
                            rets=_rets_si,
                            pos_view=pos_view,
                            latest_prices=ctx.get("latest_prices") or {},
                            interval=_interval_si,
                        )

                        if integrity.warnings:
                            st.warning("\n".join([f"• {w}" for w in integrity.warnings]))
                        else:
                            st.success("No strategy-integrity warnings (best-effort).")

                        if integrity.watchlist_audit is not None and not integrity.watchlist_audit.empty:
                            st.caption("Watchlist audit metrics (best-effort; volume metrics require 1d bars).")
                            st.dataframe(integrity.watchlist_audit, use_container_width=True, hide_index=True)

                        if integrity.corr_clusters is not None and not integrity.corr_clusters.empty:
                            st.caption("Correlation clusters (corr>0.80, positive-only; treat large clusters as 1 bet).")
                            st.dataframe(integrity.corr_clusters, use_container_width=True, hide_index=True)

                        if integrity.half_life_flags is not None and not integrity.half_life_flags.empty:
                            st.caption("Half-life flags (fast move early; advisory-only).")
                            st.dataframe(integrity.half_life_flags, use_container_width=True, hide_index=True)

                        st.caption("Read-only: does not mutate workbook state. Integrity gate may filter watchlist Entry triggers (PINGS → Watchlist Triggers).")
                    except Exception:
                        st.caption("Audit pack unavailable (missing data or module failed to load).")

            # --- Execution Vibe Check (serious + fun; read-only) ---
            try:
                from stockos_cockpit.execution_vibe import render_execution_vibe_check  # local import (optional module)

                render_execution_vibe_check(
                    workbook=ctx.get("workbook"),
                    selected_sheet=ctx.get("selected_sheet"),
                    saved_settings=ctx.get("saved_settings") or {},
                    save_settings_patch=ctx.get("_save_settings_patch"),
                    key_prefix="single",
                )
            except Exception:
                pass

            # =============== HOLDINGS PANEL ===============
            with col_holdings:
                st.subheader("Holdings Panel")
                st.caption("Stop Buffer % = proximity to invalidation • TP Gap % = proximity to profit-taking.")

                _show_cards = bool(ctx.get("show_position_cards", True))
                _cards_per_row = int(ctx.get("cards_per_row", 4)) if ctx.get("cards_per_row") is not None else 4
                if _show_cards and callable(render_position_cards):
                    st.markdown("**Quick Scan**")
                    render_position_cards(view_df, cols_per_row=_cards_per_row)

                # Positions table (compact vs full)
                saved_settings = ctx.get("saved_settings") if isinstance(ctx.get("saved_settings"), dict) else {}
                _save_settings_patch = ctx.get("_save_settings_patch") if callable(ctx.get("_save_settings_patch")) else None

                _default_mode = str(saved_settings.get("default_pos_table_mode", "Compact"))
                _default_idx = 0 if _default_mode == "Compact" else 1
                pos_table_mode = st.selectbox(
                    "Positions table view",
                    ["Compact", "Full"],
                    index=_default_idx,
                    key=f"{ns}__pos_table_mode",
                )
                if callable(_save_settings_patch):
                    try:
                        _save_settings_patch({"default_pos_table_mode": pos_table_mode})
                    except Exception:
                        pass

                if pos_table_mode == "Compact":
                    preferred_cols = [
                        "Attention",
                        "Ticker",
                        "Entry",
                        "Shares",
                        "Price",
                        "P/L %",
                        "Stop",
                        "Free Roll",
                        "Stop Buffer %",
                        "TP1",
                        "TP1 Gap %",
                        "TP2",
                        "TP2 Gap %",
                        "Weight %",
                        "Days In Trade",
                        "Time Stop (days)",
                        "Top Alert",
                        "Notes",
                    ]
                    disp = view_df[[c for c in preferred_cols if c in view_df.columns]].copy()
                    render_table_fn(disp, kind="positions", height=520, key=f"{ns}__positions_{pos_table_mode.lower()}")
                else:
                    render_table_fn(view_df, kind="positions", height=520, key=f"{ns}__positions_{pos_table_mode.lower()}")

            st.divider()
            st.caption("Ping Center + Start-of-Day templates live in the **PINGS** tab (top).")

            # Full watchlist table
            st.subheader("Watchlist (candidates + triggers)")
            st.caption("Watchlist = potential entries + conditional plays from the latest Plan Packet (NOT active holdings).")

            if not watchlist:
                st.caption("No watchlist items loaded (plan JSON missing or empty).")
            else:
                if wl_view is None or wl_view.empty:
                    st.caption("Watchlist is empty after normalization (no tickers found).")
                else:
                    leaked = wl_view[wl_view["Restricted?"] == "YES"]["Ticker"].tolist() if "Restricted?" in wl_view.columns else []
                    if leaked:
                        st.warning("Restricted tickers appear in Watchlist (should be DO-NOT-RECOMMEND): " + ", ".join(leaked))

                    tab_cand, tab_all = st.tabs(["Potential Entries", "All Watchlist Items"])

                    with tab_cand:
                        cand = wl_view[wl_view["Bucket"] == "CANDIDATE"].copy() if "Bucket" in wl_view.columns else wl_view.copy()
                        if cand.empty:
                            st.caption("No candidates (all watchlist items are already open holdings).")
                        else:
                            cand_disp = cand.drop(columns=["Bucket"], errors="ignore").copy()
                            compact_cols = [
                                "Tier",
                                "WL Pri",
                                "Ticker",
                                "Actionable",
                                "Price",
                                "Distance %",
                                "Trigger Type",
                                "Trigger Px",
                                "Side",
                                "Restricted?",
                            ]
                            render_table_fn(cand_disp[[c for c in compact_cols if c in cand_disp.columns]].copy(), kind="watchlist", key=f"{ns}__watchlist_candidates")

                            actionable = cand[cand.get("Actionable") == True].copy()
                            if actionable.empty:
                                st.caption("No candidates are near a numeric trigger level (or trigger level missing).")
                            else:
                                st.info(
                                    f"{len(actionable)} candidate(s) are near trigger levels. "
                                    "Open the **PINGS** tab → **Watchlist Triggers** to copy/paste Trigger/Pause pings."
                                )

                    with tab_all:
                        wl_disp = wl_view.drop(columns=["Bucket"], errors="ignore").copy() if isinstance(wl_view, pd.DataFrame) else pd.DataFrame()
                        if not wl_disp.empty:
                            pref_cols = [
                                "Tier",
                                "WL Pri",
                                "Ticker",
                                "Actionable",
                                "Price",
                                "Distance %",
                                "Trigger Type",
                                "Trigger Px",
                                "Side",
                                "Restricted?",
                                "Alloc $",
                                "Planned Shares",
                                "Trigger",
                                "Action",
                            ]
                            ordered = [c for c in pref_cols if c in wl_disp.columns] + [c for c in wl_disp.columns if c not in pref_cols]
                            wl_disp = wl_disp[ordered]
                        render_table_fn(wl_disp, kind="watchlist", key=f"{ns}__watchlist_all")

        else:
            # =============== FLOW (classic top-to-bottom) ===============
            st.subheader("Alerts (what demands attention)")
            if alerts.empty:
                st.success("No alerts right now (numeric stops/TPs/time-stops only; advisory/event notes are not auto-scanned).")
            else:
                alerts_disp = alerts.copy()
                try:
                    alerts_disp.insert(0, "⚑", alerts_disp["Priority"].apply(_priority_badge))  # type: ignore[misc]
                except Exception:
                    pass
                render_table_fn(alerts_disp, kind="alerts", key=f"{ns}__alerts_table")

            with st.expander("Restricted Picks (from workbook)", expanded=False):
                if restricted_picks:
                    st.write(", ".join([str(x) for x in restricted_picks]))
                else:
                    st.caption("None parsed.")

            st.divider()
            st.caption("Ping Center + Start-of-Day templates live in the **PINGS** tab (top).")

            st.divider()
            st.subheader("Open Positions (operator view)")
            st.caption("Tip: Stop Buffer % is your 'how close to invalidation' gauge; TP Gap % is your 'how close to profit-taking' gauge.")

            _show_cards = bool(ctx.get("show_position_cards", True))
            _cards_per_row = int(ctx.get("cards_per_row", 4)) if ctx.get("cards_per_row") is not None else 4
            if _show_cards and callable(render_position_cards):
                with st.expander("Quick Scan (cards)", expanded=True):
                    render_position_cards(view_df, cols_per_row=_cards_per_row)

            pos_table_mode = st.selectbox("Positions table view", ["Compact", "Full"], index=0, key=f"{ns}__pos_table_mode")
            if pos_table_mode == "Compact":
                preferred_cols = [
                    "Attention",
                    "Ticker",
                    "Lvl Src",
                    "Price",
                    "P/L %",
                    "Stop",
                    "Stop Buffer %",
                    "TP1",
                    "TP1 Gap %",
                    "TP2",
                    "TP2 Gap %",
                    "Weight %",
                    "Days In Trade",
                    "Time Stop (days)",
                    "Top Alert",
                    "Notes",
                ]
                disp = view_df[[c for c in preferred_cols if c in view_df.columns]].copy()
                render_table_fn(disp, kind="positions", key=f"{ns}__positions_{pos_table_mode.lower()}")
            else:
                render_table_fn(view_df, kind="positions", key=f"{ns}__positions_{pos_table_mode.lower()}")

            st.divider()
            st.subheader("Watchlist (candidates + triggers)")
            st.caption("Watchlist = potential entries + conditional plays from the latest Plan Packet (NOT active holdings).")

            if not watchlist:
                st.caption("No watchlist items loaded (plan JSON missing or empty).")
            else:
                if wl_view.empty:
                    st.caption("Watchlist is empty after normalization (no tickers found).")
                else:
                    leaked = wl_view[wl_view["Restricted?"] == "YES"]["Ticker"].tolist() if "Restricted?" in wl_view.columns else []
                    if leaked:
                        st.warning("Restricted tickers appear in Watchlist (should be DO-NOT-RECOMMEND): " + ", ".join(leaked))

                    tab_cand, tab_all = st.tabs(["Potential Entries", "All Watchlist Items"])

                    with tab_cand:
                        cand = wl_view[wl_view["Bucket"] == "CANDIDATE"].copy() if "Bucket" in wl_view.columns else wl_view.copy()
                        if cand.empty:
                            st.caption("No candidates (all watchlist items are already open holdings).")
                        else:
                            cand_disp = cand.drop(columns=["Bucket"], errors="ignore").copy()
                            if not cand_disp.empty:
                                pref_cols = ["Tier", "WL Pri", "Ticker", "Actionable", "Price", "Distance %", "Trigger Type", "Trigger Px", "Side", "Restricted?", "Alloc $", "Planned Shares", "Trigger", "Action"]
                                ordered = [c for c in pref_cols if c in cand_disp.columns] + [c for c in cand_disp.columns if c not in pref_cols]
                                cand_disp = cand_disp[ordered]
                            render_table_fn(cand_disp, kind="watchlist", key=f"{ns}__watchlist_candidates")

                            actionable = cand[cand.get("Actionable") == True].copy()
                            if actionable.empty:
                                st.caption("No candidates are near a numeric trigger level (or trigger level missing).")
                            else:
                                st.info(
                                    f"{len(actionable)} candidate(s) are near trigger levels. "
                                    "Open the **PINGS** tab → **Watchlist Triggers** to copy/paste Trigger/Pause pings."
                                )

                    with tab_all:
                        wl_disp = wl_view.drop(columns=["Bucket"], errors="ignore").copy() if isinstance(wl_view, pd.DataFrame) else pd.DataFrame()
                        if not wl_disp.empty:
                            pref_cols = [
                                "Tier",
                                "WL Pri",
                                "Ticker",
                                "Actionable",
                                "Price",
                                "Distance %",
                                "Trigger Type",
                                "Trigger Px",
                                "Side",
                                "Restricted?",
                                "Alloc $",
                                "Planned Shares",
                                "Trigger",
                                "Action",
                            ]
                            ordered = [c for c in pref_cols if c in wl_disp.columns] + [c for c in wl_disp.columns if c not in pref_cols]
                            wl_disp = wl_disp[ordered]
                        render_table_fn(wl_disp, kind="watchlist", key=f"{ns}__watchlist_all")

        with st.expander("Operator loop (workflow reminder)", expanded=False):
            st.caption("Operator loop: alerts → ping → execute → update workbook → delta ping → new plan/packet → refresh cockpit.")
