"""Convexity Advisory Pack (cockpit-only, indicators).

Release: v10.0.1 (2026-02-03)
Goal
----
Provide *convexity-shaped* advisory measurements that are:
- deterministic (scenario-based; no implied "true" distribution)
- workbook-safe (never mutates workbook/plan)
- bandwidth-safe (uses existing in-memory prices/returns)

This module is inspired by the research note "The_Heavenly_Sauce.md":
- Jensen-gap proxy convexity score
- Volatility drag proxy (AM–GM gap)
- Regime-aware concentration penalty (Lp + Schur-convex/H-H index)
- Convex friction penalty (size/impact proxy)
- Binding constraint explainer (max penalty component)

Hard rule
---------
Workbook (.xlsx) is the single source of truth (state machine).
"""

from __future__ import annotations

from dataclasses import dataclass
from math import exp, isfinite, sqrt
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .utils import safe_float
from .constants import PROTOCOL_VERSION

# ============================================================
# Deterministic Spec (spec pinned to PROTOCOL_VERSION) — Convexity Advisory Pack
# ============================================================
# This pack is advisory-only. It provides stable, versioned signals that
# summarize convexity-related risks using convex mathematics (AM–GM gap,
# Jensen gap proxy, regime-aware concentration penalties).
# Any change here must be paired with Protocol + PatchNotes + QA updates.

CONVEXITY_PACK_SPEC = {
    'spec_version': PROTOCOL_VERSION,
    'scenario_weights': {
        'loss': 0.55,
        'tp1': 0.30,
        'tp2': 0.15,
    },
    'norm_thresholds': {
        'concentration_hhi': {'lo': 0.15, 'hi': 0.30},
        'vol_drag': {'lo': 0.05, 'hi': 0.15},
        'friction': {'lo': 0.20, 'hi': 0.45},
    },
    'concentration_lp': {
        'risk_off_p': 2.5,
        'neutral_p': 2.0,
        'risk_on_p': 2.0,
    },
}



# -------------------------
# Data containers
# -------------------------


@dataclass(frozen=True)
class ConcentrationSummary:
    """Risk concentration summary (stop-loss dollars, proxy)."""

    p: float
    l1: Optional[float]
    lp: Optional[float]
    lp_over_l1: Optional[float]
    hhi: Optional[float]
    effective_n: Optional[float]
    top_ticker: Optional[str]
    top_share: Optional[float]


@dataclass(frozen=True)
class BindingConstraint:
    """Which penalty is currently binding (largest normalized penalty)."""

    name: str
    score: float
    components: Dict[str, float]


# -------------------------
# Parsing helpers (best-effort)
# -------------------------


def _parse_floats_from_text(s: str) -> List[float]:
    out: List[float] = []
    for tok in str(s).replace(",", " ").replace("$", " ").split():
        try:
            v = float(tok)
        except Exception:
            continue
        if isfinite(v):
            out.append(v)
    return out


def parse_stop_tightest(stop_raw: object) -> Optional[float]:
    """Parse a stop field, returning the *tightest* stop (max) when multiple exist."""
    v = safe_float(stop_raw)
    if v is not None and isfinite(v):
        return float(v)

    s = str(stop_raw or "").strip()
    if not s:
        return None

    # Common patterns from the cockpit: "100 | 105" or "100-105".
    parts: List[str] = []
    if "|" in s:
        parts = [p.strip() for p in s.split("|") if p.strip()]
    elif "-" in s and all(ch.isdigit() or ch in ".- " for ch in s):
        parts = [p.strip() for p in s.split("-") if p.strip()]
    else:
        parts = [s]

    vals: List[float] = []
    for p in parts:
        vals.extend(_parse_floats_from_text(p))

    if not vals:
        return None

    return float(max(vals))


def parse_level_min(level_raw: object) -> Optional[float]:
    """Parse a level field, returning the *closest* numeric target (min for ranges)."""
    v = safe_float(level_raw)
    if v is not None and isfinite(v):
        return float(v)

    s = str(level_raw or "").strip()
    if not s:
        return None

    # Range "140-155" → use min (closest)
    if "-" in s and all(ch.isdigit() or ch in ".- " for ch in s):
        parts = [p.strip() for p in s.split("-") if p.strip()]
        vals: List[float] = []
        for p in parts:
            vals.extend(_parse_floats_from_text(p))
        return float(min(vals)) if vals else None

    # Multi-values "140 | 145" → use min
    if "|" in s:
        vals = _parse_floats_from_text(s.replace("|", " "))
        return float(min(vals)) if vals else None

    vals = _parse_floats_from_text(s)
    return float(vals[0]) if vals else None


