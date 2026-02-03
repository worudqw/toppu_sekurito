"""Execution Posture Matrix (Regime → operator guidance).

Release: v10.0.1 (2026-02-03)
Purpose
-------
Provide a compact, protocol-aligned mapping from the *Regime Context Pack* output
into an **execution bias** summary (profit-taking + defense posture).

Hard rules
----------
- Advisory only. Never writes to workbook or plan.json.
- Does not change alerts or ping generation.
- Never invent prices/levels.

Design
------
This is intentionally heuristic and conservative:
- It should improve operator awareness, not automate decisions.
- It should not materially increase operational instability.
"""

from __future__ import annotations

from typing import Dict, List

import pandas as pd


def _classify_regime_bucket(regime_label: str) -> str:
    """Map a free-form regime label into a small stable set."""
    s = str(regime_label or "").strip().lower()

    if "risk-off" in s or "defensive" in s:
        return "RISK_OFF"
    if "chop" in s or "transition" in s or "mean" in s:
        return "CHOP"
    if "risk-on" in s or "trend" in s:
        return "RISK_ON"
    if "squeeze" in s or "mania" in s:
        return "SQUEEZE"
    return "NEUTRAL"


def build_behavior_matrix(regime_label: str, posture_label: str) -> pd.DataFrame:
    """Return a compact matrix of execution guidance for the current regime."""
    bucket = _classify_regime_bucket(regime_label)

    # Default: neutral / unknown
    rows: List[Dict[str, str]] = [
        {
            "Axis": "Exposure bias",
            "Guidance": "Normal risk posture; keep position sizing inside Protocol caps.",
            "Operator focus": "Keep execution clean; avoid over-trading.",
        },
        {
            "Axis": "Profit-taking",
            "Guidance": "Use standard TP1/TP2 behavior; take TP1 at plan; protect runners with structure.",
            "Operator focus": "Treat spikes as gifts; avoid greed.",
        },
        {
            "Axis": "Stops / invalidation",
            "Guidance": "Respect hard invalidation; no averaging down through stop.",
            "Operator focus": "If thesis breaks, cut quickly.",
        },
        {
            "Axis": "Adds / scaling",
            "Guidance": "Adds only on reclaim/confirmation; avoid adding into chop without edge.",
            "Operator focus": "Prefer patience over impulse.",
        },
        {
            "Axis": "Time stop",
            "Guidance": "Standard time-stop strictness (rotate dead money per plan).",
            "Operator focus": "Do not marry trades; keep capital working.",
        },
        {
            "Axis": "Ping bias",
            "Guidance": "Use Trigger Pings for level hits; Pause Pings for discretionary adds/trims.",
            "Operator focus": "Maintain execution-first schema; no template drift.",
        },
    ]

    if bucket == "RISK_ON":
        rows = [
            {
                "Axis": "Exposure bias",
                "Guidance": "Risk-On: allow fuller exposure within caps; favor offense.",
                "Operator focus": "Winners can run; avoid premature exits.",
            },
            {
                "Axis": "Profit-taking",
                "Guidance": "De-risk at TP1, but consider leaving a runner to TP2/trailing if structure supports.",
                "Operator focus": "Let trend pay you; do not clip gains too early.",
            },
            {
                "Axis": "Stops / invalidation",
                "Guidance": "Keep stops valid, but avoid over-tightening into normal pullbacks.",
                "Operator focus": "Structure > fear; tighten only after TP1 or parabolic move.",
            },
            {
                "Axis": "Adds / scaling",
                "Guidance": "Adds OK on constructive pullbacks/reclaims; avoid chasing extended candles.",
                "Operator focus": "Scale in with confirmation; do not FOMO.",
            },
            {
                "Axis": "Time stop",
                "Guidance": "Moderate strictness; winners should move. Dead money still rotates.",
                "Operator focus": "Cut laggards; keep exposure in leaders.",
            },
            {
                "Axis": "Ping bias",
                "Guidance": "Trigger Pings remain primary; Pause Pings for adds after big green days.",
                "Operator focus": "Keep pings fast; keep plan precise.",
            },
        ]

    elif bucket == "CHOP":
        rows = [
            {
                "Axis": "Exposure bias",
                "Guidance": "Chop/Transitional: reduce exposure bias; be selective.",
                "Operator focus": "Cash is a position; protect mental bandwidth.",
            },
            {
                "Axis": "Profit-taking",
                "Guidance": "Take profits faster (TP1 sooner); consider smaller runners.",
                "Operator focus": "Chop steals time; bank green when offered.",
            },
            {
                "Axis": "Stops / invalidation",
                "Guidance": "Stops can be tighter; avoid wide leash in sideways tape.",
                "Operator focus": "Avoid getting churned—only trade clean setups.",
            },
            {
                "Axis": "Adds / scaling",
                "Guidance": "Adds are restricted; only add on clean reclaim + confirmation.",
                "Operator focus": "No averaging into noise.",
            },
            {
                "Axis": "Time stop",
                "Guidance": "Stricter time stops; rotate dead money aggressively.",
                "Operator focus": "If it doesn't move, it is wrong (for this strategy horizon).",
            },
            {
                "Axis": "Ping bias",
                "Guidance": "More Pause Pings before discretionary actions; demand clarity.",
                "Operator focus": "Slow down decisions without slowing execution schema.",
            },
        ]

    elif bucket == "RISK_OFF":
        rows = [
            {
                "Axis": "Exposure bias",
                "Guidance": "Risk-Off: defensive bias; reduce exposure and respect cash buffers.",
                "Operator focus": "Survival first; offense only with clear edge.",
            },
            {
                "Axis": "Profit-taking",
                "Guidance": "Take profits earlier; scale out into strength; minimize runners.",
                "Operator focus": "Avoid giving back; protect green quickly.",
            },
            {
                "Axis": "Stops / invalidation",
                "Guidance": "Tighten stops after wins; respect hard invalidation immediately.",
                "Operator focus": "No hero trades; cut fast.",
            },
            {
                "Axis": "Adds / scaling",
                "Guidance": "Adds are rare; only on confirmed reversal patterns with defined invalidation.",
                "Operator focus": "Don't average down; don't catch falling knives.",
            },
            {
                "Axis": "Time stop",
                "Guidance": "Very strict time stops; if not working quickly, rotate or exit.",
                "Operator focus": "Protect capital; wait for tape to improve.",
            },
            {
                "Axis": "Ping bias",
                "Guidance": "Bias toward Pause Pings before adds/holds; be explicit about risk.",
                "Operator focus": "Keep schema; increase caution.",
            },
        ]

    elif bucket == "SQUEEZE":
        rows = [
            {
                "Axis": "Exposure bias",
                "Guidance": "Squeeze/Mania: selective offense; volatility is high.",
                "Operator focus": "Avoid chasing; manage risk around spikes.",
            },
            {
                "Axis": "Profit-taking",
                "Guidance": "Scale out into spikes; consider quicker TP1/TP2 hits.",
                "Operator focus": "Spikes revert; bank profits.",
            },
            {
                "Axis": "Stops / invalidation",
                "Guidance": "Use structure-aware stops; avoid tight stops that get wicked out.",
                "Operator focus": "Let the candle close; still respect invalidation.",
            },
            {
                "Axis": "Adds / scaling",
                "Guidance": "Adds only on pullback + reclaim; avoid adding at peak volatility.",
                "Operator focus": "Position size smaller if needed.",
            },
            {
                "Axis": "Time stop",
                "Guidance": "Standard or stricter; mania fades quickly.",
                "Operator focus": "Rotate if momentum breaks.",
            },
            {
                "Axis": "Ping bias",
                "Guidance": "Trigger Pings for level hits; Pause Pings before chasing.",
                "Operator focus": "Keep discipline; don't FOMO.",
            },
        ]

    df = pd.DataFrame(rows)
    df.insert(0, "Regime", str(regime_label or "—"))
    df.insert(1, "Posture", str(posture_label or "—"))
    return df
