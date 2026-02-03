"""UI components (Streamlit helpers).

Release: v10.0.1 (2026-02-03)
Scope
-----
Pure presentation helpers (HTML/CSS wrappers) used to reduce “developer UI” feel.
These functions must never change parsing, pricing, or protocol outputs.

Note (v3.2 build 2026-01-25.8)
--------------------
We rely on Streamlit's native code-block copy control (top-right of st.code)
and intentionally avoid custom copy buttons to keep the cockpit UI clean.
"""

from __future__ import annotations

from typing import Dict, Optional

import streamlit as st


def bubble(title: str, body: str, tone: str = "info") -> None:
    """Render a compact 'comment bubble' callout."""
    tone = (tone or "info").strip().lower()
    if tone not in {"info", "warn", "bad", "good"}:
        tone = "info"
    st.markdown(
        f"""
<div class="stockos-bubble bubble-{tone}">
  <div class="bubble-title">{title}</div>
  <div class="bubble-body">{body}</div>
</div>
""",
        unsafe_allow_html=True,
    )


def kv_card(title: str, kv: Dict[str, str], footer: Optional[str] = None) -> None:
    """Render a compact key/value card."""
    rows = []
    for k, v in kv.items():
        rows.append(f'<div class="stockos-kv"><span class="stockos-muted">{k}</span><br/><b>{v}</b></div>')
    grid = '<div class="stockos-card-grid">' + "".join(rows) + "</div>"
    foot = f'<div class="stockos-divider"></div><div class="stockos-muted">{footer}</div>' if footer else ""
    st.markdown(
        f"""
<div class="stockos-card">
  <div class="stockos-card-header">
    <div class="stockos-card-title">{title}</div>
  </div>
  {grid}
  {foot}
</div>
""",
        unsafe_allow_html=True,
    )


def code_with_copy(text: str, *, label: str = "Copy", key: str | None = None, language: str = "text") -> None:
    """Render a code block (native Streamlit copy control).

    Parameters are kept for backward compatibility with earlier call sites.
    """
    st.code(str(text or ""), language=language)


def apply_watchlist_styling(df):
    """Back-compat wrapper for watchlist styling.

    v4.0.3: Styling moved to views.style_watchlist() (tints only the Distance % column).
    """
    try:
        from .views import style_watchlist

        return style_watchlist(df)
    except Exception:
        # Safe-fail: return unstyled dataframe rather than crashing the UI.
        return df
