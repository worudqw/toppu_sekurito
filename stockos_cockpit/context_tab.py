"""stockos_cockpit.context_tab

Context tab renderer (moved out of single_account_cockpit.py (formerly legacy_single_app.py)).

Release: v10.0.1 (2026-02-03)
"""

from __future__ import annotations

from typing import Any, Dict, Tuple, Optional, List

import pandas as pd
import streamlit as st

from .behavior_matrix import build_behavior_matrix
from .constants import DEFAULT_BENCHMARK
from .tables import render_table
from .ui_components import bubble, kv_card

try:
    # Optional: richer display when the cockpit computes a Regime Pack.
    from .regime_pack import RegimePackResult  # type: ignore
except Exception:  # pragma: no cover
    RegimePackResult = None  # type: ignore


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


def _extract_regime_bits(
    *,
    ctx: Dict[str, Any],
    plan: Dict[str, Any],
) -> Tuple[str, str, List[str]]:
    """Return (regime_label, posture_label, posture_notes). Best-effort."""
    fallback_regime = str(ctx.get("regime") or plan.get("regime") or "").strip()
    posture_label = ""
    posture_notes: List[str] = []

    rp = ctx.get("regime_pack_result")

    # v6.0+: cockpit-computed dataclass (preferred)
    if RegimePackResult is not None and isinstance(rp, RegimePackResult):
        try:
            return (
                str(getattr(rp, "regime_label", "") or fallback_regime).strip(),
                str(getattr(rp, "posture_label", "") or "").strip(),
                list(getattr(rp, "posture_notes", []) or []),
            )
        except Exception:
            return (fallback_regime, posture_label, posture_notes)

    # Tolerate dict-shaped regime packs (older plan packets / external tooling)
    if isinstance(rp, dict):
        try:
            regime_label = str(rp.get("regime_label") or rp.get("regime") or fallback_regime).strip()
            posture_label = str(rp.get("posture_label") or rp.get("posture") or "").strip()
            notes = rp.get("posture_notes") or rp.get("notes") or []
            if isinstance(notes, list):
                posture_notes = [str(x) for x in notes if str(x).strip()]
            return (regime_label, posture_label, posture_notes)
        except Exception:
            return (fallback_regime, posture_label, posture_notes)

    return (fallback_regime, posture_label, posture_notes)


def render_context_tab(ctx: Dict[str, Any]) -> None:
    """Render the Context tab.

    Expects a locals()-style ctx dict from account_cockpit.
    """
    st.markdown("## Context")
    st.caption("Context lenses. Advisory-only. No workbook writes.")
    st.caption("Market regime + behavior matrix. Visual-only; workbook remains authoritative.")

    plan = ctx.get("plan") if isinstance(ctx.get("plan"), dict) else {}
    wide_close = ctx.get("wide_close")

    # Fix: previously used a mismatched quote which silently disabled charts.
    show_spy_chart = bool(ctx.get("show_spy_chart"))

    regime_label, posture_label, posture_notes = _extract_regime_bits(ctx=ctx, plan=plan)

    # --- High-level cards ---
    c1, c2, c3 = st.columns(3)
    with c1:
        kv_card("Regime", {"Label": str(regime_label or "—"), "Posture": str(posture_label or "—")})
    with c2:
        kv_card("Benchmark", {"Ticker": str(DEFAULT_BENCHMARK)})
    with c3:
        # Prefer plan account_mode if present; fallback to cockpit default if available.
        acct = str(plan.get("account_mode") or ctx.get("fallback_account") or "—")
        kv_card("Plan Mode", {"Account": acct})

    if posture_notes:
        with st.expander("Posture notes", expanded=False):
            for n in posture_notes[:12]:
                st.write(f"- {n}")

    # --- Benchmark chart (optional) ---
    if bool(show_spy_chart) and (wide_close is not None) and (DEFAULT_BENCHMARK in getattr(wide_close, "columns", [])):
        st.markdown(f"### {DEFAULT_BENCHMARK} (context chart)")
        try:
            st.line_chart(wide_close[DEFAULT_BENCHMARK].dropna().tail(180), height=220, use_container_width=True)
        except Exception:
            pass

    # --- Behavior matrix ---
    st.markdown("### Behavior Matrix")
    if str(regime_label).strip():
        try:
            df = build_behavior_matrix(str(regime_label), str(posture_label))
            st.caption("Rule-based matrix keyed off the current regime label (advisory).")
            if df is not None and not df.empty:
                render_table(df, kind="matrix", height=520)
            else:
                st.caption("No matrix rows produced.")
        except Exception as e:
            bubble("Behavior Matrix", f"Unavailable: {e}", tone="warn")
    else:
        bubble("Behavior Matrix", "Regime label unavailable (enable Context Pack / SPY history).", tone="info")

    # --- Regime pack details (if computed by cockpit) ---
    st.markdown("### Regime Pack (cockpit computed — advisory)")
    rp = ctx.get("regime_pack_result")
    rp_err = ctx.get("regime_pack_error")

    if rp_err:
        st.warning(f"Regime pack error: {rp_err}")

    if RegimePackResult is not None and isinstance(rp, RegimePackResult):
        st.success("Regime pack ready.")
        try:
            st.markdown("**Core table**")
            _df_show(rp.core_table, hide_index=True)
        except Exception:
            pass
        try:
            st.markdown("**Ratios table**")
            _df_show(rp.ratios_table, hide_index=True)
        except Exception:
            pass
        try:
            if getattr(rp, "sectors_table", None) is not None:
                st.markdown("**Sectors table**")
                _df_show(rp.sectors_table, hide_index=True)
        except Exception:
            pass
        try:
            with st.expander("Debug (optional)", expanded=False):
                _df_show(getattr(rp, "debug", None), hide_index=True)
        except Exception:
            pass
    elif isinstance(rp, dict):
        st.info("Regime pack is dict-shaped (legacy/external).")
        _df_show(pd.DataFrame([rp]), hide_index=True)
    else:
        st.caption("No regime pack (optional). Enable Context Pack / price history fetch to compute one.")
