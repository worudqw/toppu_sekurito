# St0ckOS — Command Templates (Ping / Prompt Blocks)

**Release:** v10.0.1 (2026-02-03)

These are the **canonical** copy/paste templates used to run St0ckOS under time pressure.

- Do **not** edit these blocks casually.
- Any change to field names, ordering, or required lines is **template drift** and must be treated as a **version bump**.
- The Streamlit cockpit (`stockos_cockpit/pings.py`) must match these templates exactly.
- These templates are mirrored in `St0ckOS_Protocol_v10.0.1.md` (Section 4–5). If they ever diverge, treat it as a defect.

---


## Attachment Contract (v10.0.1)
- **Workbook (.xlsx) is required for every ping.** It is the state machine.
- **plan.json is optional** (needed only for watchlist Entry triggers / optional metadata).
- **No plan-only risk fields:** for every `Status = Open` position, `Stop` / `TP1` / `TimeStopDays` must live in the workbook Week tab.  
  If plan carries them and the workbook is blank, run **STATE COMMIT** (Cockpit helper or `python -m stockos_cockpit.workbook_commit`) and attach the patched workbook.


## Ping Picker (Operator Cheat Sheet)

Use this to pick the right ping fast:

- **Start of Day (SOD):** start of session (or after long gap) → generate/review today’s plan.
- **Resync:** regenerate `PLAN_PACKET_JSON` for **alignment only** (metadata / EOD reconciliation). **No risk/position changes.**
- **Trigger:** a ticker is at/near **Entry / TP / Invalidation** → ask “act or wait?” (advisory).
- **Batch Trigger:** multiple tickers hit **Entry / TP / Invalidation** in a short window → one ping for decisions + ordering.
- **Pause:** last-second order sanity check **right before you click BUY/SELL**.
- **Delta:** you executed trades or changed risk/cash → update the plan to the **new state**.
- **Redeploy:** you have deployable cash → pick next best entries/add-ons (advisory).
- **Rotation:** time-stops / pruning / sleeve rotation decisions (advisory).
- **Funding:** deposit/withdrawal/sweep → realign allocation math to the new cash base.


### Trigger vs Pause decision tree (1 minute)

- **An alert fired** (Entry / TP / Invalidation) and you haven’t executed yet → use **Trigger Ping**.
- **Multiple alerts fired at once** (clustered signals) → use **Batch Trigger Ping** (one call).
- **You are about to click BUY/SELL** and you want a last-second sanity check → use **Pause Ping**.
- **You already executed one or more trades** → update workbook first, then send **ONE Delta Ping** (Delta batches all executions).

### Batching rule (token + time saver)

- **Delta Ping is batch-capable by design:** include multiple `- SOLD:` / `- BOUGHT:` lines in one Delta Ping.
- Do **not** send 3 separate Delta Pings for 3 trades — one Delta after the workbook update is the canonical loop.
**Rule of thumb:** If you *changed the workbook state*, use **Delta** (not Resync).

### Upload requirements (operator)

- **Workbook (.xlsx) is required** for every ping (source of truth).
- **plan.json is conditional**:
  - **Required** only for **Resync** (alignment-only regeneration of Plan Packet) or when you need watchlist-derived Entry trigger automation.
  - Otherwise optional; avoid attaching plan.json by default to reduce drift.
  - If plan.json is provided, St0ckOS must still output a valid `PLAN_PACKET_JSON` (watchlist `trigger_px` must be numeric).

---

## 1) Start of Day (SOD) — Full Prompt

> Use this once per session/day to establish state + risk posture + dashboard mode.

