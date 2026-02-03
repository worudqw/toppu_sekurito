"""stockos_cockpit.advanced_tab

Advanced tab renderer (moved out of account_cockpit.py (formerly legacy_single_app.py)).

Release: v10.0.1 (2026-02-03)
"""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from .constants import PROTOCOL_VERSION

from .gate_engine import compute_gate_dashboard, load_trade_rollup
from .schema_map import validate_plan_packet
from .ui_components import bubble, code_with_copy


def _df_show(df: Any, *, hide_index: bool = True) -> None:
    if df is None:
        return
    try:
        st.dataframe(df, hide_index=hide_index, use_container_width=True)
    except Exception:
        try:
            st.write(df)
        except Exception:
            pass


def render_advanced_tab(ctx: Dict[str, Any]) -> None:
    """Render the Advanced tab (diagnostics + drift prevention).

    Expects a locals()-style ctx dict from legacy_single_app.
    """
    st.markdown("## Advanced")
    st.caption("Deep diagnostics. Advisory-only. No workbook writes.")

    advanced_layer = bool(ctx.get("advanced_layer"))
    if not advanced_layer:
        bubble("Advanced Layer", "Enable the Advanced toggle in the sidebar to unlock diagnostics.", tone="info")
        return

    ns = (str(ctx.get("account_mode_for_pings") or ctx.get("fallback_account") or "single").strip().lower() or "single")

    plan = ctx.get("plan") if isinstance(ctx.get("plan"), dict) else {}
    plan_text = ctx.get("plan_text") or ""
    workbook = ctx.get("workbook")
    positions_open = ctx.get("positions_open")
    # Avoid `DataFrame or []` truthiness (pandas raises ValueError).
    if positions_open is None:
        positions_open = pd.DataFrame()
    elif not isinstance(positions_open, pd.DataFrame):
        try:
            positions_open = pd.DataFrame(positions_open)
        except Exception:
            positions_open = pd.DataFrame()
    pos_view = ctx.get("pos_view")
    watchlist = ctx.get("watchlist") or []

    st.markdown("### Plan JSON (raw)")
    if str(plan_text).strip():
        with st.expander("Show raw plan JSON", expanded=False):
            st.code(str(plan_text).strip(), language="json")
            code_with_copy(str(plan_text).strip(), label="Copy plan JSON", key=f"{ns}__adv_copy_plan_json", language="json")
    else:
        st.caption("No plan.json loaded.")

    st.markdown("### Plan Packet schema validation")
    if isinstance(plan, dict) and plan:
        try:
            status, warnings = validate_plan_packet(plan)
        except Exception as e:
            status, warnings = "WARN", [f"Validator failed: {e}"]

        if status != "OK":
            st.warning(f"{len(warnings)} validation warning(s). (Warnings do not block cockpit rendering.)")
            if warnings:
                st.markdown("\n".join([f"- {w}" for w in warnings]))
        else:
            st.success("Plan packet looks schema-consistent.")
    else:
        st.caption("No plan object to validate.")

    st.markdown("### Watchlist schema (deterministic)")
    try:
        from stockos_cockpit.watchlist_validation import validate_watchlist_items

        wl_val_df, wl_ok = validate_watchlist_items(watchlist)
        if not wl_ok:
            st.warning("Watchlist schema issues detected.")
            _df_show(wl_val_df, hide_index=True)
        else:
            st.success("Watchlist schema OK.")
    except Exception as e:
        st.caption(f"Watchlist schema validator unavailable: {e}")

    st.markdown("### Position view (normalized)")
    if pos_view is not None and not getattr(pos_view, "empty", True):
        with st.expander("Show position table", expanded=False):
            # Show a compact "key columns" slice first (avoids horizontal-scroll misses).
            key_cols = [
                "Attention",
                "Ticker",
                "Status",
                "Sleeve",
                "Tier",
                "Entry",
                "Entry Date",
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
                "Days In Trade",
                "Time Stop (days)",
                "Top Alert",
                "Notes",
            ]
            try:
                key_view = pos_view[[c for c in key_cols if c in pos_view.columns]].copy()
            except Exception:
                key_view = pos_view
            _df_show(key_view, hide_index=True)
            with st.expander("All columns", expanded=False):
                _df_show(pos_view, hide_index=True)
    else:
        st.caption("No open positions view.")

    st.markdown("### Gate Dashboard (deterministic; workbook-derived)")
    if workbook is None:
        st.caption("Upload a workbook to compute gates.")
    else:
        try:
            gates_df, debug = compute_gate_dashboard(workbook, selected_sheet=ctx.get('selected_sheet'))
            tr_df = load_trade_rollup(workbook)
            try:
                src = str((debug or {}).get('rollup_source') or '').strip()
                if src and src.upper() != 'TRADE_ROLLUP':
                    bubble('Gate Dashboard source', f"Using {src} (Trade_Rollup is empty or unavailable). Some gates may show N/A until Trade_Rollup is populated.", tone='info')
            except Exception:
                pass


            st.caption("Computed from Trade_Rollup + Config when available; falls back to Week-tab trade tables when Trade_Rollup is empty. Scope: latest week for closed-trade gates. Independent of Excel formula caches.")

            if gates_df is not None and not getattr(gates_df, "empty", True):
                _df_show(gates_df, hide_index=True)
            else:
                st.caption("No closed-trade history found yet (gates require Trade_Rollup or Closed rows in Week tabs).")

            if isinstance(debug, dict) and debug:
                with st.expander("Gate debug", expanded=False):
                    _df_show(pd.DataFrame([debug]), hide_index=True)

            if tr_df is not None and not getattr(tr_df, "empty", True):
                with st.expander("Trade_Rollup (normalized)", expanded=False):
                    _df_show(tr_df, hide_index=True)
        except Exception as e:
            st.error(f"Could not compute gates from workbook: {e}")

    

    st.markdown(f"### Convexity Advisory Pack ({PROTOCOL_VERSION})")
    st.caption("Advisory-only. Runs on already-loaded returns + workbook/plan levels. No workbook writes.")

    convexity_pack_on = bool(ctx.get("convexity_pack_on", False))
    if not convexity_pack_on:
        bubble("Convexity Pack", "Toggle 'Convexity Advisory Pack' in the sidebar to render this block.", tone="info")
    else:
        try:
            from stockos_cockpit.convexity_pack import build_convexity_pack
        except Exception:
            build_convexity_pack = None  # type: ignore

        pack = None
        if callable(build_convexity_pack):
            try:
                rets = ctx.get("rets")
                if rets is None or not isinstance(rets, pd.DataFrame):
                    rets = pd.DataFrame()

                pack = build_convexity_pack(
                    pos_view=pos_view if isinstance(pos_view, pd.DataFrame) else pd.DataFrame(),
                    rets=rets,
                    regime_label=str(ctx.get("regime") or ""),
                    risk_posture=str(ctx.get("plan_risk_posture") or ctx.get("risk_posture") or ""),
                )
            except Exception:
                pack = None

        if not (isinstance(pack, dict) and pack):
            st.caption("Convexity pack not available (needs enough returns + levels).")
        else:
            try:
                conc = pack.get("concentration")
                bind = pack.get("binding")
                risk_tbl = pack.get("risk_table")
                vol_tbl = pack.get("vol_drag_table")
                conv_tbl = pack.get("convexity_table")
                notes = pack.get("notes") or []
            except Exception:
                conc = None
                bind = None
                risk_tbl = None
                vol_tbl = None
                conv_tbl = None
                notes = []

            # Expand only when pressure is meaningful (keep UI quiet by default).
            expand = False
            try:
                expand = bool(getattr(bind, "score", 0.0) >= 0.6)
            except Exception:
                expand = False

            with st.expander(f"Convexity Advisory Pack ({PROTOCOL_VERSION})", expanded=expand):
                st.caption("Scenario-based + deterministic. Alerts and pings are still driven by plan/workbook levels + prices.")

                c1, c2, c3, c4 = st.columns(4)
                try:
                    c1.metric("Binding", str(getattr(bind, "name", "") or "—"))
                except Exception:
                    c1.metric("Binding", "—")
                try:
                    c2.metric("Binding score (0–1)", f"{float(getattr(bind, 'score', 0.0) or 0.0):.2f}")
                except Exception:
                    c2.metric("Binding score (0–1)", "—")

                try:
                    hhi = getattr(conc, "hhi", None)
                    c3.metric("Risk HHI", f"{float(hhi):.2f}" if hhi is not None else "—")
                except Exception:
                    c3.metric("Risk HHI", "—")

                try:
                    effn = getattr(conc, "effective_n", None)
                    c4.metric("Effective N", f"{float(effn):.1f}" if effn is not None else "—")
                except Exception:
                    c4.metric("Effective N", "—")

                # Notes (keep short)
                try:
                    for n in (notes or [])[:5]:
                        st.caption(f"- {n}")
                except Exception:
                    pass

                # Binding components
                try:
                    comps = getattr(bind, "components", {}) if bind is not None else {}
                    if isinstance(comps, dict) and comps:
                        with st.expander("Binding components (penalty scores)", expanded=False):
                            st.json({k: float(v) for k, v in comps.items()})
                except Exception:
                    pass

                # Tables (best-effort)
                try:
                    if isinstance(risk_tbl, pd.DataFrame) and (not risk_tbl.empty):
                        with st.expander("Risk to stop (concentration inputs)", expanded=False):
                            _df_show(risk_tbl, hide_index=True)
                    else:
                        st.caption("Risk table unavailable (needs Stop + Shares and ideally Price).")
                except Exception:
                    pass

                try:
                    if isinstance(vol_tbl, pd.DataFrame) and (not vol_tbl.empty):
                        with st.expander("Volatility drag (AM–GM gap; already-fetched returns)", expanded=False):
                            _df_show(vol_tbl, hide_index=True)
                    else:
                        st.caption("Volatility drag unavailable (needs enough daily returns).")
                except Exception:
                    pass

                try:
                    if isinstance(conv_tbl, pd.DataFrame) and (not conv_tbl.empty):
                        with st.expander("Convexity score (Jensen-gap proxy on R-multiples)", expanded=False):
                            _df_show(conv_tbl, hide_index=True)
                    else:
                        st.caption("Convexity score unavailable (needs Entry + Stop + target levels).")
                except Exception:
                    pass

st.caption("Advanced layer is for context + hygiene checks. Execution remains anchored to plan levels + workbook state.")
