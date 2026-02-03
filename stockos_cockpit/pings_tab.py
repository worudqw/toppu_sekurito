"""stockos_cockpit.pings_tab

Ping Center renderer (moved out of account_cockpit.py (formerly single_account_cockpit.py)).

Release: v10.0.1 (2026-02-03)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import streamlit as st

from .constants import PROTOCOL_VERSION
from .ping_console import render_ping_console
from .pings import make_pause_ping, make_trigger_ping, weekend_review_prompt
from .sizing_text import build_size_text
from .tables import render_table
from .ui_components import bubble, code_with_copy

def _compress_detail(s: Any, limit: int = 120) -> Any:
    """Best-effort detail compression (display-only) to reduce dense queue text."""
    if s is None:
        return s
    try:
        txt = str(s).strip()
    except Exception:
        return s
    if not txt:
        return txt
    txt = " ".join(txt.split())
    if len(txt) <= limit:
        return txt

    # Prefer cutting at common separators to keep meaning.
    for sep in [" | ", ". ", "; "]:
        if sep in txt:
            head = txt.split(sep)[0].strip()
            if head and len(head) >= 24:
                txt = head
                break

    return txt[:limit].rstrip() + "…"





def _df_show(df: Any, *, hide_index: bool = True) -> None:
    """Best-effort dataframe renderer (keeps pings tab self-contained)."""
    if df is None:
        return
    try:
        st.dataframe(df, hide_index=hide_index, use_container_width=True)
    except Exception:
        try:
            st.write(df)
        except Exception:
            pass


def _priority_badge(p: Any) -> str:
    try:
        ip = int(p)
    except Exception:
        return ""
    if ip <= 2:
        return "🔥"
    if ip <= 5:
        return "✅"
    return "🟦"


def _size_str_planned(metrics: Dict[str, Any], alloc_usd: Any, planned_shares: Any, price_anchor: Any) -> str:
    """Canonical planned-size line (drift-resistant)."""
    try:
        return build_size_text(metrics=metrics, alloc_usd=alloc_usd, planned_shares=planned_shares, price_anchor=price_anchor)
    except Exception:
        return ""


def _size_str_held(shares: Any, value: Any) -> str:
    parts = []
    try:
        if shares is not None and not pd.isna(shares):
            parts.append(f"Held {float(shares):.0f} sh")
    except Exception:
        pass
    try:
        if value is not None and not pd.isna(value):
            parts.append(f"Value ~${float(value):,.0f}")
    except Exception:
        pass
    return " | ".join(parts)


def render_ping_blocks(
    *,
    alerts_df: Any,
    pos_view: Any,
    metrics: Dict[str, Any],
    key_prefix: str,
    account_mode: str,
    dashboard_mode: str,
    time_mode: str,
    wide_close: Any,
    show_sparklines: bool,
    title: str = "Copy-ready ping blocks",
) -> None:
    """Render a set of copy-ready ping blocks from an alerts dataframe."""
    st.markdown(f"### {title}")
    if alerts_df is None or getattr(alerts_df, "empty", True):
        st.caption("No items.")
        return

    # Show the alert table first (operator scan)
    try:
        _df_show(alerts_df, hide_index=True)
    except Exception:
        pass

    st.caption("Blocks below are copy/paste-ready into core St0ckOS.")
    for idx, r in alerts_df.iterrows():
        ticker = str(r.get("Ticker") or "").upper().strip()
        alert = str(r.get("Alert") or "").strip()
        status = str(r.get("Status") or "").strip()
        priority = r.get("Priority")

        current_px = r.get("Current") if "Current" in alerts_df.columns else r.get("Price")
        trigger_px = r.get("Trigger")
        # Tier / WL Priority are watchlist-only metadata (omit for position alerts)
        tier = None

        # Planned sizing (if available)
        alloc_usd = r.get("AllocUSD")
        planned_shares = r.get("PlannedShares")
        size = ""
        try:
            size = _size_str_planned(metrics or {}, alloc_usd, planned_shares, current_px)
        except Exception:
            size = ""

        badge = _priority_badge(priority)
        label_bits = [b for b in [badge, ticker, alert] if str(b).strip()]
        label = " ".join(label_bits).strip()

        triggered = None
        # Heuristic: map alert to triggered type for template clarity.
        if "STOP" in alert:
            triggered = "Stop"
        elif "TP1" in alert:
            triggered = "TP1"
        elif "TP2" in alert:
            triggered = "TP2"
        elif "TIME" in alert:
            triggered = "TimeStop"
        else:
            triggered = "Update"

        block = make_trigger_ping(
            ticker=ticker,
            triggered=triggered,
            account_mode=account_mode,
            dashboard_mode=dashboard_mode,
            time_mode=time_mode,
            current_price=current_px,
            trigger_px=trigger_px,
            tier=tier,
            wl_priority=None,
            size=size,
            context=f"Alert={alert} | Status={status}",
        )

        with st.expander(label):
            # Optional micro-trend sparkline (display-only)
            if bool(show_sparklines) and (wide_close is not None) and (ticker in getattr(wide_close, "columns", [])):
                try:
                    ser = wide_close[ticker].dropna().tail(60)
                    if getattr(ser, "size", 0) > 5:
                        st.line_chart(ser, height=120, use_container_width=True)
                except Exception:
                    pass

            code_with_copy(block, label="Copy ping", key=f"{key_prefix}__alert_ping_{idx}", language="text")


def render_priority_queue(
    *,
    alerts: Any,
    pos_view: Any,
    wl_view: Any,
    restricted_picks: List[str],
    metrics: Dict[str, Any],
    key_prefix: str,
    account_mode: str,
    dashboard_mode: str,
    time_mode: str,
    wide_close: Any,
    show_sparklines: bool,
) -> None:
    """Unified priority queue (deterministic): position alerts + actionable watchlist triggers.

    Notes
    -----
    - The queue is indicators-only (no state mutation).
    - Restricted Picks are enforced: never generate BUY trigger pings for restricted tickers.
    """
    from .queue_engine import build_unified_queue, build_queue_ping_blocks

    st.markdown("### Priority Queue")
    st.caption("Deterministic rank across alerts + watchlist triggers. Copy/paste pings below.")

    c1, c2, c3 = st.columns([1.2, 1.0, 1.0])
    with c1:
        include_watchlist = st.checkbox("Include watchlist triggers", value=True, key=f"{key_prefix}__pq_include_watchlist")
    with c2:
        include_reserve = st.checkbox("Include RESERVE tier", value=False, key=f"{key_prefix}__pq_include_reserve")
        compress_detail = st.checkbox("Compress detail text", value=True, key=f"{key_prefix}__pq_compress_detail")
    with c3:
        max_items = st.slider("Max items", min_value=5, max_value=40, value=20, step=5, key=f"{key_prefix}__pq_max_items")

    qdf = build_unified_queue(
        alerts=alerts,
        pos_view=pos_view if isinstance(pos_view, pd.DataFrame) else None,
        wl_view=wl_view,
        restricted_picks=restricted_picks or [],
        include_watchlist=bool(include_watchlist),
        include_reserve=bool(include_reserve),
        include_blocked_watchlist=True,
        max_items=int(max_items),
    )

    if qdf is None or qdf.empty:
        bubble("Priority Queue", "No items (alerts empty; watchlist triggers off or unavailable).", tone="good")
        return

    # Display table (compact)
    try:
        pri_col = qdf.get("PriLabel") if ("PriLabel" in qdf.columns) else qdf.get("priority")
        view = pd.DataFrame(
            {
                "Rank": qdf.get("Rank"),
                "Pri": pri_col,
                "Source": qdf.get("source"),
                "Ticker": qdf.get("ticker"),
                "Event": qdf.get("event"),
                "Act": qdf.get("act"),
                "Detail": _compress_detail(qdf.get("detail")) if compress_detail else qdf.get("detail"),
            }
        )
    except Exception:
        view = qdf.copy()

    _df_show(view, hide_index=True)

    # Ping blocks
    blocks = build_queue_ping_blocks(
        queue_df=qdf,
        pos_view=pos_view if isinstance(pos_view, pd.DataFrame) else None,
        metrics=metrics or {},
        account_mode=account_mode,
        dashboard_mode=dashboard_mode,
        time_mode=time_mode,
    )

    st.markdown("#### Copy-ready pings")
    for idx, b in enumerate(blocks):
        title = b.get("title") or f"Item {idx+1}"
        with st.expander(title, expanded=False):
            # Optional sparkline
            if show_sparklines and (wide_close is not None) and (not getattr(wide_close, "empty", True)):
                try:
                    t = b.get("ticker") or ""
                    ser = wide_close.get(str(t).upper().strip()) if hasattr(wide_close, "get") else None
                    if ser is not None and getattr(ser, "size", 0) > 5:
                        st.line_chart(ser, height=120, use_container_width=True)
                except Exception:
                    pass

            if b.get("blocked"):
                st.warning(b.get("blocked_reason") or "Restricted pick — BUY trigger blocked.")

            trig = b.get("trigger_ping") or ""
            pau = b.get("pause_ping") or ""

            if str(trig).strip():
                code_with_copy(str(trig).strip(), label="Copy TRIGGER ping", key=f"{key_prefix}__pq_trigger_{idx}", language="text")
            if str(pau).strip():
                code_with_copy(str(pau).strip(), label="Copy PAUSE ping", key=f"{key_prefix}__pq_pause_{idx}", language="text")




def _bundle_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _render_emergency_handbook(key_prefix: str) -> None:
    root = _bundle_root()
    md = root / f"St0ckOS_Emergency_Handbook_{PROTOCOL_VERSION}.md"
    pdf = root / f"St0ckOS_Emergency_Handbook_{PROTOCOL_VERSION}.pdf"

    st.markdown("### Emergency Handbook")
    st.caption("Runbook for failures, drift, and emergency stops. Stored in the bundle and QA-enforced.")

    if md.exists():
        with st.expander("Open Emergency Handbook (markdown)", expanded=False):
            try:
                st.markdown(md.read_text(encoding="utf-8"))
            except Exception:
                st.caption("Could not render markdown.")
    else:
        st.warning(f"Missing: {md.name}")

    if pdf.exists():
        try:
            st.download_button(
                "Download Emergency Handbook (PDF)",
                data=pdf.read_bytes(),
                file_name=pdf.name,
                mime="application/pdf",
                use_container_width=True,
                key=f"{key_prefix}__emergency_handbook_pdf_download",
            )
        except Exception:
            st.caption("PDF download unavailable.")
    else:
        st.warning(f"Missing: {pdf.name}")


def render_pings_tab(ctx: Dict[str, Any]) -> None:
    """Render the Ping Center tab.

    Expects a locals()-style ctx dict from legacy_single_app (or the dual dashboard).
    """
    st.markdown("## Ping Center")
    st.caption("Copy/paste ping blocks into core St0ckOS. Workbook remains the single source of truth.")

    plan = ctx.get("plan") if isinstance(ctx.get("plan"), dict) else {}
    latest_prices = ctx.get("latest_prices") or {}
    restricted_picks = ctx.get("restricted_picks") or []
    # NOTE: positions_open is a DataFrame in the legacy single-account cockpit.
    # Avoid boolean evaluation (DataFrame truthiness is ambiguous).
    positions_open = ctx.get("positions_open")
    if positions_open is not None and not isinstance(positions_open, pd.DataFrame):
        # Best-effort: tolerate list-of-dicts inputs, but never crash the UI.
        try:
            positions_open = pd.DataFrame(positions_open)
        except Exception:
            positions_open = None
    wb_metrics = ctx.get("wb_metrics") if isinstance(ctx.get("wb_metrics"), dict) else {}
    regime_pack_result = ctx.get("regime_pack_result")

    account_mode_for_pings = ctx.get("account_mode_for_pings") or ctx.get("fallback_account") or "Production"
    dashboard_mode = ctx.get("dashboard_mode") or "Single Account"
    time_mode = ctx.get("time_mode") or "Local"

    near_pct = ctx.get("near_pct")
    wl_near_pct = ctx.get("wl_near_pct")

    pos_view = ctx.get("pos_view")
    wl_view = ctx.get("wl_view")
    alerts = ctx.get("alerts")
    watchlist = ctx.get("watchlist") or []

    wide_close = ctx.get("wide_close")
    queue_sparklines = bool(ctx.get("queue_sparklines"))

    # Account namespace (key hygiene)
    ns = (str(account_mode_for_pings or "").strip().lower() or "single")

    t_builder, t_queue, t_alerts, t_watch, t_weekend, t_qa = st.tabs(
        ["🧱 Builder", "📌 Priority Queue", "🚨 Alerts", "👀 Watchlist Triggers", "🗓 Weekend Review", "✅ QA & Runbook"]
    )

    # ---- Ping Builder (canonical; drift-resistant) ----
    with t_builder:
        st.caption("Advanced builder: generates one clean ping block at a time.")
        render_ping_console(
            ns=ns,
            account_mode=account_mode_for_pings,
            dashboard_mode=dashboard_mode,
            plan=plan,
            latest_prices=latest_prices,
            restricted_picks=restricted_picks,
            open_positions=positions_open,
            metrics=wb_metrics,
            regime_pack_result=regime_pack_result,
            wide_close=wide_close,
            near_stop_pct=near_pct,
            near_trigger_pct=wl_near_pct,
        )

    # ---- Priority Queue ----
    with t_queue:
        render_priority_queue(
            alerts=alerts,
            pos_view=pos_view,
            wl_view=wl_view,
            restricted_picks=restricted_picks or [],
            metrics=wb_metrics or {},
            key_prefix=ns,
            account_mode=account_mode_for_pings,
            dashboard_mode=dashboard_mode,
            time_mode=time_mode,
            wide_close=wide_close,
            show_sparklines=queue_sparklines,
        )

    # ---- Alerts ----
    with t_alerts:
        st.markdown("**Alert-driven pings (copy/paste into St0ckOS):**")
        if alerts is None or getattr(alerts, "empty", True):
            st.success("No pings needed right now (no active alerts).") if alerts is not None else st.caption("Alerts unavailable.")
        else:
            t1, t2, t3 = st.tabs(["Stops (HIGH)", "Profit (TP1/TP2)", "Rotation (Time Stop)"])
            with t1:
                render_ping_blocks(
                    alerts_df=alerts[alerts["Alert"].isin(["STOP BROKEN", "NEAR STOP", "MISSING STOP"])],
                    pos_view=pos_view,
                    metrics=wb_metrics or {},
                    key_prefix=ns,
                    account_mode=account_mode_for_pings,
                    dashboard_mode=dashboard_mode,
                    time_mode=time_mode,
            wide_close=wide_close,
                    show_sparklines=queue_sparklines,
                    title="High-priority risk pings",
                )
            with t2:
                render_ping_blocks(
                    alerts_df=alerts[
                    alerts["Alert"].isin(
                        [
                            # Profit ladder (include LOW/MED/HIGH so "Alerts" surfaces everything without needing Priority Queue)
                            "TP1 NEAR (TRIM)",
                            "TP1 ZONE (TRIM)",
                            "TP1 HIT",
                            "TP1 CLEARED (EXIT)",
                            "TP2 NEAR (EXIT)",
                            "TP2 ZONE (TRIM)",
                            "TP2 HIT",
                            "TP2 CLEARED (EXIT)",
                        ]
                    )
                ],
                    pos_view=pos_view,
                    metrics=wb_metrics or {},
                    key_prefix=ns,
                    account_mode=account_mode_for_pings,
                    dashboard_mode=dashboard_mode,
                    time_mode=time_mode,
            wide_close=wide_close,
                    show_sparklines=queue_sparklines,
                    title="Profit-taking pings",
                )
            with t3:
                render_ping_blocks(
                    alerts_df=alerts[alerts["Alert"].isin(["TIME STOP DUE", "TIME STOP SOON"])],
                    pos_view=pos_view,
                    metrics=wb_metrics or {},
                    key_prefix=ns,
                    account_mode=account_mode_for_pings,
                    dashboard_mode=dashboard_mode,
                    time_mode=time_mode,
            wide_close=wide_close,
                    show_sparklines=queue_sparklines,
                    title="Rotation/time-stop pings",
                )

        with st.expander("Restricted Picks (from workbook)", expanded=False):
            if restricted_picks:
                st.write(", ".join(restricted_picks))
            else:
                st.caption("None parsed.")

    # ---- Watchlist triggers ----
    with t_watch:
        st.markdown("**Watchlist triggers (near level) → generate pings:**")
        # Deterministic watchlist schema validation (ticker → missing fields)
        block_entry_triggers = False
        try:
            from stockos_cockpit.watchlist_validation import validate_watchlist_items, block_entry_triggers_needed

            wl_val_df, wl_ok = validate_watchlist_items(watchlist)

            # Hard gate (protocol-critical): Entry triggers require numeric trigger_px.
            st.caption("Schema gate enforced: watchlist Entry triggers require numeric trigger_px in plan.json.")
            if not wl_ok:
                st.warning("Watchlist schema issues detected (plan.json). Prefer fixing at source before trading.")
                st.dataframe(wl_val_df, hide_index=True, use_container_width=True)

            block_entry_triggers = bool(block_entry_triggers_needed(watchlist))
        except Exception:
            block_entry_triggers = False

        if not watchlist:
            st.caption("No watchlist items loaded (plan JSON missing or empty).")

        elif wl_view is None or getattr(wl_view, "empty", True):
            st.caption("Watchlist is empty after normalization (no tickers found).")

        else:
            cand = wl_view[wl_view["Bucket"] == "CANDIDATE"].copy() if "Bucket" in wl_view.columns else wl_view.copy()
            actionable = cand[cand.get("Actionable") == True].copy() if not cand.empty else cand.iloc[0:0]
            if bool(block_entry_triggers):
                st.error("Entry triggers blocked: watchlist missing/invalid trigger_px. Fix plan watchlist schema.")
                actionable = actionable.iloc[0:0]
            # Strategy Integrity gate (audit-driven): liquidity/event flags for watchlist entry candidates.
            integrity_flags: Dict[str, str] = {}
            try:
                from stockos_cockpit.strategy_integrity import compute_strategy_integrity
                from stockos_cockpit.live_refresh import compute_ttl_s
                from stockos_cockpit.prices import fetch_prices_auto_throttled, compute_returns

                wl_tickers = []
                for w in (watchlist or []):
                    if isinstance(w, dict):
                        t = w.get("ticker")
                    else:
                        t = w
                    if t:
                        wl_tickers.append(str(t).upper().strip())
                wl_tickers = sorted(set([t for t in wl_tickers if t]))

                if wl_tickers:
                    ttl_s = compute_ttl_s(interval="1d", auto_refresh=False, refresh_seconds=None)
                    pl_1d, _, _ = fetch_prices_auto_throttled(
                        wl_tickers,
                        period="6mo",
                        interval="1d",
                        ttl_s=ttl_s,
                        cache_ns=f"integrity_{ns}",
                        allow_stooq_fallback=True,
                    )
                    _, rets_1d = compute_returns(pl_1d)
                    integ = compute_strategy_integrity(
                        watchlist=watchlist,
                        price_long=pl_1d,
                        rets=rets_1d,
                        pos_view=pos_view,
                        latest_prices=latest_prices or {},
                        interval="1d",
                    )
                    df = getattr(integ, "watchlist_audit", None)
                    if df is not None and not getattr(df, "empty", True) and ("Ticker" in df.columns) and ("Flags" in df.columns):
                        for _, rr in df.iterrows():
                            t = str(rr.get("Ticker") or "").upper().strip()
                            if t:
                                integrity_flags[t] = str(rr.get("Flags") or "").strip()
            except Exception:
                integrity_flags = {}

            # Default behavior: hide ILLQ/EVENT names from auto-generated Entry triggers (toggle to override).
            if integrity_flags and (actionable is not None) and (not getattr(actionable, "empty", True)):
                hide_flagged = st.toggle(
                    "Integrity gate: hide ILLQ/EVENT candidates",
                    value=True,
                    key=f"{ns}__wl_integrity_gate",
                )
                if hide_flagged:
                    try:
                        def _blocked(_t: str) -> bool:
                            f = str(integrity_flags.get(str(_t).upper().strip(), "")).upper()
                            return ("ILLQ" in f) or ("EVENT" in f)
                        mask = actionable["Ticker"].astype(str).apply(_blocked)
                        actionable = actionable[~mask].copy()
                    except Exception:
                        pass



            # Optional prioritization UX: RESERVE tier is hidden by default (if present).
            try:
                _has_reserve = ("Tier" in actionable.columns) and (
                    actionable["Tier"].astype(str).str.upper().str.strip() == "RESERVE"
                ).any()
            except Exception:
                _has_reserve = False
            if _has_reserve:
                include_reserve = st.toggle("Include RESERVE tier triggers", value=False, key=f"{ns}__wl_include_reserve_ping")
                if not include_reserve:
                    actionable = actionable[actionable["Tier"].astype(str).str.upper().str.strip() != "RESERVE"].copy()

            if actionable.empty:
                st.caption("No watchlist candidates are near a numeric trigger level (or trigger levels are missing).")

            else:
                st.info(f"{len(actionable)} actionable candidate(s) near trigger levels.")
                for wl_idx, r in actionable.iterrows():
                    t = r.get("Ticker")
                    tier = r.get("Tier")
                    pri = r.get("WL Pri")
                    px = r.get("Price")
                    trig_type = r.get("Trigger Type") or "Entry L1"
                    trig_px = r.get("Trigger Px")
                    alloc_usd = r.get("Alloc $")
                    planned_shares = r.get("Planned Shares")
                    size = _size_str_planned(wb_metrics, alloc_usd, planned_shares, trig_px)

                    dist = r.get("Distance %")
                    side = r.get("Side")
                    trig_txt = r.get("Trigger") or ""
                    action_txt = r.get("Action") or ""
                    op_note = r.get("Op Note") or r.get("Operator Note") or ""

                    what_seeing = f"{trig_txt} | Action: {action_txt}".strip(" |")
                    if str(op_note).strip():
                        what_seeing += f" | Op: {str(op_note).strip()}"
                    if (dist is not None) and (not pd.isna(dist)):
                        what_seeing += f" | Distance: {dist:.2f}% ({side})"
                    if (trig_px is not None) and (not pd.isna(trig_px)):
                        what_seeing += f" | TriggerPx: {trig_px:.2f}"
                    # Integrity flags (audit): surface directly in trigger preview.
                    try:
                        _f = str(integrity_flags.get(str(t).upper().strip(), "")).strip()
                        if _f and _f.upper() != "OK":
                            what_seeing += f" | Integrity: {_f}"
                    except Exception:
                        pass
                    if tier and str(tier).strip() and str(tier).strip() != "—":
                        what_seeing += f" | Tier: {str(tier).strip()}"
                    if (pri is not None) and (not pd.isna(pri)):
                        try:
                            what_seeing += f" | WL Priority: {int(pri)}"
                        except Exception:
                            what_seeing += f" | WL Priority: {pri}"

                    block = make_trigger_ping(
                        ticker=str(t).upper().strip(),
                        triggered=str(trig_type).strip() if str(trig_type).strip() else "Entry L1",
                        current_price=px,
                        trigger_px=trig_px,
                        tier=tier,
                        wl_priority=pri,
                        size=size,
                        context=what_seeing,
                        account_mode=account_mode_for_pings,
                        dashboard_mode=dashboard_mode,
                        time_mode=time_mode,
                    )

                    pause_block = make_pause_ping(
                        ticker=str(t).upper().strip(),
                        current_price=px,
                        size=size,
                        intent="BUY",
                        reason="Watchlist trigger in proximity",
                        what_seeing=what_seeing,
                        question="Proceed or stand down?",
                        account_mode=account_mode_for_pings,
                        dashboard_mode=dashboard_mode,
                        time_mode=time_mode,
                    )

                    title_bits = []
                    if (pri is not None) and (not pd.isna(pri)):
                        try:
                            title_bits.append(f"P{int(pri)}")
                        except Exception:
                            title_bits.append(f"P{pri}")
                    if tier and str(tier).strip() and str(tier).strip() != "—":
                        title_bits.append(str(tier).strip())
                    title_bits.append(str(t))
                    if trig_type:
                        title_bits.append(str(trig_type))
                    if (trig_px is not None) and (not pd.isna(trig_px)):
                        title_bits.append(f"@ {trig_px:.2f}")
                    if (dist is not None) and (not pd.isna(dist)):
                        title_bits.append(f"dist {dist:.2f}%")
                    title = " — ".join(title_bits)

                    with st.expander(title):
                        if bool(queue_sparklines) and (wide_close is not None) and (t in getattr(wide_close, "columns", [])):
                            try:
                                ser = wide_close[t].dropna().tail(60)
                                if getattr(ser, "size", 0) > 5:
                                    st.line_chart(ser, height=120, use_container_width=True)
                            except Exception:
                                pass

                        st.caption("Trigger Ping (recommended):")
                        code_with_copy(block, label="Copy ping", key=f"{ns}__wl_trigger_{wl_idx}", language="text")
                        st.caption("Pause Ping (optional):")
                        code_with_copy(pause_block, label="Copy ping", key=f"{ns}__wl_pause_{wl_idx}", language="text")

    # ---- Weekend ----
    with t_weekend:
        st.markdown("**Weekend review prompt (copy/paste):**")
        st.caption("Designed for Fri close / Sat-Sun review. Workbook is the source of truth; plan.json is advisory/derived.")
        prompt_txt = ""
        try:
            prompt_txt = weekend_review_prompt() or ""
        except Exception:
            prompt_txt = ""
        if not str(prompt_txt).strip():
            prompt_txt = "Weekend review prompt unavailable."
        code_with_copy(str(prompt_txt).strip(), label="Copy weekend prompt", key=f"{ns}__weekend_review_prompt", language="markdown")

    # ---- QA & Runbook ----
    with t_qa:
        st.markdown("**QA (executable) + runbook:**")
        st.caption("Runs bundle consistency checks (versions + artifacts). Used to prevent drift before go-live changes.")

        col_q1, col_q2 = st.columns([1.2, 0.8], gap="large")

        with col_q1:
            if st.button("Run QA consistency checks", key=f"{ns}__qa_run_btn"):
                try:
                    import io
                    import contextlib
                    from stockos_cockpit import qa_consistency

                    buf = io.StringIO()
                    with contextlib.redirect_stdout(buf):
                        rc = qa_consistency.run()
                    out = buf.getvalue().strip()
                    if out:
                        st.code(out, language="text")
                    if rc == 0:
                        st.success("QA PASSED")
                    else:
                        st.error("QA FAILED — review failures above.")
                except Exception as e:
                    st.error("QA runner failed to execute.")
                    st.caption(str(e))


            st.divider()
            if st.button("Run release smoke (offline)", key=f"{ns}__smoke_run_btn"):
                try:
                    import io
                    import contextlib
                    from pathlib import Path
                    from stockos_cockpit import release_smoke

                    root_dir = Path(__file__).resolve().parent.parent  # bundle root
                    buf = io.StringIO()
                    with contextlib.redirect_stdout(buf):
                        rc, _steps = release_smoke.run(
                            root=root_dir,
                            plan_obj=plan if isinstance(plan, dict) else None,
                            quiet=False,
                        )
                    out = buf.getvalue().strip()
                    if out:
                        st.code(out, language="text")
                    if rc == 0:
                        st.success("SMOKE PASSED")
                    else:
                        st.error("SMOKE FAILED — review failures above.")
                except Exception as e:
                    st.error("Smoke runner failed to execute.")
                    st.caption(str(e))

        with col_q2:
            st.markdown("**Go-live checklist (P0):**")
            st.markdown("- Workbook profile matches account")
            st.markdown("- Plan `account_mode` matches workbook profile")
            st.markdown("- Restricted Picks list is clean (no leaks)")
            st.markdown("- LIVE prices are visual-only (OK if OFFLINE)")
            st.markdown("- Version strings aligned (Protocol/Cockpit/Workbook)")

        st.divider()
        st.markdown("**Quick command (local):**")
        st.code("python -m stockos_cockpit.qa_consistency", language="bash")

        # Candidate surfaced in v6.0.0: open/runbook from Ping Center
        _render_emergency_handbook(ns)
