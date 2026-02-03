"""stockos_cockpit.tables

Table render helpers (Streamlit).

Release: v10.0.1 (2026-02-03)
Goal
----
Provide a centralized, drift-resistant wrapper around Streamlit's dataframe rendering.

Why this module exists
----------------------
Historically, `account_cockpit.py` contained a large `render_table()` helper.
During THE ZENITH modularization, multiple tabs were extracted into modules and
began importing `.tables` for rendering.

To prevent template drift and import-time crashes, **all table rendering logic**
now lives here, and cockpit tabs should call:

    render_table(df, kind="positions" | "watchlist" | "alerts" | ...)

Design constraints
------------------
- Visual-only: never mutate workbook state.
- Best-effort: rendering must never crash a tab; fall back to `st.write`.
- Drift-resistant: keep the public function signature stable.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import time as pytime

import pandas as pd

# Streamlit is optional for QA/CLI usage
try:  # pragma: no cover
    import streamlit as st  # type: ignore
except Exception:  # pragma: no cover
    st = None  # type: ignore


# =========================
# Core helpers
# =========================

def _coerce_df(obj: Any) -> pd.DataFrame:
    return obj if isinstance(obj, pd.DataFrame) else pd.DataFrame()


def _round_df_for_display(df: pd.DataFrame, *, digits: int = 4) -> pd.DataFrame:
    """Light rounding pass to keep noisy floats readable (visual-only)."""
    d = _coerce_df(df)
    if d.empty:
        return d
    try:
        out = d.copy()
        for c in list(out.columns):
            try:
                if pd.api.types.is_numeric_dtype(out[c]):
                    out[c] = pd.to_numeric(out[c], errors="coerce").round(digits)
            except Exception:
                continue
        return out
    except Exception:
        return d


def _df_show(data: Any, *, hide_index: bool = True, **kwargs: Any) -> None:
    """Streamlit dataframe render helper with forward-compatible width args.

    Streamlit has been migrating away from `use_container_width` toward `width="stretch"`.
    This helper prefers `width="stretch"` when supported and falls back gracefully.
    """
    if st is None:
        return

    try:
        import inspect
        sig = inspect.signature(st.dataframe)
        params = set(sig.parameters.keys())
        supports_var_kw = any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
    except Exception:
        params = set()
        supports_var_kw = False

    # Best-effort persistence: Streamlit may accept `key=` for st.dataframe (depends on version).
    # If the current Streamlit build doesn't support it, drop it rather than crashing.
    if "key" in kwargs and ("key" not in params) and (not supports_var_kw):
        kwargs.pop("key", None)

    # Prefer new API when available.
    if "width" in params and "width" not in kwargs:
        try:
            st.dataframe(data, width="stretch", hide_index=hide_index, **kwargs)
            return
        except TypeError:
            pass
        except Exception:
            pass

    if "use_container_width" in params and "use_container_width" not in kwargs:
        try:
            st.dataframe(data, use_container_width=True, hide_index=hide_index, **kwargs)
            return
        except TypeError:
            pass
        except Exception:
            pass

    # Final fallback: strip width args and try a plain dataframe
    kwargs.pop("width", None)
    kwargs.pop("use_container_width", None)
    try:
        st.dataframe(data, hide_index=hide_index, **kwargs)
        return
    except TypeError:
        try:
            kwargs.pop("hide_index", None)
            st.dataframe(data, **kwargs)
            return
        except Exception:
            pass
    except Exception:
        pass

    try:
        st.write(data)
    except Exception:
        pass


# =========================
# Flash-on-change (visual-only)
# =========================

def _flash_state_dict(name: str) -> Dict[str, Any]:
    if st is None:
        return {}
    try:
        return st.session_state.setdefault(name, {})
    except Exception:
        return {}


def _flash_fade_seconds() -> float:
    """Compute a default flash fade duration.

    Design intent
    -------------
    - Keep the fade **shorter than the refresh interval** to avoid interrupted animations.
    - Keep it long enough to be noticeable during monitoring (Bloomberg-style).
    """
    if st is None:
        return 12.0
    try:
        rs = int(st.session_state.get("refresh_seconds") or 60)
    except Exception:
        rs = 60
    # Fade ≈ 70% of refresh interval, bounded.
    return float(max(12, min(30, int(rs * 0.7))))


def _flash_track_cells(df: pd.DataFrame, table_key: str, id_col: str, cols: List[str], fade_s: float = 12.0) -> Dict[str, Any]:
    """Track cell changes across refresh cycles and return active flash markers."""
    if st is None:
        return {}
    try:
        now = float(pytime.time())
        prev_store = _flash_state_dict("_flash_prev_values")
        mark_store = _flash_state_dict("_flash_marks")
        prev = dict(prev_store.get(table_key, {}) or {})
        marks = dict(mark_store.get(table_key, {}) or {})

        # stable row-id per row (prefer id_col if unique)
        use_ids: Optional[List[str]] = None
        if id_col and (id_col in df.columns):
            try:
                ser = df[id_col].astype(str)
                if ser.is_unique:
                    use_ids = ser.tolist()
            except Exception:
                use_ids = None
        if use_ids is None:
            use_ids = [str(i) for i in df.index.tolist()]

        # compare
        for i, rid in enumerate(use_ids):
            for c in cols:
                if c not in df.columns:
                    continue
                v = df.iloc[i][c]
                if v is None or (isinstance(v, float) and pd.isna(v)):
                    continue
                try:
                    v_f = float(v)
                except Exception:
                    continue
                cell_id = f"{rid}::{c}"
                old = prev.get(cell_id)
                if old is None or (isinstance(old, float) and pd.isna(old)):
                    prev[cell_id] = v_f
                    continue
                try:
                    old_f = float(old)
                except Exception:
                    prev[cell_id] = v_f
                    continue

                if v_f != old_f:
                    marks[cell_id] = {"ts": now, "dir": 1 if v_f > old_f else -1}
                    prev[cell_id] = v_f

        # decay
        pruned: Dict[str, Any] = {}
        for cid, meta in marks.items():
            try:
                ts = float(meta.get("ts", 0))
            except Exception:
                ts = 0.0
            if (now - ts) <= float(fade_s):
                pruned[cid] = meta

        prev_store[table_key] = prev
        mark_store[table_key] = pruned
        return pruned
    except Exception:
        return {}


def _flash_apply_style(df: pd.DataFrame, marks: Dict[str, Any], id_col: str, fade_s: float = 12.0):
    """Return a pandas Styler with background flashes for changed cells."""
    try:
        out = df.copy()

        # Align index with our row-id logic
        if id_col and (id_col in out.columns):
            try:
                ser = out[id_col].astype(str)
                if ser.is_unique:
                    out.index = ser
            except Exception:
                pass
        else:
            out.index = [str(i) for i in out.index.tolist()]

        styles = pd.DataFrame("", index=out.index, columns=out.columns)

        for cid, meta in (marks or {}).items():
            try:
                rid, col = cid.split("::", 1)
            except Exception:
                continue
            if (rid not in styles.index) or (col not in styles.columns):
                continue
            try:
                direction = int(meta.get("dir", 0))
            except Exception:
                direction = 0
            if direction == 0:
                continue

            anim = "stockosFlashUp" if direction > 0 else "stockosFlashDown"
            rgb = "46, 160, 67" if direction > 0 else "248, 81, 73"
            styles.loc[rid, col] = (
                f"background-color: rgba({rgb}, 0.45);"

                f"animation: {anim} {float(fade_s):.1f}s ease-out 1;"

                "animation-fill-mode: forwards;"

            )

        return out.style.apply(lambda _x: styles, axis=None)
    except Exception:
        try:
            return df.style
        except Exception:
            return df


def _flash_format_map(kind: str) -> Dict[str, str]:
    """Best-effort formatting (commas + $) for Styler rendering."""
    k = str(kind or "").lower().strip()
    if k == "positions":
        return {
            "Price": "${:,.2f}",
            "Entry": "${:,.2f}",
            "Value": "${:,.2f}",
            "P/L $": "${:,.2f}",
            "Stop": "${:,.2f}",
            "TP1": "${:,.2f}",
            "TP2": "${:,.2f}",
            "Shares": "{:,.2f}",
            "P/L %": "{:,.2f}",
            "Stop Buffer %": "{:,.2f}",
            "TP1 Gap %": "{:,.2f}",
            "TP2 Gap %": "{:,.2f}",
            "Weight %": "{:,.2f}",
            "Days In Trade": "{:,.0f}",
            "Time Stop (days)": "{:,.0f}",
        }
    if k == "watchlist":
        return {
            "WL Pri": "{:,.0f}",
            "Alloc $": "${:,.0f}",
            "Planned Shares": "{:,.0f}",
            "Price": "${:,.2f}",
            "Trigger Px": "${:,.2f}",
            "Distance %": "{:,.2f}",
        }
    return {}


# =========================
# Public API
# =========================

def render_table(df: Any, kind: str = "generic", height: Optional[int] = None, **kwargs: Any) -> None:
    """Render a dataframe with stable formatting (visual-only).

    Parameters
    ----------
    df:
        DataFrame (or coercible). If a Pandas Styler is passed, we attempt to render it.
    kind:
        Hint for optional formatting rules ("positions", "watchlist", "alerts", ...).
    height:
        Optional Streamlit dataframe height.
    kwargs:
        Forwarded to st.dataframe (best-effort).

    Safety
    ------
    - Never mutates the input DF.
    - Rendering errors must not crash the caller.
    """
    if df is None:
        return
    if st is None:
        return

    k = str(kind or "generic").strip().lower()

    # If a Styler was passed, try directly first.
    try:
        if hasattr(df, "_repr_html_") and not isinstance(df, pd.DataFrame):
            _df_show(df, hide_index=True, height=height, **kwargs)
            return
    except Exception:
        pass

    d = _round_df_for_display(_coerce_df(df))

    # Optional: Bloomberg-style flash on numeric changes (positions/watchlist)
    try:
        flash_on = bool(st.session_state.get("flash_changes", False))
    except Exception:
        flash_on = False

    if flash_on and k in {"positions", "watchlist"}:
        try:
            _id_col = "Ticker" if ("Ticker" in d.columns) else ""
            cols: List[str]
            if k == "positions":
                cols = ["Price", "P/L %", "P/L $", "Value", "Stop Buffer %", "TP1 Gap %", "TP2 Gap %"]
            else:
                cols = ["Price", "Trigger Px", "Distance %"]
            fade_s = _flash_fade_seconds()
            marks = _flash_track_cells(d, table_key=f"flash::{k}", id_col=_id_col, cols=cols, fade_s=fade_s)
            sty = _flash_apply_style(d, marks, id_col=_id_col, fade_s=fade_s)
            fmt = _flash_format_map(k)
            if fmt:
                try:
                    sty = sty.format(fmt, na_rep="—")
                except Exception:
                    pass
            _df_show(sty, hide_index=True, height=height, **kwargs)
            return
        except Exception:
            # Fall back to column_config rendering on any Styler incompatibility
            pass

    # Soft fade watchlist styling (Distance % only) — best-effort
    if k == "watchlist" and (not flash_on):
        try:
            from .views import style_watchlist  # local import to avoid import-time weight
            sty = style_watchlist(d)
            fmt = _flash_format_map("watchlist")
            if fmt:
                try:
                    sty = sty.format(fmt, na_rep="—")
                except Exception:
                    pass
            _df_show(sty, hide_index=True, height=height, **kwargs)
            return
        except Exception:
            pass

    # Column config (best-effort; don't block older Streamlit builds)
    col_cfg = None
    col_cfg_fallback = None

    # Tooltip helper (optional)
    try:
        from .glossary import tooltip as help_tooltip  # type: ignore
    except Exception:  # pragma: no cover
        def help_tooltip(_term: str) -> str:  # type: ignore
            return ""

    try:
        if hasattr(st, "column_config"):
            cc = st.column_config

            if k == "alerts":
                col_cfg = {
                    "⚑": cc.TextColumn(" ", help="Priority badge", width="small"),
                    "Priority": cc.TextColumn(width="small"),
                    "Ticker": cc.TextColumn(width="small"),
                    "Alert": cc.TextColumn(width="medium"),
                    "Detail": cc.TextColumn(width="large"),
                }

            elif k == "positions":
                col_cfg = {
                    "Attention": cc.TextColumn(width="small"),
                    "Ticker": cc.TextColumn(width="small"),
                    "Lvl Src": cc.TextColumn(width="small", help="Source tags for execution levels: W=Workbook, P=Plan, —=missing. (S=Stop, T1=TP1, T2=TP2, TS=Time Stop)."),

                    "Stop Src": cc.TextColumn(width="small", help="Source used for Stop (WB or PLAN)."),

                    "TP1 Src": cc.TextColumn(width="small", help="Source used for TP1 (WB or PLAN)."),

                    "TP2 Src": cc.TextColumn(width="small", help="Source used for TP2 (WB or PLAN)."),

                    "TimeStop Src": cc.TextColumn(width="small", help="Source used for Time Stop (WB or PLAN)."),

                    "Price": cc.NumberColumn(format="$%.2f", width="small"),

                    "Entry": cc.NumberColumn(format="$%.2f", width="small"),

                    "Shares": cc.NumberColumn(format="%.2f", width="small"),

                    "Value": cc.NumberColumn(format="$%.2f", width="small"),

                    "P/L %": cc.NumberColumn(format="%.2f", width="small"),

                    "P/L $": cc.NumberColumn(format="$%.2f", width="small"),

                    "Stop": cc.NumberColumn(format="$%.2f", width="small", help=help_tooltip("Stop")),

                    "Stop Buffer %": cc.NumberColumn(format="%.2f", width="small", help=help_tooltip("Stop Buffer %")),

                    "TP1": cc.NumberColumn(format="$%.2f", width="small", help=help_tooltip("TP1 / TP2")),

                    "TP1 Gap %": cc.NumberColumn(format="%.2f", width="small", help=help_tooltip("TP1 Gap %")),

                    "TP2": cc.NumberColumn(format="$%.2f", width="small", help=help_tooltip("TP1 / TP2")),

                    "TP2 Gap %": cc.NumberColumn(format="%.2f", width="small", help=help_tooltip("TP2 Gap %")),

                    "Weight %": cc.NumberColumn(format="%.2f", width="small"),

                    "Days In Trade": cc.NumberColumn(format="%.0f", width="small"),

                    "Time Stop (days)": cc.NumberColumn(format="%.0f", width="small", help=help_tooltip("Time Stop")),

                    "Top Alert": cc.TextColumn(width="medium"),

                    "Notes": cc.TextColumn(width="large"),

                }
                # Fallback formatting for older Streamlit builds (no grouping commas)
                col_cfg_fallback = col_cfg

            elif k == "watchlist":
                col_cfg = {
                    "Tier": cc.TextColumn(width="small"),

                    "WL Pri": cc.NumberColumn("WL Priority", format="%.0f", width="small"),

                    "Ticker": cc.TextColumn(width="small"),

                    "Alloc $": cc.NumberColumn(format="$%.0f", width="small"),

                    "Planned Shares": cc.NumberColumn(format="%.0f", width="small"),

                    "Price": cc.NumberColumn(format="$%.2f", width="small"),

                    "Trigger Type": cc.TextColumn(width="small"),

                    "Trigger Px": cc.NumberColumn(format="$%.2f", width="small"),

                    "Distance %": cc.NumberColumn(format="%.2f", width="small"),

                    "Side": cc.TextColumn(width="small"),

                    "Actionable": cc.CheckboxColumn(width="small"),

                    "Restricted?": cc.TextColumn(width="small"),

                    "Trigger": cc.TextColumn(width="large"),

                    "Action": cc.TextColumn(width="large"),

                }
                col_cfg_fallback = col_cfg
    except Exception:
        col_cfg = None
        col_cfg_fallback = None

    # Render with best effort (no UI crash)
    try:
        if col_cfg:
            _df_show(d, hide_index=True, column_config=col_cfg, height=height, **kwargs)
        else:
            _df_show(d, hide_index=True, height=height, **kwargs)
        return
    except Exception:
        # Second attempt: safe formats (older Streamlit builds may reject some kwargs)
        try:
            if col_cfg_fallback:
                _df_show(d, hide_index=True, column_config=col_cfg_fallback, height=height, **kwargs)
                return
        except Exception:
            pass

    _df_show(d, hide_index=True, height=height, **kwargs)
