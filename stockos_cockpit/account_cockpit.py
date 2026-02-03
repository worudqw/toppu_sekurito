"""Account cockpit UI.

Release: v10.0.1 (2026-02-03)
Why this exists
--------------
- One cockpit surface that can load either Sandbox or Production workbook clones.
- Root `app.py` stays thin; the cockpit UI lives here.

Hard rule
---------
Workbook (.xlsx) is the single source of truth (state machine).
"""

def run_account_cockpit() -> None:
    import json
    import io
    import os
    import re
    import hashlib
    import html
    from datetime import datetime, date
    from datetime import time as dt_time
    import time as pytime

    try:
        from zoneinfo import ZoneInfo  # py3.9+
    except Exception:
        ZoneInfo = None

    # Optional auto-refresh helper (pip install streamlit-autorefresh)
    try:
        from streamlit_autorefresh import st_autorefresh
    except Exception:
        st_autorefresh = None

    from typing import Dict, Optional, Tuple, List

    import numpy as np
    import pandas as pd
    import streamlit as st

    # Optional convenience data source
    try:
        import yfinance as yf
    except Exception:
        yf = None

    # Workbook reader (pip install openpyxl)
    try:
        import openpyxl
    except Exception:
        openpyxl = None

    import matplotlib.pyplot as plt  # noqa: F401  (kept for future charting)

    # =========================================================
    # St0ckOS Cockpit — Operator Friendly
    # Protocol alignment: St0ckOS Protocol (see stockos_cockpit.constants.PROTOCOL_VERSION)
    # - AUTO defaults (Timestamp/Tab/Cash/Risk/RiskPosture/Preference + Latency/QuoteScope)
    # - LIVE quotes default (yfinance)
    # - Level Stability / anti-drift (cockpit shows plan, does not recalc stops/TPs)
    # =========================================================
    try:
        from stockos_cockpit.constants import (
            PROTOCOL_VERSION,
            DEFAULT_BENCHMARK,
            COCKPIT_VERSION,
            TRADING_OS_TEMPLATE_VERSION,
        )
    except Exception:
        # Safe fallback if package import fails (keep cockpit usable).
        # IMPORTANT: do not lie about version/build in degraded mode.
        # Prefer env-provided values when available; otherwise mark as UNKNOWN/DEGRADED.
        PROTOCOL_VERSION = os.getenv("STOCKOS_PROTOCOL_VERSION", "UNKNOWN")
        DEFAULT_BENCHMARK = "SPY"
        COCKPIT_VERSION = os.getenv("STOCKOS_COCKPIT_VERSION", "DEGRADED")
        TRADING_OS_TEMPLATE_VERSION = PROTOCOL_VERSION


    try:
        from stockos_cockpit.registry import WORKBOOK_CONFIG
    except Exception:
        WORKBOOK_CONFIG = None


    # ------------------------
    # UI polish (visual-only; no protocol/logic changes)
    # ------------------------
    def _inject_modern_ui() -> None:
        """Light CSS polish to reduce visual noise and improve hierarchy.
        Safe: does not change any parsing, calculations, or protocol fields.
        """
        st.markdown(
            """
            <style>
              /* Hide Streamlit chrome (keeps UI cleaner for cockpit mode) */
              #MainMenu {visibility: hidden;}
              footer {visibility: hidden;}

              /* Slightly tighter page padding */
              .block-container { padding-top: 1.15rem; padding-bottom: 2.25rem; }

              /* KPI metric cards */
              div[data-testid="stMetric"] {
                background: rgba(49, 51, 63, 0.08);
                border: 1px solid rgba(49, 51, 63, 0.25);
                padding: 12px 14px;
                border-radius: 16px;
              }

              /* Dataframes as "cards" */
              div[data-testid="stDataFrame"] {
                border-radius: 16px;
                border: 1px solid rgba(49, 51, 63, 0.20);
                overflow: hidden;
              }

              /* Expanders as subtle cards */
              details[data-testid="stExpander"] {
                border-radius: 16px;
                border: 1px solid rgba(49, 51, 63, 0.20);
              }
              details[data-testid="stExpander"] > summary {
                padding: 0.25rem 0.55rem;
                font-weight: 600;
              }

              /* Code blocks */
              div[data-testid="stCodeBlock"] { border-radius: 16px; }
              pre { border-radius: 16px !important; }

              /* Tabs (subtle segmented-control feel) */
              div[data-baseweb="tab-list"] { gap: 0.25rem; }
              button[data-baseweb="tab"] {
                font-weight: 650;
                border-radius: 999px !important;
                padding: 0.25rem 0.85rem !important;
              }

              /* Status chips */
              .stockos-statusbar {
                display: flex;
                flex-wrap: wrap;
                gap: 0.5rem;
                margin: 0.25rem 0 0.9rem 0;
              }
              .stockos-chip {
                display: inline-flex;
                align-items: center;
                gap: 0.35rem;
                padding: 0.28rem 0.6rem;
                border-radius: 999px;
                border: 1px solid rgba(49, 51, 63, 0.25);
                background: rgba(49, 51, 63, 0.08);
                font-size: 0.86rem;
                line-height: 1.05rem;
                white-space: nowrap;
              }
              .chip-good { border-color: rgba(46, 160, 67, .35); background: rgba(46, 160, 67, .12); }
              .chip-warn { border-color: rgba(219, 147, 52, .35); background: rgba(219, 147, 52, .12); }
              .chip-bad  { border-color: rgba(248, 81, 73, .35); background: rgba(248, 81, 73, .12); }

              /* Compact cards for quick scanning */
              .stockos-card {
                border-radius: 16px;
                border: 1px solid rgba(49, 51, 63, 0.20);
                background: rgba(49, 51, 63, 0.06);
                padding: 0.75rem 0.85rem;
                margin-bottom: 0.75rem;
              }
              .stockos-card-header {
                display: flex;
                justify-content: space-between;
                align-items: center;
                margin-bottom: 0.55rem;
              }
              .stockos-card-title {
                font-weight: 750;
                font-size: 1.02rem;
                letter-spacing: 0.2px;
              }
              .stockos-card-grid {
                display: grid;
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 0.35rem 0.9rem;
              }
              .stockos-kv {
                font-size: 0.84rem;
                line-height: 1.1rem;
              }
              .stockos-kv b {
                font-size: 0.96rem;
              }
              .stockos-divider {
                height: 1px;
                background: rgba(49, 51, 63, 0.15);
                margin: 0.6rem 0 0.45rem 0;
              }


    /* Comment bubbles (operator guidance) */
    .stockos-bubble {
      border-radius: 16px;
      border: 1px solid rgba(49, 51, 63, 0.22);
      background: rgba(49, 51, 63, 0.06);
      padding: 0.65rem 0.85rem;
      margin: 0.45rem 0 0.75rem 0;
    }
    .bubble-title {
      font-weight: 750;
      margin-bottom: 0.15rem;
    }
    .bubble-body {
      opacity: 0.92;
      line-height: 1.25rem;
      font-size: 0.92rem;
    }
    .bubble-info { border-color: rgba(56, 139, 253, .35); background: rgba(56, 139, 253, .10); }
    .bubble-good { border-color: rgba(46, 160, 67, .35); background: rgba(46, 160, 67, .10); }
    .bubble-warn { border-color: rgba(219, 147, 52, .35); background: rgba(219, 147, 52, .10); }
    .bubble-bad  { border-color: rgba(248, 81, 73, .35); background: rgba(248, 81, 73, .10); }

              /* Small helper text readability */
              .stockos-muted { opacity: 0.78; }

              /* Bloomberg-style flash fade (positions/watchlist) */
              @keyframes stockosFlashUp {
                from { background-color: rgba(46, 160, 67, .45); }
                to   { background-color: rgba(46, 160, 67, 0.0); }
              }
              @keyframes stockosFlashDown {
                from { background-color: rgba(248, 81, 73, .45); }
                to   { background-color: rgba(248, 81, 73, 0.0); }
              }

              /* Sidebar tightening */
              section[data-testid="stSidebar"] .block-container { padding-top: 1.0rem; }
            </style>
            """,
            unsafe_allow_html=True,
        )


    def _priority_badge(priority: str) -> str:
        p = str(priority or "").upper().strip()
        if p == "HIGH":
            return "🔴"
        if p == "MED":
            return "🟠"
        if p == "LOW":
            return "🟡"
        return "•"


    def _chip_html(label: str, value: str, tone: str = "") -> str:
        tone_class = ""
        if tone in {"good", "warn", "bad"}:
            tone_class = f" chip-{tone}"
        safe_label = str(label).strip()
        safe_value = str(value).strip()
        return f'<span class="stockos-chip{tone_class}"><b>{safe_label}:</b> {safe_value}</span>'


    def _render_status_bar(
        data_reality_label: str,
        mode: str,
        selected_sheet: Optional[str],
        benchmark: str,
        account_mode: str,
        plan: Dict,
        data_health: Optional[object] = None,
        alignment_summary: Optional[dict] = None,
    ) -> None:
        # Market open badge is only meaningful in LIVE mode, but safe to show in both.
        try:
            market_open = us_market_open_now()
        except Exception:
            market_open = None

        plan_loaded = bool(isinstance(plan, dict) and plan)
        plan_rev = plan.get("plan_rev") if isinstance(plan, dict) else None
        plan_hash = plan.get("plan_hash") if isinstance(plan, dict) else None

        # If the plan doesn't carry a hash field, fall back to the cockpit's canonical hash
        # (indicators-only; does not change protocol semantics).
        if (not plan_hash) and (data_health is not None):
            try:
                plan_hash = getattr(data_health, "plan_hash", None) or (
                    data_health.get("plan_hash") if isinstance(data_health, dict) else None
                )
            except Exception:
                plan_hash = plan_hash

        chips = []
        chips.append(_chip_html("Data", data_reality_label, tone="good" if "LIVE" in str(data_reality_label) else "warn"))
        chips.append(_chip_html("Benchmark", str(benchmark).upper().strip() or "SPY"))
        chips.append(_chip_html("Account", account_mode))

        if selected_sheet:
            chips.append(_chip_html("Tab", selected_sheet))

        if plan_loaded:
            pr = str(plan_rev) if plan_rev is not None else "—"
            chips.append(_chip_html("Plan", f"Loaded • rev {pr}", tone="good"))

            # Watchlist anchor health (protocol-critical for Entry triggers)
            try:
                wl_items = plan.get("watchlist") if isinstance(plan, dict) else None
                bad = 0
                total = 0
                for w in (wl_items or []):
                    if not isinstance(w, dict):
                        continue
                    tkr = str(w.get("ticker") or "").strip()
                    if not tkr:
                        continue
                    total += 1
                    if _safe_float(w.get("trigger_px")) is None:
                        bad += 1
                if total > 0:
                    if bad == 0:
                        chips.append(_chip_html("WL", "OK", tone="good"))
                    else:
                        chips.append(_chip_html("WL", f"BLOCKED ({bad})", tone="bad"))
            except Exception:
                pass
        else:
            chips.append(_chip_html("Plan", "Not loaded", tone="warn"))

        if plan_hash:
            chips.append(_chip_html("Hash", str(plan_hash)[:10] + "…"))

        # Plan ↔ Workbook drift (indicators-only; workbook remains authoritative)
        try:
            if plan_loaded and alignment_summary is not None:
                drift_ct = int(alignment_summary.get("drift_tickers", 0))
                tone = "good" if drift_ct == 0 else "warn"
                chips.append(_chip_html("Drift", str(drift_ct), tone=tone))
        except Exception:
            pass

        # Data health & freshness (indicators-only; does not change protocol logic)
        if data_health is not None:
            try:
                # status
                dh_status = getattr(data_health, "status", None)
                if dh_status is None and isinstance(data_health, dict):
                    dh_status = data_health.get("status")
                dh_status = str(dh_status or "").upper().strip()
                if dh_status:
                    tone = "good" if dh_status == "OK" else ("bad" if dh_status == "BAD" else "warn")
                    chips.append(_chip_html("Health", dh_status, tone=tone))

                # quotes
                interval = getattr(data_health, "interval", None) or (data_health.get("interval") if isinstance(data_health, dict) else None)
                prices_as_of = getattr(data_health, "prices_as_of", None) or (data_health.get("prices_as_of") if isinstance(data_health, dict) else None)
                prices_age_min = getattr(data_health, "prices_age_min", None) or (data_health.get("prices_age_min") if isinstance(data_health, dict) else None)
                coverage_pct = getattr(data_health, "coverage_pct", None) or (data_health.get("coverage_pct") if isinstance(data_health, dict) else None)

                if prices_as_of:
                    if str(interval or "").lower().strip().endswith("d"):
                        chips.append(_chip_html("Bars", str(prices_as_of)[:10]))
                    else:
                        age_s = ""
                        try:
                            if prices_age_min is not None:
                                age_s = f" • {float(prices_age_min):.1f}m old"
                        except Exception:
                            age_s = ""
                        chips.append(_chip_html("Quotes", f"{str(prices_as_of).replace('T',' ')[:19]}{age_s}"))

                if coverage_pct is not None:
                    cov = float(coverage_pct)
                    chips.append(_chip_html("Coverage", f"{cov:.0f}%", tone="good" if cov >= 99.9 else "warn"))
            except Exception:
                pass

        if market_open is True:
            chips.append(_chip_html("RTH", "OPEN", tone="good"))
        elif market_open is False:
            chips.append(_chip_html("RTH", "CLOSED", tone="warn"))
        else:
            chips.append(_chip_html("RTH", "Unknown"))

        st.markdown('<div class="stockos-statusbar">' + "".join(chips) + "</div>", unsafe_allow_html=True)


    def _round_df_for_display(df: pd.DataFrame, digits: int = 2) -> pd.DataFrame:
        if df is None or df.empty:
            return df
        out = df.copy()
        for c in out.columns:
            try:
                if pd.api.types.is_float_dtype(out[c]):
                    out[c] = out[c].round(digits)
            except Exception:
                pass
        return out


    # =========================================================
    # v3.3 — Bloomberg-style change flash (display-only)
    # - Highlights numeric cell changes between refresh cycles (green/red), fading out over time.
    # - Advisory only: does NOT alter any workbook/plan state.
    # =========================================================


    # ------------------------
    # Table rendering (centralized, anti-drift)
    # ------------------------
    from stockos_cockpit.tables import render_table




    def _fmt_num(x, digits: int = 2, empty: str = "—") -> str:
        try:
            if x is None or (isinstance(x, float) and pd.isna(x)):
                return empty
            if isinstance(x, (int, float, np.number)):
                return f"{float(x):,.{digits}f}"
            return str(x)
        except Exception:
            return empty


    def _fmt_usd(x, digits: int = 2, empty: str = "—") -> str:
        """Format a numeric value as USD for UI display only (no state impact)."""
        try:
            if x is None or (isinstance(x, float) and pd.isna(x)):
                return empty
            v = float(x)
            return f"${v:,.{digits}f}"
        except Exception:
            return empty




    def _fmt_shares(x, digits: int = 0, empty: str = "—") -> str:
        """Format share/qty-like numbers for UI + ping text (visual-only)."""
        try:
            if x is None or (isinstance(x, float) and pd.isna(x)):
                return empty
            v = float(x)
            if pd.isna(v):
                return empty
            if abs(v - round(v)) < 1e-9:
                return f"{int(round(v)):,}"
            return f"{v:,.{digits}f}" if digits is not None else f"{v:,}"
        except Exception:
            return empty


    def _size_str_planned(alloc_usd, planned_shares, trigger_px=None, cash_left=None) -> str:
            """Canonical Size string builder (shared with Ping Console; drift-resistant)."""
            try:
                from stockos_cockpit.sizing_text import build_size_text

                return build_size_text(
                    metrics=wb_metrics,
                    cash_left=cash_left,
                    price_anchor=trigger_px,
                    alloc_usd=alloc_usd,
                    planned_shares=planned_shares,
                    include_cash_cap=True,
                )
            except Exception:
                return ""




    def _size_str_held(shares, value) -> str:
        """Build a compact 'Size' string for open-position pings."""
        parts = []
        try:
            if shares is not None and not (isinstance(shares, float) and pd.isna(shares)):
                parts.append(f"{_fmt_shares(shares, digits=0, empty='')} sh held")
        except Exception:
            pass
        try:
            if value is not None and not (isinstance(value, float) and pd.isna(value)):
                # Value is derived from LIVE price * workbook shares → treat as approximate.
                parts.append(f"~{_fmt_usd(value, digits=0, empty='')}")
        except Exception:
            pass
        return "; ".join([p for p in parts if p]).strip()

    def _fmt_pct(x, digits: int = 2, empty: str = "—") -> str:
        try:
            if x is None or (isinstance(x, float) and pd.isna(x)):
                return empty
            return f"{float(x):,.{digits}f}%"
        except Exception:
            return empty


    def _tone_for_attention(attn: str) -> str:
        a = str(attn or "").upper().strip()
        if a == "HIGH":
            return "bad"
        if a in {"MED", "LOW"}:
            return "warn"
        return "good"


    def _tone_for_pl(pl_pct) -> str:
        try:
            v = float(pl_pct)
        except Exception:
            return ""
        if pd.isna(v):
            return ""
        if v > 0:
            return "good"
        if v < 0:
            return "bad"
        return "warn"


    def _tone_for_stopbuf(sb_pct) -> str:
        try:
            v = float(sb_pct)
        except Exception:
            return ""
        if pd.isna(v):
            return ""
        if v <= 0:
            return "bad"
        if v <= 1.0:
            return "warn"
        return "good"


    def _position_card_html(row: pd.Series) -> str:
        t = html.escape(str(row.get("Ticker", "")).strip() or "—")
        attn = str(row.get("Attention", "OK")).upper().strip() or "OK"
        attn_tone = _tone_for_attention(attn)

        price = _fmt_num(row.get("Price"))
        pl = row.get("P/L %")
        pl_str = _fmt_pct(pl)
        pl_tone = _tone_for_pl(pl)

        sb = row.get("Stop Buffer %")
        sb_str = _fmt_pct(sb)
        sb_tone = _tone_for_stopbuf(sb)

        tp1g = _fmt_pct(row.get("TP1 Gap %"))
        tp2g = _fmt_pct(row.get("TP2 Gap %"))
        w = _fmt_pct(row.get("Weight %"))
        dit = _fmt_num(row.get("Days In Trade"), digits=0)
        tsd = _fmt_num(row.get("Time Stop (days)"), digits=0)

        top_alert = html.escape(str(row.get("Top Alert", "")).strip() or "—")
        notes = html.escape(str(row.get("Notes", "")).strip() or "")

        pl_chip = _chip_html("P/L", pl_str, tone=pl_tone) if pl_str != "—" else _chip_html("P/L", "—")
        sb_chip = _chip_html("StopBuf", sb_str, tone=sb_tone) if sb_str != "—" else _chip_html("StopBuf", "—")

        return f"""
        <div class="stockos-card">
          <div class="stockos-card-header">
            <div class="stockos-card-title">{t}</div>
            <div class="stockos-chip chip-{attn_tone}">{attn}</div>
          </div>

          <div class="stockos-card-grid">
            <div class="stockos-kv"><span class="stockos-muted">Price</span><br><b>{price}</b></div>
            <div class="stockos-kv"><span class="stockos-muted">Weight</span><br><b>{w}</b></div>
            <div class="stockos-kv">{pl_chip}</div>
            <div class="stockos-kv">{sb_chip}</div>
            <div class="stockos-kv"><span class="stockos-muted">TP1 Gap</span><br><b>{tp1g}</b></div>
            <div class="stockos-kv"><span class="stockos-muted">TP2 Gap</span><br><b>{tp2g}</b></div>
          </div>

          <div class="stockos-divider"></div>
          <div class="stockos-muted" style="font-size: 0.85rem;">
            <b>Alert:</b> {top_alert}
            {'<br><b>Notes:</b> ' + notes if notes else ''}
            {'<br><b>Days:</b> ' + dit + ' • <b>TimeStop:</b> ' + tsd if dit != '—' or tsd != '—' else ''}
          </div>
        </div>
        """


    def render_position_cards(df: pd.DataFrame, cols_per_row: int = 4, max_items: int = 24) -> None:
        """Quick-scan cards (visual-only)."""
        if df is None or df.empty:
            st.caption("No positions to display.")
            return

        d = df.copy()
        if "Attention" in d.columns:
            _rank = {"HIGH": 0, "MED": 1, "LOW": 2, "OK": 3}
            d["__attn"] = d["Attention"].astype(str).map(_rank).fillna(9)
            d = d.sort_values(["__attn", "Ticker"], ascending=[True, True]).drop(columns=["__attn"])
        d = d.head(max_items)

        cols = st.columns(cols_per_row)
        for i, (_, r) in enumerate(d.iterrows()):
            with cols[i % cols_per_row]:
                st.markdown(_position_card_html(r), unsafe_allow_html=True)


    # =========================================================
    # v3.3 — Alert cards + actionable watchlist tiles (visual-only)
    # =========================================================

    def _alert_card_html(row: pd.Series) -> str:
        t = html.escape(str(row.get("Ticker", "")).strip() or "—")
        pr = str(row.get("Priority", "—")).upper().strip() or "—"
        pr_badge = _priority_badge(pr)

        tone = "bad" if pr == "HIGH" else ("warn" if pr in {"MED", "LOW"} else "good")

        alert = html.escape(str(row.get("Alert", "")).strip() or "—")
        detail = html.escape(str(row.get("Detail", "")).strip() or "—")

        return f"""
        <div class="stockos-card">
          <div class="stockos-card-header">
            <div class="stockos-card-title">{pr_badge} {t}</div>
            <div class="stockos-chip chip-{tone}">{pr}</div>
          </div>
          <div class="stockos-muted" style="font-size: 0.90rem;">
            <b>{alert}</b><br>{detail}
          </div>
        </div>
        """


    def render_alert_cards(
        df: pd.DataFrame,
        *,
        cols_per_row: int = 2,
        max_items: int = 12,
        wide_close: pd.DataFrame | None = None,
        show_sparklines: bool = False,
    ) -> None:
        """Optional visual scan mode for alerts (does not change alert logic)."""
        if df is None or df.empty:
            st.caption("No items right now.")
            return

        d = df.copy().head(max_items)
        cols = st.columns(cols_per_row)
        for i, (_, r) in enumerate(d.iterrows()):
            t = str(r.get("Ticker", "")).upper().strip()
            with cols[i % cols_per_row]:
                st.markdown(_alert_card_html(r), unsafe_allow_html=True)
                if show_sparklines and (wide_close is not None) and (t in wide_close.columns):
                    try:
                        ser = wide_close[t].dropna().tail(60)
                        if ser.size > 5:
                            st.line_chart(ser, height=90, use_container_width=True)
                    except Exception:
                        pass


    def render_actionable_watchlist_tiles(
        df: pd.DataFrame,
        *,
        max_items: int = 10,
        wide_close: pd.DataFrame | None = None,
        show_sparklines: bool = False,
    ) -> None:
        """Visual-first actionable list (replaces raw emoji dump)."""
        if df is None or df.empty:
            st.caption("No actionable candidates to display.")
            return

        top = df.copy().head(max_items)
        for _, r in top.iterrows():
            t = str(r.get("Ticker", "")).upper().strip()
            tier = str(r.get("Tier", "") or "").strip()
            tier_u = tier.upper().strip()
            pri = r.get("WL Pri")
            trig_type = str(r.get("Trigger Type") or "Entry L1").strip()
            trig_px = r.get("Trigger Px")
            alloc_usd = r.get("Alloc $")
            planned_shares = r.get("Planned Shares")
            size = _size_str_planned(alloc_usd, planned_shares, trig_px)
            dist = r.get("Distance %")
            side = str(r.get("Side") or "").strip()
            restricted = str(r.get("Restricted?") or "").strip().upper()

            # Title line
            icon = "🧩" if tier_u == "RESERVE" else "🎯"
            pri_txt = ""
            if pri is not None and (not pd.isna(pri)):
                try:
                    pri_txt = f"P{int(pri)} "
                except Exception:
                    pri_txt = f"P{pri} "

            title = f"{icon} {pri_txt}{tier_u or 'PRIMARY'} {t}".strip()

            # Body (operator-friendly WHY)
            trigger_txt = str(r.get("Trigger") or "").strip()
            action_txt = str(r.get("Action") or "").strip()

            dist_txt = _fmt_pct(dist) if dist is not None and (not pd.isna(dist)) else ""
            lvl_txt = _fmt_usd(trig_px) if trig_px is not None and (not pd.isna(trig_px)) else ""
            side_txt = (side or "").strip().lower()

            lines = []
            if trig_type or dist_txt or lvl_txt:
                why_bits = []
                if dist_txt:
                    why_bits.append(f"within {dist_txt}")
                if trig_type:
                    why_bits.append(f"of {trig_type}")
                if lvl_txt:
                    why_bits.append(f"@ {lvl_txt}")
                if side_txt:
                    why_bits.append(f"({side_txt})")
                lines.append("<b>Why:</b> " + html.escape(" ".join([b for b in why_bits if str(b).strip()])))

            det_bits = []
            if size:
                det_bits.append(f"Size: {size}")
            if det_bits:
                lines.append('<span class="stockos-muted">Details:</span> ' + html.escape(" • ".join(det_bits)))

            if trigger_txt:
                lines.append('<span class="stockos-muted">Trigger:</span> ' + html.escape(trigger_txt))
            if action_txt:
                lines.append('<span class="stockos-muted">Action:</span> ' + html.escape(action_txt))

            body = "<br/>".join([ln for ln in lines if str(ln).strip()])
            if restricted == "YES":
                body = (body + "<br/><br/>" if body else "") + "<b>RESTRICTED PICK — DO NOT RECOMMEND</b>"


            tone = "bad" if restricted == "YES" else ("warn" if tier_u == "RESERVE" else "info")

            # Trigger Ping (copy/paste) — best-effort, visual-only
            ping_out = ""
            ping_note = ""
            plan_trigger_px = None
            try:
                for it in (watchlist or []):
                    if isinstance(it, dict) and str(it.get("ticker") or "").upper().strip() == t:
                        plan_trigger_px = _safe_float(it.get("trigger_px"))
                        break
            except Exception:
                plan_trigger_px = None

            try:
                acct = account_mode_for_pings
                dash = dashboard_mode
                tm = time_mode
            except Exception:
                acct, dash, tm = "Production", "ON", "AUTO (optional)"

            rp = str(plan_risk_posture or "AUTO").strip() or "AUTO"
            pref = str(plan_preference or "AUTO").strip() or "AUTO"
            lat = str(plan_latency_mode or "AUTO").strip() or "AUTO"
            qs = str(plan_quote_scope or "AUTO").strip() or "AUTO"

            cur_px = _safe_float(r.get("Price"))
            lvl_num = _safe_float(trig_px)
            trig_for_ping = plan_trigger_px if plan_trigger_px is not None else lvl_num

            ctx_bits = []
            if trigger_txt:
                ctx_bits.append(f"Trigger: {trigger_txt}")
            if action_txt:
                ctx_bits.append(f"Action: {action_txt}")
            ctx = " | ".join(ctx_bits)
            ctx = " ".join(ctx.split())[:160]

            missing_entry_trigger_px = (trig_type in ("Entry L1", "Entry L2")) and (plan_trigger_px is None)

            if missing_entry_trigger_px:
                ping_note = "⚠️ Entry trigger missing trigger_px in plan.json — skeleton shown (fix watchlist schema)."
                try:
                    ping_out = make_trigger_ping_skeleton(account_mode=acct, dashboard_mode=dash, time_mode=tm)
                    # Pre-fill known fields; keep Trigger Px blank on purpose
                    if "Ticker: {ticker}" in ping_out:
                        ping_out = ping_out.replace("Ticker: {ticker}", f"Ticker: {t}")
                    if "Triggered: Entry L1 / Entry L2 / TP1 / TP2 / Invalidation" in ping_out:
                        ping_out = ping_out.replace(
                            "Triggered: Entry L1 / Entry L2 / TP1 / TP2 / Invalidation", f"Triggered: {trig_type}"
                        )
                    if tier_u and "Tier: {optional PRIMARY / RESERVE}" in ping_out:
                        ping_out = ping_out.replace("Tier: {optional PRIMARY / RESERVE}", f"Tier: {tier_u}")
                    pri_num = ""
                    if pri is not None and (not pd.isna(pri)):
                        try:
                            pri_num = str(int(pri))
                        except Exception:
                            pri_num = str(pri)
                    if pri_num and "WL Priority: {optional int (1=highest)}" in ping_out:
                        ping_out = ping_out.replace("WL Priority: {optional int (1=highest)}", f"WL Priority: {pri_num}")
                    if size and "Size: {optional (planned alloc / shares)}" in ping_out:
                        ping_out = ping_out.replace("Size: {optional (planned alloc / shares)}", f"Size: {size}")
                    if cur_px is not None and "Current Price: {optional}" in ping_out:
                        ping_out = ping_out.replace("Current Price: {optional}", f"Current Price: {cur_px:.2f}")
                    if "Trigger Px: {optional}" in ping_out:
                        ping_out = ping_out.replace("Trigger Px: {optional}", "Trigger Px: ")
                    if ctx and "Context: {optional (1 line)}" in ping_out:
                        ping_out = ping_out.replace("Context: {optional (1 line)}", f"Context: {ctx}")
                except Exception:
                    ping_out = ""
            else:
                try:
                    ping_out = make_trigger_ping(
                        ticker=t,
                        triggered=trig_type,
                        account_mode=acct,
                        dashboard_mode=dash,
                        time_mode=tm,
                        current_price=cur_px,
                        trigger_px=trig_for_ping,
                        tier=tier_u if tier_u else None,
                        wl_priority=pri if pri is not None and (not pd.isna(pri)) else None,
                        size=size,
                        context=ctx,
                        risk_posture=rp,
                        preference=pref,
                        latency_mode=lat,
                        quote_scope=qs,
                    )
                except Exception:
                    ping_out = ""

            if show_sparklines:
                l, rcol = st.columns([0.62, 0.38], gap="small")
                with l:
                    bubble(title, body, tone=tone)
                    with st.expander(f"Trigger Ping — {t}", expanded=False):
                        if ping_note:
                            st.caption(ping_note)
                            if lvl_txt:
                                st.caption(f"Suggested level from tile: {lvl_txt}")
                        if ping_out:
                            try:
                                if callable(code_with_copy):
                                    code_with_copy(ping_out, language="text")
                                else:
                                    st.code(ping_out, language="text")
                            except Exception:
                                st.code(ping_out, language="text")
                        else:
                            st.caption("Ping unavailable (unexpected render error).")
                with rcol:
                    if (wide_close is not None) and (t in wide_close.columns):
                        try:
                            ser = wide_close[t].dropna().tail(60)
                            if ser.size > 5:
                                st.line_chart(ser, height=90, use_container_width=True)
                            else:
                                st.metric("Distance", _fmt_pct(dist))
                        except Exception:
                            st.metric("Distance", _fmt_pct(dist))
                    else:
                        st.metric("Distance", _fmt_pct(dist))
            else:
                bubble(title, body, tone=tone)
                with st.expander(f"Trigger Ping — {t}", expanded=False):
                    if ping_note:
                        st.caption(ping_note)
                        if lvl_txt:
                            st.caption(f"Suggested level from tile: {lvl_txt}")
                    if ping_out:
                        try:
                            if callable(code_with_copy):
                                code_with_copy(ping_out, language="text")
                            else:
                                st.code(ping_out, language="text")
                        except Exception:
                            st.code(ping_out, language="text")
                    else:
                        st.caption("Ping unavailable (unexpected render error).")



    # Inject CSS once per run
    _inject_modern_ui()

    # ------------------------
    # Persistence (optional)
    # ------------------------
    PERSIST_DIR = os.path.join(os.path.expanduser("~"), ".stockos_cockpit")
    PERSIST_WB_PATH = os.path.join(PERSIST_DIR, "last_workbook.xlsx")
    PERSIST_PLAN_PATH = os.path.join(PERSIST_DIR, "last_plan.json")
    PERSIST_SETTINGS_PATH = os.path.join(PERSIST_DIR, "last_settings.json")

    # Recovery vault (append-only snapshots; NOT cleared by "Clear saved state")
    PERSIST_PLAN_VAULT_DIR = os.path.join(PERSIST_DIR, "plan_vault")
    PERSIST_PLAN_VAULT_KEEP = 25


    def _persist_ensure_dir() -> None:
        os.makedirs(PERSIST_DIR, exist_ok=True)


    def _persist_write_bytes(path: str, raw: bytes) -> None:
        _persist_ensure_dir()
        with open(path, "wb") as f:
            f.write(raw)


    def _persist_read_bytes(path: str) -> bytes:
        with open(path, "rb") as f:
            return f.read()


    def _persist_write_json(path: str, obj: Dict) -> None:
        _persist_ensure_dir()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, sort_keys=True)


    def _persist_read_json(path: str) -> Dict:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)


    def _persist_exists(path: str) -> bool:
        try:
            return os.path.exists(path) and os.path.getsize(path) > 0
        except Exception:
            return False


    def _persist_clear_all() -> None:
        for p in [PERSIST_WB_PATH, PERSIST_PLAN_PATH, PERSIST_SETTINGS_PATH]:
            try:
                if os.path.exists(p):
                    os.remove(p)
            except Exception:
                pass


    # ------------------------
    # Plan Vault (recovery snapshots)
    # ------------------------
    def _persist_vault_ensure_dir() -> None:
        _persist_ensure_dir()
        os.makedirs(PERSIST_PLAN_VAULT_DIR, exist_ok=True)


    def _safe_slug(x: object) -> str:
        try:
            s = str(x or "").strip()
        except Exception:
            return "AUTO"
        if not s:
            return "AUTO"
        s = s.replace(" ", "_")
        s = re.sub(r"[^A-Za-z0-9_\-\.]", "", s)
        return s if s else "AUTO"


    def _plan_hash_obj(plan_obj: Dict) -> str:
        try:
            blob = json.dumps(plan_obj or {}, sort_keys=True, separators=(",", ":")).encode("utf-8")
        except Exception:
            blob = (str(plan_obj) or "{}").encode("utf-8")
        try:
            return hashlib.md5(blob).hexdigest()
        except Exception:
            return "00000000"


    def _vault_list_plans(limit: int = 25) -> List[Dict[str, str]]:
        """List plan snapshots (newest first)."""
        out: List[Dict[str, str]] = []
        try:
            if not os.path.isdir(PERSIST_PLAN_VAULT_DIR):
                return []
            files = []
            for fn in os.listdir(PERSIST_PLAN_VAULT_DIR):
                if not (fn.lower().endswith(".json") and fn.startswith("plan_")):
                    continue
                path = os.path.join(PERSIST_PLAN_VAULT_DIR, fn)
                try:
                    mtime = os.path.getmtime(path)
                except Exception:
                    mtime = 0.0
                files.append((mtime, path, fn))
            files.sort(reverse=True, key=lambda x: x[0])
            for mtime, path, fn in files[: max(1, int(limit))]:
                try:
                    ts = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")
                    label = f"{ts} • {fn}"
                except Exception:
                    label = fn
                out.append({"label": label, "path": path, "filename": fn})
        except Exception:
            return []
        return out


    def _vault_trim(keep: int = 25) -> None:
        try:
            items = _vault_list_plans(limit=9999)
            if len(items) <= keep:
                return
            for it in items[keep:]:
                try:
                    os.remove(it.get("path", ""))
                except Exception:
                    pass
        except Exception:
            pass


    def _vault_save_plan(plan_obj: Dict) -> Optional[str]:
        """Save a plan snapshot into the vault (best-effort)."""
        if not isinstance(plan_obj, dict) or not plan_obj:
            return None
        try:
            _persist_vault_ensure_dir()
            as_of = _safe_slug(plan_obj.get("as_of"))
            h = _plan_hash_obj(plan_obj)[:8]
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            fname = f"plan_{as_of}_{h}_{ts}.json"
            path = os.path.join(PERSIST_PLAN_VAULT_DIR, fname)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(plan_obj, f, indent=2, sort_keys=True)
            _vault_trim(keep=int(PERSIST_PLAN_VAULT_KEEP))
            return path
        except Exception:
            return None


    def _vault_clear_all() -> None:
        try:
            if not os.path.isdir(PERSIST_PLAN_VAULT_DIR):
                return
            for fn in os.listdir(PERSIST_PLAN_VAULT_DIR):
                if fn.lower().endswith(".json"):
                    try:
                        os.remove(os.path.join(PERSIST_PLAN_VAULT_DIR, fn))
                    except Exception:
                        pass
        except Exception:
            pass


    def _load_saved_settings() -> Dict:
        if _persist_exists(PERSIST_SETTINGS_PATH):
            try:
                return _persist_read_json(PERSIST_SETTINGS_PATH) or {}
            except Exception:
                return {}
        return {}


    def _save_settings_patch(patch: Dict) -> None:
        """Merge patch keys into persisted settings."""
        cur = _load_saved_settings()
        cur.update(patch or {})
        try:
            _persist_write_json(PERSIST_SETTINGS_PATH, cur)
        except Exception:
            # Persistence is best-effort only.
            pass


    # ------------------------
    # Plain-English helpers (for tooltips + operator clarity)
    # ------------------------
    # ------------------------
    # Glossary / tooltips (operator comfort; no state impact)
    # ------------------------
    try:
        from stockos_cockpit.glossary import tooltip as help_tooltip, render_glossary_popover
    except Exception:  # pragma: no cover
        def help_tooltip(term: str) -> str:  # type: ignore
            return ""

        def render_glossary_popover(*args, **kwargs) -> None:  # type: ignore
            return