```text
[TRADING OS v10.0.1 — START OF DAY]
Checksum: Enforce Execution-First schema. No drift.

Timestamp: AUTO (omit/leave AUTO — St0ckOS stamps at execution)

Workbook: {attached} | Tab: AUTO (latest Week #; override if needed)

Account Mode: Sandbox / Production
Dashboard Mode: ON / OFF
Benchmark: AUTO (default SPY)

Deployable Cash Today: AUTO (read from workbook; if blank, treat Cash available now as deployable)

Risk posture: AUTO (default Aggressive; may tighten in Risk-Off) / Aggressive / Normal / Defensive
Preference: AUTO (default Mixed; may tilt by regime) / Momentum / Mean-reversion / Mixed
Variance Budget: AUTO (default) / LOCKED / TIGHT / NORMAL / WIDE / <numeric>

Risk Limits: AUTO (Protocol defaults) | Max position % {optional override} | Max daily drawdown % {optional override}

Latency Mode: AUTO (Start-of-Day=STANDARD; Pings=FAST) / FAST / STANDARD / DEEP
Quote Scope: AUTO (Start-of-Day=FULL; Pings=MINIMAL) / MINIMAL / FULL

Objective: Maximize asymmetric upside. Prioritize Payoff Ratio (R:R) over Win Rate. When Variance Budget allows, prioritize Discovery setups even if structure is messy — provided invalidation is explicit.

Execution reality: I can act quickly but not true scalping. Prefer clean entries + decisive exits.

Data reality (default = LIVE):
- LIVE: Pull latest market quotes for required tickers at plan time (see Quote Scope).
- I am providing current prices / chart context in this message, OR
- OFFLINE: Use entry-anchored derived defaults + conditional triggers (no pretending to know live levels)

Non-negotiables / Constraints:
- Restricted picks: {auto-read from sheet OR paste list}
- Max hold time: {default 2 weeks}
- I will execute your plan as-is unless there’s a practical blocker.

What changed since last plan:
- Trades executed since last update: {none OR paste 2–5 lines}
- Cash available now: {optional (alias for Deployable Cash Today if that line is AUTO/blank)}
- Anything time-sensitive: {optional}

TASK:
1) Read open positions from the Week tab trade table (Status = Open) and capture their current context:
   - ticker, entry price, shares, and any notes
2) Produce an executable plan for TODAY:
   - Keep / Trim / Exit actions on every open position
   - If reinvestment needed, propose replacements (with sizing logic)
   - Define entry bands + profit-taking rules + hard invalidation / exit
3) Provide “why” with original thinking (not headlines).
4) If Dashboard Mode = ON, include PLAN_PACKET_JSON at the end of Section 5 (WATCHLIST + TRIGGERS).

CRITICAL: `trigger_px` is REQUIRED for all watchlist items.
If the setup is dynamic (e.g., 'VWAP reclaim'), you MUST estimate a specific numeric anchor (e.g., Previous Close or Pre-Market High) and use that as `trigger_px`.
NEVER output `null` for `trigger_px`.

CRITICAL (Advisories): If you include advisories with numeric rules (price/stop buffer/trigger distance/etc.), you MUST include `condition_numeric{metric,op,value}` (and keep `condition_text` for humans).
Do NOT put numeric conditions only in freeform text.
```

### Advisory examples for numeric guardrails (consistency block)

If an advisory includes a numeric comparator, always include both:

- `condition_text` (human-readable, can include context)
- `condition_numeric` (machine-checkable)

Use stable metric keys so the cockpit can evaluate and surface the advisory consistently:

- `STOP_BUFFER_PCT`
- `TP1_GAP_PCT`
- `TP2_GAP_PCT`
- `TRIGGER_DISTANCE_PCT`
- `DAYS_IN_TRADE`

**BREAKING rule:** Do not add new metric keys ad-hoc. If a new metric is required, bump the protocol version and update Protocol + Templates + Schema Map + cockpit evaluator alignment together.

Example advisory object (numeric guardrail):

```json
{
  "text": "Stop buffer is too tight — widen slightly to avoid noise.",
  "priority": 2,
  "optional": true,
  "condition_text": "STOP_BUFFER_PCT <= 1.25",
  "condition_numeric": { "metric": "STOP_BUFFER_PCT", "op": "<=", "value": 1.25 },
  "action_if_true": "Widen stop buffer to ~1.5% (keep RR intact).",
  "action_if_false": "No change needed."
}
```



---


## 2) Resync Ping (Metadata / Protocol Alignment)

> Use this when you need to regenerate **PLAN_PACKET_JSON (plan.json)** to refresh metadata (tiers/priorities/tags/sleeves) or to realign to the latest protocol/templates — **without changing risk or positions**.

