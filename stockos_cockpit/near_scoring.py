"""Near-scoring + volatility-aware proximity thresholds (cockpit, advisory).

Release: v10.0.1 (2026-02-03)
Goal
----
Unify "near" semantics across:
- position stop / invalidation alerts
- position TP alerts
- watchlist trigger proximity
- Ping Console smart trigger scan

This ships with:
- a deterministic spec (constants + formulas in this module; mirrored in Protocol)
- QA guardrails to prevent silent threshold drift

Hard rules
----------
- Advisory only: never mutates workbook/plan.
- No trade recommendations; this is a *measurement + surfacing* layer.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

from .constants import PROTOCOL_VERSION
from .utils import safe_float


# ============================================================
# Deterministic Spec (v8.0.0) — "Near scoring"
# ============================================================
#
# distance_pct = abs(px / level - 1) * 100
# actionable := distance_pct <= near_threshold_pct
#
# Volatility-aware adjustment (optional, when vol20 is available):
#   vol_d_pct = (vol20_ann / sqrt(252)) * 100
#   near_threshold_pct = max(base_near_pct, min(vol_d_pct * vol_mult, cap_pct))
#
# Banding (distance-to-level bands):
#   IMMINENT  : distance_pct <= near_threshold_pct * 0.33
#   NEAR      : distance_pct <= near_threshold_pct
#   WATCH     : distance_pct <= near_threshold_pct * 2.00
#   FAR       : otherwise
#
# IMPORTANT:
# - This is a *process* and *attention* signal, not an ROI guarantee.
# - Any change to the numbers below should be treated as drift-sensitive and must be paired with:
#   Protocol + PatchNotes + QA snapshot updates.

DEFAULT_NEAR_STOP_PCT: float = 0.50
DEFAULT_NEAR_TRIGGER_PCT: float = 0.75

VOL_WINDOW_DAYS: int = 20
TRADING_DAYS_PER_YEAR: int = 252

_VOL_AWARE_CFG: Dict[str, Dict[str, float]] = {
    # Stops are typically tight; we keep the vol-mult smaller.
    "stop": {"vol_mult": 0.25, "cap_pct": 2.00},
    # Profit targets / triggers can tolerate slightly wider near bands on volatile names.
    "tp": {"vol_mult": 0.40, "cap_pct": 2.50},
    "watchlist": {"vol_mult": 0.40, "cap_pct": 2.50},
}

_BAND_MULTIPLIERS: Dict[str, float] = {
    "IMMINENT": 0.33,
    "NEAR": 1.00,
    "WATCH": 2.00,
}

# Export a machine-readable spec for QA (and for future UI surfacing).
NEAR_SCORING_SPEC: Dict[str, object] = {
    "spec_version": PROTOCOL_VERSION,
    "distance_pct_formula": "abs(px/level - 1) * 100",
    "vol_window_days": VOL_WINDOW_DAYS,
    "trading_days_per_year": TRADING_DAYS_PER_YEAR,
    "defaults": {
        "near_stop_pct": DEFAULT_NEAR_STOP_PCT,
        "near_trigger_pct": DEFAULT_NEAR_TRIGGER_PCT,
    },
    "volatility_aware": _VOL_AWARE_CFG,
    "band_multipliers": _BAND_MULTIPLIERS,
}


def compute_level_proximity(
    current_price: Optional[float],
    level_px: Optional[float],
) -> Tuple[Optional[float], Optional[str]]:
    """Return (distance_pct, side) for proximity-to-level.

    distance_pct = abs(px/lvl - 1) * 100
    side = "Above" if px >= lvl else "Below"
    """
    px = safe_float(current_price)
    lvl = safe_float(level_px)
    if px is None or lvl is None or lvl == 0:
        return None, None
    dist_pct = abs(px / lvl - 1.0) * 100.0
    side = "Above" if px >= lvl else "Below"
    return float(dist_pct), side


def is_actionable_distance(distance_pct: Optional[float], near_pct: float) -> bool:
    """True if the distance is within the near threshold (defensive)."""
    try:
        return (distance_pct is not None) and (float(distance_pct) <= float(near_pct))
    except Exception:
        return False


def compute_vol20_ann(returns: pd.Series, window: int = VOL_WINDOW_DAYS) -> Optional[float]:
    """Compute rolling 20d annualized volatility from daily returns.

    Notes
    -----
    - returns are expected to be daily fractional returns (e.g., 0.01 for +1%).
    - This is a best-effort helper: returns None when insufficient data exists.
    """
    try:
        s = returns.dropna()
        if s.size < window:
            return None
        r = s.iloc[-window:].astype(float).to_numpy()
        # ddof=0 => deterministic; avoids small-sample wobble
        vol_d = float(np.std(r, ddof=0))
        if not np.isfinite(vol_d):
            return None
        return float(vol_d * np.sqrt(float(TRADING_DAYS_PER_YEAR)))
    except Exception:
        return None


def vol_ann_to_daily_pct(vol_ann: Optional[float]) -> Optional[float]:
    """Convert annualized volatility (fraction) to daily volatility in percent."""
    try:
        if vol_ann is None:
            return None
        v = float(vol_ann)
        if not np.isfinite(v):
            return None
        return float(abs(v) / np.sqrt(float(TRADING_DAYS_PER_YEAR)) * 100.0)
    except Exception:
        return None


def default_base_near_pct(kind: str) -> float:
    k = str(kind or "").strip().lower()
    if k == "stop":
        return float(DEFAULT_NEAR_STOP_PCT)
    return float(DEFAULT_NEAR_TRIGGER_PCT)


def adjusted_near_pct(
    base_near_pct: Optional[float],
    vol20_ann: Optional[float],
    *,
    kind: str,
) -> float:
    """Volatility-aware near threshold (% distance).

    Rules
    -----
    - If vol20 is missing/unavailable: return base_near_pct (or default).
    - Apply vol-aware widening ONLY upward (never tighten below base).
    - Cap the vol-derived component to prevent runaway thresholds.
    - If the operator sets an unusually large base_near_pct, we respect it (do not clamp it down).
    """
    base = default_base_near_pct(kind) if base_near_pct is None else float(base_near_pct)

    cfg = _VOL_AWARE_CFG.get(str(kind or "").strip().lower(), {})
    vol_mult = float(cfg.get("vol_mult", 0.0) or 0.0)
    cap_pct = cfg.get("cap_pct", None)

    vol_d_pct = vol_ann_to_daily_pct(vol20_ann)
    if vol_d_pct is None or vol_mult <= 0:
        return float(base)

    vol_component = float(vol_d_pct) * float(vol_mult)
    if cap_pct is not None:
        try:
            vol_component = min(float(vol_component), float(cap_pct))
        except Exception:
            pass

    return float(max(base, vol_component))


def proximity_band(distance_pct: Optional[float], near_threshold_pct: float, *, is_hit: bool = False) -> str:
    """Map a distance and threshold into a stable, operator-friendly band label."""
    if is_hit:
        return "HIT"
    if distance_pct is None:
        return "—"
    try:
        d = float(distance_pct)
        thr = float(near_threshold_pct)
        if thr <= 0:
            return "—"
    except Exception:
        return "—"

    if d <= thr * float(_BAND_MULTIPLIERS["IMMINENT"]):
        return "IMMINENT"
    if d <= thr * float(_BAND_MULTIPLIERS["NEAR"]):
        return "NEAR"
    if d <= thr * float(_BAND_MULTIPLIERS["WATCH"]):
        return "WATCH"
    return "FAR"


@dataclass(frozen=True)
class ProximityScore:
    distance_pct: Optional[float]
    side: Optional[str]
    near_threshold_pct: float
    band: str
    actionable: bool


def score_proximity(
    current_price: Optional[float],
    level_px: Optional[float],
    *,
    base_near_pct: Optional[float],
    vol20_ann: Optional[float],
    kind: str,
) -> ProximityScore:
    """Compute a proximity score record (single source of truth)."""
    thr = adjusted_near_pct(base_near_pct, vol20_ann, kind=kind)
    dist, side = compute_level_proximity(current_price, level_px)
    band = proximity_band(dist, thr)
    actionable = is_actionable_distance(dist, thr)
    return ProximityScore(distance_pct=dist, side=side, near_threshold_pct=thr, band=band, actionable=bool(actionable))