# -------------------------
# Core computations
# -------------------------


def choose_concentration_p(regime_label: str | None, risk_posture: str | None = None) -> float:
    """Select an Lp aggregator exponent based on regime/posture.

    Higher p → more sensitive to concentration (closer to max component).
    """
    rl = str(regime_label or "").strip().upper()
    rp = str(risk_posture or "").strip().upper()

    if any(tok in rl for tok in ("RISK OFF", "RISK-OFF", "DEFENSIVE", "PANIC", "DISTRIBUTION")) or (rp == "DEFENSIVE"):
        return 2.5
    if any(tok in rl for tok in ("CHOP", "MIXED", "MEAN REVERT", "RANGE")):
        return 2.0
    if any(tok in rl for tok in ("RISK ON", "RISK-ON", "TREND", "BREAKOUT")) or (rp in {"AGGRESSIVE", "NORMAL"}):
        return 2.0

    return 2.0


def build_risk_to_stop_table(pos_view: pd.DataFrame) -> pd.DataFrame:
    """Per-position worst-case loss to stop (USD), best-effort.

    Uses current Price when available; falls back to Entry.
    """
    if pos_view is None or getattr(pos_view, "empty", True):
        return pd.DataFrame(columns=["Ticker", "Sleeve", "Risk $ (to Stop)", "Risk Share %", "Stop", "Price", "Shares"])

    rows: List[Dict[str, Any]] = []

    for _, r in pos_view.iterrows():
        t = str(r.get("Ticker") or "").upper().strip()
        if not t:
            continue

        sh = safe_float(r.get("Shares"))
        if sh is None or sh <= 0:
            continue

        stop = parse_stop_tightest(r.get("Stop"))
        if stop is None:
            continue

        px = safe_float(r.get("Price"))
        entry = safe_float(r.get("Entry"))

        anchor = px if (px is not None and px > 0) else entry
        if anchor is None:
            continue

        # Long-only assumption (St0ckOS T1 workbook). Guard anyway.
        risk_per_share = float(anchor) - float(stop)
        risk_usd = float(sh) * max(0.0, risk_per_share)

        rows.append(
            {
                "Ticker": t,
                "Sleeve": str(r.get("Sleeve") or "").strip() or "—",
                "Risk $ (to Stop)": float(risk_usd),
                "Stop": stop,
                "Price": px,
                "Shares": float(sh),
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=["Ticker", "Sleeve", "Risk $ (to Stop)", "Risk Share %", "Stop", "Price", "Shares"])

    total = float(pd.to_numeric(df["Risk $ (to Stop)"], errors="coerce").sum(skipna=True) or 0.0)
    if total > 0:
        df["Risk Share %"] = pd.to_numeric(df["Risk $ (to Stop)"], errors="coerce") / total * 100.0
    else:
        df["Risk Share %"] = np.nan

    df = df.sort_values(["Risk $ (to Stop)"], ascending=False)
    cols = ["Ticker", "Sleeve", "Risk $ (to Stop)", "Risk Share %", "Stop", "Price", "Shares"]
    return df[[c for c in cols if c in df.columns]]


def summarize_concentration(risk_table: pd.DataFrame, *, p: float = 2.0) -> ConcentrationSummary:
    if risk_table is None or getattr(risk_table, "empty", True):
        return ConcentrationSummary(
            p=float(p),
            l1=None,
            lp=None,
            lp_over_l1=None,
            hhi=None,
            effective_n=None,
            top_ticker=None,
            top_share=None,
        )

    v = pd.to_numeric(risk_table.get("Risk $ (to Stop)"), errors="coerce").fillna(0.0)
    l1 = float(v.sum(skipna=True) or 0.0)
    if l1 <= 0:
        return ConcentrationSummary(
            p=float(p),
            l1=float(l1),
            lp=None,
            lp_over_l1=None,
            hhi=None,
            effective_n=None,
            top_ticker=None,
            top_share=None,
        )

    # Lp (Hölder-style) aggregator
    p = float(p) if (p and p > 1.0) else 2.0
    try:
        lp = float((np.power(v, p).sum() ** (1.0 / p)))
    except Exception:
        lp = None

    lp_over_l1 = (float(lp) / l1) if (lp is not None and l1 > 0) else None

    # Schur-convex concentration: HHI on risk shares
    w = (v / l1).clip(lower=0.0)
    hhi = float(np.power(w, 2).sum())
    effective_n = (1.0 / hhi) if (hhi and hhi > 0) else None

    top_idx = int(np.argmax(w.values)) if len(w.values) else None
    top_ticker = None
    top_share = None
    try:
        if top_idx is not None and "Ticker" in risk_table.columns:
            top_ticker = str(risk_table.iloc[top_idx]["Ticker"])
            top_share = float(w.iloc[top_idx])
    except Exception:
        top_ticker = None
        top_share = None

    return ConcentrationSummary(
        p=float(p),
        l1=float(l1),
        lp=float(lp) if lp is not None else None,
        lp_over_l1=float(lp_over_l1) if lp_over_l1 is not None else None,
        hhi=float(hhi) if hhi is not None else None,
        effective_n=float(effective_n) if effective_n is not None else None,
        top_ticker=top_ticker,
        top_share=float(top_share) if top_share is not None else None,
    )


def compute_volatility_drag(returns: pd.Series, *, periods_per_year: int = 252) -> Dict[str, Optional[float]]:
    """Compute arithmetic vs geometric return gap (variance tax proxy)."""
    out = {"mean_ann": None, "geom_ann": None, "drag_ann": None, "vol_ann": None, "n": None}
    if returns is None:
        return out

    r = pd.to_numeric(returns, errors="coerce").dropna()
    if r.empty:
        return out

    out["n"] = int(r.shape[0])

    try:
        mean_d = float(r.mean())
        vol_d = float(r.std(ddof=0))
    except Exception:
        return out

    # Geometric via log1p; requires r > -1
    try:
        ok = r > -0.999999
        if ok.sum() < max(10, int(0.2 * len(r))):
            return out
        mean_log = float(np.log1p(r[ok]).mean())
    except Exception:
        return out

    mean_ann = mean_d * float(periods_per_year)
    vol_ann = vol_d * sqrt(float(periods_per_year))
    geom_ann = exp(mean_log * float(periods_per_year)) - 1.0
    drag_ann = mean_ann - geom_ann

    out.update({"mean_ann": mean_ann, "geom_ann": geom_ann, "drag_ann": drag_ann, "vol_ann": vol_ann})
    return out


def build_vol_drag_table(
    pos_view: pd.DataFrame,
    rets: pd.DataFrame,
    *,
    periods_per_year: int = 252,
) -> pd.DataFrame:
    """Build a sleeve-level volatility drag table from already-fetched returns."""
    if pos_view is None or getattr(pos_view, "empty", True) or rets is None or getattr(rets, "empty", True):
        return pd.DataFrame(columns=["Sleeve", "Tickers", "N", "Mean (ann)", "Geom (ann)", "Vol Drag (ann)", "Vol (ann)"])

    # Only open tickers that have returns
    tickers = [str(t).upper().strip() for t in pos_view.get("Ticker", pd.Series(dtype=str)).tolist()]
    tickers = [t for t in tickers if t and (t in rets.columns)]
    if not tickers:
        return pd.DataFrame(columns=["Sleeve", "Tickers", "N", "Mean (ann)", "Geom (ann)", "Vol Drag (ann)", "Vol (ann)"])

    df = pos_view.copy()
    df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()

    # Build per-sleeve weighted return series (static weights from current Value).
    rows: List[Dict[str, Any]] = []

    for sleeve, g in df.groupby("Sleeve", dropna=False):
        sleeve_name = str(sleeve or "").strip() or "—"
        tks = [str(x).upper().strip() for x in g["Ticker"].tolist() if str(x).strip()]
        tks = [t for t in tks if t in rets.columns]
        if not tks:
            continue

        # Weights (Value-based when possible; else equal)
        vals = pd.to_numeric(g.get("Value"), errors="coerce")
        if vals.notna().sum() >= 1 and float(vals.sum(skipna=True) or 0.0) > 0:
            w = (vals / float(vals.sum(skipna=True))).fillna(0.0).tolist()
        else:
            w = [1.0 / float(len(tks))] * len(tks)

        try:
            mat = rets[tks].copy()
            # Align weights to columns
            w_map = {t: float(w[i]) if i < len(w) else 0.0 for i, t in enumerate(tks)}
            w_vec = pd.Series(w_map)

            valid = mat.notna().astype(float)
            weighted_sum = mat.mul(w_vec, axis=1).sum(axis=1, min_count=1)
            weight_sum = valid.mul(w_vec, axis=1).sum(axis=1, min_count=1)
            sleeve_ret = weighted_sum / weight_sum
        except Exception:
            continue

        stats = compute_volatility_drag(sleeve_ret, periods_per_year=periods_per_year)
        rows.append(
            {
                "Sleeve": sleeve_name,
                "Tickers": len(tks),
                "N": stats.get("n"),
                "Mean (ann)": stats.get("mean_ann"),
                "Geom (ann)": stats.get("geom_ann"),
                "Vol Drag (ann)": stats.get("drag_ann"),
                "Vol (ann)": stats.get("vol_ann"),
            }
        )

    out = pd.DataFrame(rows)
    if out.empty:
        return pd.DataFrame(columns=["Sleeve", "Tickers", "N", "Mean (ann)", "Geom (ann)", "Vol Drag (ann)", "Vol (ann)"])

    # Sort: highest drag first
    out = out.sort_values(["Vol Drag (ann)"], ascending=False, na_position="last")
    return out


def _phi_upside_sq(x: float) -> float:
    # Convex, upside-emphasizing (one-sided)
    return float(max(0.0, x) ** 2)


def compute_jensen_gap_proxy(
    *,
    entry: Optional[float],
    stop: Optional[float],
    tp1: Optional[float],
    tp2: Optional[float],
    p_loss: float = 0.55,
    p_tp1: float = 0.30,
    p_tp2: float = 0.15,
) -> Dict[str, Optional[float]]:
    """Scenario-based Jensen gap proxy on R-multiples.

    - Outcomes are *not* claimed to be true probabilities; they are a stable scenario set.
    - Uses a convex upside-emphasizing function: phi(x)=max(0,x)^2.
    """
    out: Dict[str, Optional[float]] = {
        "r_tp1": None,
        "r_tp2": None,
        "exp_r": None,
        "jensen_gap": None,
        "score_0_100": None,
    }

    if entry is None or stop is None:
        return out

    per_share_risk = float(entry) - float(stop)
    if per_share_risk <= 0:
        return out

    r1 = None
    r2 = None
    if tp1 is not None:
        r1 = (float(tp1) - float(entry)) / per_share_risk
    if tp2 is not None:
        r2 = (float(tp2) - float(entry)) / per_share_risk

    # Require at least one upside target
    if r1 is None and r2 is None:
        return out

    # Stable scenario set
    scenarios: List[Tuple[float, float]] = []  # (prob, R-multiple)
    scenarios.append((float(p_loss), -1.0))

    if r1 is not None:
        scenarios.append((float(p_tp1), float(r1)))
    if r2 is not None:
        scenarios.append((float(p_tp2), float(r2)))

    # Renormalize if one of the targets is missing
    psum = sum(p for p, _x in scenarios)
    if psum <= 0:
        return out

    scenarios = [(p / psum, x) for p, x in scenarios]

    exp_r = sum(p * x for p, x in scenarios)
    e_phi = sum(p * _phi_upside_sq(x) for p, x in scenarios)
    phi_ex = _phi_upside_sq(exp_r)

    gap = e_phi - phi_ex

    # Squash to 0..100 for UI
    score = None
    try:
        score = 100.0 * float(gap) / (float(gap) + 1.0) if gap is not None and gap >= 0 else 0.0
    except Exception:
        score = None

    out.update(
        {
            "r_tp1": float(r1) if r1 is not None else None,
            "r_tp2": float(r2) if r2 is not None else None,
            "exp_r": float(exp_r),
            "jensen_gap": float(gap),
            "score_0_100": float(score) if score is not None else None,
        }
    )
    return out


def build_convexity_score_table(pos_view: pd.DataFrame) -> pd.DataFrame:
    """Compute Jensen-gap proxy convexity scores from plan/workbook levels."""
    if pos_view is None or getattr(pos_view, "empty", True):
        return pd.DataFrame(columns=["Ticker", "Sleeve", "R@TP1", "R@TP2", "E[R] (scenario)", "Jensen Gap", "Convexity Score"])

    rows: List[Dict[str, Any]] = []

    for _, r in pos_view.iterrows():
        t = str(r.get("Ticker") or "").upper().strip()
        if not t:
            continue

        entry = safe_float(r.get("Entry"))
        stop = parse_stop_tightest(r.get("Stop"))
        tp1 = parse_level_min(r.get("TP1"))
        tp2 = parse_level_min(r.get("TP2"))

        res = compute_jensen_gap_proxy(entry=entry, stop=stop, tp1=tp1, tp2=tp2)
        if res.get("jensen_gap") is None:
            continue

        rows.append(
            {
                "Ticker": t,
                "Sleeve": str(r.get("Sleeve") or "").strip() or "—",
                "R@TP1": res.get("r_tp1"),
                "R@TP2": res.get("r_tp2"),
                "E[R] (scenario)": res.get("exp_r"),
                "Jensen Gap": res.get("jensen_gap"),
                "Convexity Score": res.get("score_0_100"),
            }
        )

    out = pd.DataFrame(rows)
    if out.empty:
        return pd.DataFrame(columns=["Ticker", "Sleeve", "R@TP1", "R@TP2", "E[R] (scenario)", "Jensen Gap", "Convexity Score"])

    out = out.sort_values(["Convexity Score"], ascending=False, na_position="last")
    return out


def _norm_penalty(x: Optional[float], *, lo: float, hi: float) -> float:
    """Normalize x into [0,1] between lo..hi."""
    if x is None or (not isfinite(float(x))):
        return 0.0
    if hi <= lo:
        return 0.0
    v = (float(x) - float(lo)) / (float(hi) - float(lo))
    return float(min(1.0, max(0.0, v)))


def explain_binding_constraint(
    *,
    concentration: ConcentrationSummary,
    vol_drag_table: pd.DataFrame,
    risk_table: pd.DataFrame,
) -> BindingConstraint:
    """Return the currently binding convexity-style constraint (max penalty component)."""
    # Penalty score heuristics (all advisory)
    # - Concentration: HHI threshold ~0.25 (effective N ~4)
    conc_pen = _norm_penalty(concentration.hhi, lo=0.15, hi=0.30)

    # - Vol drag: annual drag >10% is severe; 5% is noticeable
    drag_ann = None
    try:
        if vol_drag_table is not None and not getattr(vol_drag_table, "empty", True) and "Vol Drag (ann)" in vol_drag_table.columns:
            drag_ann = float(pd.to_numeric(vol_drag_table["Vol Drag (ann)"], errors="coerce").max(skipna=True))
    except Exception:
        drag_ann = None
    drag_pen = _norm_penalty(drag_ann, lo=0.05, hi=0.15)

    # - Friction proxy: largest notional share (of open value)
    max_notional_share = None
    try:
        if risk_table is not None and not getattr(risk_table, "empty", True):
            # Risk table uses risk share; friction uses notional share, but we don't have it here.
            # As a conservative proxy, use the max Risk Share %.
            mx = float(pd.to_numeric(risk_table.get("Risk Share %"), errors="coerce").max(skipna=True))
            max_notional_share = mx / 100.0
    except Exception:
        max_notional_share = None
    fric_pen = _norm_penalty(max_notional_share, lo=0.20, hi=0.45)

    comps = {
        "Risk concentration": float(conc_pen),
        "Volatility drag": float(drag_pen),
        "Friction proxy": float(fric_pen),
    }

    name = max(comps, key=lambda k: comps[k]) if comps else "—"
    score = float(comps.get(name, 0.0))
    return BindingConstraint(name=str(name), score=float(score), components=comps)


def build_convexity_pack(
    *,
    pos_view: pd.DataFrame,
    rets: pd.DataFrame,
    regime_label: str | None = None,
    risk_posture: str | None = None,
) -> Dict[str, Any]:
    """High-level builder used by the cockpit UI.

    Returns a dict with:
    - risk_table
    - concentration_summary
    - vol_drag_table
    - convexity_table
    - binding_constraint

    Safe-fail guarantee: never raises.
    """
    out: Dict[str, Any] = {
        "risk_table": pd.DataFrame(),
        "concentration": None,
        "vol_drag_table": pd.DataFrame(),
        "convexity_table": pd.DataFrame(),
        "binding": None,
        "notes": [],
    }

    try:
        risk_table = build_risk_to_stop_table(pos_view)
        out["risk_table"] = risk_table

        p = choose_concentration_p(regime_label, risk_posture=risk_posture)
        conc = summarize_concentration(risk_table, p=p)
        out["concentration"] = conc

        vol_tbl = build_vol_drag_table(pos_view, rets)
        out["vol_drag_table"] = vol_tbl

        cvx_tbl = build_convexity_score_table(pos_view)
        out["convexity_table"] = cvx_tbl

        bind = explain_binding_constraint(concentration=conc, vol_drag_table=vol_tbl, risk_table=risk_table)
        out["binding"] = bind

        # Notes (scenario weights)
        out["notes"] = [
            "Convexity score is a scenario-based Jensen-gap proxy on R-multiples.",
            "Scenario weights (stable heuristic): loss=55%, TP1=30%, TP2=15% (renormalized if TP missing).",
            "Volatility drag uses already-fetched returns (no extra price calls).",
        ]
    except Exception as e:
        out["notes"] = [f"Convexity pack build failed (safe-fail): {e}"]

    return out
