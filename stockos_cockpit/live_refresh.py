"""Live refresh controller (auto-refresh + TTL helpers).

Release: v10.0.1 (2026-02-03)
Scope
-----
- Visual-only cockpit concerns (does not mutate workbook state).
- Provides a single, drift-resistant place for:
  - Auto-refresh gating (streamlit-autorefresh optional)
  - LIVE price cache TTL computation

Why
---
Legacy `account_cockpit.py` accumulated refresh + TTL logic in-line. This module is
the first step of decontamination: call-site stays simple; behavior stays identical.

Hard rule
---------
Workbook (.xlsx) remains the state machine (authoritative).
"""

from __future__ import annotations

from typing import Callable, Optional

# Streamlit is optional for QA/CLI usage
try:  # pragma: no cover
    import streamlit as st  # type: ignore
except Exception:  # pragma: no cover
    st = None  # type: ignore

from .time_utils import interval_to_seconds, us_market_open_now


def compute_ttl_s(
    *,
    interval: str,
    auto_refresh: bool,
    refresh_seconds: Optional[int],
) -> int:
    """Compute a cache TTL (seconds) for LIVE price fetches.

    Design
    ------
    - If auto-refresh is enabled, TTL is slightly under the refresh cadence so each
      scheduled rerun fetches fresh data.
    - If auto-refresh is OFF, TTL is bounded to avoid stale visuals:
      max(60, min(interval_s, 300)) with a floor of 20.
    - Always clamp to safe minimums to avoid rapid-fire API calls.

    This is *display-only* cadence control. It does not change any trading logic.
    """
    try:
        interval_s = int(interval_to_seconds(interval))
    except Exception:
        interval_s = 60

    try:
        rs = int(refresh_seconds) if refresh_seconds is not None else 0
    except Exception:
        rs = 0

    if bool(auto_refresh) and rs > 0:
        desired = rs
        return max(5, desired - 2)

    desired = max(60, min(interval_s, 300))
    return max(20, desired)


def maybe_autorefresh(
    *,
    enabled: bool,
    refresh_seconds: Optional[int],
    interval: str,
    st_autorefresh: Optional[Callable[..., object]],
    market_open_fn: Optional[Callable[[], bool]] = None,
    key: str = "auto_refresh_tick",
) -> None:
    """Invoke streamlit-autorefresh if installed and allowed.

    Behavior
    --------
    - If `enabled` is False: do nothing.
    - If streamlit-autorefresh is missing: show a friendly warning (no crash).
    - Pause intraday auto-refresh when US market is closed (unless interval == '1d').
    - Never raises — the cockpit must not crash due to refresh helpers.
    """
    if not enabled:
        return
    if st is None:
        return

    if st_autorefresh is None:
        st.warning("Auto-refresh needs streamlit-autorefresh. Install: pip install streamlit-autorefresh")
        return

    try:
        rs = int(refresh_seconds) if refresh_seconds is not None else 0
    except Exception:
        rs = 0
    if rs <= 0:
        return

    is_intraday = str(interval or "").strip().lower() != "1d"

    try:
        market_open = market_open_fn() if market_open_fn is not None else us_market_open_now()
    except Exception:
        market_open = True  # degrade gracefully

    if (not market_open) and is_intraday:
        st.caption("Market closed — auto-refresh paused (intraday).")
        return

    try:
        st_autorefresh(interval=int(rs) * 1000, key=key)
    except Exception:
        return