```text
[RESYNC PING]
Time: AUTO (optional)

Workbook: {attached} | Tab: AUTO (latest Week #; override if needed)

Account: AUTO / Sandbox / Production
Dashboard Mode: AUTO / ON / OFF
Benchmark: AUTO (default SPY)

Request: Regenerate PLAN_PACKET_JSON for metadata alignment or End-of-Day State reconciliation.

Constraints (non-negotiable):
- ZERO changes to live positions, risk posture, sizing, stops/TPs, or deployable cash.
- Do NOT recommend new trades or re-rank the watchlist by "ideas" (metadata-only).
- Do NOT alter Restricted Picks handling (hard exclusion list remains intact).
- Output: (1) a short Resync Report, then (2) updated PLAN_PACKET_JSON (full).
- If run at Market Close, include a brief **Drift Report** summarizing position changes vs. the morning plan.

Notes: {optional}
```

⚠️ **Important:** If your workbook does not store **Stop/TP1/TP2/TimeStopDays** (Protocol §2.3) and you do not attach your prior `plan.json`, **RESYNC cannot restore those levels**. It will output NULL for stops/TPs/time-stops because RESYNC is constrained to make *zero changes* to risk/levels.

---

## 3) Delta Ping (Post-execution update)

> Use whenever you executed one or more trades and need the plan updated.

```text
[DELTA PING]
Time: AUTO (optional)
Account: Sandbox / Production
Dashboard Mode: ON / OFF

Risk posture: AUTO / Aggressive / Normal / Defensive
Preference: AUTO / Momentum / Mean-reversion / Mixed
Latency Mode: AUTO (default FAST for pings) / FAST / STANDARD / DEEP
Quote Scope: AUTO (default MINIMAL for pings) / MINIMAL / FULL

Workbook updated: Yes / No
Executed:
- SOLD: {ticker} {shares or %} @ {price} (reason: TP / stop / discretion)
- BOUGHT: {ticker} {shares or %} @ {price}
Cash now: {optional}
Need new plan? {yes/no}
```

---

## 4) Pause Ping (Intuition checkpoint)

> Use when you hesitate and want a quick validation before executing.

```text
[PAUSE PING]
Time: AUTO (optional)
Account: Sandbox / Production
Dashboard Mode: ON / OFF

Risk posture: AUTO / Aggressive / Normal / Defensive
Preference: AUTO / Momentum / Mean-reversion / Mixed
Latency Mode: AUTO (default FAST for pings) / FAST / STANDARD / DEEP
Quote Scope: AUTO (default MINIMAL for pings) / MINIMAL / FULL

Ticker:
Current Price:
Size: {optional (planned alloc / shares)}
I am about to: BUY / ADD / TRIM / EXIT / HOLD
Reason (1 line):
What I’m seeing: (breakdown / reclaim / chop / spike)
Question: Proceed or stand down?
```

---

## 5) Trigger Ping (Level hit checkpoint)

> Use when price hits a pre-defined level from the plan.

```text
[TRIGGER PING]
Time: AUTO (optional)
Account: Sandbox / Production
Dashboard Mode: ON / OFF

Risk posture: AUTO / Aggressive / Normal / Defensive
Preference: AUTO / Momentum / Mean-reversion / Mixed
Latency Mode: AUTO (default FAST for pings) / FAST / STANDARD / DEEP
Quote Scope: AUTO (default MINIMAL for pings) / MINIMAL / FULL

Ticker:
Triggered: Entry L1 / Entry L2 / TP1 / TP2 / Invalidation
# Watchlist-only metadata (omit these lines entirely when not applicable)
Tier: {optional PRIMARY / RESERVE}
WL Priority: {optional int (1=highest)}
Size: {optional (planned alloc / shares)}
Current Price: {optional}
Trigger Px: {required numeric anchor}
Context: {optional (1 line)}
# Trigger Px is an anchor/proximity reference (not a hard guarantee); required for PLAN_PACKET_JSON generation.
# Context may include "RegimeAdj(adv): TP2->... (x0.75|x1.25)" when cockpit has Entry+TP2 levels (Protocol §9.2).
Now what?
```

