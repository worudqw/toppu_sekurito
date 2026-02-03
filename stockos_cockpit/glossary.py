"""Glossary (operator-facing).

Release: v10.0.1 (2026-02-03)
Goal
----
Provide *layman's* definitions for cockpit terms without cluttering the main UI.

Design
------
- Purely informational (no trading logic).
- Safe to load anywhere (sidebar popover / expander).
- Also provides `tooltip()` for compact in-table help text.

Enhancements (v5.4.1)
--------------------
- Tag filters (quick scoping).
- Optional fuzzy match scoring (typo-tolerant search).
- In-page highlight of matched substring.

Notes
-----
This is an *operator comfort* feature. It does not change:
- workbook authority
- plan packet schema requirements
- sizing/alerts logic
"""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
import html
import re
from typing import Dict, Iterable, List, Optional, Tuple

import streamlit as st


@dataclass(frozen=True)
class GlossaryItem:
    term: str
    meaning: str
    helpful: str
    aliases: Tuple[str, ...] = ()
    tags: Tuple[str, ...] = ()


# Canonical glossary items.
# Keep these short. The sidebar popover is intentionally compact.
_ITEMS: List[GlossaryItem] = [
    GlossaryItem(
        term="Stop",
        meaning="The invalidation level. If price crosses it, the thesis is wrong and risk must be cut.",
        helpful="Keeps one-trade damage capped; prevents 'hopium holds'.",
        aliases=("Hard stop", "Stop-loss"),
        tags=("risk", "execution"),
    ),
    GlossaryItem(
        term="StopBuf / Stop Buffer %",
        meaning="How far current price is from the Stop (as a % of price). Smaller buffer = higher risk.",
        helpful="Tells you how close you are to being stopped; helps prioritize attention and trims.",
        aliases=("StopBuf", "Stop Buffer %", "Stop Buffer"),
        tags=("risk", "monitoring"),
    ),
    GlossaryItem(
        term="Free Roll",
        meaning="A position state where Stop is at/above Entry and price is above Entry (downside largely removed).",
        helpful="Signals you can prioritize targets/time stop over stop-risk (still watch for give-back).",
        aliases=("Free roll", "FR", "Break-even+"),
        tags=("risk", "monitoring"),
    ),
    GlossaryItem(
        term="Days In Trade",
        meaning="Trading-day (weekdays) count since the earliest entry date for the position.",
        helpful="Used for time-stop rotation logic and DAYS_IN_TRADE advisories without counting weekends.",
        aliases=("DIT", "DaysInTrade"),
        tags=("process", "monitoring"),
    ),
    GlossaryItem(
        term="TP1 / TP2",
        meaning="Profit targets. TP1 is where you de-risk (partial). TP2 is where you usually finish the trade.",
        helpful="Turns 'winning' into realized gains and reduces the chance of giving winners back.",
        aliases=("TP1", "TP2"),
        tags=("profit", "execution"),
    ),
    GlossaryItem(
        term="TP1 Gap % / TP2 Gap %",
        meaning="How far price is from TP1/TP2. Negative means the target is already exceeded.",
        helpful="Quickly shows whether you're near a take-profit decision point.",
        aliases=("TP1 Gap %", "TP2 Gap %"),
        tags=("profit", "monitoring"),
    ),
    GlossaryItem(
        term="Time Stop",
        meaning="A rotation rule: if the trade doesn't work within the expected trading-day window, rotate to better setups.",
        helpful="Avoids dead-money holds and opportunity cost; keeps the 1–10 trading-day intent honest.",
        aliases=("Rotation stop",),
        tags=("process", "execution"),
    ),
    GlossaryItem(
        term="CashCap",
        meaning="A cash safety cap for new exposure (max dollars you're willing to deploy right now).",
        helpful="Prevents accidental over-deployment during fast markets; keeps reserve cash intentional.",
        aliases=("Cash Cap",),
        tags=("risk", "process"),
    ),
    GlossaryItem(
        term="Tape",
        meaning="Broad market behavior (often SPY/QQQ). 'Tape up' = tailwind, 'tape down' = headwind.",
        helpful="Explains why multiple names move together; helps you avoid fighting market direction.",
        aliases=("Market tape",),
        tags=("market",),
    ),
    GlossaryItem(
        term="Chop",
        meaning="Broad market behavior (often SPY/QQQ). 'Tape up' = tailwind, 'tape down' = headwind.",
        helpful="Explains why multiple names move together; helps you avoid fighting market direction.",
        aliases=("Choppy", "Chop zone"),
        tags=("market",),
    ),
    GlossaryItem(
        term="Tier (PRIMARY / RESERVE)",
        meaning="Advisory watchlist tier. PRIMARY = higher conviction / closer fit; RESERVE = optional/backup.",
        helpful="Keeps your attention on the best ideas first without deleting backups.",
        aliases=("Tier",),
        tags=("watchlist", "process"),
    ),
    GlossaryItem(
        term="WL Pri",
        meaning="Watchlist priority (1 = highest). Advisory ordering only (not a trading command).",
        helpful="Creates an explicit 'what to look at first' queue when everything is moving.",
        aliases=("Priority", "WL Priority"),
        tags=("watchlist",),
    ),
    GlossaryItem(
        term="Trigger Px",
        meaning="The numeric anchor level used to compute proximity (Distance %) and drive Entry/Exit triggers.",
        helpful="Makes watchlist triggers deterministic (no text scraping) and keeps cockpit alerting stable.",
        aliases=("trigger_px", "Trigger Price", "Trigger"),
        tags=("watchlist", "execution"),
    ),
    GlossaryItem(
        term="Variance Budget (VB)",
        meaning="How much 'Discovery/Joker' risk you're allowing (AUTO/LOCKED/TIGHT/NORMAL/WIDE or numeric cap).",
        helpful="Lets you widen/tighten exploration without changing the whole strategy.",
        aliases=("variance_budget", "VB"),
        tags=("risk", "process"),
    ),
    GlossaryItem(
        term="Latency Mode",
        meaning="Your execution posture (fast vs patient). Used only to frame pings; not state.",
        helpful="Stops you from taking 'fast entries' while mentally in 'patient mode' (and vice versa).",
        aliases=("latency_mode",),
        tags=("process",),
    ),
    GlossaryItem(
        term="Quote Scope",
        meaning="Where prices are coming from (LIVE / 1D close / limited). Visual-only in cockpit.",
        helpful="Prevents misreads when data is stale or delayed.",
        aliases=("quote_scope",),
        tags=("cockpit", "data"),
    ),
    GlossaryItem(
        term="Orphan open trade",
        meaning="An open trade that hasn't been 'seen' in the latest week (stale row / missing maintenance).",
        helpful="Catches bookkeeping drift that can silently break stats, alerts, and regime readouts.",
        aliases=("Orphans", "Orphan"),
        tags=("process", "data"),
    ),
    GlossaryItem(
        term="Payoff ratio",
        meaning="Average win divided by average loss (AvgWin/abs(AvgLoss)).",
        helpful="Shows whether your winners pay for your losers — the core engine of swing profitability.",
        aliases=("Payoff",),
        tags=("stats", "process"),
    ),
    GlossaryItem(
        term="Advisory",
        meaning="A guidance note in the Plan Packet. It can be static (always true) or reactive (condition-based).",
        helpful="Turns protocol intent into operator awareness without silently changing workbook state.",
        aliases=("Advisories",),
        tags=("plan", "process"),
    ),
    GlossaryItem(
        term="Advisory condition",
        meaning="A structured rule (often numeric) that can be evaluated against LIVE prices or workbook metrics.",
        helpful="Lets the cockpit show whether an advisory is TRIGGERED vs PENDING, instead of just text.",
        aliases=("condition_numeric", "condition"),
        tags=("plan", "data"),
    ),
    GlossaryItem(
        term="Regime Pack",
        meaning="A compact market-context bundle (regime + posture + notes). Used for framing and sizing multipliers.",
        helpful="Prevents you from treating every week like the same tape (risk-on vs risk-off vs squeeze).",
        aliases=("Regime Context Pack",),
        tags=("market", "process"),
    ),
    GlossaryItem(
        term="Risk multiplier",
        meaning="A scalar applied to base risk/size to reflect the current regime (e.g., smaller in Risk-Off).",
        helpful="Keeps sizing robust when regime naming evolves (unknown labels default conservative).",
        aliases=("risk_multiplier",),
        tags=("risk", "regime"),
    ),
    GlossaryItem(
        term="Flash LIVE changes",
        meaning="A visual effect: cells briefly highlight when numeric values change between refresh cycles.",
        helpful="Helps you spot what actually moved without staring at every column. Display-only.",
        aliases=("Flash", "green/red fade"),
        tags=("cockpit", "ux"),
    ),
    GlossaryItem(
        term="Plan Packet",
        meaning="The derived JSON bridge between workbook state and cockpit. Not authoritative over the workbook.",
        helpful="Keeps the workflow deterministic: Workbook → Plan → Cockpit actions → EOD prompt.",
        aliases=("plan.json", "PLAN_PACKET_JSON"),
        tags=("plan", "process"),
    ),
    GlossaryItem(
        term="Drift",
        meaning="A mismatch between artifacts (workbook, plan packet, templates, cockpit constants).",
        helpful="Drift is the #1 cause of silent failures. Version sync + QA checks exist to prevent it.",
        aliases=("drift", "version drift"),
        tags=("qa", "process"),
    ),
    GlossaryItem(
        term="Restricted Picks",
        meaning="A hard exclusion list for purchase recommendations (new exposure). Restricted names may still appear for advisory/awareness, but must not be framed as buy/add.",
        helpful="Prevents accidental re-entry into names you intentionally banned while still allowing context/awareness.",
        aliases=("Restricted?", "Do-not-recommend"),
        tags=("risk", "guardrails"),
    ),

    GlossaryItem(
        term="Deterministic layer",
        meaning="The part of St0ckOS that is deterministic: same workbook state + same inputs ⇒ same alerts/queues/pings/actions.",
        helpful="This is about process determinism (repeatability), not guaranteed profits.",
        aliases=("determinism", "process determinism"),
        tags=("process", "qa"),
    ),
    GlossaryItem(
        term="Probabilistic outcomes",
        meaning="Market outcomes (P&L) depend on market paths and execution realities; they cannot be guaranteed.",
        helpful="St0ckOS hardens process + risk + data integrity to increase probability, not certainty.",
        aliases=("probabilistic", "outcomes"),
        tags=("process", "risk"),
    ),
    GlossaryItem(
        term="Probability Hardening Scorecard",
        meaning="A compact set of confidence signals (workbook integrity, plan validity, drift, risk envelope coverage, data health, version sync).",
        helpful="Use it as a fast 'is the machine intact?' check before acting on any ping.",
        aliases=("scorecard", "confidence signals"),
        tags=("process", "qa"),
    ),
    GlossaryItem(
        term="Next Actions Queue",
        meaning="A deterministic top-N ranking of the most actionable items from alerts + (optional) watchlist triggers.",
        helpful="Restricted Picks are enforced: restricted watchlist triggers are shown as BLOCKED and will not produce BUY trigger pings.",
        aliases=("priority queue", "queue"),
        tags=("process", "ui"),
    ),
    GlossaryItem(
        term="Profit Capture Scorecard",
        meaning="A compact summary of profit/rotation pressure based on TP and time-stop alerts.",
        helpful="It helps prevent slow giveback by making profit-taking signals visible without changing any state.",
        aliases=("profit capture",),
        tags=("process", "ui"),
    ),
]


