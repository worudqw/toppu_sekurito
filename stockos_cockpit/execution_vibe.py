"""Execution Vibe Check (serious + fun micro-visual).

Release: v10.0.1 (2026-02-03)
This is intentionally *not* a trading signal. It's a process-quality mirror:
- Uses deterministic Gate metrics computed from the workbook.
- Produces a lightweight "vibe score" and a tiny trend chart.

Goal
----
Give the operator a small, recurring nudge to revisit:
- logging hygiene (SetupTags)
- payoff/risk shape
- over-reliance on a few outlier wins
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

import json
import os
import re
import pandas as pd
import streamlit as st

from .gate_engine import compute_gate_dashboard
from .ui_components import bubble
from .persistence import (
    blackbox_append,
    blackbox_read,
    blackbox_clear,
    PERSIST_BLACKBOX_PATH,
)
from .registry import WORKBOOK_CONFIG
from .constants import PROTOCOL_VERSION


def compute_vibe_score(gates_df: pd.DataFrame, debug: Dict[str, Any]) -> Tuple[int, str, List[str]]:
    """Return (score_0_100, label, reasons).

    Notes
    -----
    - Advisory-only: does not change workbook/plan.
    - Uses Gate Dashboard metrics (deterministic) + a few light rollup-derived nudges.
    - Scored on the gate-engine scope (default: LATEST_WEEK) to avoid stale-history dominance.
    """
    reasons: List[str] = []

    if gates_df is None or gates_df.empty:
        return 0, "No gate data yet", ["No gate metrics available yet (Trade_Rollup empty and no Week-tab fallback)."]

    # --- Gate-weighted penalties (deterministic) ---
    score = 100

    # Gate severity weights: bookkeeping > positioning hygiene > exits > misc.
    gate_weight = {"G1": 30, "G2": 18, "G3": 22, "G4": 10}

    def _gate_code(gate_label: object) -> str:
        s = str(gate_label or "").strip().upper()
        m = re.search(r"\bGATE\s*(\d)\b", s)
        if m:
            return f"G{m.group(1)}"
        return s

    # Count metrics per gate (for weight-splitting across multiple rows per gate).
    metrics_per_gate: Dict[str, int] = {}
    try:
        for _, row in gates_df.iterrows():
            code = _gate_code(row.get("Gate"))
            p = str(row.get("Pass?") or "").strip().upper()
            if code in gate_weight and p in {"PASS", "FAIL", "N/A"}:
                metrics_per_gate[code] = int(metrics_per_gate.get(code, 0)) + 1
    except Exception:
        metrics_per_gate = {}

    # Fail + N/A counts (used for penalties + reasons)
    fail_ct = 0
    na_all_ct = 0
    na_key_ct = 0

    closed_ct = 0
    try:
        closed_ct = int(debug.get("closed_ct") or 0)
    except Exception:
        closed_ct = 0

    key_na_metrics = {
        "Orphan open trades",
        "Open risk fields filled (Stop+TP1+TimeStopDays %)",
    }

    try:
        for _, row in gates_df.iterrows():
            code = _gate_code(row.get("Gate"))
            metric = str(row.get("Metric") or "").strip()
            p = str(row.get("Pass?") or "").strip().upper()

            if p == "FAIL" and code in gate_weight:
                w = int(gate_weight.get(code, 15))
                denom = max(1, int(metrics_per_gate.get(code, 1)))
                per_metric = max(5, int(round(w / denom)))
                score -= per_metric
                fail_ct += 1

            if p == "N/A":
                na_all_ct += 1
                if metric in key_na_metrics:
                    na_key_ct += 1
    except Exception:
        pass

    # Mild penalty: missing thresholds/inputs reduce confidence.
    # If no closed trades yet, don't punish N/A on closed-trade-dependent stats (avoid noisy early-week scores).
    na_penalty_ct = na_all_ct if closed_ct > 0 else na_key_ct
    score -= int(na_penalty_ct) * 4

    scope = str(debug.get("scope") or "").strip().upper()
    if closed_ct <= 0:
        if scope:
            reasons.append(f"No closed trades yet in {scope} scope — score emphasizes hygiene + open-risk completeness.")
        else:
            reasons.append("No closed trades yet — score emphasizes hygiene + open-risk completeness.")

    # --- Rollup-derived nudges (still deterministic) ---
    total_pnl = debug.get("total_pnl")
    if isinstance(total_pnl, (int, float)) and total_pnl < 0:
        score -= 10
        reasons.append("Realized P&L < 0 (scope).")

    payoff = debug.get("payoff")
    if isinstance(payoff, (int, float)):
        if payoff < 1.0:
            score -= 12
            reasons.append("Payoff < 1.0 (wins aren't paying for losses).")
        elif payoff >= 1.8:
            score += 4  # small bonus (can't exceed clamp)
            reasons.append("Payoff is strong (wins paying for losses).")

    win_rate = debug.get("win_rate")
    if isinstance(win_rate, (int, float)) and win_rate < 0.38:
        score -= 6
        reasons.append("Win rate is low (needs better selection or faster cuts).")

    best_trade_contrib = debug.get("best_trade_contrib_pct")
    if best_trade_contrib is None:
        # Gate engine emits ratio (0-1) as `best_contrib`.
        bc = debug.get("best_contrib")
        if isinstance(bc, (int, float)):
            best_trade_contrib = float(bc) * 100.0
    if isinstance(best_trade_contrib, (int, float)) and best_trade_contrib >= 80:
        score -= 5
        reasons.append("One-trade carry risk (best trade dominates profits).")

    orphans = debug.get("orphans_count")
    if orphans is None:
        orphans = debug.get("orphans")
    if isinstance(orphans, (int, float)) and orphans > 0:
        reasons.append("Orphan open trades detected (bookkeeping drift risk).")

    open_comp = debug.get("open_compliance")
    th_open = None
    try:
        th_open = gates_df.loc[gates_df["Metric"] == "Open risk fields filled (Stop+TP1+TimeStopDays %)", "Threshold"].iloc[0]
    except Exception:
        th_open = None
    try:
        th_open_f = float(th_open) if th_open is not None and th_open != "" else None
    except Exception:
        th_open_f = None

    if isinstance(open_comp, (int, float)) and th_open_f is not None and float(open_comp) < float(th_open_f):
        reasons.append("Open trades missing required risk fields (Stop/TP1/TimeStopDays).")
    elif isinstance(open_comp, (int, float)) and th_open_f is None and float(open_comp) < 0.85:
        reasons.append("Open trades missing required risk fields (Stop/TP1/TimeStopDays).")

    trades_closed = debug.get("trades_closed")
    if trades_closed is None:
        trades_closed = debug.get("closed_ct")
    if isinstance(trades_closed, (int, float)) and trades_closed < 3:
        reasons.append("Small sample (few closed trades) — treat stats as noisy.")

    # Clamp
    score = max(0, min(100, int(round(score))))

    # Personality mapping (keep it light)
    if score >= 92:
        label = "Smooth execution 🧠"
    elif score >= 85:
        label = "Locked in 🔒"
    elif score >= 75:
        label = "Clean-ish 😤"
    elif score >= 65:
        label = "Mid — tighten screws 🪛"
    elif score >= 55:
        label = "Leaking edge 🫠"
    elif score >= 45:
        label = "Messy 🧨"
    else:
        label = "Step back, reset 🔥"

    # If nothing notable was detected, add a steady-state reason.
    if not reasons:
        reasons.append("No major leaks detected in gates + rollup. Keep doing the boring things.")

    # Always mention failing gates count (when available) to keep it actionable.
    if fail_ct:
        reasons.append(f"{fail_ct} gate metric(s) failing → fix the biggest leak first.")

    return score, label, reasons
def _fingerprint(debug: Dict[str, Any]) -> str:
    """Stable-ish fingerprint to avoid appending vibe history on every rerun."""
    def _f(x: object, nd: int = 4) -> str:
        try:
            if x is None:
                return ""
            return str(round(float(x), nd))
        except Exception:
            return str(x or "")

    parts = [
        str(debug.get("scope") or ""),
        str(debug.get("latest_week_used") or ""),
        str(debug.get("closed_ct") or 0),
        str(debug.get("open_ct") or 0),
        _f(debug.get("total_pnl"), 2),
        _f(debug.get("payoff"), 4),
        _f(debug.get("max_loss"), 2),
        _f(debug.get("best_contrib"), 4),
        _f(debug.get("top3_contrib"), 4),
        str(debug.get("orphans") or 0),
        str(debug.get("missing_tag") or 0),
        _f(debug.get("open_compliance"), 4),
    ]
    return "|".join(parts)


def render_execution_vibe_check(
    *,
    workbook,
    selected_sheet: str | None = None,
    saved_settings: Optional[Dict[str, Any]] = None,
    save_settings_patch: Optional[Callable[[Dict[str, Any]], None]] = None,
    key_prefix: str = "vibe",
) -> None:
    """Render the Vibe Check block (safe-fail; never crashes the cockpit)."""
    saved_settings = saved_settings or {}
    gates_df, debug = compute_gate_dashboard(workbook, selected_sheet=selected_sheet)

    score, label, reasons = compute_vibe_score(gates_df, debug)

    # Update history (best-effort)
    hist: List[Dict[str, Any]] = []
    try:
        hist = list(saved_settings.get("vibe_history") or [])
    except Exception:
        hist = []

    fp = _fingerprint(debug)
    now = datetime.utcnow().isoformat(timespec="seconds") + "Z"

    # Only append when something "material" changed (prevents log spam on Streamlit reruns).
    did_append = False
    if hist:
        last = hist[-1] if isinstance(hist[-1], dict) else {}
        if str(last.get("fp") or "") != fp:
            hist.append({"ts": now, "score": int(score), "label": label, "fp": fp})
            did_append = True
    else:
        hist = [{"ts": now, "score": int(score), "label": label, "fp": fp}]
        did_append = True

    # Trim
    hist = hist[-40:]

    if callable(save_settings_patch):
        try:
            save_settings_patch({"vibe_history": hist})
        except Exception:
            pass


    # Black Box: append-only local log (vibe + basic day stats) for later review.
    if did_append:
        wb_meta: Dict[str, Any] = {}
        try:
            if workbook is not None and WORKBOOK_CONFIG.sheet_name in getattr(workbook, "sheetnames", []):
                ws_cfg = workbook[WORKBOOK_CONFIG.sheet_name]
                wb_meta = {
                    "workbook_version": ws_cfg[WORKBOOK_CONFIG.version_cell].value,
                    "workbook_build": ws_cfg[WORKBOOK_CONFIG.build_cell].value,
                    "workbook_profile": ws_cfg[WORKBOOK_CONFIG.profile_cell].value,
                }
        except Exception:
            wb_meta = {}

        event: Dict[str, Any] = {
            "ts": now,
            "event": "vibe_check",
            "protocol_version": PROTOCOL_VERSION,
            "key_prefix": str(key_prefix or ""),
            "score": int(score),
            "label": label,
            "fp": fp,
            "closed_ct": debug.get("closed_ct"),
            "open_ct": debug.get("open_ct"),
            "total_pnl": debug.get("total_pnl"),
            "payoff": debug.get("payoff"),
            "win_rate": debug.get("win_rate"),
            "orphans": debug.get("orphans"),
            "reasons": reasons[:6],
            **(wb_meta or {}),
        }
        try:
            blackbox_append(event)
        except Exception:
            pass

    # ---- UI ----
    st.markdown("### Execution Vibe Check")
    cols = st.columns([1, 2])
    with cols[0]:
        prev = hist[-2]["score"] if len(hist) >= 2 else None
        delta = None
        if isinstance(prev, int):
            delta = int(score) - int(prev)
        st.metric("Score (0–100)", int(score), delta=None if delta is None else delta)

    with cols[1]:
        no_data = bool(gates_df is None or getattr(gates_df, "empty", True))
        tone = "info" if no_data else ("good" if score >= 70 else ("warn" if score >= 50 else "bad"))
        bubble("Third-person POV", label, tone=tone)
        if reasons:
            st.caption(" | ".join(reasons[:2]))

    # Trend
    try:
        if len(hist) >= 2:
            df_hist = pd.DataFrame(hist)
            df_hist["ts"] = pd.to_datetime(df_hist["ts"], errors="coerce")
            df_hist = df_hist.dropna(subset=["ts"]).set_index("ts").sort_index()
            if not df_hist.empty and "score" in df_hist.columns:
                st.line_chart(df_hist["score"])
    except Exception:
        pass

    with st.expander("Why this score?", expanded=False):
        st.caption("Computed deterministically from the workbook (Trade_Rollup + Config thresholds, with Week-table fallback). Scope: latest week for closed-trade stats. Advisory-only.")
        try:
            st.dataframe(gates_df, hide_index=True, use_container_width=True)
        except Exception:
            st.write(gates_df)

    # Black Box UI (optional)
    try:
        with st.expander("Black Box (local log)", expanded=False):
            st.caption("Append-only local JSON log for vibe score + basic day stats. Advisory-only.")
            st.caption(f"Path: {PERSIST_BLACKBOX_PATH}")
            rows = blackbox_read()
            st.caption(f"Entries: {len(rows)}")

            if rows:
                st.write(rows[-5:])
                try:
                    raw = json.dumps(rows, indent=2).encode("utf-8")
                    st.download_button(
                        "Download log (JSON)",
                        data=raw,
                        file_name=os.path.basename(PERSIST_BLACKBOX_PATH),
                        mime="application/json",
                        key=f"{key_prefix}__blackbox_download",
                    )
                except Exception:
                    pass

            if st.button("Clear log", key=f"{key_prefix}__blackbox_clear"):
                try:
                    blackbox_clear()
                    st.success("Black box log cleared.")
                except Exception:
                    pass
    except Exception:
        pass