# ------------------------
    # Generic helpers
    # ------------------------
    def _safe_float(x):
        """Back-compat wrapper (centralized in utils to prevent drift)."""
        try:
            from stockos_cockpit.utils import safe_float as _sf
            return _sf(x)
        except Exception:
            return None

    def interval_to_seconds(interval: str) -> int:
        s = str(interval).strip().lower()
        if s.endswith("m") and s[:-1].isdigit():
            return int(s[:-1]) * 60
        if s.endswith("h") and s[:-1].isdigit():
            return int(s[:-1]) * 60 * 60
        if s.endswith("d") and s[:-1].isdigit():
            return int(s[:-1]) * 24 * 60 * 60
        return 60  # fallback


    def us_market_open_now() -> bool:
        """US equities regular trading hours (RTH): weekdays 9:30–16:00 ET.
        Note: does NOT account for market holidays/half-days.
        """
        if ZoneInfo is None:
            return True  # degrade gracefully if zoneinfo missing

        now_et = datetime.now(tz=ZoneInfo("America/New_York"))
        if now_et.weekday() >= 5:
            return False

        t = now_et.time()
        return (t >= dt_time(9, 30)) and (t < dt_time(16, 0))


    def _normalize_header(x: str) -> str:
        s = str(x or "").strip().lower()
        s = re.sub(r"\s+", " ", s)
        return s


    def _is_auto_token(x: Optional[str]) -> bool:
        if x is None:
            return True
        s = str(x).strip()
        if s == "":
            return True
        return s.upper() in {"AUTO", "LATEST"}


    def normalize_positions_df(df_raw: pd.DataFrame) -> pd.DataFrame:
        """Normalize positions DF to the cockpit's canonical schema."""
        if df_raw is None or df_raw.empty:
            return pd.DataFrame(columns=["Status", "Ticker", "EntryDate", "EntryPrice", "Shares", "Notes"])

        rename = {}
        for c in df_raw.columns:
            lc = _normalize_header(c)
            if lc == "entry date":
                rename[c] = "EntryDate"
            elif lc == "entry price":
                rename[c] = "EntryPrice"
            elif lc == "shares":
                rename[c] = "Shares"
            elif lc == "notes":
                rename[c] = "Notes"
            elif lc == "status":
                rename[c] = "Status"
            elif lc == "ticker":
                rename[c] = "Ticker"
            elif lc == "account":
                rename[c] = "Account"
            # Optional (workbook-as-state-machine): if present, these override Plan Packet levels in the cockpit.
            elif lc in {"stop", "stop px", "stop price", "invalidation", "invalidation px"}:
                rename[c] = "Stop"
            elif lc in {"tp1", "tp 1", "target 1", "tp1 px", "tp1 price"}:
                rename[c] = "TP1"
            elif lc in {"tp2", "tp 2", "target 2", "tp2 px", "tp2 price"}:
                rename[c] = "TP2"
            elif lc in {"timestopdays", "time stop days", "time stop (days)", "time stop days (t)", "time stop"}:
                rename[c] = "TimeStopDays"

        df = df_raw.rename(columns=rename).copy()

        # Required
        for req in ["Status", "Ticker"]:
            if req not in df.columns:
                raise ValueError(f"Positions table missing required column: {req}")

        # Optional columns
        for opt in ["EntryDate", "EntryPrice", "Shares", "Notes", "Account"]:
            if opt not in df.columns:
                df[opt] = None

        df["Status"] = df["Status"].astype(str).str.strip()
        df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()
        return df


    # ------------------------
    # Workbook input (xlsx)
    # ------------------------
    def _workbook_from_bytes(raw_bytes: bytes):
        if openpyxl is None:
            raise RuntimeError("openpyxl is not available. Install it: pip install openpyxl")
        return openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)


    def _workbook_from_path(path: str):
        if openpyxl is None:
            raise RuntimeError("openpyxl is not available. Install it: pip install openpyxl")
        return openpyxl.load_workbook(path, data_only=True)


    def load_workbook_cached_from_upload(uploaded):
        raw_bytes = uploaded.getvalue() if hasattr(uploaded, "getvalue") else uploaded.read()
        h = hashlib.md5(raw_bytes).hexdigest()
        cache = st.session_state.get("_wb_cache_upload", {})
        if cache.get("hash") == h and cache.get("wb") is not None:
            return cache["wb"], raw_bytes
        wb = _workbook_from_bytes(raw_bytes)
        st.session_state["_wb_cache_upload"] = {"hash": h, "wb": wb}
        return wb, raw_bytes


    def load_workbook_cached_from_path(path: str):
        path = (path or "").strip()
        if not path:
            raise ValueError("Workbook path is empty.")
        if not os.path.exists(path):
            raise FileNotFoundError(f"Workbook not found: {path}")

        mtime = os.path.getmtime(path)
        cache = st.session_state.get("_wb_cache_path", {})
        if cache.get("path") == path and cache.get("mtime") == mtime and cache.get("wb") is not None:
            return cache["wb"]
        wb = _workbook_from_path(path)
        st.session_state["_wb_cache_path"] = {"path": path, "mtime": mtime, "wb": wb}
        return wb


    def find_trade_table_header(ws, max_rows: int = 200, max_cols: int = 40) -> int:
        """Locate a header row that contains (Status, Ticker).

        v2.2: fast-path for the "Performance Mode" workbook contract (A5:B5 = Status/Ticker).
        """
        # Fast path: workbook contract (A5 = Status, B5 = Ticker)
        try:
            a5 = _normalize_header(ws.cell(row=5, column=1).value)
            b5 = _normalize_header(ws.cell(row=5, column=2).value)
            if a5 == "status" and b5 == "ticker":
                return 5
        except Exception:
            pass

        # Fallback: flexible scan (keeps backward compatibility)
        target = {"status", "ticker"}
        for r in range(1, max_rows + 1):
            keys = set()
            for c in range(1, max_cols + 1):
                v = ws.cell(row=r, column=c).value
                if isinstance(v, str) and v.strip() != "":
                    keys.add(_normalize_header(v))
            if target.issubset(keys):
                return r
        raise ValueError("Could not find trade table header row (needs 'Status' + 'Ticker').")

    def read_table(ws, header_row: int, max_cols: int = 50, max_rows: int = 500) -> pd.DataFrame:
        """Read a row-based table that starts at header_row and ends at first blank ticker row."""
        headers = []
        col_indices = []
        started = False
        for c in range(1, max_cols + 1):
            v = ws.cell(row=header_row, column=c).value
            if v is None or str(v).strip() == "":
                if started:
                    break
                continue
            started = True
            headers.append(str(v).strip())
            col_indices.append(c)

        if not headers:
            raise ValueError("Header row found but no headers parsed.")

        # Find ticker column index
        tick_col = None
        for h, c in zip(headers, col_indices):
            if _normalize_header(h) == "ticker":
                tick_col = c
                break
        if tick_col is None:
            raise ValueError("Trade table header row missing 'Ticker' column.")

        rows = []
        for r in range(header_row + 1, header_row + 1 + max_rows):
            t = ws.cell(row=r, column=tick_col).value
            if t is None or str(t).strip() == "":
                break
            row = {}
            for h, c in zip(headers, col_indices):
                row[h] = ws.cell(row=r, column=c).value
            rows.append(row)

        return pd.DataFrame(rows)


    def find_restricted_picks(ws, max_rows: int = 200, max_cols: int = 40) -> List[str]:
        """Locate 'Restricted Picks' header and read tickers below until stop word/blank.

        v2.2: fast-path for the "Performance Mode" workbook contract (N2 = Restricted Picks).
        """
        stop_words = {"legend", "open", "closed"}

        # Fast path: workbook contract (N2)
        try:
            v = ws.cell(row=2, column=14).value  # N2
            if isinstance(v, str) and _normalize_header(v) == "restricted picks":
                picks = []
                c = 14
                for rr in range(3, 3 + 400):  # start at N3
                    vv = ws.cell(row=rr, column=c).value
                    if vv is None or str(vv).strip() == "":
                        break
                    s = str(vv).strip()
                    if s.lower() in stop_words:
                        break
                    t = re.sub(r"[^A-Za-z0-9\.\-]", "", s).upper()
                    if t:
                        picks.append(t)
                return picks
        except Exception:
            pass

        # Fallback: flexible scan
        for r in range(1, max_rows + 1):
            for c in range(1, max_cols + 1):
                v = ws.cell(row=r, column=c).value
                if isinstance(v, str) and _normalize_header(v) == "restricted picks":
                    picks = []
                    for rr in range(r + 1, r + 1 + 400):
                        vv = ws.cell(row=rr, column=c).value
                        if vv is None or str(vv).strip() == "":
                            break
                        s = str(vv).strip()
                        if s.lower() in stop_words:
                            break
                        # Strip non-alnum and uppercase
                        t = re.sub(r"[^A-Za-z0-9\.\-]", "", s).upper()
                        if t:
                            picks.append(t)
                    return picks

        return []

    def find_key_metrics(ws, max_rows: int = 15, max_cols: int = 15) -> Dict[str, float]:
        """Best-effort parse of top-left summary metrics (Starting Cap, Cash Left, etc.)."""
        wanted = {
            "starting cap": "Starting Cap",
            "invested (open)": "Invested (Open)",
            "cash left": "Cash Left",
            "realized p/l": "Realized P/L",
            "return %": "Return %",
            "open count": "Open Count",
        }
        out: Dict[str, float] = {}
        for r in range(1, max_rows + 1):
            for c in range(1, max_cols + 1):
                v = ws.cell(row=r, column=c).value
                if not isinstance(v, str):
                    continue
                k = _normalize_header(v)
                if k in wanted:
                    val = ws.cell(row=r, column=c + 1).value
                    out[wanted[k]] = _safe_float(val)
        return out


    def load_positions_from_workbook(wb, sheet_name: str) -> Tuple[pd.DataFrame, List[str], Dict[str, float]]:
        ws = wb[sheet_name]
        header_row = find_trade_table_header(ws)
        df_raw = read_table(ws, header_row=header_row)
        positions = normalize_positions_df(df_raw)
        restricted = find_restricted_picks(ws)
        metrics = find_key_metrics(ws)
        return positions, restricted, metrics


    # ------------------------
    # Plan JSON parsing
    # ------------------------
    def load_plan_json_from_uploaded(uploaded) -> Dict:
        raw_bytes = uploaded.getvalue() if hasattr(uploaded, "getvalue") else uploaded.read()
        raw = raw_bytes.decode("utf-8")
        return json.loads(raw)


    def load_plan_json_from_text(text: str) -> Dict:
        text = (text or "").strip()
        if not text:
            return {}
        return json.loads(text)


    def load_plan_json_from_path(path: str) -> Dict:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)


    def extract_plan_by_ticker(plan: Dict) -> Dict[str, Dict]:
        out: Dict[str, Dict] = {}
        for item in plan.get("positions", []) or []:
            t = str(item.get("ticker", "")).upper().strip()
            if not t:
                continue
            out[t] = item
        return out


    # ------------------------
    # Prices (yfinance or upload)
    # ------------------------

    def fetch_prices_yf(tickers: List[str], period: str, interval: str) -> pd.DataFrame:
        """Fetch prices from yfinance and normalize to long format.

        Output columns
        --------------
        - Date
        - Ticker
        - Close
        - Volume (optional; present when yfinance provides it)

        Notes
        -----
        - LIVE only (requires yfinance).
        - Volume is used for *advisory* liquidity checks; it does not change protocol logic.
        """
        if yf is None:
            raise RuntimeError("yfinance is not available. Install dependencies or use offline price upload.")

        df = yf.download(
            tickers=tickers,
            period=period,
            interval=interval,
            auto_adjust=True,
            progress=False,
            group_by="ticker",
        )

        if df is None or len(df) == 0:
            raise RuntimeError("No price data returned. Check tickers/period/interval.")

        def _extract_field_multi(field: str) -> Optional[pd.DataFrame]:
            if not isinstance(df.columns, pd.MultiIndex):
                return None
            # Try exact match in either level
            for lvl in (0, 1):
                lv = df.columns.get_level_values(lvl).astype(str)
                if field in set(lv):
                    return df.xs(field, axis=1, level=lvl) if lvl == 1 else df[field]

            # Case-insensitive fallback
            want = field.lower()
            for lvl in (0, 1):
                uniq = [str(x) for x in df.columns.get_level_values(lvl).unique()]
                mapping = {u.lower(): u for u in uniq}
                if want in mapping:
                    key = mapping[want]
                    return df.xs(key, axis=1, level=lvl) if lvl == 1 else df[key]
            return None

        # Normalize into long format: Date, Ticker, Close (+ optional Volume)
        if isinstance(df.columns, pd.MultiIndex):
            close = _extract_field_multi("Close")
            if close is None:
                close = _extract_field_multi("Adj Close")
            vol = _extract_field_multi("Volume")

            if close is None:
                raise RuntimeError("Could not locate a Close column in yfinance output.")

            close = close.copy()
            close.index = pd.to_datetime(close.index)

            tmp = close.reset_index()
            idx_col = tmp.columns[0]  # could be Date / Datetime / index
            tmp = tmp.rename(columns={idx_col: "Date"})

            long_close = tmp.melt(id_vars=["Date"], var_name="Ticker", value_name="Close")

            if vol is not None:
                vol = vol.copy()
                vol.index = pd.to_datetime(vol.index)
                tmpv = vol.reset_index()
                idx_col2 = tmpv.columns[0]
                tmpv = tmpv.rename(columns={idx_col2: "Date"})
                long_vol = tmpv.melt(id_vars=["Date"], var_name="Ticker", value_name="Volume")

                long = long_close.merge(long_vol, on=["Date", "Ticker"], how="left")
            else:
                long = long_close

            long["Ticker"] = long["Ticker"].astype(str).str.upper()
            long = long.dropna(subset=["Close"])
            return long

        # Single ticker: columns are typically OHLCV
        if "Close" in df.columns:
            close_series = df["Close"]
        elif "Adj Close" in df.columns:
            close_series = df["Adj Close"]
        else:
            close_series = df[df.columns[0]]

        long = pd.DataFrame({"Date": pd.to_datetime(df.index), "Ticker": tickers[0], "Close": close_series.values})

        if "Volume" in df.columns:
            try:
                long["Volume"] = pd.to_numeric(df["Volume"].values, errors="coerce")
            except Exception:
                long["Volume"] = df["Volume"].values

        long["Ticker"] = long["Ticker"].astype(str).str.upper()
        long = long.dropna(subset=["Close"])
        return long


    def fetch_prices_yf_throttled(tickers: List[str], period: str, interval: str, ttl_s: int) -> pd.DataFrame:
        """Session-state cache wrapper to avoid re-hitting yfinance on every Streamlit rerun."""
        ttl_s = max(5, int(ttl_s))
        key = ("|".join(sorted([str(t).upper() for t in tickers])), str(period), str(interval))

        cache = st.session_state.get("_price_cache", {})
        cached = cache.get(key)

        now_ts = pytime.time()
        if cached and (now_ts - cached.get("ts", 0) < ttl_s):
            return cached["df"]

        df = fetch_prices_yf(tickers, period=period, interval=interval)
        cache[key] = {"ts": now_ts, "df": df}
        st.session_state["_price_cache"] = cache
        return df



    def compute_returns(price_long: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
        wide = price_long.pivot_table(index="Date", columns="Ticker", values="Close", aggfunc="last").sort_index()
        rets = wide.pct_change().dropna(how="all")
        return wide, rets


    def rolling_corr(a: pd.Series, b: pd.Series, window: int) -> float:
        x = pd.concat([a, b], axis=1).dropna()
        if len(x) < window + 1:
            return np.nan
        return x.iloc[-window:].corr().iloc[0, 1]


    def rolling_beta(asset: pd.Series, spy: pd.Series, window: int) -> float:
        x = pd.concat([asset, spy], axis=1).dropna()
        if len(x) < window + 1:
            return np.nan
        sub = x.iloc[-window:]
        # Use consistent *sample* covariance/variance (ddof=1) so beta matches the OLS slope intuition.
        cov = sub.iloc[:, 0].cov(sub.iloc[:, 1])
        var = sub.iloc[:, 1].var()
        if var == 0:
            return np.nan
        return cov / var


    def regime_heuristic(spy_close: pd.Series) -> str:
        """Simple MA crossover heuristic (context only; not a replacement for St0ckOS regime read)."""
        s = spy_close.dropna()
        if len(s) < 60:
            return "Unknown (insufficient data)"
        ma20 = s.rolling(20).mean().iloc[-1]
        ma50 = s.rolling(50).mean().iloc[-1]
        last = s.iloc[-1]
        if last > ma50 and ma20 > ma50:
            return "Risk-On Trend (heuristic)"
        if last < ma50 and ma20 < ma50:
            return "Risk-Off / Defensive (heuristic)"
        return "Chop / Range (heuristic)"


    # ------------------------
    # Views
    # ------------------------
    def build_positions_view(
        positions_open: pd.DataFrame,
        plan_by_ticker: Dict[str, Dict],
        latest_prices: Dict[str, float],
        spy_returns: pd.Series,
        all_returns: pd.DataFrame,
        corr_window: int = 20,
        beta_window: int = 60,
    ) -> pd.DataFrame:
        # Delegate to the canonical view builder to avoid drift.
        from .views import build_positions_view as _build_positions_view
        return _build_positions_view(
            positions_open=positions_open,
            plan_by_ticker=plan_by_ticker,
            latest_prices=latest_prices,
            spy_returns=spy_returns,
            all_returns=all_returns,
            corr_window=corr_window,
            beta_window=beta_window,
        )

    def build_alerts(pos_view: pd.DataFrame, near_pct: float = 0.5, near_tp_pct: Optional[float] = None) -> pd.DataFrame:
        # Delegate to the canonical alerts builder to avoid drift.
        from .views import build_alerts as _build_alerts
        return _build_alerts(pos_view=pos_view, near_pct=near_pct, near_tp_pct=near_tp_pct)

    def _parse_first_float(text: str) -> Optional[float]:
        """Best-effort: extract the first float from a string (e.g., 'Entry L1 @ 123.45')."""
        try:
            if text is None:
                return None
            m = re.search(r"(-?\d+(?:\.\d+)?)", str(text))
            if not m:
                return None
            return float(m.group(1))
        except Exception:
            return None


    def _infer_trigger_type(trigger_text: str) -> str:
        """Map freeform trigger text → cockpit-compatible Trigger Ping type."""
        s = str(trigger_text or "").upper()
        # Order matters (more specific first)
        if "ENTRY L2" in s:
            return "Entry L2"
        if "ENTRY L1" in s:
            return "Entry L1"
        if "TP2" in s:
            return "TP2"
        if "TP1" in s:
            return "TP1"
        if "INVALID" in s or "STOP" in s:
            return "Invalidation"
        return "Entry L1"


    def build_watchlist_view(
        watchlist_items: List[Dict],
        latest_prices: Dict[str, float],
        open_tickers: List[str],
        restricted_picks: Optional[List[str]] = None,
        near_pct: float = 0.75,
    ) -> pd.DataFrame:
        """Normalize watchlist items and compute proximity to numeric trigger levels (if present)."""
        restricted_set = set([str(x).upper().strip() for x in (restricted_picks or []) if str(x).strip()])

        rows = []
        for item in (watchlist_items or []):
            t = str(item.get("ticker", "") or "").upper().strip()
            if not t:
                continue

            trigger = str(item.get("trigger", "") or "").strip()
            action = str(item.get("action", "") or "").strip()

            # Optional structured fields (recommended in Protocol v2.2)
            trigger_type = str(item.get("trigger_type", "") or "").strip() or _infer_trigger_type(trigger)

            # Prefer explicit numeric levels; fall back to parsing text
            lvl = (
                _safe_float(item.get("trigger_px"))
                or (_safe_float(item.get("entry_l2")) if trigger_type == "Entry L2" else None)
                or (_safe_float(item.get("entry_l1")) if trigger_type == "Entry L1" else None)
                or _safe_float(item.get("entry_l1"))
                or _safe_float(item.get("entry_l2"))
                or _parse_first_float(trigger)
            )

            px = latest_prices.get(t)

            dist_pct = None
            side = None
            if (px is not None) and (lvl is not None) and (lvl != 0):
                dist_pct = abs(px / lvl - 1.0) * 100.0
                side = "Above" if px >= lvl else "Below"

            actionable = bool((dist_pct is not None) and (dist_pct <= float(near_pct)))

            bucket = "OPEN" if t in set([str(x).upper().strip() for x in (open_tickers or [])]) else "CANDIDATE"
            is_restricted = t in restricted_set

            rows.append(
                {
                    "Bucket": bucket,
                    "Ticker": t,
                    "Price": px,
                    "Trigger Type": trigger_type,
                    "Trigger Px": lvl,
                    "Distance %": dist_pct,
                    "Side": side,
                    "Trigger": trigger,
                    "Action": action,
                    "Actionable": actionable,
                    "Restricted?": "YES" if is_restricted else "NO",
                }
            )

        if not rows:
            return pd.DataFrame(columns=["Bucket", "Ticker", "Price", "Trigger Type", "Trigger Px", "Distance %", "Side", "Trigger", "Action", "Actionable", "Restricted?"])

        df = pd.DataFrame(rows)

        # Sort: actionable first, then closest
        df["__a"] = df["Actionable"].astype(int) * -1
        df["__d"] = df["Distance %"].fillna(9999.0)
        df = df.sort_values(["__a", "__d", "Ticker"]).drop(columns=["__a", "__d"])
        return df


    # ------------------------
    # Prompt generator (must match Command Templates v3.3 PATCHED)
    # ------------------------
    def _now_str() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


    def _time_line(time_mode: str) -> str:
        # Templates: "Time: AUTO (optional)"
        if (time_mode or "").startswith("AUTO"):
            return "Time: AUTO (optional)"
        return f"Time: {_now_str()}"


    def make_trigger_ping(
        ticker: str,
        triggered: str,
        account_mode: str,
        dashboard_mode: str,
        time_mode: str,
        current_price: Optional[float] = None,
        trigger_px: Optional[float] = None,
        tier: Optional[str] = None,
        wl_priority: Optional[int] = None,
        size: str = "",
        context: str = "",
        risk_posture: str = "AUTO",
        preference: str = "AUTO",
        latency_mode: str = "AUTO",
        quote_scope: str = "AUTO",
    ) -> str:
        px_str = f"{current_price:.2f}" if isinstance(current_price, (int, float, np.number)) else ""
        size_str = str(size or "").strip()
        trig_str = f"{trigger_px:.2f}" if isinstance(trigger_px, (int, float, np.number)) else ""
        ctx_str = str(context or "").strip()
        tier_str = str(tier or "").strip()
        pri_str = ""
        if wl_priority is not None:
            try:
                pri_str = str(int(wl_priority))
            except Exception:
                pri_str = str(wl_priority)
        return "\n".join(
            [
                "[TRIGGER PING]",
                _time_line(time_mode),
                f"Account: {account_mode}",
                f"Dashboard Mode: {dashboard_mode}",
                f"Risk posture: {risk_posture}",
                f"Preference: {preference}",
                f"Latency Mode: {latency_mode}",
                f"Quote Scope: {quote_scope}",
                f"Ticker: {ticker}",
                f"Triggered: {triggered}",
                f"Tier: {tier_str}",
                f"WL Priority: {pri_str}",
                f"Size: {size_str}",
                f"Current Price: {px_str}",
                f"Trigger Px: {trig_str}",
                f"Context: {ctx_str}",
                "Now what?",
            ]
        )

    def make_pause_ping(
        ticker: str,
        current_price: Optional[float],
        intent: str,
        reason: str,
        what_seeing: str,
        question: str,
        account_mode: str,
        dashboard_mode: str,
        time_mode: str,
        size: str = "",
        risk_posture: str = "AUTO",
        preference: str = "AUTO",
        latency_mode: str = "AUTO",
        quote_scope: str = "AUTO",
    ) -> str:
        px_str = f"{current_price:.2f}" if isinstance(current_price, (int, float, np.number)) else ""
        size_str = str(size or "").strip()
        return "\n".join(
            [
                "[PAUSE PING]",
                _time_line(time_mode),
                f"Account: {account_mode}",
                f"Dashboard Mode: {dashboard_mode}",
                f"Risk posture: {risk_posture}",
                f"Preference: {preference}",
                f"Latency Mode: {latency_mode}",
                f"Quote Scope: {quote_scope}",
                f"Ticker: {ticker}",
                f"Current Price: {px_str}",
                f"Size: {size_str}",
                f"I am about to: {intent}",
                f"Reason (1 line): {reason}",
                f"What I’m seeing: {what_seeing}",
                f"Question: {question}",
            ]
        )


    def make_delta_ping_skeleton(account_mode: str, dashboard_mode: str, time_mode: str) -> str:
        # Patched v1.5 template uses "Time: AUTO (optional)" by default.
        time_line = _time_line(time_mode)
        return "\n".join(
            [
                "[DELTA PING]",
                time_line,
                f"Account: {account_mode}",
                f"Dashboard Mode: {dashboard_mode}",
                "",
                "Risk posture: AUTO / Aggressive / Normal / Defensive",
                "Preference: AUTO / Momentum / Mean-reversion / Mixed",
                "Latency Mode: AUTO (default FAST for pings) / FAST / STANDARD / DEEP",
                "Quote Scope: AUTO (default MINIMAL for pings) / MINIMAL / FULL",
                "",
                "Workbook updated: Yes / No",
                "Executed:",
                "- SOLD: {ticker} {shares or %} @ {price} (reason: TP / stop / discretion)",
                "- BOUGHT: {ticker} {shares or %} @ {price}",
                "Cash now: {optional}",
                "Need new plan? {yes/no}",
            ]
        )


    def make_trigger_ping_skeleton(account_mode: str, dashboard_mode: str, time_mode: str) -> str:
        return "\n".join(
            [
                "[TRIGGER PING]",
                _time_line(time_mode),
                f"Account: {account_mode}",
                f"Dashboard Mode: {dashboard_mode}",
                "",
                "Risk posture: AUTO / Aggressive / Normal / Defensive",
                "Preference: AUTO / Momentum / Mean-reversion / Mixed",
                "Latency Mode: AUTO (default FAST for pings) / FAST / STANDARD / DEEP",
                "Quote Scope: AUTO (default MINIMAL for pings) / MINIMAL / FULL",
                "",
                "Ticker: {ticker}",
                "Triggered: Entry L1 / Entry L2 / TP1 / TP2 / Invalidation",
                "Tier: {optional PRIMARY / RESERVE}",
                "WL Priority: {optional int (1=highest)}",
                "Size: {optional (planned alloc / shares)}",
                "Current Price: {optional}",
                "Trigger Px: {optional}",
                "Context: {optional (1 line)}",
                "Now what?",
            ]
        )


    def make_pause_ping_skeleton(account_mode: str, dashboard_mode: str, time_mode: str) -> str:
        return "\n".join(
            [
                "[PAUSE PING]",
                _time_line(time_mode),
                f"Account: {account_mode}",
                f"Dashboard Mode: {dashboard_mode}",
                "",
                "Risk posture: AUTO / Aggressive / Normal / Defensive",
                "Preference: AUTO / Momentum / Mean-reversion / Mixed",
                "Latency Mode: AUTO (default FAST for pings) / FAST / STANDARD / DEEP",
                "Quote Scope: AUTO (default MINIMAL for pings) / MINIMAL / FULL",
                "",
                "Ticker: {ticker}",
                "Current Price: {optional}",
                "Size: {optional (planned alloc / shares)}",
                "I am about to: BUY / ADD / TRIM / EXIT / HOLD",
                "Reason (1 line): {1 line}",
                "What I’m seeing: {breakdown / reclaim / chop / spike}",
                "Question: Proceed or stand down?",
            ]
        )


    def make_redeploy_ping_skeleton(
        cash_to_deploy: Optional[float],
        open_tickers: List[str],
        restricted_picks: List[str],
        account_mode: str,
        dashboard_mode: str,
        time_mode: str,
    ) -> str:
        cash_str = f"{cash_to_deploy:.2f}" if isinstance(cash_to_deploy, (int, float, np.number)) else "{amount}"
        open_str = ", ".join([str(t).upper().strip() for t in (open_tickers or []) if str(t).strip()]) or "see workbook"
        # Keep restricted compact; cockpit already shows the full list elsewhere.
        restricted_str = ", ".join([str(t).upper().strip() for t in (restricted_picks or []) if str(t).strip()][:25]) or "see workbook"
        return "\n".join(
            [
                "[REDEPLOY PING]",
                _time_line(time_mode),
                f"Account: {account_mode}",
                f"Dashboard Mode: {dashboard_mode}",
                f"Cash to deploy: {cash_str}",
                "Why cash is available: {took profit / stopped out / rotation}",
                f"Open positions (tickers): {open_str}",
                f"Restricted picks: {restricted_str}",
                "Hold horizon: 1–10 trading days (max 2 weeks)",
                "",
                "Risk posture: AUTO / Aggressive / Normal / Defensive",
                "Preference: AUTO / Momentum / Mean-reversion / Mixed",
                "Latency Mode: AUTO / FAST / STANDARD / DEEP",
                "Quote Scope: AUTO / MINIMAL / FULL",
                "",
                "Need: Propose replacement tickers + entries/exits + allocation logic",
            ]
        )


    def make_funding_ping_skeleton(
        account_mode: str,
        dashboard_mode: str,
        time_mode: str,
    ) -> str:
        return "\n".join(
            [
                "[FUNDING PING]",
                _time_line(time_mode),
                f"Account: {account_mode}  # Production recommended",
                f"Dashboard Mode: {dashboard_mode}",
                "New cash available: {amount}",
                "Deploy preference: Gradual / Full deploy",
                "",
                "Risk posture: AUTO / Aggressive / Normal / Defensive",
                "Preference: AUTO / Momentum / Mean-reversion / Mixed",
                "Latency Mode: AUTO / FAST / STANDARD / DEEP",
                "Quote Scope: AUTO / MINIMAL / FULL",
                "",
                "Restricted picks: {see workbook / paste list}",
                "Need: Initial allocation plan + entry logic + risk caps",
            ]
        )


    def make_start_of_day_block(account_mode: str, dashboard_mode: str, benchmark: str) -> str:
        # Mirrors the patched Command Templates v3.3 [START OF DAY] block (AUTO defaults, LIVE mode default).
        return "\n".join(
            [
                f"[TRADING OS {TRADING_OS_TEMPLATE_VERSION} — START OF DAY]",
                "Checksum: Enforce Execution-First schema. No drift.",
                "",
                "Timestamp: AUTO (omit/leave AUTO — St0ckOS stamps at execution)",
                "",
                "Workbook: {attached} | Tab: AUTO (latest Week #; override if needed)",
                "",
                f"Account Mode: {account_mode}",
                f"Dashboard Mode: {dashboard_mode}",
                f"Benchmark: {benchmark} (default)",
                "",
                "Deployable Cash Today: AUTO (read from workbook; if blank, treat Cash available now as deployable)",
                "",
                "Risk posture: AUTO (default Aggressive; may tighten in Risk-Off) / Aggressive / Normal / Defensive",
                "Preference: AUTO (default Mixed; may tilt by regime) / Momentum / Mean-reversion / Mixed",
                "",
                "Risk Limits: AUTO (Protocol defaults) | Max position % {optional override} | Max daily drawdown % {optional override}",
                "",
                "Latency Mode: AUTO (Start-of-Day=STANDARD; Pings=FAST) / FAST / STANDARD / DEEP",
                "Quote Scope: AUTO (Start-of-Day=FULL; Pings=MINIMAL) / MINIMAL / FULL",
                "",
                "Objective: Maximize 1-day to 2-week profit under high-risk posture (no long-term bias).",
                "",
                "Execution reality: I can act quickly but not true scalping. Prefer clean entries + decisive exits.",
                "",
                "Data reality (default = LIVE):",
                "- LIVE: Pull latest market quotes for required tickers at plan time (see Quote Scope).",
                "- I am providing current prices / chart context in this message, OR",
                "- OFFLINE: Use entry-anchored derived defaults + conditional triggers (no pretending to know live levels)",
                "",
                "Non-negotiables / Constraints:",
                "- Restricted picks: auto-read from sheet",
                "- Max hold time: 2 weeks",
                "- I will execute your plan as-is unless there’s a practical blocker.",
                "",
                "What changed since last plan:",
                "- Trades executed since last update: none",
                "- Cash available now: {optional (alias for Deployable Cash Today if that line is AUTO/blank)}",
                "- Anything time-sensitive: {optional}",
                "",
                "TASK:",
                "1) Read open positions from the Week tab trade table (Status = Open) and capture their current context:",
                "   - ticker, entry price, shares, and any notes",
                "2) Produce an executable plan for TODAY:",
                "   - Keep / Trim / Exit actions on every open position",
                "   - If reinvestment needed, propose replacements (with sizing logic)",
                "   - Define entry bands + profit-taking rules + hard invalidation / exit",
                "3) Provide “why” with original thinking (not headlines).",
                "4) If Dashboard Mode = ON, include PLAN_PACKET_JSON at the end of Section 5 (WATCHLIST + TRIGGERS).",
            ]
        )


    # =========================================================
    # =========================================================

    # =========================================================
    # v3.3 modular core (separation of concerns)
    # Minimal-risk migration:
    # - Keep legacy implementations above for rollback.
    # - Route runtime calls through package modules if present.
    # =========================================================
    # Fail-fast policy (v7.x):
    # - Default: stop if modular-core imports fail (prevents silent drift).
    # - Emergency override (NOT recommended): set ALLOW_LEGACY_FALLBACK=1 to run legacy view-only mode.
    _ALLOW_LEGACY_FALLBACK = str(os.getenv("ALLOW_LEGACY_FALLBACK", "")).strip().lower() in ("1", "true", "yes")
    # Back-compat: keep STRICT_MODULAR_CORE; if enabled, ALWAYS stop even if legacy fallback is allowed.
    _STRICT_MODULAR_CORE = str(os.getenv("STRICT_MODULAR_CORE", "")).strip().lower() in ("1", "true", "yes")
    _MODULAR_CORE_OK = False
    _MODULAR_CORE_IMPORT_ERROR = None
    try:
        from stockos_cockpit.positions import normalize_positions_df
        from stockos_cockpit.workbook_io import (
            load_workbook_cached_from_upload,
            load_workbook_cached_from_path,
            load_positions_from_workbook,
            validate_workbook_integrity,
        )
        from stockos_cockpit.plan_io import (
            load_plan_json_from_uploaded,
            load_plan_json_from_text,
            load_plan_json_from_path,
            extract_plan_by_ticker,
        )
        from stockos_cockpit.prices import (
            fetch_prices_yf,
            fetch_prices_yf_throttled,
            fetch_prices_auto_throttled,
            compute_returns,
        )
        from stockos_cockpit.analytics import rolling_corr, rolling_beta, regime_heuristic
        from stockos_cockpit.views import build_positions_view, build_alerts, build_watchlist_view
        from stockos_cockpit.near_scoring import DEFAULT_NEAR_STOP_PCT, DEFAULT_NEAR_TRIGGER_PCT
        from stockos_cockpit.pings import (
            make_trigger_ping,
            make_pause_ping,
            make_delta_ping_skeleton,
            make_trigger_ping_skeleton,
            make_pause_ping_skeleton,
            make_redeploy_ping_skeleton,
            make_funding_ping_skeleton,
            make_start_of_day_block,
        )
        from stockos_cockpit.data_health import compute_data_health
        from stockos_cockpit.regime_pack import compute_regime_context_pack
        from stockos_cockpit.behavior_matrix import build_behavior_matrix
        from stockos_cockpit.schema_map import schema_table as cockpit_schema_table, validate_plan_packet, PLAN_TOP_LEVEL_KEYS
        from stockos_cockpit.registry import default_context_pack_tickers
        from stockos_cockpit.alignment import build_level_alignment_report, summarize_alignment
        from stockos_cockpit.ui_components import bubble, kv_card, code_with_copy

        _MODULAR_CORE_OK = True
    except Exception as e:
        # Legacy fallback is available only when ALLOW_LEGACY_FALLBACK=1 (drift-prone).
        _MODULAR_CORE_OK = False
        try:
            _MODULAR_CORE_IMPORT_ERROR = f"{type(e).__name__}: {e}"
        except Exception:
            _MODULAR_CORE_IMPORT_ERROR = "Unknown import error"


    if (not _MODULAR_CORE_OK) and (_STRICT_MODULAR_CORE or (not _ALLOW_LEGACY_FALLBACK)):
        st.error(
            "P0 — Modular-core imports failed. This build is fail-fast to prevent legacy drift.\n\n"
            f"Import error: {_MODULAR_CORE_IMPORT_ERROR}\n\n"
            "Fix: run from the bundle root (so `stockos_cockpit/` is importable) and install dependencies.\n"
            "Emergency override (drift-prone): set ALLOW_LEGACY_FALLBACK=1."
        )
        st.stop()


    if (not _MODULAR_CORE_OK) and _ALLOW_LEGACY_FALLBACK:
        # Minimal UI fallbacks (keep cockpit usable even if package imports fail).
        def bubble(title: str, body: str, tone: str = "info") -> None:  # type: ignore
            try:
                st.info(f"{title} — {body}")
            except Exception:
                pass

        def kv_card(title: str, kv: dict, footer: str | None = None) -> None:  # type: ignore
            try:
                lines = [f"{k}: {v}" for k, v in (kv or {}).items()]
                if footer:
                    lines.append(str(footer))
                st.info(title + "\n" + "\n".join(lines))
            except Exception:
                pass

        def copy_button(text: str, label: str = "Copy", key: str | None = None) -> None:  # type: ignore
            try:
                st.caption("Copy button unavailable (UI components import failed). Copy manually from the code block.")
            except Exception:
                pass

        def code_with_copy(text: str, *, label: str = "Copy", key: str | None = None, language: str = "text") -> None:  # type: ignore
            try:
                st.code(str(text or ""), language=language)
            except Exception:
                pass



        def build_behavior_matrix(regime_label: str, posture_label: str):  # type: ignore
            try:
                return pd.DataFrame([])
            except Exception:
                return None

        def cockpit_schema_table():  # type: ignore
            try:
                return pd.DataFrame([])
            except Exception:
                return None

        def validate_plan_packet(plan):  # type: ignore
            return "WARN", ["Plan schema validation unavailable (core import failed)."]

        def default_context_pack_tickers(include_sectors: bool = False):  # type: ignore
            return [DEFAULT_BENCHMARK]

        def compute_regime_context_pack(*args, **kwargs):  # type: ignore
            raise RuntimeError("Regime Context Pack unavailable (core import failed).")

    # UI (Sidebar)
    # =========================================================
    st.title(f"St0ckOS Cockpit ({PROTOCOL_VERSION})")
    st.caption(
        f"cockpit build: {COCKPIT_VERSION} • UI refresh: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (local) • see Data Health for quote freshness"
    )

    # Explicit drift surface: if modular core failed to import, we are running legacy fallbacks.
    if (not _MODULAR_CORE_OK) and _ALLOW_LEGACY_FALLBACK:
        st.warning(
            "⚠️ Legacy fallback mode (ALLOW_LEGACY_FALLBACK=1): modular core imports failed. "
            "Cockpit is running with legacy in-file implementations (safe to VIEW, but drift-prone). "
            "Run `python -m stockos_cockpit.qa_consistency --root .` and reinstall/repair the bundle to restore modular core."
        )
        if _MODULAR_CORE_IMPORT_ERROR:
            with st.expander("Modular core import error (debug)"):
                st.code(str(_MODULAR_CORE_IMPORT_ERROR))


    saved_settings = _load_saved_settings()
    # -------------------------
    # v2.2 — first-run safety defaults
    # -------------------------
    # Streamlit tabs *usually* execute all tab bodies, but we never want runtime
    # variables to be undefined on a clean import (e.g., workbook loaded, plan not
    # yet uploaded). These defaults are overwritten by sidebar widgets when those
    # blocks run.
    fallback_account = str(saved_settings.get("fallback_account", "Production"))
    dashboard_mode = str(saved_settings.get("dashboard_mode", "ON"))
    time_mode = str(saved_settings.get("time_mode", "AUTO (optional)"))

    _default_near_stop = float(DEFAULT_NEAR_STOP_PCT) if 'DEFAULT_NEAR_STOP_PCT' in locals() else 0.50
    _default_near_trigger = float(DEFAULT_NEAR_TRIGGER_PCT) if 'DEFAULT_NEAR_TRIGGER_PCT' in locals() else 0.75
    near_pct = float(saved_settings.get("near_pct", _default_near_stop))
    wl_near_pct = float(saved_settings.get("wl_near_pct", _default_near_trigger))

    exec_layout = str(saved_settings.get("exec_layout", "Panels (side-by-side)"))
    show_spy_chart = bool(saved_settings.get("show_spy_chart", True))
    advanced_layer = bool(saved_settings.get("advanced_layer", False))
    regime_pack_on = bool(saved_settings.get("regime_pack_on", True))
    regime_pack_include_sectors = bool(saved_settings.get("regime_pack_include_sectors", False))

    show_position_cards = bool(saved_settings.get("show_position_cards", True))
    cards_per_row = int(saved_settings.get("cards_per_row", 4))
    focus_non_ok = bool(saved_settings.get("focus_non_ok", False))

    # v3.3 — UI fidelity toggles (display-only; no state impact)
    flash_changes = bool(saved_settings.get("flash_changes", True))
    alerts_card_view = bool(saved_settings.get("alerts_card_view", False))
    queue_sparklines = bool(saved_settings.get("queue_sparklines", False))

    # Ensure stable defaults even if some sidebar tabs don't execute (older Streamlit quirks)
    try:
        st.session_state.setdefault('flash_changes', flash_changes)
        st.session_state.setdefault('alerts_card_view', alerts_card_view)
        st.session_state.setdefault('queue_sparklines', queue_sparklines)
    except Exception:
        pass



    with st.sidebar:
        st.header("Cockpit Controls")
        st.caption("Read-only cockpit: alerts + visualization + ping generator.")

        render_glossary_popover(key_prefix="sidebar")

        tab_data, tab_display, tab_pings = st.tabs(["📥 Data", "🎛 Display", "⚡ Pings"])

        # =========================
        # TAB: DATA
        # =========================
        with tab_data:
            # ---------- Persistence ----------
            st.subheader("Persistence")
            persist_enabled = st.toggle(
                "Remember last workbook/plan on this machine",
                value=bool(saved_settings.get("persist_enabled", True)),
                help=f"Stores files under: {PERSIST_DIR}. Use 'Clear saved state' to remove.",
            )
            _save_settings_patch({"persist_enabled": persist_enabled})

            if persist_enabled:
                st.caption(
                    f"Plan vault (recovery): {PERSIST_PLAN_VAULT_DIR} "
                    f"(keeps last {PERSIST_PLAN_VAULT_KEEP} plan snapshots; clearing saved state does NOT delete the vault)."
                )

                cols = st.columns([1, 1])
                with cols[0]:
                    confirm_clear = st.checkbox(
                        "Confirm delete last saved workbook/plan/settings (disk)",
                        value=False,
                        key="confirm_clear_saved_state",
                    )
                    if st.button("Clear saved state", use_container_width=True, disabled=not confirm_clear):
                        _persist_clear_all()
                        st.success("Cleared last saved workbook/plan/settings. (Plan vault history retained.)")
                        st.rerun()
                with cols[1]:
                    st.caption("Best for single-user local. Disable for multi-user deployments.")

                with st.expander("Plan Vault (recovery)", expanded=False):
                    vault_items = _vault_list_plans(limit=int(PERSIST_PLAN_VAULT_KEEP))
                    if not vault_items:
                        st.caption(
                            "No plan snapshots saved yet. Snapshots are added automatically when you upload/paste a plan.json "
                            "(and persistence is enabled)."
                        )
                    else:
                        labels = [x.get("label", x.get("filename", "")) for x in vault_items]
                        sel_label = st.selectbox("Select a snapshot", options=labels, index=0, key="vault_select_snapshot")
                        sel_path = None
                        for x in vault_items:
                            if x.get("label") == sel_label or x.get("filename") == sel_label:
                                sel_path = x.get("path")
                                break
                        st.code(sel_path or "", language="text")

                        cols2 = st.columns([1, 1])
                        with cols2[0]:
                            if st.button("Restore snapshot to 'Use last saved'", use_container_width=True, key="vault_restore_snapshot"):
                                try:
                                    plan_v = _persist_read_json(sel_path) if sel_path else {}
                                    if isinstance(plan_v, dict) and plan_v:
                                        _persist_write_json(PERSIST_PLAN_PATH, plan_v)
                                        st.success("Restored snapshot. It is now the 'last saved' plan.")
                                        st.rerun()
                                    else:
                                        st.warning("Snapshot was empty or unreadable.")
                                except Exception as e:
                                    st.error(f"Could not restore snapshot: {e}")
                        with cols2[1]:
                            confirm_vault_clear = st.checkbox(
                                "Confirm clear plan vault history",
                                value=False,
                                key="confirm_clear_plan_vault",
                            )
                            if st.button(
                                "Clear plan vault",
                                use_container_width=True,
                                disabled=not confirm_vault_clear,
                                key="vault_clear_all",
                            ):
                                _vault_clear_all()
                                st.success("Cleared plan vault.")
                                st.rerun()

            # -------- Positions source --------
            st.divider()
            st.subheader("Positions")
            st.caption("Workbook (.xlsx) is the single source of truth. Upload the workbook to begin.")

            # v3.3: track data sources for health/freshness indicators
            workbook_source_label = "Workbook (.xlsx)"
            workbook_path_used: Optional[str] = None
            plan_source_label: str = "N/A"
            plan_path_used: Optional[str] = None
            plan_raw_text: Optional[str] = None

            workbook = None
            selected_sheet = None
            restricted_picks: List[str] = []
            wb_metrics: Dict[str, float] = {}
            raw_wb_bytes: Optional[bytes] = None

            # Default: workbook-backed positions
            positions = None

            wb_mode_opts = []
            if persist_enabled and _persist_exists(PERSIST_WB_PATH):
                wb_mode_opts.append("Use last saved")
            wb_mode_opts += ["Upload .xlsx", "Local file path"]
            wb_mode = st.radio("Workbook source", options=wb_mode_opts, index=0)

            # v2.2: for data-health indicators
            workbook_source_label = wb_mode
            if wb_mode == "Use last saved":
                workbook_path_used = PERSIST_WB_PATH
            else:
                workbook_path_used = None

            if wb_mode == "Use last saved":
                try:
                    raw_wb_bytes = _persist_read_bytes(PERSIST_WB_PATH)
                    workbook = _workbook_from_bytes(raw_wb_bytes)
                except Exception as e:
                    st.error(f"Saved workbook load failed: {e}")
                    workbook = None
            elif wb_mode.startswith("Upload"):
                wb_file = st.file_uploader("Upload workbook (.xlsx)", type=["xlsx"])
                if wb_file is not None:
                    try:
                        workbook, raw_wb_bytes = load_workbook_cached_from_upload(wb_file)
                        if persist_enabled and raw_wb_bytes is not None:
                            _persist_write_bytes(PERSIST_WB_PATH, raw_wb_bytes)
                    except Exception as e:
                        st.error(f"Workbook load failed: {e}")
            else:
                wb_path = st.text_input("Workbook path (local) • see Data Health for quote freshness", value=str(saved_settings.get("wb_path", "")))
                if wb_path.strip():
                    try:
                        workbook = load_workbook_cached_from_path(wb_path.strip())
                        workbook_path_used = wb_path.strip()
                        _save_settings_patch({"wb_path": wb_path.strip()})
                        # Best-effort: also persist a copy of bytes so reopening a tab can still restore.
                        if persist_enabled:
                            try:
                                raw_wb_bytes = open(wb_path.strip(), "rb").read()
                                _persist_write_bytes(PERSIST_WB_PATH, raw_wb_bytes)
                            except Exception:
                                pass
                    except Exception as e:
                        st.error(f"Workbook load failed: {e}")

            if workbook is not None:
                sheetnames = workbook.sheetnames

                # Workbook meta (visual-only; helps prevent loading the wrong environment)
                try:
                    wb_meta_bits: List[str] = []
                    if WORKBOOK_CONFIG and "Config" in workbook.sheetnames:
                        ws_conf = workbook["Config"]
                        wb_v = ws_conf[WORKBOOK_CONFIG.version_cell].value
                        wb_b = ws_conf[WORKBOOK_CONFIG.build_cell].value
                        wb_profile = ws_conf["B12"].value  # optional (v3.4+)
                        if wb_profile:
                            wb_meta_bits.append(f"profile: {wb_profile}")
                            # Guardrail: Production workbook should not ship with sandbox reference ledger rows.
                            try:
                                st.session_state["_wb_profile"] = str(wb_profile).strip()
                                if str(wb_profile).strip().lower().startswith("prod") and "Ledger_Events" in workbook.sheetnames:
                                    ws_led = workbook["Ledger_Events"]
                                    has_rows = False
                                    for r in range(2, min(ws_led.max_row, 200) + 1):
                                        v = ws_led.cell(r, 1).value
                                        if v not in (None, ""):
                                            has_rows = True
                                            break
                                    if has_rows:
                                        st.warning("Workbook profile=Production but Ledger_Events contains rows (likely sandbox reference). Clear Ledger_Events for the production workbook to avoid wrongful state assumptions.")
                            except Exception:
                                pass
                        if wb_v:
                            wb_meta_bits.append(f"version: {wb_v}")
                        if wb_b:
                            wb_meta_bits.append(f"build: {wb_b}")
                    if wb_meta_bits:
                        st.caption("Workbook meta — " + " | ".join(wb_meta_bits))
                except Exception:
                    pass


                def _week_num(name: str) -> int:
                    m = re.search(r"week\s*(\d+)", str(name).lower())
                    return int(m.group(1)) if m else -1

                # Default: last used sheet if it exists; else highest Week #; else last sheet.
                preferred_sheet = saved_settings.get("selected_sheet")
                if preferred_sheet in sheetnames:
                    default_sheet = preferred_sheet
                else:
                    try:
                        default_sheet = sorted(sheetnames, key=_week_num)[-1]
                    except Exception:
                        default_sheet = sheetnames[-1]

                show_all_sheets = st.checkbox(
                    "Show all workbook sheets",
                    value=False,
                    help="Default = only sheets that look like 'Week #'. Turn on if you need to inspect other tabs.",
                )

                sheet_options = sheetnames if show_all_sheets else [s for s in sheetnames if re.match(r"(?i)^week\s*\d+\b", str(s).strip())]
                if not sheet_options:
                    sheet_options = sheetnames

                if default_sheet not in sheet_options:
                    try:
                        default_sheet = sorted(sheet_options, key=_week_num)[-1]
                    except Exception:
                        default_sheet = sheet_options[-1]

                selected_sheet = st.selectbox(
                    "Week tab",
                    options=sheet_options,
                    index=sheet_options.index(default_sheet),
                    help="If your St0ckOS plan uses Tab: AUTO, keep this set to the latest Week tab.",
                )
                _save_settings_patch({"selected_sheet": selected_sheet})

                # Load positions now (best-effort)
                restricted_picks = []
                wb_metrics = {}
                # Pre-flight: workbook integrity checks (best-effort)
                try:
                    from stockos_cockpit.registry import required_named_ranges_for_profile

                    _prof = st.session_state.get("_wb_profile")
                    _req_names = required_named_ranges_for_profile(str(_prof) if _prof is not None else None)
                    wb_warnings = validate_workbook_integrity(workbook, selected_sheet, required_named_ranges=_req_names)
                except Exception:
                    wb_warnings = []

                if wb_warnings:
                    with st.expander("Workbook integrity warnings (pre-flight)", expanded=False):
                        for w in wb_warnings:
                            try:
                                st.warning(w)
                            except Exception:
                                st.write(f"- {w}")

                try:
                    positions, restricted_picks, wb_metrics = load_positions_from_workbook(workbook, selected_sheet)
                except Exception as e:
                    st.error(f"Could not parse positions from '{selected_sheet}': {e}")
                    positions = None
                    restricted_picks = []
                    wb_metrics = {}

                # ---- Workbook Delta (auto-detect executed trades; advisory-only) ----
                try:
                    from datetime import datetime
                    from stockos_cockpit.delta_detector import (
                        compute_trade_table_delta,
                        normalize_account_ns,
                        workbook_identity,
                    )

                    delta_ns = normalize_account_ns(
                        str(st.session_state.get("_wb_profile") or fallback_account or "single")
                    )
                    delta_wb_id = workbook_identity(raw_bytes=raw_wb_bytes, path=workbook_path_used)
                    delta_prefix = f"delta__{delta_ns}"

                    last_id = st.session_state.get(f"{delta_prefix}__wb_id")
                    last_sheet = st.session_state.get(f"{delta_prefix}__sheet")
                    last_df = st.session_state.get(f"{delta_prefix}__df")

                    # Compute delta ONLY when a new workbook is loaded (hash changed) and the sheet matches.
                    if (
                        delta_wb_id
                        and last_id
                        and (delta_wb_id != last_id)
                        and (str(last_sheet or "") == str(selected_sheet or ""))
                        and isinstance(last_df, pd.DataFrame)
                        and isinstance(positions, pd.DataFrame)
                    ):
                        st.session_state[f"{delta_prefix}__last"] = compute_trade_table_delta(last_df, positions)

                    # Update baseline snapshot (only when workbook id or sheet changes)
                    baseline_needs_update = False
                    if delta_wb_id and (not last_id or delta_wb_id != last_id):
                        baseline_needs_update = True
                    if str(last_sheet or "") != str(selected_sheet or ""):
                        baseline_needs_update = True

                    if baseline_needs_update and delta_wb_id and isinstance(positions, pd.DataFrame):
                        st.session_state[f"{delta_prefix}__wb_id"] = delta_wb_id
                        st.session_state[f"{delta_prefix}__sheet"] = str(selected_sheet or "")
                        st.session_state[f"{delta_prefix}__df"] = positions.copy()
                        st.session_state[f"{delta_prefix}__baseline_set_at"] = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
                except Exception:
                    pass

                # Small summary (visual-only)
                if restricted_picks:
                    st.caption(f"Restricted Picks loaded: {len(restricted_picks)}")
                else:
                    st.caption("Restricted Picks: (none found)")

                if wb_metrics:
                    with st.expander("Workbook summary (parsed)"):
                        for k, v in wb_metrics.items():
                            if v is None:
                                continue
                            if k == "Return %":
                                st.write(f"- **{k}:** {v*100:.2f}%")
                            elif k in {"Open Count"}:
                                st.write(f"- **{k}:** {int(v)}")
                            else:
                                st.write(f"- **{k}:** {v:.2f}")
            else:
                positions = None

    # -------- Plan Packet --------
            st.divider()
            st.subheader("Plan Packet (plan.json)")
            st.caption(
                "Plan.json is optional for most intraday ops. "
                "It is required only for watchlist Entry triggers + optional metadata. "
                "Workbook remains authoritative."
            )
            plan_mode_opts = []
            if persist_enabled and _persist_exists(PERSIST_PLAN_PATH):
                plan_mode_opts.append("Use last saved")
            # Recovery option: load from vault snapshots (if any exist)
            if persist_enabled and _vault_list_plans(limit=1):
                plan_mode_opts.append("Restore from vault")
            plan_mode_opts.append("Workbook-only (no plan)")
            plan_mode_opts += ["Upload plan.json", "Paste JSON", "Local plan.json path"]
            plan_mode = st.radio("Load plan from", options=plan_mode_opts, index=0)

            # v2.2: for data-health indicators
            plan_source_label = plan_mode
            if plan_mode == "Use last saved":
                plan_path_used = PERSIST_PLAN_PATH
            else:
                plan_path_used = None

            plan: Dict = {}
            plan_error = None
            if plan_mode.startswith("Workbook-only"):
                plan = {}
            elif plan_mode == "Use last saved":
                try:
                    plan = _persist_read_json(PERSIST_PLAN_PATH) or {}
                    try:
                        plan_raw_text = json.dumps(plan, sort_keys=True)
                    except Exception:
                        plan_raw_text = None
                except Exception as e:
                    plan_error = str(e)
            elif plan_mode.startswith("Restore from vault"):
                vault_items = _vault_list_plans(limit=int(PERSIST_PLAN_VAULT_KEEP))
                if not vault_items:
                    st.info("Plan vault is empty.")
                else:
                    labels = [x.get("label", x.get("filename", "")) for x in vault_items]
                    sel_label = st.selectbox(
                        "Select a plan snapshot",
                        options=labels,
                        index=0,
                        key="plan_vault_snapshot_select",
                    )
                    sel_path = None
                    for x in vault_items:
                        if x.get("label") == sel_label or x.get("filename") == sel_label:
                            sel_path = x.get("path")
                            break
                    try:
                        plan = _persist_read_json(sel_path) if sel_path else {}
                        plan_path_used = sel_path
                        try:
                            plan_raw_text = json.dumps(plan, sort_keys=True)
                        except Exception:
                            plan_raw_text = None
                    except Exception as e:
                        plan_error = str(e)

                    if sel_path and st.button(
                        "Set snapshot as 'Use last saved'",
                        use_container_width=True,
                        key="plan_vault_set_last_saved",
                    ):
                        try:
                            _persist_write_json(PERSIST_PLAN_PATH, plan)
                            st.success("Snapshot set as last saved.")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Could not set last saved: {e}")
            elif plan_mode.startswith("Upload"):
                plan_file = st.file_uploader("Upload plan.json", type=["json"])
                if plan_file is not None:
                    try:
                        try:
                            plan_raw_text = plan_file.getvalue().decode("utf-8")
                        except Exception:
                            plan_raw_text = None
                        plan = load_plan_json_from_uploaded(plan_file)
                        if persist_enabled:
                            _persist_write_json(PERSIST_PLAN_PATH, plan)
                            _vault_save_plan(plan)
                    except Exception as e:
                        plan_error = str(e)
            elif plan_mode.startswith("Paste"):
                plan_text = st.text_area("Paste PLAN_PACKET_JSON (strict JSON)", value="", height=160)
                if plan_text.strip():
                    try:
                        plan_raw_text = plan_text
                        plan = load_plan_json_from_text(plan_text)
                        if persist_enabled:
                            _persist_write_json(PERSIST_PLAN_PATH, plan)
                            _vault_save_plan(plan)
                    except Exception as e:
                        plan_error = str(e)
            else:
                plan_path = st.text_input("plan.json path (local) • see Data Health for quote freshness", value=str(saved_settings.get("plan_path", "")))
                if plan_path.strip():
                    try:
                        plan = load_plan_json_from_path(plan_path.strip())
                        plan_path_used = plan_path.strip()
                        try:
                            plan_raw_text = open(plan_path.strip(), "r", encoding="utf-8").read()
                        except Exception:
                            try:
                                plan_raw_text = json.dumps(plan, sort_keys=True)
                            except Exception:
                                plan_raw_text = None
                        _save_settings_patch({"plan_path": plan_path.strip()})
                        if persist_enabled:
                            _persist_write_json(PERSIST_PLAN_PATH, plan)
                            _vault_save_plan(plan)
                    except Exception as e:
                        plan_error = str(e)

            if plan_error:
                st.warning(f"Plan load error: {plan_error}")

            # Convenience: download the currently loaded plan.json (if any).
            try:
                if isinstance(plan, dict) and plan:
                    _dl = json.dumps(plan, indent=2, sort_keys=True)
                    st.download_button(
                        "Download active plan.json",
                        data=_dl,
                        file_name="plan.json",
                        mime="application/json",
                        key="download_active_plan",
                    )
            except Exception:
                pass

            # --------------------------------------------------------------
            # v9.0.1 — State Commit (Stop/TP/TimeStopDays) helper
            # --------------------------------------------------------------
            # Goal: prevent "plan-only levels" drift by offering a cache-safe workbook patch
            # that fills Week-tab level columns from plan.json (fills blanks; workbook still wins).
            try:
                if workbook is not None and raw_wb_bytes is not None and isinstance(plan, dict) and plan:
                    from io import BytesIO
                    import zipfile
                    from .constants import PROTOCOL_VERSION
                    from .workbook_commit import (
                        _sheet_name_to_xml_path,
                        plan_level_commits,
                        commit_levels_from_plan_bytes,
                    )

                    with zipfile.ZipFile(BytesIO(raw_wb_bytes), "r") as _zin:
                        _sheet_map = _sheet_name_to_xml_path(_zin)

                    _patches, _rep = plan_level_commits(wb=workbook, plan=plan, sheet_map=_sheet_map, default_time_stop_days=10)
                    _need = int(_rep.get("patches_planned") or 0)
                    _blockers = list(_rep.get("tickers_missing_required_levels") or [])
                    _tick_ct = len({p.ticker for p in (_patches or [])})
                    _miss_plan_ct = len(list(_rep.get("tickers_missing_in_plan") or []))

                    if _need > 0:
                        st.info(
                            f"State commit available: {_need} level cells across {_tick_ct} tickers can be committed into the workbook "
                            f"(plan missing for {_miss_plan_ct} open tickers; blockers={len(_blockers)})."
                        )
                        # Persist committed workbook bytes so the download button doesn't disappear on rerun.
                        _commit_ns = re.sub(r"[^a-z0-9]+", "_", str(st.session_state.get("_wb_profile") or "single").strip().lower()) or "single"
                        _commit_bytes_key = f"{_commit_ns}__state_commit_workbook_bytes"
                        _commit_report_key = f"{_commit_ns}__state_commit_report"

                        if st.button(
                            "Generate patched workbook (commit levels)",
                            use_container_width=True,
                            key=f"{_commit_ns}__state_commit_levels_btn",
                        ):
                            _out_bytes, _rep2 = commit_levels_from_plan_bytes(raw_wb_bytes, plan, default_time_stop_days=10)
                            st.session_state[_commit_bytes_key] = _out_bytes
                            st.session_state[_commit_report_key] = _rep2

                        if _commit_bytes_key in st.session_state:
                            _rep2 = st.session_state.get(_commit_report_key) or {}
                            st.download_button(
                                "Download patched workbook (.xlsx)",
                                data=st.session_state[_commit_bytes_key],
                                file_name=f"T1-Workbook-LevelsCommitted-{PROTOCOL_VERSION}.xlsx",
                                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                use_container_width=True,
                                key=f"{_commit_ns}__download_committed_workbook",
                            )
                            try:
                                _b2 = list(_rep2.get("tickers_missing_required_levels") or [])
                                if _b2:
                                    st.warning("Still missing required levels (Stop/TP1) for: " + ", ".join(_b2[:12]) + ("…" if len(_b2) > 12 else ""))
                            except Exception:
                                pass
                    elif _blockers:
                        st.warning("Missing required levels (Stop/TP1) for open positions (in BOTH workbook and plan): " + ", ".join(_blockers[:12]) + ("…" if len(_blockers) > 12 else ""))
            except Exception:
                # Best-effort only; never crash cockpit for this helper.
                pass

            # Plan packet normalization (display-safe; tolerant to minor schema drift)
            raw_wl = []
            try:
                if isinstance(plan, dict):
                    raw_wl = list(plan.get("watchlist") or [])
            except Exception:
                raw_wl = []

            try:
                from stockos_cockpit.plan_views import normalize_plan_packet
                plan_norm = normalize_plan_packet(plan)
            except Exception:
                plan_norm = plan if isinstance(plan, dict) else {}

            # Report: trigger_px repaired from entry levels (common generator omission)
            try:
                repaired = []
                still_bad = []

                raw_by = {}
                for w in (raw_wl or []):
                    if not isinstance(w, dict):
                        continue
                    t = str(w.get("ticker") or "").strip().upper()
                    if not t:
                        continue
                    raw_by[t] = w

                for w in (plan_norm.get("watchlist") or []):
                    if not isinstance(w, dict):
                        continue
                    t = str(w.get("ticker") or "").strip().upper()
                    if not t:
                        continue

                    raw_item = raw_by.get(t, {})

                    raw_trig_ok = _safe_float(raw_item.get("trigger_px")) is not None
                    norm_trig_ok = _safe_float(w.get("trigger_px")) is not None

                    if (not raw_trig_ok) and norm_trig_ok:
                        raw_entry_ok = (
                            _safe_float(raw_item.get("entry_l1") or raw_item.get("entryL1")) is not None
                            or _safe_float(raw_item.get("entry_l2") or raw_item.get("entryL2")) is not None
                        )
                        if raw_entry_ok:
                            repaired.append(t)

                    if not norm_trig_ok:
                        still_bad.append(t)

                if repaired:
                    st.warning(
                        "Plan watchlist had missing trigger_px for: "
                        + ", ".join(sorted(set(repaired)))
                        + ". Cockpit repaired from entry levels for display. "
                        "Recommendation: request a fresh plan packet (RESYNC) or download the repaired plan below."
                    )
                    try:
                        _dl2 = json.dumps(plan_norm, indent=2, sort_keys=True)
                        st.download_button(
                            "Download repaired plan.json",
                            data=_dl2,
                            file_name="plan_repaired.json",
                            mime="application/json",
                            key="download_repaired_plan",
                        )
                    except Exception:
                        pass

                if still_bad:
                    uniq_bad = sorted(set([x for x in still_bad if x]))
                    if uniq_bad:
                        st.error(
                            "Plan watchlist is invalid: missing/invalid trigger_px for "
                            + ", ".join(uniq_bad[:20])
                            + ("" if len(uniq_bad) <= 20 else " ...")
                            + ". Entry triggers from watchlist are blocked until fixed."
                        )
            except Exception:
                pass

            plan = plan_norm


            # Plan metadata (optional)
            plan_account_mode = plan.get("account_mode") if isinstance(plan, dict) else None
            plan_tab = plan.get("workbook_tab") if isinstance(plan, dict) else None
            plan_proto = plan.get("protocol_version") if isinstance(plan, dict) else None
            plan_as_of = plan.get("as_of") if isinstance(plan, dict) else None
            plan_benchmark = plan.get("benchmark") if isinstance(plan, dict) else None
            plan_risk_posture = plan.get("risk_posture") if isinstance(plan, dict) else None
            plan_preference = plan.get("preference") if isinstance(plan, dict) else None
            plan_latency_mode = plan.get("latency_mode") if isinstance(plan, dict) else None
            plan_quote_scope = plan.get("quote_scope") if isinstance(plan, dict) else None
            # Guardrail: workbook profile vs plan account_mode (visual-only)
            try:
                wb_profile_seen = st.session_state.get("_wb_profile")
                if wb_profile_seen and plan_account_mode:
                    if str(wb_profile_seen).strip().lower() != str(plan_account_mode).strip().lower():
                        st.warning(
                            f"Workbook profile mismatch: workbook={wb_profile_seen} vs plan account_mode={plan_account_mode}. "
                            "Use the matching workbook clone (Sandbox vs Production) to avoid wrongful state."
                        )
            except Exception:
                pass

            # Level-storage guardrail (prevents silent NULL Stop/TP after plan loss)
            try:
                if positions is not None and isinstance(positions, pd.DataFrame) and not positions.empty:
                    wb_has_levels = any(c in positions.columns for c in ["Stop", "TP1", "TP2", "TimeStopDays"])
                    plan_has_positions = bool(plan.get("positions")) if isinstance(plan, dict) else False

                    if not wb_has_levels:
                        st.warning(
                            "Workbook does not store Stop/TP/TimeStopDays columns (legacy workbook). Levels must come from plan.json. "
                            "Upgrade to the v6.4.1 templates or add the optional columns (Protocol §2.3) to prevent 'amnesia'."
                        )

                    if (not wb_has_levels) and (not plan_has_positions):
                        st.error(
                            "LEVELS MISSING: No level columns found in workbook and no plan positions loaded. "
                            "RESYNC cannot recover missing Stop/TP/TimeStop; attach plan.json or store levels in the workbook.",
                            icon="🚨",
                        )
            except Exception:
                pass


            # -------- Price Source --------
            st.divider()
            st.subheader("Prices (cockpit)")
            st.caption("LIVE prices via yfinance (primary) with automatic fallback to Stooq (daily close) if needed.")
            mode = "LIVE"
            allow_price_fallback = st.toggle(
                "Allow fallback feed if yfinance fails (daily only)",
                value=bool(saved_settings.get("allow_price_fallback", True)),
                help="Fallback uses Stooq daily close. Intraday intervals remain yfinance-only.",
                key="allow_price_fallback",
            )
            _save_settings_patch({"allow_price_fallback": allow_price_fallback})
            interval = st.selectbox("Interval", ["1d", "1h", "15m", "5m", "1m"], index=0, key="interval")

            # Yahoo/yfinance has strict lookback limits for intraday intervals.
            if interval == "1m":
                period_options = ["1d", "5d"]
                period_default = 1
            elif interval in ("5m", "15m"):
                period_options = ["5d", "1mo"]
                period_default = 1
            elif interval == "1h":
                period_options = ["1mo", "3mo", "6mo", "1y"]
                period_default = 1
            else:  # 1d
                period_options = ["1mo", "3mo", "6mo", "1y"]
                period_default = 2

            period = st.selectbox(
                "History period",
                period_options,
                index=min(period_default, len(period_options) - 1),
                key=f"period_{interval}",
            )

            if yf is None:
                st.warning("yfinance import failed. Daily may still work via Stooq fallback, but intraday is unavailable. Install requirements.txt for full LIVE feed.")

            st.divider()
            st.subheader("Refresh")
            auto_refresh = st.toggle("Auto-refresh", key="global_autorefresh")
            rs_default = int(saved_settings.get("refresh_seconds", 60) or 60)
            rs_options = [30, 60, 90, 120, 300]
            refresh_seconds = st.selectbox(
                "Refresh every (seconds)",
                rs_options,
                index=rs_options.index(rs_default) if rs_default in rs_options else 1,
                key="refresh_seconds",
            )
            _save_settings_patch({"auto_refresh": auto_refresh, "refresh_seconds": refresh_seconds})

            market_open = us_market_open_now()
            st.caption(f"US market open (RTH): {'YES' if market_open else 'NO'}")
    # =========================
        # TAB: DISPLAY
        # =========================
        with tab_display:
            st.subheader("Layers")
            show_spy_chart = st.toggle(
                "Show SPY chart (Context tab)",
                value=bool(saved_settings.get("show_spy_chart", True)),
            )
            advanced_layer = st.toggle(
                "Advanced layer (matrices + diagnostics)",
                value=bool(saved_settings.get("advanced_layer", False)),
            )
            regime_pack_on = st.toggle(
                "Regime Context Pack (deep daily)",
                value=bool(saved_settings.get("regime_pack_on", True)),
                help="Fetches daily cross-asset ETF data for tape/regime context. Advisory only (does not change plan/workbook).",
            )
            regime_pack_include_sectors = st.toggle(
                "Context Pack: include sectors (XL*)",
                value=bool(saved_settings.get("regime_pack_include_sectors", False)),
                disabled=not bool(advanced_layer),
                help="Adds a sector participation deep-dive table. Enabled when Advanced layer is ON.",
            )
            
            convexity_pack_on = st.toggle(
                f"Convexity Advisory Pack ({PROTOCOL_VERSION})",
                value=bool(saved_settings.get("convexity_pack_on", False)),
                disabled=not bool(advanced_layer),
                help="Advisory-only convexity proxy metrics (uses already-fetched returns). Rendered in the Advanced tab to keep Execution focused.",
            )
            _save_settings_patch(
                {
                    "show_spy_chart": show_spy_chart,
                    "advanced_layer": advanced_layer,
                    "regime_pack_on": regime_pack_on,
                    "regime_pack_include_sectors": regime_pack_include_sectors,
                    "convexity_pack_on": convexity_pack_on,
                }
            )

            st.divider()


            st.subheader("Layout + ingestion")
            exec_layout = st.selectbox(
                "Execution layout",
                ["Panels (side-by-side)", "Flow (scroll)"],
                index=0 if str(saved_settings.get("exec_layout", "Panels (side-by-side)")).startswith("Panels") else 1,
                help="Panels reduces scrolling: Alerts + Holdings shown together. Flow keeps the classic top-to-bottom layout.",
            )
            show_position_cards = st.toggle("Show position cards (quick scan)", value=bool(saved_settings.get("show_position_cards", True)))
            _cards = saved_settings.get("cards_per_row", 4)
            try:
                _cards_i = int(_cards)
            except Exception:
                _cards_i = 4

            cards_per_row = st.selectbox(
                "Cards per row",
                [2, 3, 4],
                index=[2, 3, 4].index(_cards_i) if _cards_i in {2, 3, 4} else 2,
            )
            focus_non_ok = st.toggle(
                "Focus mode: hide OK attention rows",
                value=bool(saved_settings.get("focus_non_ok", False)),
                help="Display-only filter. Keeps the table/card view focused on non-OK Attention.",
            )
            _save_settings_patch(
                {
                    "exec_layout": exec_layout,
                    "show_position_cards": show_position_cards,
                    "cards_per_row": cards_per_row,
                    "focus_non_ok": focus_non_ok,
                }
            )

            st.divider()
            with st.expander("Visual fidelity", expanded=False):
                flash_changes = st.toggle(
                    "Flash LIVE changes (green/red fade)",
                    value=bool(saved_settings.get("flash_changes", True)),
                    key="flash_changes",
                    help="Highlights numeric changes between refresh cycles (display-only).",
                )
                alerts_card_view = st.toggle(
                    "Alerts: card view (optional)",
                    value=bool(saved_settings.get("alerts_card_view", False)),
                    key="alerts_card_view",
                    help="Off by default. Adds compact alert cards for faster scanning (table remains available).",
                )
                queue_sparklines = st.toggle(
                    "Queue: mini sparklines (optional)",
                    value=bool(saved_settings.get("queue_sparklines", False)),
                    key="queue_sparklines",
                    help="Off by default. Adds tiny trend lines to Priority Queue + actionable watchlist tiles.",
                )
                _save_settings_patch(
                    {
                        "flash_changes": flash_changes,
                        "alerts_card_view": alerts_card_view,
                        "queue_sparklines": queue_sparklines,
                    }
                )

            st.divider()
            st.subheader("Sensitivity")
            near_pct = st.slider(
                "Near-stop threshold (%)",
                min_value=0.01,
                max_value=5.0,
                value=float(saved_settings.get("near_pct", _default_near_stop)),
                step=0.01,
            )
            wl_near_pct = st.slider(
                "Near-trigger threshold (%)",
                min_value=0.01,
                max_value=5.0,
                value=float(saved_settings.get("wl_near_pct", _default_near_trigger)),
                step=0.01,
                help="Flags triggers when current price is within this % of a numeric trigger level. Volatility-aware widening applies when Vol20 data is available (advisory-only).",
            )
            _save_settings_patch({"near_pct": near_pct, "wl_near_pct": wl_near_pct})

        # =========================
        # TAB: PINGS
        # =========================
        with tab_pings:
            st.subheader("Ping defaults")
            fallback_account = st.selectbox(
                "Account (fallback if plan missing)",
                ["Sandbox", "Production"],
                index=0 if str(saved_settings.get("fallback_account", "Production")) == "Sandbox" else 1,
            )
            dashboard_mode = st.selectbox(
                "Dashboard Mode for pings",
                ["ON", "OFF"],
                index=0 if str(saved_settings.get("dashboard_mode", "ON")) == "ON" else 1,
            )
            time_mode = st.selectbox(
                "Time field",
                ["AUTO (optional)", "Local timestamp"],
                index=0 if str(saved_settings.get("time_mode", "AUTO (optional)")).startswith("AUTO") else 1,
                help="Patched templates support AUTO stamping. Use local timestamp only if you want the ping to carry a fixed time.",
            )
            _save_settings_patch({"fallback_account": fallback_account, "dashboard_mode": dashboard_mode, "time_mode": time_mode})

            st.divider()
            st.caption("Need a definition? Use the 📚 Glossary button in the sidebar header.")

            st.caption("Cockpit is visualization + prompt generation. Workbook remains the state machine.")


    # Auto-refresh (safe gating) — extracted to stockos_cockpit/live_refresh.py
    try:
        from stockos_cockpit.live_refresh import maybe_autorefresh
        maybe_autorefresh(
            enabled=bool(auto_refresh),
            refresh_seconds=refresh_seconds,
            interval=interval,
            st_autorefresh=st_autorefresh,
            market_open_fn=us_market_open_now,
            key="auto_refresh_tick",
        )
    except Exception:
        pass


    # -------- Validate positions loaded --------
    if positions is None:
        st.info("Load positions to begin (upload workbook).")
        st.stop()

    positions_open = positions[positions["Status"].astype(str).str.upper().str.strip() == "OPEN"].copy()
    if positions_open.empty:
        st.info("No open positions found (Status != Open). Cockpit will run in watchlist-only mode.")


    # Plan-by-ticker
    plan_by_ticker = extract_plan_by_ticker(plan) if isinstance(plan, dict) else {}
    watchlist = plan.get("watchlist", []) if isinstance(plan, dict) else []

    # Determine account_mode for pings
    account_mode_for_pings = plan_account_mode if plan_account_mode in {"Sandbox", "Production"} else fallback_account

    # Benchmark (plan optional; default SPY)
    benchmark = str(plan_benchmark).upper().strip() if plan_benchmark else DEFAULT_BENCHMARK

    # Surface plan metadata + drift checks
    if isinstance(plan, dict) and plan:
        meta_bits = []
        if plan_as_of:
            meta_bits.append(f"as_of: {plan_as_of}")
        if plan_account_mode:
            meta_bits.append(f"account_mode: {plan_account_mode}")
        if plan_tab:
            meta_bits.append(f"workbook_tab: {plan_tab}")
        if plan_proto:
            meta_bits.append(f"protocol_version: {plan_proto}")
        if plan_benchmark:
            meta_bits.append(f"benchmark: {benchmark}")
        if plan_risk_posture:
            meta_bits.append(f"risk_posture: {plan_risk_posture}")
        if plan_preference:
            meta_bits.append(f"preference: {plan_preference}")
        if plan_latency_mode:
            meta_bits.append(f"latency_mode: {plan_latency_mode}")
        if plan_quote_scope:
            meta_bits.append(f"quote_scope: {plan_quote_scope}")
        st.sidebar.caption("Plan meta — " + " | ".join(meta_bits))

    # Drift check (patched: treat AUTO/LATEST/blank as wildcard; and normalize Week tab aliases)
    def _canon_week_tab(name: str) -> str:
        """Normalize common workbook tab aliases (e.g., 'Week 1 (Prod)' → 'Week 1')."""
        s = str(name or "").strip()
        m = re.match(r"(?i)^week\s*(\d+)", s)
        if m:
            return f"Week {int(m.group(1))}"
        return s

    if selected_sheet and plan_tab and (not _is_auto_token(plan_tab)):
        if _canon_week_tab(plan_tab) != _canon_week_tab(selected_sheet):
            st.warning(
                f"Plan Packet says workbook_tab='{plan_tab}', but you loaded '{selected_sheet}'. "
                "This might be drift (plan built for different week tab)."
            )

        # Protocol version check (soft drift)
        if plan_proto and str(plan_proto).strip() != PROTOCOL_VERSION:
            def _proto_tuple(v: str):
                m = re.match(r"^v?(\d+)\.(\d+)", str(v).strip().lower())
                if not m:
                    return None
                return int(m.group(1)), int(m.group(2))

            plan_t = _proto_tuple(str(plan_proto))
            cockpit_t = _proto_tuple(PROTOCOL_VERSION)

            # Minor-version drift within the same major is usually non-breaking.
            if plan_t and cockpit_t and plan_t[0] == cockpit_t[0]:
                st.info(
                    f"Plan Packet protocol_version='{plan_proto}' but cockpit is set to {PROTOCOL_VERSION}. "
                    "(Minor version drift — recommended: regenerate the plan packet.)"
                )
            else:
                st.warning(
                    f"Plan Packet protocol_version='{plan_proto}' but cockpit is set to {PROTOCOL_VERSION}. "
                    "(Possible drift)"
                )

    # Coverage check
    missing_in_plan: List[str] = []
    if isinstance(plan, dict) and plan:
        missing_in_plan = [t for t in positions_open["Ticker"].tolist() if t not in plan_by_ticker]
        if missing_in_plan:
            st.warning(
                "Plan JSON is missing {} open position(s): {}.\n".format(len(missing_in_plan), ", ".join(missing_in_plan))
                + "Protocol v3.3 expects Plan Packet positions[] to include ALL open positions."
            )




    # -------- Alignment Audit (Plan ↔ Workbook; indicators-only) --------
    # Purpose: ensure every execution level shown on the cockpit is traceable to:
    # - Workbook (authoritative) OR
    # - Plan Packet (fallback)
    # and that any drift is surfaced to the operator (workbook always wins).
    alignment_df = None
    alignment_summary = None
    try:
        _build_align = locals().get("build_level_alignment_report")
        _summ_align = locals().get("summarize_alignment")
        if _MODULAR_CORE_OK and callable(_build_align) and callable(_summ_align):
            alignment_df = _build_align(positions_open, plan_by_ticker)
            alignment_summary = _summ_align(alignment_df)
    except Exception:
        alignment_df = None
        alignment_summary = None

    # -------- Prices --------
    # Include watchlist tickers too so triggers can be proximity-scored.
    watchlist_tickers: List[str] = []
    for w in (watchlist or []):
        if isinstance(w, dict):
            t = w.get("ticker")
        else:
            t = w
        if t:
            watchlist_tickers.append(str(t).upper().strip())

    tickers = sorted(set(positions_open["Ticker"].tolist() + watchlist_tickers + [DEFAULT_BENCHMARK]))

    # Prices (LIVE; yfinance primary + stooq fallback for daily)
    # Cache TTL tuning lives in stockos_cockpit/live_refresh.py (anti-drift).
    try:
        from stockos_cockpit.live_refresh import compute_ttl_s
        ttl_s = compute_ttl_s(interval=interval, auto_refresh=bool(auto_refresh), refresh_seconds=refresh_seconds)
    except Exception:
        # Fallback (should never be hit in-bundle)
        interval_s = interval_to_seconds(interval)
        if auto_refresh and refresh_seconds:
            desired_ttl = int(refresh_seconds)
            ttl_s = max(5, desired_ttl - 2)
        else:
            desired_ttl = max(60, min(interval_s, 300))
            ttl_s = max(20, desired_ttl)

    try:
        price_long, price_provider, price_note = fetch_prices_auto_throttled(
            tickers,
            period=period,
            interval=interval,
            ttl_s=ttl_s,
            cache_ns="legacy",
            allow_stooq_fallback=bool(allow_price_fallback),
        )
    except Exception as e:
        st.warning(f"LIVE price fetch failed (non-blocking) — period={period}, interval={interval}.")
        st.caption(str(e))
        st.caption("Continuing without LIVE prices. Workbook values remain authoritative.")
        if str(interval).lower() != "1d":
            st.info("Tip: intraday intervals are yfinance-only. Try interval=1d or a shorter period.")
        else:
            st.info("Tip: if Yahoo/yfinance is blocked, keep interval=1d and enable fallback; otherwise retry.")
        # Degrade gracefully: keep the cockpit usable without LIVE quotes.
        price_provider = "error"
        price_note = "OFFLINE (prices unavailable)"
        price_long = pd.DataFrame(columns=["Date", "Ticker", "Close"])

    data_reality_label = str(price_note or "").strip() or f"LIVE ({price_provider})"

    wide_close, rets = compute_returns(price_long)

    latest_prices: Dict[str, float] = {}
    for t in tickers:
        if t in wide_close.columns and wide_close[t].dropna().size > 0:
            latest_prices[t] = float(wide_close[t].dropna().iloc[-1])

    # Regime (quick SPY heuristic; always available if SPY prices are present)
    regime = "Unknown"
    if DEFAULT_BENCHMARK in wide_close.columns:
        regime = regime_heuristic(wide_close[DEFAULT_BENCHMARK])

    # Regime Context Pack (daily, advisory — deeper tape map)
    regime_pack_result = None
    regime_pack_prices_long = None
    regime_pack_error = None
    if bool(regime_pack_on):
        try:
            ctx_tickers = default_context_pack_tickers(include_sectors=bool(regime_pack_include_sectors and advanced_layer))
            # Keep this fetch independent from intraday interval/period to provide stable trend context.
            ctx_long, ctx_provider, ctx_note = fetch_prices_auto_throttled(sorted(set(ctx_tickers)), period="1y", interval="1d", ttl_s=900, allow_stooq_fallback=True)
            regime_pack_prices_long = ctx_long
            regime_pack_result = compute_regime_context_pack(
                ctx_long,
                include_sectors=bool(regime_pack_include_sectors and advanced_layer),
                benchmark=DEFAULT_BENCHMARK,
            )
        except Exception as e:
            regime_pack_error = str(e)

    # Build views
    spy_returns = rets[DEFAULT_BENCHMARK] if DEFAULT_BENCHMARK in rets.columns else pd.Series(dtype=float)
    pos_view = build_positions_view(
        positions_open,
        plan_by_ticker,
        latest_prices,
        spy_returns,
        rets,
        corr_window=20,
        beta_window=60,
    )
    alerts = build_alerts(pos_view, near_pct=near_pct, near_tp_pct=wl_near_pct if "wl_near_pct" in locals() else None)

    # Weight % (best-effort)
    if "Value" in pos_view.columns:
        total_val = pos_view["Value"].sum(skipna=True)
        if total_val is not None and total_val > 0:
            pos_view["Weight %"] = pos_view["Value"] / total_val * 100.0

    # Attention markers (one scan: what needs action first)
    if "Ticker" in pos_view.columns:
        if alerts is not None and not alerts.empty and {"Ticker", "WL Pri", "Alert"}.issubset(set(alerts.columns)):
            _rank = {"HIGH": 0, "MED": 1, "LOW": 2}
            best_rank = {}
            top_alert = {}
            for _, a in alerts.iterrows():
                t = str(a.get("Ticker", "")).upper().strip()
                p = str(a.get("WL Pri", "")).upper().strip()
                r = _rank.get(p, 9)
                if t and (t not in best_rank or r < best_rank[t]):
                    best_rank[t] = r
                    top_alert[t] = str(a.get("Alert", ""))

            def _attn_label(t: str) -> str:
                r = best_rank.get(str(t).upper().strip())
                if r == 0:
                    return "HIGH"
                if r == 1:
                    return "MED"
                if r == 2:
                    return "LOW"
                return "OK"

            pos_view["Attention"] = pos_view["Ticker"].apply(_attn_label)
            pos_view["Top Alert"] = pos_view["Ticker"].apply(lambda x: top_alert.get(str(x).upper().strip(), "—"))
        else:
            pos_view["Attention"] = "OK"
            pos_view["Top Alert"] = "—"

    # Watchlist view (computed once; used across tabs)
    wl_view = pd.DataFrame()
    if watchlist:
        try:
            wl_view = build_watchlist_view(
                watchlist_items=watchlist,
                latest_prices=latest_prices,
                open_tickers=positions_open["Ticker"].tolist(),
                restricted_picks=restricted_picks,
                near_pct=wl_near_pct if "wl_near_pct" in locals() else _default_near_trigger,
                all_returns=rets if "rets" in locals() else None,
            )
        except Exception:
            wl_view = pd.DataFrame()

    # =========================================================
    # =========================================================
    # Main Layout (layered to reduce clutter)
    # =========================================================

    # data_reality_label is set by the price provider note (yfinance primary; fallback when needed).

    # v2.2: Data health & freshness indicators (indicators-only; no protocol/decision changes)
    data_health = None
    try:
        # Build a stable raw JSON string if we didn't capture it during ingestion.
        if (plan_raw_text is None) and isinstance(plan, dict) and plan:
            try:
                plan_raw_text = json.dumps(plan, sort_keys=True)
            except Exception:
                plan_raw_text = None

        _compute_health = locals().get("compute_data_health")
        if _MODULAR_CORE_OK and callable(_compute_health):
            data_health = _compute_health(
                workbook_source=str(locals().get("workbook_source_label", "") or ""),
                workbook_bytes=raw_wb_bytes,
                workbook_path=workbook_path_used,
                plan_source=str(locals().get("plan_source_label", "") or ""),
                plan=plan if isinstance(plan, dict) else {},
                plan_raw_text=plan_raw_text,
                plan_path=plan_path_used,
                prices_mode=data_reality_label,
                interval=str(locals().get("interval") or "1d"),
                market_open_hint=locals().get("market_open"),
                refresh_seconds=locals().get("refresh_seconds"),
                expected_tickers=tickers,
                latest_prices=latest_prices,
                price_long=price_long,
            )
    except Exception:
        data_health = None

    _render_status_bar(
        data_reality_label=data_reality_label,
        mode=mode,
        selected_sheet=selected_sheet,
        benchmark=benchmark,
        account_mode=account_mode_for_pings,
        plan=plan,
        data_health=data_health,
        alignment_summary=alignment_summary,
    )
    st.caption("Workbook is state machine • Plan Packet is cockpit bridge (read-only).")

    # Optional detail panel (kept compact)
    if data_health is not None:
        try:
            warn_list = getattr(data_health, "warnings", []) or []
        except Exception:
            warn_list = []
        with st.expander("Data Health / Freshness", expanded=False):
            if not warn_list:
                st.success("OK — no freshness/coverage issues detected.")
            else:
                st.warning(f"{len(warn_list)} warning(s)")
                for w in warn_list:
                    st.write(f"- {w}")
            try:
                st.caption(
                    f"Workbook source: {getattr(data_health,'workbook_source','')} • Plan source: {getattr(data_health,'plan_source','')} • Interval: {getattr(data_health,'interval','')}"
                )
            except Exception:
                pass

            # --- Plan Packet Schema sanity (non-authoritative; guardrails only) ---
            try:
                st.divider()
                st.markdown("**Plan Packet schema sanity**")
                status, plan_warns = validate_plan_packet(plan if isinstance(plan, dict) else {})
                if status == "OK":
                    st.success("Plan Packet schema looks sane (basic keys present).")
                elif status == "WARN":
                    st.warning("Plan Packet schema warnings (cockpit will still run; workbook remains authoritative):")
                else:
                    st.error("Plan Packet schema errors (plan may be malformed).")

                for w in (plan_warns or []):
                    st.write(f"- {w}")
            except Exception:
                pass

            
            # --- Plan Packet Trace (inputs/outputs + discovery) ---
            try:
                st.divider()
                st.markdown("**Plan Packet trace (inputs/outputs + discovery)**")

                if isinstance(plan, dict) and plan:
                    known = set(PLAN_TOP_LEVEL_KEYS or [])
                    present = set(plan.keys())

                    missing = [k for k in (PLAN_TOP_LEVEL_KEYS or []) if k not in present]
                    extra = sorted([k for k in present if k not in known])

                    c1, c2 = st.columns(2)
                    with c1:
                        st.caption("Missing expected top-level keys (schema)")
                        st.write(", ".join(missing) if missing else "—")
                    with c2:
                        st.caption("Extra keys (preserved; cockpit does not drop them)")
                        st.write(", ".join(extra) if extra else "—")

                    # Raw notes (if present) are *not* parsed into logic unless explicitly structured fields exist.
                    raw_notes = plan.get("notes") or plan.get("raw_notes") or plan.get("model_notes")
                    if raw_notes:
                        with st.expander("Raw notes (non-authoritative)", expanded=False):
                            code_with_copy(str(raw_notes).strip(), label="Copy raw notes", key="plan_raw_notes", language="markdown")

                    # Optional: structured advisories (future-proof; no strict schema requirement)
                    adv = plan.get("advisories") or plan.get("advisory") or []
                    if isinstance(adv, list) and len(adv) > 0:
                        with st.expander(f"Advisories (optional) — {len(adv)}", expanded=False):
                            try:
                                st.dataframe(pd.DataFrame(adv), use_container_width=True, hide_index=True)
                            except Exception:
                                code_with_copy(json.dumps(adv, indent=2), label="Copy advisories JSON", key="plan_advisories", language="json")
                else:
                    st.caption("No plan loaded; trace panel is empty.")
            except Exception:
                pass


            # --- Ledger / Trade_Rollup bootstrap helper (one-off) ---
            try:
                with st.expander("Ledger / Trade_Rollup bootstrap helper (one-off)", expanded=False):
                    st.caption(
                        "One-off workaround when Ledger_Events / Trade_Rollup were cleared. "
                        "This generates *copy/paste* rows for your current OPEN positions. "
                        "It does **not** write the workbook (safe: avoids stripping formula caches)."
                    )

                    if isinstance(positions_open, pd.DataFrame) and (not positions_open.empty):
                        _df = positions_open.copy()

                        # Normalize columns (best-effort; tolerate schema drift)
                        col_t = "Ticker" if "Ticker" in _df.columns else ("ticker" if "ticker" in _df.columns else None)
                        col_side = "Side" if "Side" in _df.columns else ("side" if "side" in _df.columns else None)
                        col_entry_dt = "EntryDate" if "EntryDate" in _df.columns else ("Entry Date" if "Entry Date" in _df.columns else None)
                        col_entry_px = (
                            "Entry"
                            if "Entry" in _df.columns
                            else ("Entry Price" if "Entry Price" in _df.columns else ("EntryPx" if "EntryPx" in _df.columns else None))
                        )
                        col_shares = "Shares" if "Shares" in _df.columns else ("qty" if "qty" in _df.columns else None)

                        if not col_t:
                            st.warning("Cannot generate bootstrap rows: missing Ticker column in positions table.")
                        else:
                            def _fmt_dt(x: object) -> str:
                                try:
                                    if x is None or (isinstance(x, float) and pd.isna(x)):
                                        return ""
                                    # Excel-cached dates may arrive as datetime/date or string
                                    if hasattr(x, "strftime"):
                                        return x.strftime("%Y-%m-%d")
                                    s = str(x).strip()
                                    return s
                                except Exception:
                                    return str(x or "").strip()

                            # Stable TradeID per row (ticker + entry date + sequence)
                            seq = {}
                            trade_ids = []
                            for _, r in _df.iterrows():
                                t = str(r.get(col_t, "") or "").strip().upper()
                                d = _fmt_dt(r.get(col_entry_dt)) if col_entry_dt else ""
                                d_compact = d.replace("-", "") if d else "NA"
                                seq[t] = seq.get(t, 0) + 1
                                trade_ids.append(f"{t}-{d_compact}-{seq[t]:02d}")

                            _df["_TradeID"] = trade_ids

                            # Ledger_Events starter rows
                            ledger_rows = []
                            for _, r in _df.iterrows():
                                t = str(r.get(col_t, "") or "").strip().upper()
                                ledger_rows.append(
                                    {
                                        "EventDate": _fmt_dt(r.get(col_entry_dt)) if col_entry_dt else "",
                                        "Account": str(account_mode or "").strip() or "Production",
                                        "TradeID": r.get("_TradeID"),
                                        "Ticker": t,
                                        "Side": str(r.get(col_side, "") or "").strip().upper() if col_side else "",
                                        "Event": "OPEN",
                                        "Shares": r.get(col_shares) if col_shares else "",
                                        "Price": r.get(col_entry_px) if col_entry_px else "",
                                        "Stop": r.get("Stop", ""),
                                        "TP1": r.get("TP1", ""),
                                        "TP2": r.get("TP2", ""),
                                        "Notes": "bootstrap from OPEN positions (one-off)",
                                        "Source": "cockpit_bootstrap",
                                        "Tags": "",
                                        "WeekRef": "",
                                    }
                                )

                            ledger_df = pd.DataFrame(ledger_rows)
                            st.markdown("**Ledger_Events rows (copy/paste)**")
                            st.dataframe(ledger_df, use_container_width=True, hide_index=True)
                            code_with_copy(
                                ledger_df.to_csv(index=False),
                                label="Copy Ledger_Events CSV",
                                key="ledger_bootstrap_csv",
                                language="text",
                            )

                            # Trade_Rollup starter rows (OPEN)
                            rollup_rows = []
                            for _, r in _df.iterrows():
                                t = str(r.get(col_t, "") or "").strip().upper()
                                rollup_rows.append(
                                    {
                                        "TradeID": r.get("_TradeID"),
                                        "Ticker": t,
                                        "Side": str(r.get(col_side, "") or "").strip().upper() if col_side else "",
                                        "OpenDate": _fmt_dt(r.get(col_entry_dt)) if col_entry_dt else "",
                                        "CloseDate": "",
                                        "EntryPx": r.get(col_entry_px) if col_entry_px else "",
                                        "ExitPx": "",
                                        "Shares": r.get(col_shares) if col_shares else "",
                                        "Status": "OPEN",
                                        "GrossPnL": "",
                                        "PnL%": "",
                                        "MaxAdverse%": "",
                                        "MaxFavorable%": "",
                                        "Notes": "bootstrap from OPEN positions (one-off)",
                                        "Tags": "",
                                        "WeekRef": "",
                                        "DurationDays": "",
                                    }
                                )

                            rollup_df = pd.DataFrame(rollup_rows)
                            st.markdown("**Trade_Rollup rows (copy/paste)**")
                            st.dataframe(rollup_df, use_container_width=True, hide_index=True)
                            code_with_copy(
                                rollup_df.to_csv(index=False),
                                label="Copy Trade_Rollup CSV",
                                key="rollup_bootstrap_csv",
                                language="text",
                            )

                            st.caption(
                                "Tip: paste the CSV into Excel starting at row 2 under the headers. "
                                "If you already have historical rows, append instead of overwrite."
                            )
                    else:
                        st.caption("No OPEN positions found; nothing to bootstrap.")
            except Exception:
                pass

            # --- Cockpit Schema Map (where fields come from) ---
            try:
                schema_df = cockpit_schema_table()
                if schema_df is not None and hasattr(schema_df, "empty") and (not schema_df.empty):
                    with st.expander("Schema map (sources: Workbook vs Plan vs LIVE)", expanded=False):
                        render_table(schema_df, kind="generic")
            except Exception:
                pass


            # --- Plan ↔ Workbook Alignment (execution levels) ---
            try:
                if alignment_summary is not None and alignment_df is not None and (not alignment_df.empty):
                    st.divider()
                    st.markdown("**Plan ↔ Workbook Alignment (execution levels)**")
                    drift_ct = int(alignment_summary.get("drift_tickers", 0) or 0)
                    miss_stop = int(alignment_summary.get("missing_stop", 0) or 0)
                    miss_tp1 = int(alignment_summary.get("missing_tp1", 0) or 0)
                    miss_tp2 = int(alignment_summary.get("missing_tp2", 0) or 0)

                    st.caption(
                        "Workbook is authoritative. Plan Packet is fallback only. "
                        "This panel makes level provenance + drift explicit."
                    )

                    if drift_ct:
                        st.warning(
                            f"Drift detected: {drift_ct} ticker(s) where workbook levels differ from plan.json. "
                            "Cockpit uses workbook levels (authoritative). Regenerate plan.json to re-sync."
                        )
                    else:
                        st.success("No workbook↔plan drift detected for Stop/TP levels (or plan not providing levels).")

                    st.caption(f"Missing levels (Stop/TP1/TP2) after workbook+plan merge: {miss_stop} / {miss_tp1} / {miss_tp2}")

                    # Only show drift rows by default to keep it compact.
                    if drift_ct and ("Any Drift" in alignment_df.columns):
                        drift_rows = alignment_df[alignment_df["Any Drift"] == True]
                    else:
                        drift_rows = pd.DataFrame()

                    if drift_ct and drift_rows is not None and (not drift_rows.empty):
                        render_table(drift_rows, kind="generic")
            except Exception:
                pass

    # =========================
    # Main Navigation (scroll-lock mitigation)
    # =========================
    # Default to single-render navigation (radio) to avoid Streamlit tab scroll/height glitches
    # observed during rapid tab switching. To restore legacy tabs, set:
    #   STOCKOS_MAIN_NAV=tabs

    import os as _os
    _main_nav_mode = str(_os.environ.get("STOCKOS_MAIN_NAV", "radio")).strip().lower()

    if _main_nav_mode.startswith("tab"):
        tab_exec, tab_pings, tab_context, tab_adv = st.tabs(["EXECUTION", "PINGS", "CONTEXT", "ADVANCED"])

        # -------------------------
        # EXECUTION TAB
        # -------------------------
        try:
            from stockos_cockpit.execution_tab import render_execution_tab
            render_execution_tab(locals())
        except Exception as _e:
            # Non-blocking: keep the rest of the cockpit usable.
            with tab_exec:
                st.error("Execution tab failed to render (non-blocking).")
                st.caption(str(_e))

        # -------------------------
        # PINGS TAB (modular)
        # -------------------------
        with tab_pings:
            try:
                from stockos_cockpit.pings_tab import render_pings_tab

                render_pings_tab(locals())
            except Exception as e:
                st.error("Ping Center renderer failed (stockos_cockpit/pings_tab.py).")
                st.exception(e)

        # -------------------------
        # CONTEXT TAB (modular)
        # -------------------------
        with tab_context:
            try:
                from stockos_cockpit.context_tab import render_context_tab

                render_context_tab(locals())
            except Exception as e:
                st.error("Context renderer failed (stockos_cockpit/context_tab.py).")
                st.exception(e)

        # -------------------------
        # ADVANCED TAB (modular)
        # -------------------------
        with tab_adv:
            try:
                from stockos_cockpit.advanced_tab import render_advanced_tab

                render_advanced_tab(locals())
            except Exception as e:
                st.error("Advanced renderer failed (stockos_cockpit/advanced_tab.py).")
                st.exception(e)

    else:
        # Radio nav: render only one section per rerun (reduces scroll/height state issues).
        _acct = str(fallback_account or "single").strip().lower().replace(" ", "_")
        _nav = st.radio(
            "",
            ["EXECUTION", "PINGS", "CONTEXT", "ADVANCED"],
            horizontal=True,
            key=f"{_acct}__main_nav",
        )

        if _nav == "EXECUTION":
            tab_exec = st.container()
            try:
                from stockos_cockpit.execution_tab import render_execution_tab
                render_execution_tab(locals())
            except Exception as _e:
                with tab_exec:
                    st.error("Execution tab failed to render (non-blocking).")
                    st.caption(str(_e))

        elif _nav == "PINGS":
            tab_pings = st.container()
            with tab_pings:
                try:
                    from stockos_cockpit.pings_tab import render_pings_tab
                    render_pings_tab(locals())
                except Exception as e:
                    st.error("Ping Center renderer failed (stockos_cockpit/pings_tab.py).")
                    st.exception(e)

        elif _nav == "CONTEXT":
            tab_context = st.container()
            with tab_context:
                try:
                    from stockos_cockpit.context_tab import render_context_tab
                    render_context_tab(locals())
                except Exception as e:
                    st.error("Context renderer failed (stockos_cockpit/context_tab.py).")
                    st.exception(e)

        else:
            tab_adv = st.container()
            with tab_adv:
                try:
                    from stockos_cockpit.advanced_tab import render_advanced_tab
                    render_advanced_tab(locals())
                except Exception as e:
                    st.error("Advanced renderer failed (stockos_cockpit/advanced_tab.py).")
                    st.exception(e)


# Back-compat shim (deprecated): older entrypoints may still import run_single_account.

def run_single_account() -> None:
    return run_account_cockpit()

# Deprecated alias kept for older imports.
run_single_account_legacy = run_single_account