def glossary_items() -> List[GlossaryItem]:
    return list(_ITEMS)


def _iter_lookup_keys(item: GlossaryItem) -> Iterable[str]:
    yield item.term
    for a in (item.aliases or ()):
        yield a


def lookup(term: str) -> Optional[GlossaryItem]:
    """Best-effort lookup by term or alias (case-insensitive)."""
    q = str(term or "").strip().lower()
    if not q:
        return None
    for it in _ITEMS:
        for k in _iter_lookup_keys(it):
            if str(k).strip().lower() == q:
                return it
    return None


def tooltip(term: str) -> str:
    """Compact tooltip string for tables/editors."""
    it = lookup(term)
    if not it:
        return ""
    # Keep tooltips short.
    return f"{it.meaning}  Helpful: {it.helpful}".strip()


_HL_RE_FLAGS = re.IGNORECASE


def _highlight(text: str, q: str) -> str:
    """HTML-safe highlight of substring matches using <mark>."""
    raw = str(text or "")
    if not q:
        return html.escape(raw)

    try:
        pat = re.compile(re.escape(q), flags=_HL_RE_FLAGS)
    except Exception:
        return html.escape(raw)

    out: List[str] = []
    last = 0
    for m in pat.finditer(raw):
        out.append(html.escape(raw[last : m.start()]))
        out.append(f"<mark>{html.escape(raw[m.start() : m.end()])}</mark>")
        last = m.end()
    out.append(html.escape(raw[last:]))
    return "".join(out)


