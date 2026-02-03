"""Trigger Logic (cockpit, advisory).

Release: v10.0.1 (2026-02-03)
Objective
---------
Decouple proximity / trigger scanning from UI rendering to enable:
- programmatic trigger discovery (Ping Console auto-fill)
- shared semantics across Watchlist view + Alerts

This module delegates all distance/banding math to `near_scoring.py` to avoid drift.

Hard rules
----------
- Advisory only: never mutates workbook/plan.
- Never invent prices. Requires `prices` input.
- Does not execute trades or generate recommendations for restricted picks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple, Union

import pandas as pd

from .near_scoring import (
    DEFAULT_NEAR_STOP_PCT,
    DEFAULT_NEAR_TRIGGER_PCT,
    adjusted_near_pct,
    compute_level_proximity,
    is_actionable_distance,
    proximity_band,
)
from .utils import infer_trigger_type, safe_float, safe_int, norm_tier, pick_num, infer_trigger_px


_TRIGGER_TYPES = {"Entry L1", "Entry L2", "TP1", "TP2", "Invalidation"}


@dataclass(frozen=True)
class ActionableEvent:
    """A programmatic trigger/alert event that can drive Ping auto-fill (advisory)."""
    source: str  # "WATCHLIST" | "POSITION"
    ticker: str
    triggered: str  # one of _TRIGGER_TYPES (ping-compatible)
    current_price: Optional[float]
    trigger_px: Optional[float]
    distance_pct: Optional[float]
    side: Optional[str]  # Above | Below
    actionable: bool
    context: str  # 1-liner (ping-friendly)
    # drift-sensitive derived signals (advisory-only; used for consistent labeling)
    near_threshold_pct: Optional[float] = None
    band: Optional[str] = None
    vol20_ann: Optional[float] = None

    # watchlist metadata (optional)
    tier: Optional[str] = None
    wl_priority: Optional[int] = None
    bucket: Optional[str] = None  # OPEN | CANDIDATE (for watchlist)
    restricted: bool = False

    def label(self) -> str:
        """Human label for dropdowns (stable + compact)."""
        bits: List[str] = [self.ticker, self.triggered]

        if isinstance(self.trigger_px, (int, float)):
            bits.append(f"@ {self.trigger_px:.2f}")
        if isinstance(self.current_price, (int, float)):
            bits.append(f"px {self.current_price:.2f}")
        if isinstance(self.distance_pct, (int, float)):
            bits.append(f"{self.distance_pct:.2f}% {self.side or ''}".strip())
        if self.band and self.band != "—":
            bits.append(self.band)

        if self.bucket:
            bits.append(self.bucket)
        if self.tier and self.tier != "—":
            bits.append(self.tier)
        if self.wl_priority is not None:
            bits.append(f"Pri {self.wl_priority}")
        if self.restricted:
            bits.append("RESTRICTED")

        return " — ".join([b for b in bits if str(b).strip()])


def _norm_tier(x: object) -> str:
    """Back-compat wrapper (centralized in utils to prevent drift)."""
    try:
        return norm_tier(x)
    except Exception:
        return ""


def _safe_int(x: object) -> Optional[int]:
    """Back-compat wrapper (centralized in utils to prevent drift)."""
    return safe_int(x)


def _pick_num(d: Dict, keys: Sequence[str]) -> Optional[float]:
    """Back-compat wrapper (centralized in utils to prevent drift)."""
    try:
        return pick_num(d, list(keys))
    except Exception:
        return None


def _infer_trigger_px(item: Dict, trigger_type: str) -> Optional[float]:
    """Strict trigger price extraction (Protocol-aligned).

    Protocol v4.3+ contract: `trigger_px` is REQUIRED for watchlist items.
    We intentionally do **not** fall back to entry_l1/entry_l2 because that
    permissiveness masks ambiguous/lazy plan packets.
    """
    try:
        return infer_trigger_px(item, trigger_type=trigger_type)
    except Exception:
        return None


def _coerce_open_tickers(positions: object) -> List[str]:
    """Try to infer open tickers from positions input (DataFrame or list-of-dicts)."""
    out: List[str] = []
    try:
        if isinstance(positions, pd.DataFrame) and "Ticker" in positions.columns:
            out = [str(x).upper().strip() for x in positions["Ticker"].tolist() if str(x).strip()]
    except Exception:
        out = []
    if out:
        return out

    try:
        if isinstance(positions, list):
            for it in positions:
                if isinstance(it, dict):
                    t = str(it.get("ticker") or "").upper().strip()
                    if t:
                        out.append(t)
    except Exception:
        out = []
    return out


def scan_opportunities(
    positions: Union[pd.DataFrame, List[Dict], Dict, None],
    watchlist: Union[List[Dict], None],
    prices: Dict[str, float],
    *,
    near_pct_watchlist: float = DEFAULT_NEAR_TRIGGER_PCT,
    near_pct_stop: float = DEFAULT_NEAR_STOP_PCT,
    near_pct_tp: float = DEFAULT_NEAR_TRIGGER_PCT,
    include_non_actionable_watchlist: bool = False,
    open_tickers: Optional[Iterable[str]] = None,
    restricted_picks: Optional[Iterable[str]] = None,
    vol20_map: Optional[Dict[str, float]] = None,
) -> List[ActionableEvent]:
    """Scan positions + watchlist for ping-compatible actionable events.

    Parameters
    ----------
    positions:
        Plan Packet "positions" (list of dicts) OR a positions DataFrame.
        If levels are missing, only watchlist scanning may produce events.
    watchlist:
        Plan Packet watchlist list-of-dicts.
    prices:
        dict[ticker] -> latest price (visual-only).
    near_pct_watchlist:
        Base actionable proximity threshold for watchlist triggers.
    near_pct_stop:
        Base "near stop" threshold for positions invalidation alerts.
    near_pct_tp:
        Base actionable proximity threshold for *position* TP alerts (TP1/TP2).
    include_non_actionable_watchlist:
        If True, include watchlist items even when not actionable (for table building).
    open_tickers:
        Optional explicit open ticker list (Workbook-authoritative). Used for watchlist bucket tagging.
    restricted_picks:
        Optional restricted ticker list (Workbook-authoritative). Events are still surfaced but flagged.
    vol20_map:
        Optional dict[ticker] -> vol20 annualized (fraction). Enables volatility-aware near thresholds.
    """
    restricted_set = set([str(x).upper().strip() for x in (restricted_picks or []) if str(x).strip()])
    open_set = set([str(x).upper().strip() for x in (open_tickers or []) if str(x).strip()])
    if not open_set:
        open_set = set([str(x).upper().strip() for x in _coerce_open_tickers(positions) if str(x).strip()])

    vol20_map = vol20_map if isinstance(vol20_map, dict) else {}

    events: List[ActionableEvent] = []

    # ---- Positions → TP/Invalidation events ----
    pos_list: List[Dict] = []
    if isinstance(positions, dict):
        # tolerate callers passing the entire plan packet (defensive: filter non-dicts)
        raw_pos = positions.get("positions", [])
        if isinstance(raw_pos, list):
            pos_list = [it for it in raw_pos if isinstance(it, dict)]
        else:
            pos_list = []
    elif isinstance(positions, list):
        pos_list = [it for it in positions if isinstance(it, dict)]
    elif isinstance(positions, pd.DataFrame):
        # DataFrame path: allow columns Stop/TP1/TP2 if present
        try:
            for _, r in positions.iterrows():
                pos_list.append({k: r.get(k) for k in positions.columns})
        except Exception:
            pos_list = []

    for it in pos_list:
        if not isinstance(it, dict):
            continue
        try:
            t = str(it.get("ticker") if "ticker" in it else it.get("Ticker") or "").upper().strip()
            if not t:
                continue

            # If open_set is workbook-authoritative and this ticker isn't open, ignore position events
            if open_set and t not in open_set:
                continue

            px = safe_float(prices.get(t))
            vol20 = safe_float(vol20_map.get(t))

            stop = _pick_num(it, ["stop", "stop_px", "stop_price", "invalidation", "invalidation_px", "stop level"])
            tp1 = _pick_num(it, ["tp1", "tp1_px", "target1", "target_1", "tp 1"])
            tp2 = _pick_num(it, ["tp2", "tp2_px", "target2", "target_2", "tp 2"])

            # Invalidation (stop) — broken or near
            if px is not None and stop is not None:
                dist, side = compute_level_proximity(px, stop)
                thr_stop = adjusted_near_pct(near_pct_stop, vol20, kind="stop")

                if px <= stop:
                    ctx = f"STOP BROKEN (HIT): px {px:.2f} <= stop {stop:.2f}"
                    events.append(
                        ActionableEvent(
                            source="POSITION",
                            ticker=t,
                            triggered="Invalidation",
                            current_price=px,
                            trigger_px=stop,
                            distance_pct=dist,
                            side=side,
                            actionable=True,
                            context=ctx,
                            near_threshold_pct=thr_stop,
                            band="HIT",
                            vol20_ann=vol20,
                            bucket="OPEN",
                            restricted=(t in restricted_set),
                        )
                    )
                else:
                    # Near stop (within thr_stop)
                    if is_actionable_distance(dist, thr_stop):
                        band = proximity_band(dist, thr_stop)
                        ctx = f"NEAR STOP ({band}): {dist:.2f}% {side} stop {stop:.2f} (≤{thr_stop:.2f}%)"
                        events.append(
                            ActionableEvent(
                                source="POSITION",
                                ticker=t,
                                triggered="Invalidation",
                                current_price=px,
                                trigger_px=stop,
                                distance_pct=dist,
                                side=side,
                                actionable=True,
                                context=ctx,
                                near_threshold_pct=thr_stop,
                                band=band,
                                vol20_ann=vol20,
                                bucket="OPEN",
                                restricted=(t in restricted_set),
                            )
                        )

            # Profit targets (positions): HIT + NEAR (operator decides; advisory-only)
            if px is not None and tp1 is not None:
                dist, side = compute_level_proximity(px, tp1)
                thr_tp = adjusted_near_pct(near_pct_tp, vol20, kind="tp")

                if px >= tp1:
                    events.append(
                        ActionableEvent(
                            source="POSITION",
                            ticker=t,
                            triggered="TP1",
                            current_price=px,
                            trigger_px=tp1,
                            distance_pct=dist,
                            side=side,
                            actionable=True,
                            context=f"TP1 HIT (HIT): px {px:.2f} >= {tp1:.2f}",
                            near_threshold_pct=thr_tp,
                            band="HIT",
                            vol20_ann=vol20,
                            bucket="OPEN",
                            restricted=(t in restricted_set),
                        )
                    )
                elif is_actionable_distance(dist, thr_tp):
                    band = proximity_band(dist, thr_tp)
                    events.append(
                        ActionableEvent(
                            source="POSITION",
                            ticker=t,
                            triggered="TP1",
                            current_price=px,
                            trigger_px=tp1,
                            distance_pct=dist,
                            side=side,
                            actionable=True,
                            context=f"TP1 NEAR ({band}): {dist:.2f}% {side} {tp1:.2f} (≤{thr_tp:.2f}%)",
                            near_threshold_pct=thr_tp,
                            band=band,
                            vol20_ann=vol20,
                            bucket="OPEN",
                            restricted=(t in restricted_set),
                        )
                    )

            if px is not None and tp2 is not None:
                dist, side = compute_level_proximity(px, tp2)
                thr_tp = adjusted_near_pct(near_pct_tp, vol20, kind="tp")

                if px >= tp2:
                    events.append(
                        ActionableEvent(
                            source="POSITION",
                            ticker=t,
                            triggered="TP2",
                            current_price=px,
                            trigger_px=tp2,
                            distance_pct=dist,
                            side=side,
                            actionable=True,
                            context=f"TP2 HIT (HIT): px {px:.2f} >= {tp2:.2f}",
                            near_threshold_pct=thr_tp,
                            band="HIT",
                            vol20_ann=vol20,
                            bucket="OPEN",
                            restricted=(t in restricted_set),
                        )
                    )
                elif is_actionable_distance(dist, thr_tp):
                    band = proximity_band(dist, thr_tp)
                    events.append(
                        ActionableEvent(
                            source="POSITION",
                            ticker=t,
                            triggered="TP2",
                            current_price=px,
                            trigger_px=tp2,
                            distance_pct=dist,
                            side=side,
                            actionable=True,
                            context=f"TP2 NEAR ({band}): {dist:.2f}% {side} {tp2:.2f} (≤{thr_tp:.2f}%)",
                            near_threshold_pct=thr_tp,
                            band=band,
                            vol20_ann=vol20,
                            bucket="OPEN",
                            restricted=(t in restricted_set),
                        )
                    )
        except Exception:
            continue

    # ---- Watchlist → proximity events ----
    wl_list = watchlist if isinstance(watchlist, list) else []
    for item in (wl_list or []):
        if not isinstance(item, dict):
            continue
        t = str(item.get("ticker") or "").upper().strip()
        if not t:
            continue

        trig_text = str(item.get("trigger") or "").strip()
        trigger_type = str(item.get("trigger_type") or "").strip() or infer_trigger_type(trig_text)
        if trigger_type not in _TRIGGER_TYPES:
            # keep scan ping-compatible
            trigger_type = infer_trigger_type(trig_text)
            if trigger_type not in _TRIGGER_TYPES:
                trigger_type = "Entry L1"

        lvl = _infer_trigger_px(item, trigger_type)
        px = safe_float(prices.get(t))
        vol20 = safe_float(vol20_map.get(t))

        thr_wl = adjusted_near_pct(near_pct_watchlist, vol20, kind="watchlist")
        dist, side = compute_level_proximity(px, lvl)
        actionable = is_actionable_distance(dist, thr_wl)
        band = proximity_band(dist, thr_wl) if dist is not None else "—"

        if (not actionable) and (not include_non_actionable_watchlist):
            continue

        tier = _norm_tier(item.get("tier") if "tier" in item else item.get("Tier"))
        pri = _safe_int(item.get("priority") if "priority" in item else item.get("WL Pri"))
        bucket = "OPEN" if t in open_set else "CANDIDATE"

        ctx = " ".join((trig_text or "").split())[:140]
        if lvl is None:
            ctx = ("⚠ MISSING trigger_px | " + ctx) if ctx else "⚠ MISSING trigger_px"
        elif (dist is not None) and (side is not None):
            ctx = (ctx + f" | {band} {dist:.2f}% {side} (≤{thr_wl:.2f}%)").strip(" |")

        events.append(
            ActionableEvent(
                source="WATCHLIST",
                ticker=t,
                triggered=trigger_type,
                current_price=px,
                trigger_px=lvl,
                distance_pct=dist,
                side=side,
                actionable=bool(actionable),
                context=ctx,
                near_threshold_pct=thr_wl,
                band=band,
                vol20_ann=vol20,
                tier=tier or "—",
                wl_priority=pri,
                bucket=bucket,
                restricted=(t in restricted_set),
            )
        )

    # Stable sort: actionable first, then source (POSITION first), then band, then distance, then ticker.
    band_rank = {"HIT": 0, "IMMINENT": 1, "NEAR": 2, "WATCH": 3, "FAR": 4, "—": 9, None: 9}

    def _k(e: ActionableEvent):
        a = 0 if e.actionable else 1
        src = 0 if e.source == "POSITION" else 1
        b = band_rank.get(e.band, 9)
        d = e.distance_pct if e.distance_pct is not None else 9999.0
        return (a, src, b, d, e.ticker, e.triggered)

    return sorted(events, key=_k)