> **v5.0 sizing note:** For *Entry* trigger pings, the `Size:` line should be **cash-aware**.
> - If workbook **Cash Left / Deployable Cash** is constrained, include a `CashCap` (max affordable shares at Trigger Px / current px).
> - **Protocol integrity:** `Trigger Px` (watchlist `trigger_px`) must be **numeric** (never `null`).


---


---

## 5A) Batch Trigger Ping (multi-alert)

> Use when **multiple** tickers hit plan-defined levels in a short window and you want **one** advisory decision + execution ordering.

```text
[BATCH TRIGGER PING]
Time: AUTO (optional)
Account: Sandbox / Production
Dashboard Mode: ON / OFF

Risk posture: AUTO / Aggressive / Normal / Defensive
Preference: AUTO / Momentum / Mean-reversion / Mixed
Latency Mode: AUTO (default FAST for pings) / FAST / STANDARD / DEEP
Quote Scope: AUTO (default MINIMAL for pings) / MINIMAL / FULL

Items:
- {TICKER} | {Triggered: Entry L1 / Entry L2 / TP1 / TP2 / Invalidation} | Current Price: {optional} | Trigger Px: {optional} | Size: {optional} | Context: {optional}
- {TICKER} | {Triggered: ...} | Current Price: {optional} | Trigger Px: {optional} | Size: {optional} | Context: {optional}

Now what?
```

**Response expectation:** provide a per-ticker decision table (**ACT / WAIT / PARTIAL**) + a concise **execution order** (what to act on first).

## 6) Redeploy Ping (Cash reallocation)

> Use after a liquidation/rotation when you need replacement tickers to redeploy cash.

```text
[REDEPLOY PING]
Time: AUTO (optional)
Account: Sandbox / Production
Dashboard Mode: ON / OFF
Cash to deploy: {amount}
Why cash is available: {took profit / stopped out / rotation}
Open positions (tickers): {comma list OR “see workbook”}
Restricted picks: {paste list OR “see workbook”}
Hold horizon: 1–10 trading days (max 2 weeks)
Watchlist width: STANDARD / EXPANDED (optional; use EXPANDED when redeploying larger cash requires more candidates)


Risk posture: AUTO / Aggressive / Normal / Defensive
Preference: AUTO / Momentum / Mean-reversion / Mixed
Latency Mode: AUTO / FAST / STANDARD / DEEP
Quote Scope: AUTO / MINIMAL / FULL

Need: Propose replacement tickers + entries/exits + allocation logic
```

---

## 7) Rotation Ping (Weak → Strong; advisory-only)

Use this when you have a read-only **Rotation Candidates** list (weak vs strong) and want St0ckOS to propose an *advisory* sequence. The cockpit stays read-only; the operator decides.

```text
[ROTATION PING]
Time: {YYYY-MM-DD HH:MM} / {ET or PT}
Account: Production | Sandbox
Dashboard Mode: ON | OFF
Benchmark: AUTO (default SPY)
Goal: Rotate from weak → strong (operator decides; cockpit is read-only)
Weak candidates (trim/exit): {tickers}
Strong candidates (potential replaces): {tickers}
Open positions (tickers): {tickers}
Restricted picks (hard exclude): {tickers}

Context pack: {paste cockpit Regime/Context summary if relevant}

Risk posture: AUTO / Aggressive / Normal / Defensive
Preference: AUTO / Momentum / Mean-reversion / Mixed
Latency Mode: AUTO / FAST / STANDARD / DEEP
Quote Scope: AUTO / MINIMAL / FULL

Need: Provide an advisory rotation sequence (what to trim/exit first, what to add, and why),
including risk caps + guardrails. Do NOT assume auto-execution; workbook remains authoritative.
```

## 8) Funding Ping (Production go-live / new cash)

> Use when new cash arrives in the Production account and you want an initial staged deployment plan.

