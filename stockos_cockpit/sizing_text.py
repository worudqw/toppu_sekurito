"""Sizing text builder (canonical, drift-resistant).

Release: v10.0.1 (2026-02-03)
Purpose
-------
Provide ONE canonical builder for the `Size:` line used in pings and watchlist tiles.

This is **presentation only** (visual/advisory):
- Workbook remains the state machine.
- Not a recommendation engine.

Used by:
- Ping Console (canonical)
- Legacy watchlist tiles (advanced/deprecated surface)
"""

from __future__ import annotations

from typing import Dict, List, Optional

from .utils import safe_float
from .sizing_engine import extract_deployable_cash


def _fmt_usd0(x: Optional[float], empty: str = "—") -> str:
    v = safe_float(x)
    if v is None:
        return empty
    try:
        return f"${float(v):,.0f}"
    except Exception:
        return empty


def _fmt_shares(x: Optional[float], digits: int = 0, empty: str = "—") -> str:
    v = safe_float(x)
    if v is None:
        return empty
    try:
        if digits <= 0 and abs(v - round(v)) < 1e-9:
            return f"{int(round(v)):,}"
        return f"{float(v):,.{digits}f}"
    except Exception:
        return empty


def cash_cap_str(cash_left: Optional[float], px: Optional[float]) -> str:
    """Compact, actionable max-affordable shares string (visual-only)."""
    cash = safe_float(cash_left)
    price = safe_float(px)
    if cash is None or price is None or price <= 0:
        return ""
    try:
        max_frac = cash / price
        max_whole = int(max_frac)  # floor
        if max_whole >= 1:
            sh = f"{max_whole:,} sh"
        elif max_frac > 0:
            sh = f"~{max_frac:.3f} sh frac"
        else:
            sh = "0 sh"
        return f"CashCap {_fmt_usd0(cash)} → {sh} @ {price:.2f}"
    except Exception:
        return ""


def plan_size_str(alloc_usd: Optional[float], planned_shares: Optional[float], px: Optional[float]) -> str:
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


def build_size_text(
    *,
    metrics: Optional[Dict[str, object]] = None,
    cash_left: Optional[float] = None,
    price_anchor: Optional[float] = None,
    alloc_usd: Optional[float] = None,
    planned_shares: Optional[float] = None,
    rec_text: str = "",
    include_cash_cap: bool = True,
    sep: str = " | ",
) -> str:
    """Build the canonical Size string.

    Order (stable)
    --------------
    1) CashCap (if deployable cash known)
    2) Plan sizing (alloc/shares)
    3) Recommended sizing hint (Rec ...)

    Notes
    -----
    - This output is presentation-only and may be approximate.
    """
    parts: List[str] = []

    # CashCap
    if include_cash_cap:
        cash = safe_float(cash_left)
        if cash is None and isinstance(metrics, dict):
            try:
                cash = safe_float(extract_deployable_cash(metrics))
            except Exception:
                cash = None
        cc = cash_cap_str(cash, price_anchor)
        if cc:
            parts.append(cc)

    # Plan sizing
    ps = plan_size_str(alloc_usd, planned_shares, price_anchor)
    if ps:
        parts.append(ps)

    # Recommended sizing hint
    rt = str(rec_text or "").strip()
    if rt and rt != "No Rec":
        parts.append(f"Rec {rt}")

    return sep.join([p for p in parts if p]).strip()