def _fuzzy_score(q: str, candidates: Iterable[str]) -> float:
    """Return best SequenceMatcher score in [0, 1]."""
    ql = str(q or "").strip().lower()
    if not ql:
        return 0.0

    best = 0.0
    for c in candidates:
        cl = str(c or "").strip().lower()
        if not cl:
            continue
        if ql in cl:
            return 1.0
        try:
            best = max(best, SequenceMatcher(None, ql, cl).ratio())
        except Exception:
            continue
    return best


def render_glossary_popover(*, key_prefix: str = "glossary", default_open: bool = False) -> None:
    """Render a compact glossary access point (popover if available; expander fallback)."""
    has_popover = hasattr(st, "popover")
    label = "📚 Glossary"
    key = f"{key_prefix}__search"
    key_tags = f"{key_prefix}__tags"
    key_fuzzy = f"{key_prefix}__fuzzy"
    key_score = f"{key_prefix}__show_score"

    all_tags = sorted({t for it in _ITEMS for t in (it.tags or ())})

    def _render_body() -> None:
        top1, top2 = st.columns([0.62, 0.38])
        with top1:
            q = st.text_input("Search", value="", key=key, placeholder="type a term…")
        with top2:
            show_score = st.toggle("Show score", value=False, key=key_score)

        ql = str(q or "").strip().lower()

        # Tag filter
        selected_tags: List[str] = []
        if all_tags:
            selected_tags = st.multiselect("Tags", options=all_tags, default=[], key=key_tags, help="Filter terms by tag.")
        sel_tags_set = {t.strip().lower() for t in selected_tags if str(t).strip()}

        fuzzy = st.toggle("Fuzzy include (typo tolerant)", value=True, key=key_fuzzy, help="Include near-matches when your query isn't an exact substring.")
        fuzzy_threshold = 0.62  # tuned for short glossary terms; keep constant to avoid UI clutter

        items = glossary_items()
        total = len(items)

        # Apply tag filter first
        if sel_tags_set:
            items = [it for it in items if sel_tags_set.issubset({t.lower() for t in (it.tags or ())})]

        # Search filter + scoring
        scored: List[Tuple[float, bool, GlossaryItem]] = []
        if ql:
            for it in items:
                blob = " ".join([it.term, it.meaning, it.helpful, " ".join(it.aliases or ()), " ".join(it.tags or ())]).lower()
                is_sub = ql in blob
                score = 1.0 if is_sub else _fuzzy_score(ql, [it.term, *it.aliases, *it.tags])
                if is_sub or (fuzzy and score >= fuzzy_threshold):
                    scored.append((score, is_sub, it))

            # Sort: substring matches first, then score desc, then term
            scored.sort(key=lambda x: (0 if x[1] else 1, -x[0], x[2].term.lower()))
            items = [it for _, _, it in scored]

            st.caption(f"Showing {len(items)} / {total} terms" + (f" for '{q}'" if ql else ""))
        else:
            st.caption(f"Showing {len(items)} / {total} terms")

        if not items:
            st.caption("No matches.")
            return

        for it in items:
            score_txt = ""
            if show_score and ql:
                score = _fuzzy_score(ql, [it.term, *it.aliases, *it.tags])
                score_txt = f" <span style='opacity:0.65'>(score {score:.2f})</span>"

            st.markdown(f"<b>{_highlight(it.term, ql)}</b>{score_txt}", unsafe_allow_html=True)
            st.markdown(f"- Meaning: {_highlight(it.meaning, ql)}", unsafe_allow_html=True)
            st.markdown(f"- Helpful because: {_highlight(it.helpful, ql)}", unsafe_allow_html=True)

            if it.aliases:
                aliases_hl = ", ".join([_highlight(a, ql) for a in it.aliases])
                st.caption("Aliases: " + aliases_hl, unsafe_allow_html=True)

            if it.tags:
                st.caption("Tags: " + ", ".join([html.escape(t) for t in it.tags]))

    if has_popover:
        # Popover is light and doesn't steal permanent UI real estate.
        with st.popover(label, use_container_width=True):
            _render_body()
    else:
        with st.expander(label, expanded=bool(default_open)):
            _render_body()
