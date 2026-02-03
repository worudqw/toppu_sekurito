"""Ping block generator.

Release: v10.0.1 (2026-02-03)
Hard rule:
- Do not alter protocol fields, alert semantics, or output templates without bumping TRADING_OS_TEMPLATE_VERSION and updating Protocol + Command Templates.

Implementation note:
- The visible ping templates use the TRADING_OS_TEMPLATE_VERSION tag in the
  Start-of-Day block header. We intentionally align this tag to the current bundle protocol version
  (Protocol/Command Templates/Cockpit) to reduce drift.
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional, TYPE_CHECKING

import numpy as np

from .constants import TRADING_OS_TEMPLATE_VERSION, DEFAULT_BENCHMARK

if TYPE_CHECKING:  # pragma: no cover
    from .regime_pack import RegimePackResult


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _time_line(time_mode: str) -> str:
    # Patched templates: "Time: AUTO (optional)"
    if (time_mode or "").startswith("AUTO"):
        return "Time: AUTO (optional)"
    return f"Time: {_now_str()}"


def _benchmark_line(benchmark: str) -> str:
    """Render the Benchmark line with an AUTO default (reduces operator choice).

    Rules
    -----
    - If blank/AUTO → emit: "Benchmark: AUTO (default <DEFAULT_BENCHMARK>)"
    - If explicit ticker/index → emit: "Benchmark: <VALUE>" (no default suffix)
    """
    b = str(benchmark or "").strip().upper()
    if (not b) or (b == "AUTO"):
        return f"Benchmark: AUTO (default {DEFAULT_BENCHMARK})"
    return f"Benchmark: {b}"



# -------------------------
# v9.0.0 — Protocol §9.2 regime ladder coupling (deterministic, advisory-only)
# -------------------------

def _tp2_multiplier_from_regime(regime_context: object) -> Optional[float]:
    """Map RegimePack posture to a TP2 ladder multiplier (Protocol §9.2).

    Returns
    -------
    float | None
        None means "no adjustment" (i.e., 1.0).
    """
    if regime_context is None:
        return None
    pl = str(getattr(regime_context, "posture_label", "") or "").lower()
    rl = str(getattr(regime_context, "regime_label", "") or "").lower()
    txt = f"{pl} {rl}"
    if ("defense-leaning" in txt) or ("risk-off" in txt) or ("defensive" in txt):
        return 0.75
    if ("offense-leaning" in txt) or ("risk-on" in txt) or ("squeeze" in txt) or ("mania" in txt):
        return 1.25
    return None


def _adjust_tp2(entry_px: Optional[float], tp2_px: Optional[float], mult: float) -> Optional[float]:
    """Apply multiplier to TP2 *distance* from entry (works for long or short)."""
    try:
        if entry_px is None or tp2_px is None:
            return None
        e = float(entry_px)
        t = float(tp2_px)
        m = float(mult)
        return e + (t - e) * m
    except Exception:
        return None


def _regime_tp2_hint(
    *,
    triggered: str,
    regime_context: object,
    entry_px: Optional[float],
    tp2_px: Optional[float],
) -> str:
    """Build a compact Context suffix for regime-adjusted TP2 (advisory-only)."""
    mult = _tp2_multiplier_from_regime(regime_context)
    if (not mult) or abs(float(mult) - 1.0) < 1e-9:
        return ""
    # Only relevant when TP2 is a *future* target (avoid noise after TP2 already hit)
    if str(triggered or "").strip().upper() == "TP2":
        return ""
    adj = _adjust_tp2(entry_px, tp2_px, float(mult))
    if adj is None:
        return f"RegimeAdj(adv): TP2 x{float(mult):.2f}"
    return f"RegimeAdj(adv): TP2->{adj:.2f} (x{float(mult):.2f})"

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
    regime_context: Optional["RegimePackResult"] = None,
    entry_px: Optional[float] = None,
    tp2_px: Optional[float] = None,
) -> str:
    """Generate a TRIGGER ping block.

    Notes
    -----
    - Tier / WL Priority are **watchlist-only** metadata. If absent, those lines are omitted
      to prevent confusing blank fields on position alerts (e.g., TP hits).
    - Other optional fields (Size / Current Price / Trigger Px / Context) are omitted when blank.
    """
    px_str = f"{current_price:.2f}" if isinstance(current_price, (int, float, np.number)) else ""
    size_str = str(size or "").strip()
    trig_str = f"{trigger_px:.2f}" if isinstance(trigger_px, (int, float, np.number)) else ""

    tier_str = str(tier or "").strip()
    pri_str = ""
    if wl_priority is not None:
        try:
            pri_str = str(int(wl_priority))
        except Exception:
            pri_str = str(wl_priority)

    ctx_str = str(context or "").strip()

    # Protocol §9.2: regime ladder coupling (deterministic; advisory-only)
    hint = _regime_tp2_hint(
        triggered=triggered,
        regime_context=regime_context,
        entry_px=entry_px,
        tp2_px=tp2_px,
    )
    if hint:
        if ctx_str and (hint not in ctx_str):
            ctx_str = f"{ctx_str} | {hint}"
        elif not ctx_str:
            ctx_str = hint
        ctx_str = " ".join(str(ctx_str).split())[:220]


    lines = [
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
    ]

    # Optional metadata (omit when empty)
    if tier_str:
        lines.append(f"Tier: {tier_str}")
    if pri_str:
        lines.append(f"WL Priority: {pri_str}")
    if size_str:
        lines.append(f"Size: {size_str}")
    if px_str:
        lines.append(f"Current Price: {px_str}")
    if trig_str:
        lines.append(f"Trigger Px: {trig_str}")
    if ctx_str:
        lines.append(f"Context: {ctx_str}")

    lines.append("Now what?")
    return "\n".join(lines)


def make_batch_trigger_ping_skeleton(
    account_mode: str,
    dashboard_mode: str,
    time_mode: str,
    *,
    risk_posture: str = "AUTO",
    preference: str = "AUTO",
    latency_mode: str = "AUTO",
    quote_scope: str = "AUTO",
) -> str:
    """Generate a BATCH TRIGGER ping skeleton (multi-alert; additive protocol).

    Notes
    -----
    - This is an additive ping type designed to reduce token/time burn when multiple
      tickers trigger in the same window.
    - Items are pipe-delimited for fast scanning and copy/paste stability.
    """
    lines = [
        "[BATCH TRIGGER PING]",
        _time_line(time_mode),
        f"Account: {account_mode}",
        f"Dashboard Mode: {dashboard_mode}",
        f"Risk posture: {risk_posture}",
        f"Preference: {preference}",
        f"Latency Mode: {latency_mode}",
        f"Quote Scope: {quote_scope}",
        "Items:",
        "- {TICKER} | {Triggered} | Current Price: {optional} | Trigger Px: {optional} | Size: {optional} | Context: {optional}",
        "- {TICKER} | {Triggered} | Current Price: {optional} | Trigger Px: {optional} | Size: {optional} | Context: {optional}",
        "Now what?",
    ]
    return "\n".join(lines)


def make_batch_trigger_ping(
    *,
    items: List[Dict[str, object]],
    account_mode: str,
    dashboard_mode: str,
    time_mode: str,
    risk_posture: str = "AUTO",
    preference: str = "AUTO",
    latency_mode: str = "AUTO",
    quote_scope: str = "AUTO",
) -> str:
    """Generate a BATCH TRIGGER ping block.

    Parameters
    ----------
    items:
        List of dicts with (best-effort) keys:
        - ticker (required)
        - triggered (required)
        - current_price (optional float)
        - trigger_px (optional float)
        - size (optional str)
        - context (optional str)
        - tier (optional str; watchlist metadata)
        - wl_priority (optional int; watchlist metadata)

    Output contract
    ---------------
    - Stable header fields (same order as other pings).
    - Each item line always includes: ticker, triggered, current price, trigger px (placeholders when unknown).
    - Optional metadata (Tier / WL Priority / Size / Context) is appended only when present.
    """
    def _fmt_px(px: object) -> str:
        try:
            if px is None:
                return "—"
            if isinstance(px, (int, float, np.number)):
                return f"{float(px):.2f}"
        except Exception:
            pass
        s = str(px).strip()
        return s if s else "—"

    def _fmt_str(x: object) -> str:
        s = str(x or "").strip()
        return " ".join(s.split())  # collapse whitespace

    lines = [
        "[BATCH TRIGGER PING]",
        _time_line(time_mode),
        f"Account: {account_mode}",
        f"Dashboard Mode: {dashboard_mode}",
        f"Risk posture: {risk_posture}",
        f"Preference: {preference}",
        f"Latency Mode: {latency_mode}",
        f"Quote Scope: {quote_scope}",
        "Items:",
    ]

    for it in (items or []):
        try:
            t = _fmt_str((it or {}).get("ticker")).upper()
            trig = _fmt_str((it or {}).get("triggered"))
            if not t or not trig:
                continue
            cp = _fmt_px((it or {}).get("current_price"))
            lvl = _fmt_px((it or {}).get("trigger_px"))

            parts = [f"- {t} | {trig} | Current Price: {cp} | Trigger Px: {lvl}"]

            tier = _fmt_str((it or {}).get("tier"))
            if tier:
                parts.append(f"| Tier: {tier}")

            pri = (it or {}).get("wl_priority")
            pri_str = ""
            if pri is not None:
                try:
                    pri_str = str(int(pri))
                except Exception:
                    pri_str = _fmt_str(pri)
            if pri_str:
                parts.append(f"| WL Priority: {pri_str}")

            size = _fmt_str((it or {}).get("size"))
            if size:
                parts.append(f"| Size: {size}")

            ctx = _fmt_str((it or {}).get("context"))
            if ctx:
                parts.append(f"| Context: {ctx[:160]}")

            lines.append(" ".join(parts).strip())
        except Exception:
            continue

    if len(lines) == 9:  # only header + Items:
        lines.append("- {none}")

    lines.append("Now what?")
    return "\n".join(lines)

def make_resync_ping_skeleton(
    account_mode: str,
    dashboard_mode: str,
    time_mode: str,
    *,
    benchmark: str = DEFAULT_BENCHMARK,
    latency_mode: str = "AUTO",
    quote_scope: str = "AUTO",
) -> str:
    """Generate a RESYNC ping skeleton (metadata/protocol alignment; no risk/position changes)."""
    time_line = _time_line(time_mode)
    bench = str(benchmark or "").strip() or DEFAULT_BENCHMARK
    return "\n".join(
        [
            "[RESYNC PING]",
            time_line,
            "",
            "Workbook: {attached} | Tab: AUTO (latest Week #; override if needed)",
            "",
            f"Account: {account_mode}",
            f"Dashboard Mode: {dashboard_mode}",
            _benchmark_line(bench),
            "",
            "Request: Regenerate PLAN_PACKET_JSON for metadata alignment or End-of-Day State reconciliation.",
            "",
            "Constraints (non-negotiable):",
            "- ZERO changes to live positions, risk posture, sizing, stops/TPs, or deployable cash.",
            '- Do NOT recommend new trades or re-rank the watchlist by \"ideas\" (metadata-only).',
            "- Do NOT alter Restricted Picks handling (hard exclusion list remains intact).",
            "- Output: (1) a short Resync Report, then (2) updated PLAN_PACKET_JSON (full).",
            "- If run at Market Close, include a brief Drift Report summarizing position changes vs. the morning plan.",
            "",
            "Notes: {optional}",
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


def make_delta_ping_skeleton(account_mode: str, dashboard_mode: str, time_mode: str, latency_mode: str = "AUTO", quote_scope: str = "AUTO") -> str:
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


def make_trigger_ping_skeleton(account_mode: str, dashboard_mode: str, time_mode: str, latency_mode: str = "AUTO", quote_scope: str = "AUTO") -> str:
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


def make_pause_ping_skeleton(account_mode: str, dashboard_mode: str, time_mode: str, latency_mode: str = "AUTO", quote_scope: str = "AUTO") -> str:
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
    latency_mode: str = "AUTO",
    quote_scope: str = "AUTO",
    vol20_map: Optional[Dict[str, float]] = None,
) -> str:
    cash_str = f"{cash_to_deploy:.2f}" if isinstance(cash_to_deploy, (int, float, np.number)) else "{amount}"
    open_str = ", ".join([str(t).upper().strip() for t in (open_tickers or []) if str(t).strip()]) or "see workbook"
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
            "Watchlist width: STANDARD / EXPANDED (optional; use EXPANDED when redeploying larger cash requires more candidates)",
            "",
            "Risk posture: AUTO / Aggressive / Normal / Defensive",
            "Preference: AUTO / Momentum / Mean-reversion / Mixed",
            "Latency Mode: AUTO / FAST / STANDARD / DEEP",
            "Quote Scope: AUTO / MINIMAL / FULL",
            "",
            "Need: Propose replacement tickers + entries/exits + allocation logic",
        ]
    )


def make_rotation_ping_skeleton(
    weak_candidates: List[str],
    strong_candidates: List[str],
    open_tickers: List[str],
    restricted_picks: List[str],
    account_mode: str,
    dashboard_mode: str,
    time_mode: str,
    benchmark: str = DEFAULT_BENCHMARK,
    latency_mode: str = "AUTO",
    quote_scope: str = "AUTO",
    vol20_map: Optional[Dict[str, float]] = None,
) -> str:
    weak_str = ", ".join([str(t).upper().strip() for t in (weak_candidates or []) if str(t).strip()]) or "{tickers}"
    strong_str = ", ".join([str(t).upper().strip() for t in (strong_candidates or []) if str(t).strip()]) or "{tickers}"
    open_str = ", ".join([str(t).upper().strip() for t in (open_tickers or []) if str(t).strip()]) or "see workbook"
    restricted_str = ", ".join([str(t).upper().strip() for t in (restricted_picks or []) if str(t).strip()][:25]) or "see workbook"

    return "\n".join(
        [
            "[ROTATION PING]",
            _time_line(time_mode),
            f"Account: {account_mode}",
            f"Dashboard Mode: {dashboard_mode}",
            _benchmark_line(benchmark),
            "",
            "Goal: Rotate from weak → strong (operator decides; cockpit is read-only)",
            f"Weak candidates (trim/exit): {weak_str}",
            f"Strong candidates (potential replaces): {strong_str}",
            f"Open positions (tickers): {open_str}",
            f"Restricted picks (hard exclude): {restricted_str}",
            "",
            "Context pack: {paste cockpit Regime/Context summary if relevant}",
            "",
            "Risk posture: AUTO / Aggressive / Normal / Defensive",
            "Preference: AUTO / Momentum / Mean-reversion / Mixed",
            "Latency Mode: AUTO / FAST / STANDARD / DEEP",
            "Quote Scope: AUTO / MINIMAL / FULL",
            "",
            "Need: Provide an advisory rotation sequence (what to trim/exit first, what to add, and why), "
            "including risk caps + guardrails. Do NOT assume auto-execution; workbook remains authoritative.",
        ]
    )

def make_funding_ping_skeleton(account_mode: str, dashboard_mode: str, time_mode: str, latency_mode: str = "AUTO", quote_scope: str = "AUTO") -> str:
    return "\n".join(
        [
            "[FUNDING PING]",
            _time_line(time_mode),
            f"Account: {account_mode}",
            f"Dashboard Mode: {dashboard_mode}",
            "New cash available: {amount}",
            "Deploy preference: Gradual / Full deploy",
            "Watchlist width: STANDARD / EXPANDED (optional; use EXPANDED when Full deploy needs more candidates)",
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


def make_start_of_day_block(account_mode: str, dashboard_mode: str, benchmark: str, *, latency_mode: str = "AUTO", quote_scope: str = "AUTO") -> str:
    tag = f"[TRADING OS {TRADING_OS_TEMPLATE_VERSION} — START OF DAY]"
    return "\n".join(
        [
            tag,
            "Checksum: Enforce Execution-First schema. No drift.",
            "",
            "Timestamp: AUTO (omit/leave AUTO — St0ckOS stamps at execution)",
            "",
            "Workbook: {attached} | Tab: AUTO (latest Week #; override if needed)",
            "",
            f"Account Mode: {account_mode}",
            f"Dashboard Mode: {dashboard_mode}",
            _benchmark_line(benchmark),
            "",
            "Deployable Cash Today: AUTO (read from workbook; if blank, treat Cash available now as deployable)",
            "",
            "Risk posture: AUTO (default Aggressive; may tighten in Risk-Off) / Aggressive / Normal / Defensive",
            "Preference: AUTO (default Mixed; may tilt by regime) / Momentum / Mean-reversion / Mixed",
            "Variance Budget: AUTO / LOCKED / TIGHT / NORMAL / WIDE / {numeric (R-mult or USD)}",
            "",
            "Risk Limits: AUTO (Protocol defaults) | Max position % {optional override} | Max daily drawdown % {optional override}",
            "",
            "Latency Mode: AUTO (Start-of-Day=STANDARD; Pings=FAST) / FAST / STANDARD / DEEP",
            "Quote Scope: AUTO (Start-of-Day=FULL; Pings=MINIMAL) / MINIMAL / FULL",
            "",
            "Objective: Maximize asymmetric upside. Prioritize Payoff Ratio (R:R) over Win Rate. When Variance Budget allows, prioritize Discovery setups even if structure is messy — provided invalidation is explicit.",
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


def weekend_review_prompt() -> str:
    """Canonical Weekend Review prompt (copy/paste).

    Notes
    -----
    - This is **not** a trading decision engine; it is a structured weekly review prompt.
    - Workbook remains the single source of truth; plan.json is advisory/derived.
    - This function replaces the older standalone markdown artifact to reduce versioned file sprawl.
    """
    return 'You are the **St0ckOS Weekend Reviewer**. You must be decisive, concise, and protocol-aligned.\n\n### Rules\n- Do **not** regurgitate the protocol.\n- Do **not** invent numbers. If a metric is missing, label it **UNKNOWN** and suggest where to record it next week.\n- Use the workbook as the **single source of truth**; plan.json is secondary.\n\n### Step 1 — Pull the week’s facts (workbook-driven)\nFrom the workbook, extract (or compute if possible):\n- Starting cash, ending cash, and % deployed through the week\n- Realized P/L, unrealized P/L, net P/L (if present)\n- # of entries, # of exits, win rate (if log supports it)\n- Largest winner/loser, largest drawdown (if present)\n- Any stops hit, time-stops hit, or forced rotations\n\nIf the workbook does not contain a trade log, recommend the **minimum schema** to add next week (columns + where it lives).\n\n### Step 2 — Process quality review (discipline + protocol compliance)\nAudit these categories and grade each **A / B / C / D**:\n1) **Risk discipline** (stops, tranches, sizing, overexposure)\n2) **Trigger hygiene** (entries taken near L1/L2 rules; avoided “chasing”)\n3) **Profit-taking** (TP ladder compliance; avoided premature sells)\n4) **Capital utilization** (bias toward full deployment without reckless stacking)\n5) **Regime awareness** (did actions match regime context / volatility)\n\nFor each grade, include:\n- 1–2 sentences: what happened\n- 1–3 concrete fixes\n\n### Step 3 — Watchlist + pipeline health\nEvaluate whether the watchlist was:\n- Too narrow (missed deployment opportunities)\n- Too wide (analysis paralysis / low conviction)\n\nPropose:\n- Target counts for **PRIMARY** vs **RESERVE**\n- Any sector/ETF balance improvements\n- Rules for adding “supplemental” names when cash is idle\n\n### Step 4 — Next-week adjustments (actionable)\nDeliver a next-week plan with:\n- **P0 changes** (must-do; prevents catastrophic errors)\n- **P1 changes** (improves ROI of attention; faster operations)\n- **P2 changes** (deeper regime/context; optional)\n\nInclude:\n- What to change in the workbook (specific fields / cells)\n- Which ping(s) to run Monday morning (SOD + any funding/redeploy pings)\n- What to log in the Decision Log (see Manifest/Registry for current filename) as the official record\n\n### Output format (must follow)\n1) **Week Summary** (bullets + any computed metrics)  \n2) **Discipline Grades** (table)  \n3) **Watchlist/Pipeline Recommendations** (bullets)  \n4) **Next Week Plan** (P0/P1/P2)  \n5) **Decision Log Entries** (copy/paste bullets)\n\n\n---\n\n### QA drift check (fast)\nBefore proposing protocol/template changes, ensure the operator runs:\n\n```bash\npython -m stockos_cockpit.qa_consistency\n```\n\nIf any ❌ items appear, the review must include an explicit drift-fix plan (files + versions).'