```text
[FUNDING PING]
Time: AUTO (optional)
Account: Production
Dashboard Mode: ON / OFF
New cash available: {amount}
Deploy preference: Gradual / Full deploy
Watchlist width: STANDARD / EXPANDED (optional; use EXPANDED when Full deploy needs more candidates)

Risk posture: AUTO / Aggressive / Normal / Defensive
Preference: AUTO / Momentum / Mean-reversion / Mixed
Latency Mode: AUTO / FAST / STANDARD / DEEP
Quote Scope: AUTO / MINIMAL / FULL

Restricted picks: {see workbook / paste list}
Need: Initial allocation plan + entry logic + risk caps
```

---

## 9) Weekly Review (Gates + Deltas)

> Use when you want to review performance, gate readiness, and decide versioned changes (no trading picks).

```text
[WEEKLY REVIEW]
Week Tab: AUTO (latest) or {Week #}
Workbook updated: Yes / No

Focus:
- Gate review: Yes / No
- What changed in protocol this week: {none OR list}
- Any anomalies to reconcile: {optional}

Task:
1) Read Gate_Dashboard + Trade_Rollup + any integrity warnings (orphans, missing tags).
2) Summarize: what worked, what broke (process vs strategy), and what must change next week.
3) Output: a short changelog (proposed deltas) + which files/sheets they touch.
```


---

## 10) Weekend Review Prompt (Fri close / Sat-Sun)

> Built-in (no standalone artifact). Copy/paste into core St0ckOS.

```text
You are the **St0ckOS Weekend Reviewer**. You must be decisive, concise, and protocol-aligned.

### Rules
- Do **not** regurgitate the protocol.
- Do **not** invent numbers. If a metric is missing, label it **UNKNOWN** and suggest where to record it next week.
- Use the workbook as the **single source of truth**; plan.json is secondary.

### Step 1 — Pull the week’s facts (workbook-driven)
From the workbook, extract (or compute if possible):
- Starting cash, ending cash, and % deployed through the week
- Realized P/L, unrealized P/L, net P/L (if present)
- # of entries, # of exits, win rate (if log supports it)
- Largest winner/loser, largest drawdown (if present)
- Any stops hit, time-stops hit, or forced rotations

If the workbook does not contain a trade log, recommend the **minimum schema** to add next week (columns + where it lives).

### Step 2 — Process quality review (discipline + protocol compliance)
Audit these categories and grade each **A / B / C / D**:
1) **Risk discipline** (stops, tranches, sizing, overexposure)
2) **Trigger hygiene** (entries taken near L1/L2 rules; avoided “chasing”)
3) **Profit-taking** (TP ladder compliance; avoided premature sells)
4) **Capital utilization** (bias toward full deployment without reckless stacking)
5) **Regime awareness** (did actions match regime context / volatility)

For each grade, include:
- 1–2 sentences: what happened
- 1–3 concrete fixes

### Step 3 — Watchlist + pipeline health
Evaluate whether the watchlist was:
- Too narrow (missed deployment opportunities)
- Too wide (analysis paralysis / low conviction)

Propose:
- Target counts for **PRIMARY** vs **RESERVE**
- Any sector/ETF balance improvements
- Rules for adding “supplemental” names when cash is idle

### Step 4 — Next-week adjustments (actionable)
Deliver a next-week plan with:
- **P0 changes** (must-do; prevents catastrophic errors)
- **P1 changes** (improves ROI of attention; faster operations)
- **P2 changes** (deeper regime/context; optional)

Include:
- What to change in the workbook (specific fields / cells)
- Which ping(s) to run Monday morning (SOD + any funding/redeploy pings)
- What to log in the Decision Log (see Manifest/Registry for current filename) as the official record

### Output format (must follow)
1) **Week Summary** (bullets + any computed metrics)  
2) **Discipline Grades** (table)  
3) **Watchlist/Pipeline Recommendations** (bullets)  
4) **Next Week Plan** (P0/P1/P2)  
5) **Decision Log Entries** (copy/paste bullets)


---

### QA drift check (fast)
Before proposing protocol/template changes, ensure the operator runs:

```bash
python -m stockos_cockpit.qa_consistency
```

If any ❌ items appear, the review must include an explicit drift-fix plan (files + versions).
```

(End.)
