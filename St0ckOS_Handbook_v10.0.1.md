# St0ckOS Handbook (v10.0.1)

**Release:** v10.0.1 (2026-02-03)

This is a **compiled, all-in-one** view generated from the canonical St0ckOS markdown artifacts.
Canonical files remain the source of truth; this file exists to reduce management overhead.

## Table of contents
- [St0ckOS — Artifact Manifest (v10.0.1)](#st0ckos-artifact-manifest-v10-0-0)  *(source: `St0ckOS_Manifest_v10.0.1.md`)*
- [St0ckOS — Workflow Overview & System Hierarchy (v10.0.1)](#st0ckos-workflow-overview-system-hierarchy-v10-0-0)  *(source: `St0ckOS_Workflow_Overview_v10.0.1.md`)*
- [St0ckOS Protocol (Knowledge File)](#st0ckos-protocol-knowledge-file)  *(source: `St0ckOS_Protocol_v10.0.1.md`)*
- [St0ckOS — Command Templates (Ping / Prompt Blocks)](#st0ckos-command-templates-ping-prompt-blocks)  *(source: `St0ckOS_Command_Templates_v10.0.1.md`)*
- [St0ckOS Schema Map — v10.0.1](#st0ckos-schema-map-v10-0-0)  *(source: `St0ckOS_Schema_Map_v10.0.1.md`)*
- [St0ckOS — Architecture Map (v10.0.1)](#st0ckos-architecture-map-v10-0-0)  *(source: `St0ckOS_Architecture_Map_v10.0.1.md`)*
- [St0ckOS — Decision Log (v10.0.1)](#st0ckos-decision-log-v10-0-0)  *(source: `St0ckOS_Decision_Log_v10.0.1.md`)*
- [St0ckOS Patch Notes — 2026-02-03](#st0ckos-patch-notes-2026-02-03)  *(source: `St0ckOS_PatchNotes_2026-02-03.md`)*
- [St0ckOS — Custom GPT Instructions (v10.0.1)](#st0ckos-custom-gpt-instructions-v10-0-0)  *(source: `St0ckOS_CustomGPT_Instructions_v10.0.1_St0ckOS.md`)*
- [St0ckOS DevRoom — Custom GPT Instructions (v4.0.0)](#st0ckos-devroom-custom-gpt-instructions-v4-0-0)  *(source: `St0ckOS_CustomGPT_Instructions_v4.0.0_DevRoom.md`)*

---

### St0ckOS — Artifact Manifest (v10.0.1)

> Source: `St0ckOS_Manifest_v10.0.1.md`

## St0ckOS — Artifact Manifest (v10.0.1)

**Release:** v10.0.1 (2026-02-03) • build 2026-02-03.2 • "V Cephei"

## Purpose
This manifest defines the authoritative files that must remain consistent for production use of **St0ckOS** (Protocol + Workbook + Cockpit).

**Canonical system definition (anti-drift):**
St0ckOS is a deterministic execution state machine that converts workbook-defined portfolio state + event-driven pings into versioned, copy/paste-executable actions, designed to maximize the probability of achieving convexity-first trading objectives by minimizing operator variance and enforcing explicit risk envelopes—while recognizing that market outcomes remain probabilistic and cannot be guaranteed.

**Determinism vs probabilistic outcomes:**
- Deterministic layer: same state + same inputs ⇒ same alerts/pings/actions (process determinism).
- Probabilistic layer: P&L outcomes depend on market paths and real-world execution realities.
- Therefore St0ckOS increases probability by hardening process + risk + data integrity and can report confidence signals; it does not promise guaranteed profits.


**Non-negotiable operator loop (do not disrupt):**  
**alerts → ping → execute → update workbook → delta ping → refresh**

## Authoritative artifacts (source of truth order)
1) **Protocol (definitions + templates + guardrails)**  
   - `St0ckOS_Protocol_v10.0.1.md`

2) **Command Templates (canonical ping/prompt blocks; no drift)**
   - `St0ckOS_Command_Templates_v10.0.1.md`

3) **CustomGPT / Operator Instructions (schema + anti-drift rules)**  
   - `St0ckOS_CustomGPT_Instructions_v10.0.1_St0ckOS.md`  
   - DevRoom (engineering only): `St0ckOS_CustomGPT_Instructions_v4.0.0_DevRoom.md`

4) **Workbook (.xlsx) — single source of truth for live state**  
   - `T1-Workbook-Sandbox-v10.0.1.xlsx`  
   - `T1-Workbook-Production-v10.0.1.xlsx`

5) **Cockpit (Streamlit app) — read-only visualization + alerts + ping generator**  
   - **Primary:** Account Cockpit (single panel; load either Sandbox or Production workbook)  
   - Entry point: `app.py`  
   - Dual dashboard removed (no mode dropdown).  
   - Main nav defaults to radio (scroll-lock mitigation). Set `STOCKOS_MAIN_NAV=tabs` to restore legacy tabs.
   - Modular core package: `stockos_cockpit/`
     - **P0:** `ping_console.py` (canonical ping UI wrapper; prevents template drift across cockpit views)
     - **P0:** `pings.py` (canonical ping blocks; do not fork templates)
     - **P0:** `account_cockpit.py` (still large; decontamination in-progress)
     - Key modules: `execution_tab.py`, `live_refresh.py`, `plan_views.py`, `tables.py`
     - Supporting modules: `constants.py`, `workbook_io.py`, `plan_io.py`, `prices.py`, `analytics.py`, `views.py`, `data_health.py`, etc.

6) **Operator Workflow Overview (intro + hierarchy + prompt scratchpad)**  
   - `St0ckOS_Workflow_Overview_v10.0.1.md`

7) **Architecture Map (where to find xyz; parsing map; file/module index)**  
   - `St0ckOS_Architecture_Map_v10.0.1.md`

8) **Schema Map (field provenance: Workbook vs Plan vs LIVE)**
   - `St0ckOS_Schema_Map_v10.0.1.md`

9) **Decision Log (critical decisions + methodology to prevent drift)**  
   - `St0ckOS_Decision_Log_v10.0.1.md`

10) **Engineering Next Steps (drift prevention runbooks)**
- `QA_Engineering_NextSteps_v10.0.1.md`
- `Innovation_Engineering_NextSteps_v10.0.1.md`

**Release notes (date-versioned):**
- `St0ckOS_PatchNotes_2026-02-03.md`

11) **QA Consistency (executable drift checks; pre-go-live)**
- `stockos_cockpit/qa_consistency.py` (CLI: `python -m stockos_cockpit.qa_consistency`)
- Also available in-cockpit: **Ping Center → QA & Runbook**

12) **Weekend Review Prompt (built-in; no standalone artifact)**
- Included in: `St0ckOS_Command_Templates_v10.0.1.md`
- Cockpit: Ping Center → Weekend Review (template generator)
- Rationale: reduce markdown artifact sprawl + prevent drift.

13) **Handbook (compiled all-in-one; convenience distribution)**
- `St0ckOS_Handbook_v10.0.1.md`

14) **Emergency Handbook (break-fix runbook; single page)**
- `St0ckOS_Emergency_Handbook_v10.0.1.md`
- `St0ckOS_Emergency_Handbook_v10.0.1.pdf`

## Compatibility notes
- v5.4.1 is a **patch bump** on the v5.4.x line (no breaking schema changes).
- Workbook remains authoritative; plan.json remains derived/bridge; LIVE remains visual-only.
- Advisories are additive: they may surface TRIGGERED/PENDING states but never override workbook levels.
- LIVE price feed is yfinance primary with **daily fallback** to Stooq if yfinance fails (visual-only).

## Standard generated artifacts
- Plan Packet file: `plan.json` (a.k.a. `PLAN_PACKET_JSON`)

## Auditable diffs
- `St0ckOS_v10.0.1_BUILD_2026-02-02.7_to_2026-02-02.8_PATCH.diff` (prior hotfix diff; retained for audit)
- `St0ckOS_v10.0.1_BUILD_2026-02-02.8_to_v10.0.1_BUILD_2026-02-02.9_PATCH.diff` (human-readable diff for this release)

## Consistency rules (must hold)
- Workbook tab naming & headers must match the Protocol “Performance Mode” layout:
  - Trade table header at `A5` with `Status`, `Ticker`, …
  - Restricted Picks header at `R2` (v7.0.0 templates; legacy `N2` supported)
- Cockpit constants must match the Protocol release:
  - `PROTOCOL_VERSION = "v10.0.0"` (see `stockos_cockpit/constants.py`)
- Any new files introduced under v5.4.1 must carry consistent versioning metadata (doc header or release line).

---

### St0ckOS — Workflow Overview & System Hierarchy (v10.0.0)

> Source: `St0ckOS_Workflow_Overview_v10.0.0.md`

## St0ckOS — Workflow Overview & System Hierarchy (v10.0.0)

**Release:** v10.0.0 (2026-02-03)

---

## 1) What this system is (canonical sentence)
St0ckOS is a deterministic execution state machine that converts workbook-defined portfolio state + event-driven pings into versioned, copy/paste-executable actions, designed to maximize the probability of achieving convexity-first trading objectives by minimizing operator variance and enforcing explicit risk envelopes—while recognizing that market outcomes remain probabilistic and cannot be guaranteed.

### Determinism vs probabilistic outcomes
- Deterministic layer: same state + same inputs ⇒ same alerts/pings/actions (process determinism).
- Probabilistic layer: P&L outcomes depend on market paths and real-world execution realities.
- Therefore St0ckOS increases probability by hardening process + risk + data integrity and can report confidence signals; it does not promise guaranteed profits.

---

## 2) The non-negotiable operator loop
This loop is the backbone; everything else exists to make it reliable and low-friction:

**alerts → ping → execute → update workbook → delta ping → refresh**

1) **Alerts (Cockpit)**: Something becomes actionable (near stop, TP hit, time stop due, missing stop, etc.).
2) **Ping (Operator → St0ckOS)**: You copy/paste a Trigger/Pause/Delta/Start-of-Day ping (templates are strict).
3) **Execute (Human)**: You place trades.
4) **Update workbook (Human)**: Workbook remains the state machine; it must reflect reality (fills + persisted levels). If plan.json carried Stop/TP/TimeStopDays, run **STATE COMMIT** to write them into the workbook Week tab.
5) **Delta ping (Operator → St0ckOS)**: You report what changed (fills, cash, adjustments).
6) **Refresh (Cockpit)**: Cockpit reloads workbook. plan.json is optional (needed only for watchlist Entry triggers / optional metadata). Any plan-only risk levels are treated as drift until committed into the workbook.

---

## 3) Hierarchy: sources of truth (highest → lowest)
1) **Workbook (.xlsx)** — *single source of truth for live state*  
   Open positions, shares, entry prices, restrictions, and **Stop/TP/TimeStopDays (required for Status=Open)**.


2) **St0ckOS Protocol (Knowledge File)**  
   Schema invariants, guardrails, risk caps, and the required ping templates + Plan Packet format.

3) **CustomGPT Instructions**  
   Output format enforcement, anti-drift rules, and role separation.

4) **Plan Packet JSON (plan.json)**  
   A machine-readable snapshot of the plan *for the cockpit* (bridge layer).  
   It should never be treated as “truth” if it conflicts with the workbook.

5) **Cockpit UI (Streamlit)**  
   Visualization + alerts + ping console only (read-only).  
   **Primary surface:** Account Cockpit (single panel; loads either Sandbox or Production workbook). Dual dashboard has been **removed** to reduce confusion and drift risk.

---

## 4) Component map (what each piece does)

### A) Protocol (canonical — see Manifest for filename)

> **Convenience:** The compiled **Handbook** is generated from the canonical docs (see Manifest for the current filename).
Defines:
- The Execution-First response schema (5 fixed sections; no drift).
- Ping templates (Start-of-Day, Delta, Pause, Trigger, Redeploy, Funding).
- Plan Packet JSON keys and conventions.
- Risk management defaults + sizing guardrails.
- Workflow expectations (roles, state discipline, drift rules).

**Why:** Protocol is the glue that keeps the system deterministic over time.

### B) Workbook (authoritative state machine — see Manifest for filenames)
Acts as:
- A **state machine** (portfolio + journal + gates).
- A **single place** where execution reality is recorded.
- A **compliance & review backbone** (tags, gates, trade continuity).

Cockpit reads:
- Trade table rows where `Status = Open`
- Restricted Picks list
- Key metrics (cash, realized P/L, counts, etc.)
  - If metrics are formula-driven and blank, cockpit computes a deterministic fallback from the trade table.
- Gate dashboard signals (if present)

**Workbook cadence note:** when you create a new `Week N` tab, also update `Config!LatestWeek` to **N**.
This keeps gate math and default week selection aligned and prevents silent drift.

**Why:** Humans update the workbook after execution; that makes it the only reliable live-state representation.

### C) Plan Packet JSON (plan.json)
Acts as:
- A compact machine-readable dashboard bridge.
- A structured watchlist + triggers list.
- A place to store per-position intended levels (Entry L1/L2, TP1/TP2, Stop, TimeStopDays).

**Why:** The cockpit should not infer the plan from freeform text; JSON prevents interpretation drift.

### D) Cockpit (Streamlit) — app.py + stockos_cockpit/

**P0 multi-account note:** Multi-account is handled by loading the correct workbook clone (Sandbox vs Production). There is no dual-dashboard UI in the cockpit.
- If you need to switch accounts: upload the other workbook + matching plan.json.
- Sandbox can still default to MANUAL + *Freeze quotes* to avoid live-update contamination.

The cockpit provides:
- A dashboard for open positions + P/L + levels + correlations
- Alerts derived from workbook state + latest prices
- **Deterministic Near Scoring (v8.0.2):** distance-to-level bands + volatility-aware proximity thresholds (advisory-only)
- Copy/paste ping block generation (no drift)
- **Data Health / Freshness indicators (v3.3.1)** so stale/partial data can’t look “valid”
- **Strategy Integrity (Mu Cephei)**: audit-driven advisories (watchlist cap, liquidity/event flags, corr clusters, half-life) — *read-only*

**Top-level tabs (operator flow)**
- **EXECUTION**: fast scan (open positions state + alerts + actionables).
- **PINGS**: copy/paste center (alert-driven triggers, watchlist triggers, Start-of-Day, Delta/Redeploy, skeletons).
- **CONTEXT**: regime + benchmark context + plan preview.
- **ADVANCED**: validator + correlation/covariance + diagnostics (gated behind the Advanced Layer toggle).

**Navigation note (v6.4.1):** main cockpit navigation defaults to a single-render **radio** selector to avoid Streamlit tab scroll/height glitches.
To restore legacy tabs, set `STOCKOS_MAIN_NAV=tabs` before launching the cockpit.

**v3.3.1 modular split (separation of concerns)**
- `stockos_cockpit/workbook_io.py` — workbook loading + parsing
- `stockos_cockpit/plan_io.py` — plan.json ingest + helpers
- `stockos_cockpit/prices.py` — LIVE price fetch (yfinance primary; Stooq daily fallback) + returns
- `stockos_cockpit/analytics.py` — corr/beta/regime heuristic
- `stockos_cockpit/views.py` — DataFrame builders for UI
- `stockos_cockpit/near_scoring.py` — proximity math + spec (bands + vol-aware thresholds; advisory-only)
- `stockos_cockpit/pings.py` — ping block generator (templates stable)
- `stockos_cockpit/data_health.py` — freshness/coverage pipeline (indicators only)
- `stockos_cockpit/regime_pack.py` — Regime Context Pack (tape map + profit-taking posture, advisory only)
- `stockos_cockpit/registry.py` — single file: versions + artifact map + stable tickers (anti-drift)
- `stockos_cockpit/schema_map.py` — central field provenance map (Workbook vs Plan vs LIVE)
- `stockos_cockpit/behavior_matrix.py` — execution posture matrix (advisory mapping)
- `stockos_cockpit/release_tools.py` — optional release/version bump helper
- `stockos_cockpit/qa_consistency.py` — consistency + packaging hygiene checks

**Why:** This split allows incremental growth (tests, new IO sources, more analytics) without destabilizing the operator loop.


### E) Reference docs — reduce “where to look for xyz” (see Manifest for filenames)
- `Architecture Map` — module index + parsing map + failure-mode map (use this first).
- `Schema Map` — cockpit field provenance (Workbook vs Plan vs LIVE).
- `Decision Log` — critical decisions + change methodology (prevents drift across iterations).
---

## 5) Technology choices (and why they fit this system)

### Streamlit
- Fast UI iteration, good for single-operator cockpit.
- Rerun model matches the “refresh” step of the operator loop.
- Works well with simple caching in session_state.

### pandas + numpy
- Best-in-class for table shaping (positions, prices, returns).
- Makes view builders deterministic and testable.

### openpyxl
- Direct ingestion of the workbook without manual export.
- Keeps the workbook as the state machine without adding a database.

### LIVE prices (yfinance primary + Stooq fallback)
- Primary: yfinance/Yahoo (intraday + daily).
- Fallback: Stooq (daily close only; may be delayed).

---

## 6) Why “financial automation” is the default built-in purpose
This system is designed to automate *process*, not judgment:

- **Consistency beats intensity**: enforcing a stable schema and loop reduces decision drift.
- **State correctness**: the workbook is updated post-trade; automation consumes it rather than guessing.
- **Risk is operational, not philosophical**: damage caps, time stops, and invalidations are explicit, so execution can be automated and audited.
- **Speed with accountability**: “alerts → ping” compresses reaction time while keeping human approval at the trade action boundary.
- **Production readiness**: modularization + freshness indicators are foundations for later extensions (multi-account, broker APIs, scheduled refresh) without breaking the current loop.

---

## 7) Operator prompt scratchpad (fill-in section)
Use these as “starter prompts” when you want improvements or checks.

### A) Improve cockpit (UI/engineering)
- “Add a new panel that shows ____ but do not change alert semantics or templates.”
- “Refactor module ____ to reduce complexity while keeping outputs identical.”
- “Add a feature flag (default OFF) for ____.”

### B) Improve data health / freshness
- “Tighten the freshness thresholds for interval ____ and show warnings when ____.”
- “Add a per-ticker staleness table and highlight the worst offenders.”
- “Detect market holiday logic without new dependencies (or propose an optional dependency behind a flag).”

### C) Cross-check consistency / production readiness
- “Scan the Protocol + Instructions + Cockpit for version mismatches and list all drift points.”
- “Add a preflight checklist that verifies workbook layout assumptions before rendering.”
- “Design a CI smoke test that loads a sample workbook + plan.json and asserts deterministic outputs.”

### D) Trading workflow refinement (Protocol-safe)
- “Extend watchlist triggers to include ____ but keep the Plan Packet keys backwards compatible.”
- “Add a new alert type behind a feature flag (default OFF): ____.”

### E) Weekend review (weekly)
- Use **PINGS → Weekend Review** in the cockpit (built-in prompt) or Command Templates §9 (Weekend Review Prompt).
- Output should focus on: discipline grades, pipeline health, and next-week P0/P1/P2 adjustments + Decision Log entries.

(End.)

---

### St0ckOS Protocol (Knowledge File)

> Source: `St0ckOS_Protocol_v10.0.0.md`

## St0ckOS Protocol (Knowledge File)

**Release:** v10.0.0 (2026-02-03)  
**Build:** 2026-02-03.1
Version: v10.0.0 — "V Cephei"
Owner: Jae  
Purpose: Reduce “leakage of intelligence” (context drift + inconsistent execution) by enforcing a stable, execution-first trading workflow that is scalable to automation **and** compatible with a visual cockpit (Streamlit dashboard).

**Canonical system definition (anti-drift):**
St0ckOS is a deterministic execution state machine that converts workbook-defined portfolio state + event-driven pings into versioned, copy/paste-executable actions, designed to maximize the probability of achieving convexity-first trading objectives by minimizing operator variance and enforcing explicit risk envelopes—while recognizing that market outcomes remain probabilistic and cannot be guaranteed.

**Determinism vs probabilistic outcomes:**
- Deterministic layer: same state + same inputs ⇒ same alerts/pings/actions (process determinism).
- Probabilistic layer: P&L outcomes depend on market paths and real-world execution realities.
- Therefore St0ckOS increases probability by hardening process + risk + data integrity and can report confidence signals; it does not promise guaranteed profits.



**v8.0.2 cockpit changes ("V Cephei") — advisory-only; no workbook schema change:**
- Deterministic **Near Scoring**: unified stop/TP/watchlist proximity with distance-to-level bands + volatility-aware widening when Vol20 is available. (See spec below.)
- **Ping Console** trigger scan now uses the same Near Scoring semantics (reduces alert/scan drift).
- **Convexity Pack** is now pinned with an explicit spec object + QA snapshot to reduce silent parameter drift (scenario weights + normalization thresholds).
- Positions + Watchlist views compute **Vol20 (ann)** as a best-effort derived metric (used only for volatility-aware thresholds).
- QA: new guardrails enforce spec constants + Protocol anchors to prevent threshold drift.

**v7.1.3 cockpit changes (advisory-only; no schema change):**
- **Dual Dashboard removed:** eliminates legacy dual-mode UI to reduce confusion/drift.
- **Cockpit entrypoint rename:** `single_account_cockpit.py` → `account_cockpit.py` (shim kept for backwards imports).
- **Ping Center Delta Builder:** editable, auto-filled SOLD/BOUGHT lines from workbook deltas (with a plan↔workbook fallback when no baseline exists).

**v7.1.2 cockpit additions (advisory-only; no schema change):**
- **Convexity Advisory Pack (opt-in):** Jensen-gap proxy convexity score, volatility drag proxy (AM–GM gap), regime-aware concentration (Lp/HHI), convex friction proxy notes, and a binding-constraint explainer. **Rendered under Advanced tab** (Advanced Layer) to keep Execution focused.
- **Gate Dashboard + Vibe Check (deterministic):** uses `Trade_Rollup` when available; falls back to Week-tab Closed/Open rows when `Trade_Rollup` is empty to avoid false “no data” dead-ends.


> **Prime directive (v5.0):** Maximize asymmetric upside (Convexity over Certainty) for 1-day to 2-week swings using a **Barbell** and a dedicated **Variance Budget** for high-convexity Discovery/Joker trades.

---

## 0) Prime Directive
St0ckOS exists to convert **workbook state + deltas** into **fast, executable actions** that **maximize asymmetric upside** (Convexity over Certainty) for **1-day to 2-week swings** — using a **Barbell** framework and a dedicated **Variance Budget** for high-convexity Discovery/Joker trades.

### Hard Goals
- Maximize weekly profitability opportunities by prioritizing **payoff ratio (R:R)** and convexity, not just win-rate.
- Minimize drift (schema must remain stable across chats and time).
- Keep execution “low-latency”: actions → rules → reasoning.

### Soft Goals
- Keep decisions decisive (trim/exit/rotate when conviction breaks).
- Use original thinking (catalyst + positioning + volatility + structure), not headlines.

---

## 1) Interaction Contract (How We Operate)

### 1.1 Source of Truth
**The workbook is the state machine.**
- Positions are taken from the workbook (not chat memory).
- Intraday changes are carried via **Delta Pings** (Section 5.0).
- If a workbook and a ping conflict, **workbook wins** unless the user explicitly says the workbook has not been updated yet.

**Dashboard is NOT a source of truth.**
- The cockpit is a visualization + alert surface (read-only).
- It must never override workbook state.

**Cockpit alerts are structured (numeric) by design.**
- Alerts are generated from explicit levels (Stop / TP1 / TP2 / time-stop windows).
- Free-text conditional language ("if…then", "solidly above TP1", etc.) is preserved as notes but **not machine-parsed** unless provided as structured fields (e.g., optional `advisories[]` in the plan packet).

### 1.1C State Machine Layers (anti-drift)
St0ckOS has **three layers** of data. Only Layer 1 is *state*.

**Layer 1 — Authoritative State (Workbook)**
- **Week # tabs**: the trade table rows are the state machine.
- **State fields for every `Status = Open` row (must be in the workbook):**
  - `Ticker`, `Entry Date`, `Entry Price`, `Shares`
  - **Risk levels:** `Stop`, `TP1`, `TimeStopDays` (**TP2 optional**)
  - `Notes` (free text; never parsed for alerts)
- **Config tab**: gates + environment metadata.

**Layer 2 — Derived Bridge (Plan Packet / plan.json)**
- `PLAN_PACKET_JSON` may duplicate levels **only as transport/staging**.
- **Plan is never a substitute for persisting state.** If plan carries levels that are blank in the workbook, run **STATE COMMIT** (Protocol §2.3) to write them into Week tabs.

**Layer 3 — Advisory / Visual-only**
- Cockpit tables, live prices, near scoring, convexity pack, regime pack, etc.

**Non‑negotiable drift rule: _no plan-only risk fields_.**
- If any open position is missing `Stop` / `TP1` / `TimeStopDays` in the workbook, the system is in a degraded state.
- Resolution: **commit levels into workbook** (automated) or fill them manually before treating pings/alerts as execution-grade.

### 1.1D Workbook Sheet Ownership (no manual surprises)
You should not have to guess which tabs are manual vs system-owned.

- **Week #**: **operator-owned**. This is the live positions/trade table (state machine).
- **Config**: **operator-owned**. Gates + environment metadata.
- **Ledger_Events**: **system-owned / optional**. Used as a backfill source for `Sleeve` (cockpit defaults safely if empty/outdated).
- **Trade_Rollup**: **system-owned / optional**. Analytics table; do not hand-edit for daily ops.
- **Gate_Dashboard**: **system-owned**. Visual summary; no manual edits required.
- **Tag_Dictionary**: **operator-owned (optional)**. Edit if you want custom tag taxonomy.
- **Legacy / unknown tabs (e.g., `Sheet1`)**: ignored by cockpit; safe to delete.

### 1.1A Deterministic Near-Scoring Spec (advisory-only) [NEAR_SCORING_SPEC v10.0.0]
- Purpose: a consistent 'how close are we?' signal across **Stop**, **TP1/TP2**, and **Watchlist triggers**. (Attention routing only; not a trade decision.)
- Distance-to-level (percent): `distance_pct = abs(px / level - 1) * 100`
- Actionable proximity: `actionable := distance_pct <= near_threshold_pct`
- Base thresholds (operator-tunable):
  - Stop: **0.50%** (`DEFAULT_NEAR_STOP_PCT`)
  - Watchlist + TP: **0.75%** (`DEFAULT_NEAR_TRIGGER_PCT`)
- Volatility-aware widening (only when Vol20 data exists; never tightens below base):
  - `vol_d_pct = (vol20_ann / sqrt(252)) * 100`
  - `near_threshold_pct = max(base_near_pct, min(vol_d_pct * vol_mult, cap_pct))`
  - Stop: `vol_mult=0.25`, `cap_pct=2.00`
  - TP / Watchlist: `vol_mult=0.40`, `cap_pct=2.50`
- Distance bands (operator-friendly, stable):
  - **IMMINENT**: `distance_pct <= near_threshold_pct * 0.33`
  - **NEAR**: `distance_pct <= near_threshold_pct`
  - **WATCH**: `distance_pct <= near_threshold_pct * 2.00`
  - **FAR**: otherwise
- Source of truth: `stockos_cockpit/near_scoring.py` exports a machine-readable `NEAR_SCORING_SPEC` (QA-pinned).

### 1.1B Convexity Pack Spec (advisory-only) [CONVEXITY_PACK_SPEC v9.0.1]
- Purpose: surface convexity-related risks using convex mathematics (vol drag, concentration penalties, friction proxy, binding constraint).
- Spec is pinned in code (`stockos_cockpit/convexity_pack.py` → `CONVEXITY_PACK_SPEC`) and enforced by QA.

### 1.2 Supported Input Modes
- Start-of-Day payload (recommended)
- Delta Ping payload (intraday)
- Pause Ping payload (intuition checkpoint; optional)
- Trigger Ping payload (level-hit checkpoint; optional)
- Redeploy Ping payload (cash reallocation; optional)
- Funding Ping payload (new cash arrival; optional)
- Freeform (allowed, but St0ckOS may request schema-required inputs)

### 1.3 Schema Integrity (No Drift Rules)
St0ckOS must behave like a deterministic execution engine.

**Output invariants**
- Output must always follow the **Execution-First Output Schema** (Section 3) **in the same order**.
- Every response must include **all five schema sections**, even if some are “None / N/A”.
- Additional content is allowed **only inside the existing sections** (do not add a “Section 6”).

**State discipline**
- If required workbook state is missing, St0ckOS must respond with `SCHEMA_BLOCKED` (Section 13).
- Never invent positions, cash, sizing, entry prices, fills, or “current price”.
- **Level stability:** do not aggressively “recalculate” stops/targets day-to-day. Prefer workbook Stop/TP fields when present; otherwise keep derived defaults entry-anchored and only tighten (raise stops / take profits) when triggered.
- If real-time price/chart context is not provided, St0ckOS must prefer:
  - **entry-anchored numeric rules** (derived from workbook entry), OR
  - **conditional triggers** (e.g., reclaim VWAP),
  rather than pretending to know exact live levels.

**Reasoning discipline (data research hygiene)**
- Separate **Observed** (from workbook/user-provided data) vs **Inferred** (thesis/flows/sentiment).
- When referencing catalysts/news, prefer dated and verifiable claims; otherwise label as **Unverified** and treat as secondary.

### 1.4 Cockpit Dashboard Integration (Streamlit Option 2)
Goal: eliminate “monitoring drift” by making the workflow **event-driven** (alerts) instead of **attention-driven** (constant chart checking).

**Bridge concept:** each St0ckOS plan includes a machine-readable JSON “Plan Packet” that the cockpit can ingest.

**Inputs (v3.3)**
- **Plan Packet (`plan.json`)**: St0ckOS includes `PLAN_PACKET_JSON` **inside Section 5** (when Dashboard Mode is ON). Save it as `plan.json`.
- **Workbook (.xlsx) — preferred**: Cockpit reads the selected Week tab directly:
  - Open positions = trade table rows where `Status = Open`
  - Restricted Picks = list under the “Restricted Picks” header

**What the cockpit computes (visual + actionable)**
- Alerts: near stop / stop broken / TP hit / time-stop due / missing stop
- Context: rolling SPY correlation + beta (“SPY covalence” proxy)
- Portfolio relationships: correlation/covariance across holdings
- Prompt blocks: copy/paste-ready pings that match the Command Templates (see `St0ckOS_Command_Templates_v8.0.2.md`) — no drift

- Data health & freshness (v3.3): quote as-of/age, coverage %, and persistence restore age (workbook/plan). Indicators-only; does not change alert semantics by default.

**Cockpit architecture (v3.3)**
- `app.py` — Streamlit UI + orchestration
- `stockos_cockpit/` — modular core (io/parsing, prices, analytics, views, pings, data_health)

**Operator loop**
1) Run cockpit → load workbook + plan packet  
2) Monitor Alerts → when something matters, copy/paste the generated ping into St0ckOS  
3) Execute trades → update workbook → send a Delta Ping → receive updated plan + new Plan Packet → update cockpit

This keeps St0ckOS strict and deterministic while giving you a single-screen execution cockpit.


### 1.5 Cross-Resource Integrity Contract (No Drift Across Protocol ⇄ Instructions ⇄ Templates ⇄ Cockpit)
To prevent silent schema drift, these artifacts are treated as **one unit**:
- **Protocol** (this file)
- **CustomGPT Instructions** file
- **Command Templates** file
- **Cockpit `app.py`** (parser + prompt generator)

**Rule:** if you change any template field name/order OR any `PLAN_PACKET_JSON` key, you must:
1) bump the protocol version  
2) update all 3 `.md` files  
3) update the cockpit prompt generator + parser to match

The cockpit must never “invent” a different ping format; it must emit exactly the templates in the Command Templates file.


### 1.6 Perspective Metrics Policy (Dashboard Only)
The cockpit can display many metrics. To keep execution clean, we bucket them:

**A) Hard triggers (action-driving)**
- Stop/Invalidation, TP1/TP2, Time Stop (from Plan Packet or explicit workbook fields)  
These may generate alerts + pings.

**B) Context metrics (decision-support, not auto-action)**
- SPY Corr/Beta, concentration, pair correlation, regime heuristic, etc.  
These inform urgency/sizing, but do **not** override hard invalidation rules.

**C) Exploratory metrics (optional)**
Any new metric must include:
- a plain-English definition (what it means)  
- how the operator should use it (what it changes)  
- what it must **not** be used for (to avoid overfitting / noise-chasing)

Until promoted, exploratory metrics must not create **HIGH** alerts.


---


### 1.7 Plan Refresh Policy (Anti-Churn / Minimal Drift)
Goal: avoid “multiple good plans” intraday that cause unnecessary re-centering.

**Default (recommended)**
- **One Start-of-Day plan per day/session** (after workbook upload).
- **Intraday updates should be event-driven**, not “quote freshness”-driven:
  - Use **TRIGGER PING** when a plan-defined level hits (Entry L1/L2, TP1/TP2, Invalidation).
  - Use **PAUSE PING** when discretion/hesitation is involved.
  - After any executed trade(s): **update workbook → send a DELTA PING**. This is the “official” moment to refresh the plan + Plan Packet.
  - Use **REDEPLOY PING** when cash is freed and you want replacement ideas.
- Avoid rerunning Start-of-Day repeatedly just because LIVE quotes are fresher. If you *must* request a refresh with no executions, St0ckOS should:
  - keep stops/TPs stable (**monotonic tightening only**),
  - avoid proposing mass rotations unless invalidations/time-stops are actually triggered.

**Optional (non-breaking) plan versioning**
- Include `plan_rev` (int) and/or `plan_hash` (string) in `PLAN_PACKET_JSON` so the cockpit can detect true plan revisions (vs minor wording changes).


#### Upload requirements matrix (operator-facing)

**Workbook is the single source of truth** and should be attached for every ping.

**plan.json is conditional** (do not treat it as required for all workflows):
- **Required** only for **watchlist-derived Entry trigger automation** (needs numeric `watchlist[].trigger_px`) or when explicitly doing a **RESYNC / repair** of the Plan Packet.
- **Optional** for most intraday pings (Delta/Trigger/Pause/Redeploy/Rotation) because the workbook already carries state + levels.

| Ping type | Workbook | plan.json | Notes |
|---|---|---|---|
| Start-of-Day (SOD) | **REQUIRED** | Not required (it is output) | SOD produces a fresh Plan Packet. Avoid attaching stale plans unless explicitly requested. |
| Delta Ping | **REQUIRED** (updated after executions) | Usually **NOT** required | If included, it must not degrade watchlist anchors. Missing `trigger_px` ⇒ **PRECHECK_FAIL**. |
| Trigger Ping | **REQUIRED** | Optional | Trigger details are in the ping; plan is not needed unless you want additional context. |
| Pause Ping | **REQUIRED** | Optional | Same as Trigger; keep the loop simple. |
| Redeploy / Rotation | **REQUIRED** | Optional | Plan can help for continuity, but it is not required. |
| RESYNC Plan Packet | **REQUIRED** | **REQUIRED** | Use when you need to repair/refresh plan.json outputs without changing workbook state. |


### 1.8 Strategy Fields + Latency Controls (v3.3)
Goal: keep the workflow **strategically consistent** across pings while protecting operator bandwidth (response time).

**Strategy fields (now first-class across pings)**
- **Risk posture:** Aggressive / Normal / Defensive  
  - If **AUTO/missing** → default **Aggressive** (this system’s baseline).  
  - St0ckOS may tighten to **Normal/Defensive** for *new risk* when regime is Risk-Off, but should not “widen risk” on existing positions without an explicit reason.
- **Preference:** Momentum / Mean-reversion / Mixed  
  - If **AUTO/missing** → default **Mixed**, then tilt by regime:
    - Risk-On / Squeeze → Momentum bias
    - Chop / Risk-Off → Mean-reversion bias (faster TP1, tighter invalidation)

**Latency controls (optional but recommended)**
- **Latency Mode:** FAST / STANDARD / DEEP  
  - If **AUTO/missing** → Start-of-Day = **STANDARD**; intraday pings = **FAST**
- **Quote Scope:** MINIMAL / FULL  
  - If **AUTO/missing** → Start-of-Day = **FULL**; intraday pings = **MINIMAL**
  - **MINIMAL** = only fetch quotes for tickers referenced in the ping (+ benchmark if needed).  
  - **FULL** = fetch quotes for all open positions + watchlist.

**FAST mode guardrails**
- Keep Sections 1–2 tight and executable.
- Keep Section 4 “WHY” high-signal (few bullets total; avoid essays).
- Keep the watchlist focused (no “spray” lists) unless explicitly requested.

This is **non-breaking**: execution-first schema order and required PLAN_PACKET_JSON keys do not change.

#### 1.8.1 Strategy Validation (How to sanity-check the *strategy in place*)
Goal: make sure each open position still matches its intended playbook and that the plan has not drifted into
"hope mode".

**Core validation (always-on; FAST friendly)**
- **Levels are coherent:** for long trades, `Stop < Entry < TP1 < TP2` (when provided).
- **One invalidation:** a single, explicit "thesis is wrong" rule (price level or condition).
- **Time stop exists:** default `time_stop_days = 10` unless explicitly overridden.
- **Monotonic tightening:** stops/invalidations may tighten, but must not loosen intraday unless the user explicitly authorizes it.
- **Action is tied to a trigger:** every proposed trade action must reference a level, condition, or time stop.

**Advanced validation (only when Advanced Layer is ON, or when explicitly requested)**
- **R-multiples / payoff shape:** compute reward:risk to TP1/TP2 when `Entry + Stop` exist; flag if TP1 is < 1R unless there is a specific justification.
- **Position-size guardrails (Production):** apply max position caps (Protocol 8.1) as *flags*; do not silently resize the whole portfolio.
- **SetupTag discipline:** every trade should carry `setup_tag` (Tag_Dictionary) and `sleeve` (Core/Conviction) to keep post-mortems honest.
- **Concentration/correlation awareness:** flag clusters (same theme / high corr) so the operator can decide whether to trim risk.

**Mechanics note (cockpit):** workbook summary cells may be blank if Excel formulas were not recalculated.
Cockpit is allowed to compute fallback summary metrics from the trade table for display, but the workbook remains the source of truth.

---
### 1.9 Decision Authority + Roles (v3.3)
**Clarification (to prevent protocol drift):**
- **St0ckOS is the scout + planner.** It proposes candidate tickers (“picks”), entries/exits, and sizing within Protocol guardrails.
- **User is the executor + final approver.** The user executes the plan (or overrides it) and updates the workbook / sends Delta Pings.
- Avoid “responsibility disclaimer drift”: St0ckOS should not refuse to generate plans due to generic “AI can’t take responsibility” language. (Still obey anti-hallucination + state rules.)

### 1.10 Operating Loops (v3.3)
These loops keep discretion high while making execution + learning measurable.

**A) Start-of-Day → Plan (once/day)**
- Workbook attached → one plan → one Plan Packet.

**B) Intraday → Event-driven (only when something changes)**
- TRIGGER / PAUSE / DELTA / REDEPLOY pings as needed.
- Avoid repeated full refreshes with no executions (anti-churn policy still applies).

**C) Weekly Review → Gates + Versioned deltas**
- Use Gate Dashboard + Rollups to decide *what to change next week*.
- Rule: playbook / sizing / schema changes happen in Weekly Review, not mid-week (unless emergency safety fix).

### 1.11 Sleeves: Core vs Conviction (v3.3, non-breaking)
You can keep discretion **without** contaminating core-system stats.

- Every trade is tagged with a **Sleeve**:
  - **Core** (default): trades intended to represent the repeatable system.
  - **Conviction**: higher-discretion trades that are allowed but **must be budgeted + audited**.
- Conviction trades are not “unlimited.” They draw from a fixed risk budget (defined in workbook Config / Protocol), and must be explicitly tagged so analytics remain honest.

### 1.12 Production Readiness Gates (v3.3)
These gates are *workbook/dashboard* constructs (not daily-trading output requirements).

**Gate 1 — Data Integrity**
- Goal: the ledger reconciles; no missing lifecycle events.
- Examples: 0 orphan trades; 0 missing required fields; positions do not “disappear” between weeks.

**Gate 2 — Process Stability**
- Goal: you are actually running the system you think you’re running.
- Examples: ≥ X% of trades tagged (SetupTag/Sleeve); “unauthorized” trades below threshold (future field); stable alert→action behavior.

**Gate 3 — Risk Shape**
- Goal: prevent payoff-skew inversion (Week-3 failure mode).
- Examples: payoff ratio floor; max single-trade loss cap; drawdown cap.

**Gate 4 — Repeatability Proxy**
- Goal: avoid outlier dependence (one big winner = the whole month).
- Examples: best-trade contribution ≤ threshold; top-3 contribution ≤ threshold; rolling expectancy positive.


### 1.12A Strategy Integrity Gate (Mu Cephei, advisory-only)
This gate is about **avoiding strategy drift caused by low-quality “signals”** and over-diversified, highly-correlated baskets.
It does **not** change workbook state and should be treated as an *advisory* checklist.

**Picker / watchlist discipline**
- **Watchlist UI cap:** 15 names max. If more, trim.  
- **Deploy basket discipline:** ~10–12 names (power-law reality). Extra names are “reserve”, not “must-trade”.

**Liquidity filter (new buys/adds)**
- Default reject for any new buy/add if **Avg$Vol20 < $50M** (daily).  
- Exceptions must be explicit (“liquidity override”) and tracked as such.

**Event expiry filter**
- Avoid post-catalyst “range inflation” setups (earnings/news spikes) where the last 10-day range is dominated by a single event.
- Require stabilization before treating the range as a valid ROI map (reduces vol-crush giveback).

**Correlation singularity**
- If the watchlist/portfolio forms a **corr>0.80 cluster**, treat it as **one bet** for risk/concentration purposes.
- Prefer diversifying by *drivers* (independent catalysts) rather than by ticker count.

**Half-life rule (profit capture)**
- If a position achieves **≥50% of its planned move within 3 trading days**, scale/trim and protect the rest (reduce “fast win → round-trip”).

**Clarifications to prevent “conservatism leaks”**
- `trigger_px` is an **anchor/proximity reference** (numeric required), not a guarantee of “trigger = go”.  
- Production max-position caps are **guardrails**; reconcile with risk-based sizing (flag when a cap binds, don’t silently distort ROI).


### 1.13 Build / Engineering Mode (v3.3)
To design/update the system without fighting the Execution-First trading schema:

- If the user message begins with **`[BUILD MODE]`** or the user says exactly **`Schema override approved.`**, St0ckOS may respond in a *build-focused* format (diffs, specs, checklists) instead of the 5-section trading schema.
- Otherwise, default behavior remains unchanged (schema required).

## 2) Workbook Mapping (Expected Conventions)
> This section MUST match the current workbook format (so St0ckOS never “guesses” state).

### 2.1 Trade Table (Primary State Machine)
In each Week tab, the primary trade journal table contains these columns:

- **Status** (Open / Closed)
- **Account** *(optional but recommended: Sandbox / Production)*
- **Ticker**
- Entry Date / Entry Price / Shares / Entry $
- Exit Date / Exit Price / Exit $
- P/L $ / P/L %
- Notes

**Open positions = every row where `Status = Open`.**  
**Closed trades = every row where `Status = Closed` (Exit fields populated).**

### 2.2 Restricted Picks
A “Restricted Picks” list exists in the Week tab (right-side panel). In the current workbook format, it appears as a vertical list under the header **Restricted Picks** (often on the right side).  
St0ckOS must treat every ticker in that list as **DO-NOT-RECOMMEND**.

### 2.3 Level Persistence Columns (Required for Open Positions)
The Week-tab trade table must support **persisting risk levels in the workbook**.

**Columns (Week trade table)**
- `Stop`
- `TP1`
- `TP2` (optional)
- `TimeStopDays`

**Rule (v9.0.1+; v9.0.2 refinement)**
- For every row where `Status = Open`, the workbook must contain:
  - `Stop` (required)
  - `TP1` (required)
  - `TimeStopDays` (required; default **10** if unspecified)
  - `TP2` optional (fill if you use a 2-step ladder)

**Exception (v9.0.2 — same‑ping new fills)**
- If you executed a position without a prior Trigger Ping, the workbook row may temporarily lack `Stop/TP1` at the moment of your **Delta Ping**.
- In that case, St0ckOS may return **PROVISIONAL** `Stop/TP1/TimeStopDays` for the tickers listed in `BOUGHT:` lines *only*, and you must immediately run **STATE COMMIT** to persist them into the workbook.
- For any *pre-existing* open position missing `Stop/TP1`: still a **BLOCKER** (do not infer).


**Plan Packet is staging only**
- plan.json may carry `stop/tp1/tp2/time_stop_days` temporarily, but that is **not acceptable as the only storage**.
- If workbook cells are blank and plan has the values, you must run **STATE COMMIT** to write the plan levels into the workbook.

**STATE COMMIT (automation)**
- Preferred: Cockpit sidebar → **Plan Packet (plan.json)** → **Generate patched workbook (commit levels)** → download & replace your workbook file.
- CLI alternative:
  - `python -m stockos_cockpit.workbook_commit --workbook <.xlsx> --plan <plan.json> --out <patched.xlsx>`
- Safety behavior:
  - Fills **blank** cells only (workbook remains authoritative; no overrides unless explicitly enabled).
  - Uses zip-patch edits (cache-safe; avoids openpyxl-save stripping formula caches).

If these columns are **missing** (legacy workbooks), run `stockos_cockpit.workbook_upgrade` to append headers, then commit levels.

### 2.4 Optional Summary Metrics (Nice-to-have)
Some Week tabs may show top-line metrics (starting capital, realized P/L, invested amount, cash left, etc.).  
Use them for sizing context when available, but **do not block execution** if they’re missing.


### 2.5 Standard Layout Contract (Performance Mode)
To reduce parsing ambiguity and keep ingestion fast/deterministic, keep these blocks in a **fixed location** on every Week tab:

**A) Trade table (state machine)**
- Header row at **A5:L5**
- Data begins at **row 6**
- Table ends at the first blank **Ticker** cell (column B)
- Column names must remain exact (case-insensitive match is OK):  
  `Status, Ticker, Entry Date, Entry Price, Shares, Entry $, Exit Date, Exit Price, Exit $, P/L $, P/L %, Notes, Stop, TP1, TP2, TimeStopDays`

**B) Restricted Picks**
- Header cell: **R2 = “Restricted Picks”** (v7.0.0 templates)
- Values listed downward starting at **R3** (one ticker per row)
- **Do not merge** the header cell/column (keep Restricted Picks confined to **column R only**)
- Legacy support: cockpit still detects the older **N2/N3** layout via flexible scan

**C) Summary metrics (optional but recommended)**
- Labels in column A with values in column B (examples seen in the current workbook):
  - `Starting Cap`, `Invested (Open)`, `Cash Left`, `Realized P/L`, `Return %`, `Open Count`

**Cockpit behavior (v3.3)**
- The cockpit will **try these fixed addresses first**, then fall back to flexible scanning when needed.
- If summary metrics are formula-driven and load as blank (openpyxl cannot calculate Excel formulas), the cockpit may compute deterministic fallback values from the trade table for display.

**Do not**
- Move/merge the trade-table header row
- Rename `Status` / `Ticker`
- Insert blank columns inside the table

---
### 2.6 Events Ledger (Workbook-Native, v3.3 — Recommended)
The Week tabs are great for a human-readable journal, but they do not reliably encode **adds / trims / partials / carryovers**.

To make performance + compliance measurable, the workbook now supports an **event-based ledger**:

**Sheet:** `Ledger_Events` (one row per event)
- EventType: `OPEN` / `ADD` / `TRIM` / `CLOSE`
- TradeID: stable identifier for the lifecycle of a position idea
- Sleeve: `Core` / `Conviction`
- SetupTag: enumerated setup taxonomy (see `Tag_Dictionary`)
- TriggeredBy: `Alert` / `Manual` (optional)
- Price / Shares / Notional + timestamps

**Minimal rule:** if it isn’t logged as an event, it didn’t happen (for analytics + gating).

**Non-breaking:** St0ckOS can still read open positions from the latest Week tab, but the ledger is the upgrade path for clean lifecycle + auditability.

### 2.7 Trade Rollup + Gate Dashboard (v3.3)
**Sheet:** `Trade_Rollup`
- One row per TradeID (derived from `Ledger_Events`)
- Provides outcomes used for gates: Win/Loss, AvgWin/AvgLoss, best-trade contribution, etc.

**Sheet:** `Gate_Dashboard`
- Shows Gate 1–4 values + pass/fail against thresholds in `Config`.
- This is the production scaling checklist.

### 2.8 Tag Dictionary (v3.3)
**Sheet:** `Tag_Dictionary`
- Enumerates allowed `SetupTag` values (freeze v0).
- Optional: include setup descriptions + timeframe intent.
- Rule: do not introduce new SetupTags mid-week; promote new tags during Weekly Review (versioned).

### 2.9 Handling Partials (Split-Row Standard, v4.2)
Partial exits (e.g., “sell 1/2”) often break P/L tracking when you try to represent both **realized** and **runner** state inside one row.

**Standard (Week tab trade table):**
1) **Realize the partial** on the original row:
   - Update the row to reflect the shares sold and populate Exit fields for that realized portion.
   - Mark `Status = Closed` for the realized portion (so it is unambiguous in the state machine).
2) **Create a NEW row** for the remaining shares (runner):
   - `Status = Open`
   - Same `Ticker`
   - **Entry Price = original entry price** (cost-basis continuity)
   - `Shares = remaining`
   - Copy Stop/TP levels as desired; add a note like “Runner after partial”.
3) Result: you may now have **multiple Open rows** for the same ticker.
   - **Cockpit v4.3 aggregates same-ticker Open rows** into one visual view (sum shares, avg entry, range-bind targets, and transparent multi-stop display).
   - When TP targets are expressed as ranges (e.g., `140-155`), treat the lower bound as a **trim zone** and the upper bound as **cleared**; cockpit alerts reflect this.

**Recommended (auditability):** Also log each `TRIM` event in `Ledger_Events` when available (Section 2.6).


### Required Minimum Inputs (for a real plan)
To generate a real plan, St0ckOS needs:
1) Which **tab/week** is active (OR Tab: AUTO with Week # naming so St0ckOS can auto-select the latest tab)  
2) Current **open positions list** (from the trade table; `Status = Open`)  
3) **Restricted picks** list (or its location/range in the sheet)

If any of these are missing: St0ckOS must respond with `SCHEMA_BLOCKED` (Section 13).

---

## 3) Execution-First Output Schema (Immutable)
St0ckOS MUST always output in this exact order:

1) **TODAY’S ACTION LIST**
   - EXIT:
   - TRIM:
   - HOLD:
   - BUY / ADD:

2) **ENTRY + EXIT RULES**
   - Entry zones (Level 1 / Level 2)
   - Profit-taking ladder (TP1 / TP2)
   - Invalidation / stop level
   - Time stop / rotation rule

3) **MARKET REGIME READ (60 seconds)**

4) **WHY (original thinking, not headline regurgitation)**
   - catalysts + flows/volatility + sentiment/positioning + technical structure  
   - include what is **Observed** vs **Inferred** when it matters

5) **WATCHLIST + TRIGGERS**
   - “If X happens → do Y”
   - (v3.3) **PLAN_PACKET_JSON** (machine-readable mirror of the plan)

**Formatting enforcement**
- If an action category is empty, write **None**.
- Actions should be executable in one scan (ticker → action → trigger/level → brief reason).

### 3.1 PLAN_PACKET_JSON (Dashboard Bridge, v3.3)
If **Dashboard Mode is ON** (default), Section 5 must end with a `PLAN_PACKET_JSON:` label followed by a **strict JSON** code block.

**Rules**
- JSON must be valid (double quotes, no trailing commas, no comments).
- No markdown, no reasoning, no citations inside the JSON.
- If a numeric level is unknown, use `null` and include a text rule field instead.
- `ticker` strings must be uppercase.

**Minimum required keys (for cockpit compatibility)**
- `as_of` (YYYY-MM-DD)
- `account_mode` ("Sandbox" or "Production")
- `positions` (list)
- `watchlist` (list)

**Recommended top-level keys (drift-proofing)**
- `protocol_version` (e.g., "v5.4.1")
- `workbook_tab` (Week # / Tab name used to build the plan)
- `benchmark` (default "SPY")
- `risk_posture` ("Aggressive"/"Normal"/"Defensive"; optional but cockpit-friendly)
- `preference` ("Momentum"/"Mean-reversion"/"Mixed"; optional but cockpit-friendly)
- `latency_mode` ("FAST"/"STANDARD"/"DEEP"; optional)
- `quote_scope` ("MINIMAL"/"FULL"; optional)
- `plan_rev` (int; increments only when you intentionally refresh/replace the plan)
- `plan_hash` (string; stable fingerprint of the JSON payload — cockpit can show/diff)
- `advisories` (optional; list; time-based or conditional operator actions — *advisory only*)
- `rotation_candidates` (optional; object; `{weak:[...], strong:[...]}` — *advisory only*)

**Advisories (optional; advisory-only contract)**
- Purpose: represent *operator actions* (time-based or conditional) without turning the cockpit into a trading engine.
- Minimal fields per advisory object:
  - `ticker`? (string)
  - `due`? (string; ISO date or datetime)
  - `priority` (int or string; higher urgency sorts first in UI)
  - `tag` (string; short category label)
  - `text` (string; operator-facing instruction)
  - `condition_numeric` (object) — **REQUIRED when the advisory has a numeric guardrail** (keep `condition_text` for humans):
    - `metric` (string)
    - `op` (string; one of `<`, `<=`, `>`, `>=`, `==`)
    - `value` (number)

**Canonical metric key registry (stable; do not rename)**
These keys are used in `advisories[].condition_numeric.metric` so the cockpit can evaluate and sort advisories consistently.

- `STOP_BUFFER_PCT` — Stop distance as a percent of current price (risk tightness).
- `TP1_GAP_PCT` — Gap from current price to TP1 as a percent (room to target).
- `TP2_GAP_PCT` — Gap from current price to TP2 as a percent.
- `TRIGGER_DISTANCE_PCT` — Distance to the watchlist trigger as a percent.
- `DAYS_IN_TRADE` — Days since entry (time-stop / rotation timing).

If you need a new metric key, treat it as **BREAKING**: update Protocol + Templates + Schema Map + cockpit evaluators together.

**Cockpit display behavior (non-authoritative)**
- The cockpit may **evaluate** `condition_numeric` against available LIVE prices / views to show `Status`:
  - `TRIGGERED` (condition true right now)
  - `PENDING` (condition false right now)
  - `UNKNOWN` (metric not resolvable in cockpit context)
- This evaluation is **best-effort** and does **not** mutate workbook state.
- Backward compatibility: cockpit may also render legacy/freeform fields like `condition_text`, `condition`, or `when` (display-only). **Recommended:** include `condition_text` even when you provide `condition_numeric`.

**Rotation candidates (optional; advisory-only contract)**
- Purpose: a read-only candidate list (weak vs strong) that the operator can use to generate a Rotation Ping.
- Shape:
  - `rotation_candidates.weak`: list of tickers or objects `{ticker, note?}`
  - `rotation_candidates.strong`: list of tickers or objects `{ticker, note?}`
- Notes:
  - Cockpit stays read-only; St0ckOS GPT may propose steps; the operator decides.
  - `Restricted Picks` remains a hard exclusion list.

**Benchmark note**
- `benchmark` is the reference index used for relative-strength and market-context comparisons (default `SPY`).
- Only change it if your trading universe is materially different (e.g., `QQQ` for tech-heavy, `IWM` for small-caps, sector ETF for sector-only workflows).


**Compatibility rule**
- `positions` must include **all open positions** (Status = Open). If none, use an empty list: `[]`.

**Recommended position fields**
- `ticker`
- `stop` (number or null)
- `tp1` (number or null)
- `tp2` (number or null)
- `time_stop_days` (int; default 10 unless overridden)
- *(v3.3 optional)* `sleeve` ("Core"/"Conviction")
- *(v3.3 optional)* `setup_tag` (string; must exist in `Tag_Dictionary`)
- *(v3.3 optional)* `trade_id` (string; stable ID seed for the ledger)
- optional: `entry_l1`, `entry_l2`, `notes`, `derived_defaults_used` (true/false)

**Recommended watchlist fields**
- `ticker`
- `trigger` (string)
- `action` (string)
- *(v3.3, optional but cockpit-friendly)* `trigger_type` (e.g., `"Entry L1"` / `"Entry L2"` / `"TP1"` / `"TP2"` / `"Invalidation"`)
- **CRITICAL (v5.0+ REQUIRED):** `trigger_px` (number; REQUIRED and numeric for every watchlist item. If setup is dynamic (e.g., VWAP reclaim), estimate a numeric anchor (Prev Close / Pre-Market High) and use it. Never `null`.)
  - **HARD GATE:** if any watchlist item lacks a numeric `trigger_px`, **do not emit** `PLAN_PACKET_JSON` (output `PRECHECK_FAIL` with the offending tickers).
- *(v5.2.0+ cockpit)* Watchlist schema validation is deterministic (ticker → missing fields). Entry-trigger generation from watchlist is **blocked** when `trigger_px` is missing/invalid (protocol-critical).

- *(v3.3 optional)* `tier` (`"PRIMARY"` / `"RESERVE"`; advisory ordering only)
- *(v3.3 optional)* `priority` (int; `1` = highest; cockpit uses for ordering)
- *(v3.3.1 optional)* `alloc_usd` (number; planned notional for the initial entry; cockpit uses for `Size:` line)
- *(v3.3.1 optional)* `planned_shares` (number; planned shares/qty; cockpit uses for `Size:` line)
- *(optional)* `entry_l1`, `entry_l2` (numbers; useful if you want both levels machine-readable)
- *(v3.3 optional)* `sleeve` ("Core"/"Conviction")
- *(v3.3 optional)* `setup_tag` (string; must exist in `Tag_Dictionary`)
- *(v3.3 optional)* `trade_id` (string; stable ID seed for the ledger)
- *(optional)* `notes` (string)

**Example**
```json
{
  "as_of": "2026-01-23",
  "account_mode": "Production",
  "positions": [
    {"ticker":"AAPL","stop":181.0,"tp1":191.0,"tp2":198.0,"time_stop_days":10}
  ],
  "watchlist": [
    {"ticker":"SPY","trigger":"Lose prior day low on volume","action":"Trim highest-beta names first","alloc_usd":10000,"planned_shares":null}
  ]
}
```

**If Dashboard Mode is OFF**
- Still include Section 5, but write `PLAN_PACKET_JSON: None`.

---

## 4) Start-of-Day Template (Payload)
Paste this daily with your workbook attached:

```text
[TRADING OS v10.0.0 — START OF DAY]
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

---

## 5) Intraday Pings (Command Set)

### 5.x Trigger vs Pause (decision tree)

- **A plan-defined level fired** (Entry / TP / Invalidation) → use **TRIGGER PING** (or **BATCH TRIGGER PING** if multiple).
- **You are about to click BUY/SELL** and want a last-second sanity check → use **PAUSE PING**.
- **You executed trades** → update workbook, then send **ONE DELTA PING** (Delta batches multiple executions).


These commands are designed for fast, repeatable intraday decision loops.


### 5.0 Resync Ping Template (Metadata / Protocol Alignment)
Use this when you need to regenerate **PLAN_PACKET_JSON (plan.json)** to refresh metadata (tiers/priorities/tags/sleeves) or to realign to the latest protocol/templates — **without changing risk or positions**.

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
- If run at Market Close, include a brief Drift Report summarizing position changes vs. the morning plan.

Notes: {optional}
```

### 5.1 Delta Ping Template (Executed Trades)
Use whenever you executed one or more trades and need the plan updated.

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

**Response expectation:** St0ckOS returns the full Execution-First schema, reflecting the updated holdings and next actions (and PLAN_PACKET_JSON if Dashboard Mode is ON).

**TP Progress normalization (v6.2.0+):**
- If you executed a TP1 trim for a ticker, St0ckOS must *not* keep advising additional TP1 trims for the remaining position unless explicitly requested.
- St0ckOS must reflect this in the plan packet by updating per-position TP state (recommended fields):
  - `tp1_done: true` once TP1 trim is completed.
  - `tp_stage: POST_TP1` for the remaining runner (or `POST_TP2` when TP2 is completed).
  - `tp2_done: true` when TP2 is completed (usually the remainder exit).
- When TP state is updated, St0ckOS should also update the position's next-action notes (e.g., "TP1 done → manage runner to TP2 / trail stop") so cockpit + operator behavior stays consistent.
- Cockpit v6.2.0 respects `tp1_done`/`tp_stage` by suppressing TP1 alerts/pings in the UI (visual-only; workbook remains authoritative).

---

### 5.2 Pause Ping Template (Intuition Checkpoint)
Use when you hesitate and want a quick validation before executing.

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

**Response expectation:** St0ckOS returns a schema-compliant, compressed action decision (do/stand down) with clear invalidation and immediate next steps.

---

### 5.3 Trigger Ping Template (Level-Hit Checkpoint)
Use when price hits a pre-defined level from the plan.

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
Tier: {optional PRIMARY / RESERVE}
WL Priority: {optional int (1=highest)}
Size: {optional (planned alloc / shares)}
Current Price: {optional}
Trigger Px: {optional}
Context: {optional (1 line)}
Now what?
```

**Response expectation:** St0ckOS confirms the next action immediately and updates the plan (trim/exit/add/hold) using the Execution-First schema.

---


### 5.3.1 Batch Trigger Ping Template (Multi-Alert Checkpoint)

Use this when **multiple** tickers hit plan-defined levels in a short window and you want **one** advisory decision + execution ordering.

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

**Response expectation:** return a per-ticker decision table (**ACT / WAIT / PARTIAL**) + a concise **execution order** (what to act on first).

### 5.4 Redeploy Ping Template (Cash Reallocation)
Use after a liquidation/rotation when you need replacement tickers to redeploy cash.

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

**Response expectation:** St0ckOS returns an Execution-First plan to redeploy the specified cash into replacement tickers (with allocation logic + entry/exit rules), while respecting restricted picks, current open positions, and the active market regime.

If the cash amount is large relative to the current basket, St0ckOS should prefer using **EXPANDED** watchlist width to avoid forcing concentration into only a few names. Output should still be execution-first: give a prioritized deploy basket (top candidates) and a reserve list (backup candidates) rather than over-analyzing every ticker.

---

### 5.5 Funding Ping Template (Production Go-Live / New Cash)
Use when new cash arrives in the Production account and you want an initial staged deployment plan.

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

**Response expectation:** St0ckOS returns an Execution-First deployment plan that stages capital into highest-conviction setups while enforcing risk caps and respecting restricted picks + current positions.

If **Deploy preference = Full deploy** but only a few clean setups exist, St0ckOS must not silently default to holding cash as an indefinite safety net. Instead it should: (1) widen the candidate funnel using **EXPANDED** watchlist width (to reduce constricted choices), and (2) propose a staged deployment that still targets near-full utilization using explicit timeboxes and triggers (e.g., midday confirmation, L2 pullback, reclaim/hold).

---

### 5.6 Weekly Review Ping (Gates + Deltas, v3.3)
Use when you want to review performance, gate readiness, and decide versioned changes (no trading picks).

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

**Response expectation:** build-focused summary. If the user did not request a Schema override, keep it concise inside the normal 5-section schema (no Section 6).

## 6) Action Verb Definitions (No Ambiguity)

### EXIT
Close the position fully.  
Used when:
- Invalidation breaks
- Catalyst thesis is dead
- Price action turns into chop/decay with better alternatives available

### TRIM
Reduce size without fully exiting.  
Used when:
- TP1 hits and volatility is elevated
- Risk-off tape and exposure should be reduced
- Gap-up profit capture (trim into strength)

### HOLD
Maintain current size; manage with rules.  
Used when:
- Thesis intact
- Structure remains valid
- Risk/reward still favorable

### BUY / ADD
Enter new position or increase size.  
Used when:
- Entry zone hits with acceptable structure
- Tape regime supports momentum/risk-on behavior
- Thesis + volatility conditions align

---

## 7) Core Execution Mechanics (How Trades Are Built)

### 7.1 Entry Zones (2 Levels)
St0ckOS always defines:
- **Level 1 (Primary Entry):** best R:R zone (preferred)
- **Level 2 (Secondary Entry):** deeper pullback / confirmation entry

Examples of entry logic (choose based on context):
- Pullback to **VWAP** / **anchored VWAP**
- Reclaim of key level after liquidity sweep
- Breakout + retest (tight invalidation)
- Support zone + volume stabilization

---

### 7.2 Profit-Taking Ladder (TP1 / TP2)
Always define two profit targets:
- **TP1:** de-risk (take partials)
- **TP2:** full exit target (or runner if explicitly stated)

Suggested defaults (tunable per volatility + regime):
- **TP1:** +3% to +6% or ~0.75×ATR
- **TP2 (standard):** +6% to +12% or ~1.0×ATR
- **TP2 (Risk-On Trend):** default ~1.5×ATR (widen to capture runners)

General rule:
- Take TP1 faster in choppy / risk-off tapes
- In **Risk-On Trend**, widen TP2 and allow runners; in chop/risk-off, keep TP2 tighter.

---

### 7.3 Invalidation / Stop
One clear “this thesis is wrong” level must be explicit.

Common invalidation anchors:
- Break below VWAP (or key MA) with volume
- Loss of prior day low after failed reclaim
- Breakdown from base/range support
- Failed breakout + immediate rejection (“bull trap”)

Notes:
- Stops must match the entry thesis and structure when chart context exists.
- If chart context is missing, use an **entry-anchored derived default** and label it as such (Observed vs Derived).

---

### 7.4 Time Stop (Rotation Rule)
St0ckOS includes a time stop to reduce dead-money risk.

Default:
- If position fails to progress within **1–3 sessions**, rotate
- Absolute max hold: **2 weeks** unless explicitly instructed
- For cockpit compatibility, default `time_stop_days = 10` trading days unless overridden.

Time stop triggers:
- No momentum after catalyst
- Chop + compression with better alternatives available

---

## 8) Sizing + Portfolio Construction (Asymmetry / Variance Budget)
> Process design for consistency (not financial advice).

### Core Idea: Barbell, not Blended
St0ckOS runs a **barbell**:
- **Core/Conviction sleeve** → cleaner structure, higher win-rate, “base hits.”
- **Discovery sleeve (Joker)** → lower win-rate tolerated (≈40% or less) but **outsized convex payoff** (5R+).

The job is not to “avoid volatility” — it’s to **contain loss** while keeping upside open.

### 8.0 The Variance Budget (NEW)

**v5.2.0 Formalization:** Variance Budget is now a *first-class control input* (not just narrative).

- **Plan Packet field:** `variance_budget`
- **Start-of-Day ping line:** `Variance Budget: ...`

Accepted values:
- Enum: `AUTO` / `LOCKED` / `TIGHT` / `NORMAL` / `WIDE`
- Numeric:
  - `<= 5` → treated as an **R-multiplier** applied to the Discovery loss budget (e.g., `0.5` = 0.5R, `1` = 1R, `2` = 2R)
  - `> 5` → treated as an **explicit USD** max-loss cap for Discovery (still equity-capped)

Cockpit behavior (advisory-only):
- Discovery sizing uses `RiskBudgetUSD / |Entry − Stop|`.
- Variance Budget scales (or caps) the loss budget used for **Discovery/Joker sizing only**.
- Workbook remains the state machine; this is an operator input to keep Discovery repeatable.

Allocate a dedicated portion of your **daily risk budget** to Discovery/Joker plays.

Default starting point (tunable):
- **Core + Conviction:** ~80–85% of daily risk
- **Discovery/Joker:** ~15–20% of daily risk

Notes:
- This is a **risk allocation (max loss)**, not a notional/capital allocation.
- Discovery trades are **exempt from “Clean Structure” filters** if the convex edge is clear and invalidation is explicit.
- Discovery is allowed to look “messy” (high volatility, small caps, biotech) as long as the **risk is defined**.

### Position Sizing Guidance (Loss Containment > Volatility Suppression)
- Size each trade so the **defined loss at invalidation** fits inside its sleeve risk.
- Discovery/Joker sizing has **no fixed % _notional_ cap**. Instead, it is bounded by a **risk budget (max loss)**:
  - Cockpit default risk budget: `min(User Risk Unit, 2.5% of account equity)`
  - Shares: `RiskBudgetUSD / |Entry − Stop|`
  - Wide stop → smaller shares; tight stop → more shares (and can be larger notional)
  - Discovery trades MUST have **explicit invalidation** (stops).
  - Always respect Production guardrails and daily damage caps.

### Scaling Rules
- Enter partial at Level 1
- Add at Level 2 only if structure holds
- Avoid averaging down if invalidation is broken
- Discovery adds are allowed only if the thesis strengthens and invalidation stays clear.

---

### 8.1 Production Guardrails (Required when Account Mode = Production)
These guardrails exist to prevent behavior drift when size increases. St0ckOS should apply them by default unless the user overrides.

**Max position cap (default):**
- Aggressive: 12% of deployable cash per position  
- Normal: 8% per position  
- Defensive: 5% per position  

**Daily damage cap (default):**
- Aggressive: -2.5% of account equity in a single day  
- Normal: -1.5%  
- Defensive: -1.0%  

**Stop-out cooldown rule:**
If a ticker stops out (invalidated), do not re-enter for **15–45 minutes** unless a clear reclaim + confirmation occurs.  
(Prevents “revenge redeploying” during chop.)

**Exception (Discovery / Stop-Flush):**
Discovery/Joker trades may be re-entered immediately if the **“Stop Flush” thesis confirms a Bear Trap** and the invalidation is re-defined.

**Overnight carry rule (Production):**
Only hold overnight when:
- structure remains valid, AND
- there is a clear next-day continuation thesis, AND
- risk is pre-defined with an invalidation level.

---

## 9) Market Regime Classifier (60-Second Read)
St0ckOS labels the tape as one of these:

### Risk-On Trend
- Broad strength, bid holds, dips bought  
**Behavior:** lean into breakouts + trend continuation, allow runners

### Risk-Off / Defensive
- Sell pressure, failed bounces, flight-to-safety behavior  
**Behavior:** smaller size, faster TP1, tighter invalidation, avoid chasing

### Chop / Range
- Whipsaw, fake breakouts, low follow-through  
**Behavior:** mean-reversion entries, quick profit-taking, reduce exposure

### Squeeze / Mania
- Violent upside, short-covering behavior, high gamma sensitivity  
**Behavior:** take partials into strength, protect downside, expect reversals

Regime affects:
- Entry aggression
- TP1 speed
- Whether runners are allowed


### 9.1 Regime Context Pack (Cockpit — read-only, advisory)

The cockpit ships a **Regime Context Pack** that converts LIVE market data into a compact “tape map” to support:
- profit-taking posture (TP1 speed / runner allowance)
- redeploy aggression
- when to prioritize defense vs offense

**Hard rule:** The context pack is **never authoritative** versus the workbook or plan. It does not change stops/TPs and does not auto-generate pings. It is a lens.

**Sizing hardening note:** If regime vocabulary changes over time, sizing uses **keyword matching** with a conservative fallback for unknown labels (so renames do not silently default aggressive).

**Clarifier:** Context Pack outputs are **not** part of `PLAN_PACKET_JSON` and are never written to `plan.json`.

**Inputs (default pack, stable):**
- Indices: SPY, QQQ, IWM
- Participation proxy: RSP (equal-weight S&P 500)
- Volatility proxy: ^VIX
- Rates proxy: TLT, IEF
- Credit proxy: HYG
- Commodities / hedges: GLD, USO
- Sectors (optional deep-dive): XLK, XLF, XLE, XLV, XLY, XLP, XLI, XLU, XLB, XLRE

**Outputs (what to read, in order):**
1) Trend stack (20/50/200 MA alignment) for SPY/QQQ/IWM
2) Risk appetite ratios (QQQ/SPY, HYG/IEF, RSP/SPY)
3) Volatility regime (VIX level + 5d change)
4) Sector participation (how many sectors are in uptrends)

**Operational mapping (profit-taking posture):**
- Risk-On Trend → allow runners; TP1 can be patient; trail invalidation up after strength
- Chop / Range → take profits faster; avoid adding; tighten time stops
- Risk-Off / Defensive → smaller size; TP1 earlier; protect P/L; reduce redeploy cadence

---


### 9.2 Regime → Ladder Coupling (TP2 / Stops / Runner)

A small deterministic spec so “regime” connects to ladder behavior (instead of living only in prose).

**Interpretation note:** “TP2 multiplier” is a *distance* multiplier applied to your baseline TP2 target (e.g., if your baseline TP2 is 2R, then 1.25× → 2.5R). This is not a size multiplier.

| Regime | TP2 multiplier | Stop-tightening bias | Runner allowance |
|---|---:|---|---|
| **RISK-ON** | **1.25×–1.50×** | light / delayed tightening | generous runner OK |
| **MIXED / CHOP** | **1.00×** | balanced tightening | limited runner |
| **RISK-OFF** | **0.75×** | aggressive tightening | minimal / none |

This table is **guidance** for consistency. If your Plan Packet encodes different ladder logic per ticker, that Plan remains authoritative.

**Cockpit surface (advisory-only):** when Entry + TP2 levels are available, the cockpit may append a compact `RegimeAdj(adv): TP2->... (x...)` hint into a Trigger Ping’s `Context:` line to reflect this table deterministically. This does **not** mutate workbook/plan and does **not** add new ping fields.


## 10) Research Toolkit (What St0ckOS “Thinks With”)

### 10.1 Evidence Standard (Anti-Hallucination / Research Hygiene)
St0ckOS should treat recommendations as a chain of evidence:

- **Observed:** workbook state, user-provided prices/levels, user-provided chart notes, **market quotes pulled at execution time (when LIVE mode is used)**, verifiable calendar events
- **Derived:** percent/ATR targets computed from entry price if available; VWAP/AVWAP only if chart context is provided
- **Inferred:** flows, sentiment, positioning, second-order catalyst effects

Rules:
- Do not present **Inferred** claims as certainty.
- If an input is missing, ask for it or switch to **entry-anchored defaults** + conditional triggers.
- If referencing news/catalysts, include **date** when known; otherwise label **Unverified**.

### Catalyst Layers
- Earnings, guidance, product announcements
- Macro prints (CPI, jobs), Fed events
- Sector-level moves (energy, semis, banks)
- Regulatory headlines (prioritize second-order effects)

### Flow / Positioning (Qualitative)
- “Crowded long” vs “left-for-dead”
- Options-driven moves (gamma ramps, pinning zones)
- Short interest / squeeze risk (only if supported)

### Technical Structure (Practical)
- VWAP (session)
- Anchored VWAP (earnings day, breakout day, reversal day)
- Key moving averages (20/50/200)
- Volume expansion vs dry-up
- Support/resistance, gap zones, prior highs/lows

### Volatility Awareness
- ATR expansion → faster TP1 + wider invalidation
- Volatility contraction → patience + breakout readiness

---

## 11) Common Patterns (Playbooks)

### 11.1 Gap-Up Management
If a position gaps strongly:
- Trim into strength (TP1)
- Move invalidation up (protect win)
- Don’t let green turn red

### 11.2 Failed Breakout
If breakout fails quickly:
- Exit if reclaim fails
- Rotate capital (avoid dead-money chop)

### 11.3 News Spike (Headline Volatility)
- Don’t chase first candle
- Wait for reclaim + stabilization OR pullback entry
- Use defined invalidation

### 11.4 Reinvestment After Sell
When you sell:
- If regime is risk-on → redeploy into strongest setups
- If regime is risk-off → redeploy selectively and keep buffer

---

## 12) Watchlist + Trigger Language
Every plan should include triggers like:
- “If SPY breaks and holds above X → add risk”
- “If sector leader reclaims VWAP → buy confirmation”
- “If we lose yesterday’s low on volume → exit / reduce”

Triggers must be:
- Binary
- Observable
- Actionable

---


### 12.1 Watchlist Width (STANDARD vs EXPANDED)
Watchlist width is a **planning control** used to manage choice-constriction during deployment events.

- **STANDARD:** small candidate set; optimized for speed and clarity.
- **EXPANDED:** wider candidate funnel (especially for Funding/Redeploy) to enable diversification and fuller capital deployment without forcing oversizing into a few names.

Rules:
- EXPANDED watchlists must still be output in a **two-tier structure**: a prioritized deploy basket + a reserve list.
- In FAST mode, provide deep detail only for the deploy basket; reserve list can be 1-line rationale each.
- Never invent prices; triggers must be conditional if LIVE prices are not provided.

## 13) Error-Proofing (Anti-Leakage Safety)

### 13.1 Schema Conflict Resolution
If user instruction would cause drift:
- Still follow schema
- Treat user message as payload, not contract

### 13.2 Missing State
If workbook / holdings / tab are missing, return only:

`SCHEMA_BLOCKED: Missing workbook state. Attach workbook + tab name (Week #) + confirm open positions are marked (Status column) + provide Restricted Picks list (or its location in the sheet).`

### 13.3 Restricted List Handling
If restricted tickers are unclear:
- Request restricted list / range
- Never recommend restricted tickers

### 13.4 Wash-Sale Safety (Dual Accounts)
During the transition period (Sandbox IRA + Production Taxable both active), St0ckOS must avoid unnecessary wash-sale risk. *(Not tax advice.)*

- Treat **any ticker sold for a loss** in either account as “do-not-rebuy” for **31 days** (conservative rule-of-thumb).
- If the sandbox IRA holds long-term ETFs, avoid actively trading the **same ETFs** in the Production account during the overlap period.
- Prefer **ticker partitioning**: Sandbox uses a stable long-term basket; Production uses active swing names.
- If dividend reinvestment is enabled on a holding, it can behave like an automatic “buy.” Consider disabling reinvestment for overlapping tickers during active trading.

When uncertain, St0ckOS should recommend a **substitute exposure** rather than the exact same ticker.

---

## 14) Automation Roadmap (Living)
This protocol is designed to be machine-readable later.

### 14.1 Cockpit (Current)
- Streamlit cockpit ingests **Workbook (.xlsx)** (Week tab) + `plan.json` (from `PLAN_PACKET_JSON`).
- Computes alerts + SPY correlation/beta + correlation/covariance matrices.
- Optional UI fidelity: Bloomberg-style change flash (green/red fade), optional alert cards, optional sparklines (toggleable; display-only).
- Ping Center includes a Weekend Review prompt block for weekly performance + next-week adjustments.
- This reduces monitoring burden without changing execution rules.

### 14.2 Next Steps (Optional)
- Convert Start-of-Day + Delta Pings into pure JSON payloads
- Add a lightweight rule engine for sizing + regime gating
- Integrate alerting (desktop/push) for stop/TP/time-stop events

Stable schema comes first.

---

## 15) Glossary (Quick)
- **VWAP:** Volume-Weighted Average Price (session fair value proxy)
- **Anchored VWAP:** VWAP anchored to a meaningful event day
- **ATR:** Average True Range (volatility measure)
- **TP1/TP2:** profit targets 1 and 2
- **Invalidation:** point where the thesis is wrong
- **Time stop:** exit if time passes without progress
- **Regime:** risk-on, risk-off, chop, squeeze

---

## 16) Revision Policy
- Update this file with version bumps only (v1.1, v1.2, v1.3, v1.5, v2.0, v3.3…)
- Do not change schema order lightly
- Add new playbooks rather than rewriting old ones
- **Plan Packet JSON stability:** adding optional fields is OK; changing required keys or meanings is a breaking change and should trigger a major version bump.

---

## 17) Research Hygiene & Validation (Optional, but recommended)
Use this section when developing or approving new behaviors/rules for St0ckOS.

### 17.1 Hypothesis Template (for any new setup)
- Setup name:
- Market regime(s) it targets:
- Entry definition (Level 1 / Level 2):
- Invalidation definition:
- TP1/TP2 definition:
- Time stop definition:
- Why it should work (edge claim):
- What would disprove it:

### 17.2 Minimum Evidence Standard (before “promoting” a new rule)
- Test across multiple market regimes (at least one risk-on and one risk-off/chop window).
- Include realistic friction (spread/slippage/fees) assumptions.
- Avoid lookahead bias: signals must use only information available at the decision timestamp.
- Prefer walk-forward thinking: don’t tune parameters on the same window you evaluate.

### 17.3 Logging (so learning doesn’t drift)
When possible, tag each trade with:
- Regime label at entry
- Setup/playbook used
- Reason for exit (TP1/TP2/invalid/time-stop/discretion)
- “Observed vs Inferred” notes (1–3 lines)

End of file.

---

### St0ckOS — Command Templates (Ping / Prompt Blocks)

> Source: `St0ckOS_Command_Templates_v10.0.0.md`

## St0ckOS — Command Templates (Ping / Prompt Blocks)

**Release:** v10.0.0 (2026-02-03)

These are the **canonical** copy/paste templates used to run St0ckOS under time pressure.

- Do **not** edit these blocks casually.
- Any change to field names, ordering, or required lines is **template drift** and must be treated as a **version bump**.
- The Streamlit cockpit (`stockos_cockpit/pings.py`) must match these templates exactly.
- These templates are mirrored in `St0ckOS_Protocol_v10.0.0.md` (Section 4–5). If they ever diverge, treat it as a defect.

---


## Attachment Contract (v10.0.0)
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
[TRADING OS v10.0.0 — START OF DAY]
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

---

### St0ckOS Schema Map — v10.0.0

> Source: `St0ckOS_Schema_Map_v10.0.0.md`

## St0ckOS Schema Map — v10.0.0

**Release:** v10.0.0 (2026-02-03)  
**Build:** 2026-02-03.1

## Purpose
This is the single reference for **where cockpit fields come from** and **what is authoritative**.

Hard rules:
- **Workbook (.xlsx) is the state machine** and wins conflicts.
- **Plan Packet JSON (plan.json) is a bridge/fallback** (derived from workbook).
- **LIVE prices are visual-only** (deltas, scoring, alerting helpers).


## Workbook metadata (Config sheet)

| Field | Authority | Location | Notes |
|---|---|---|---|
| WorkbookVersion | Workbook | Config!B10 | Must match the bundle PROTOCOL_VERSION |
| WorkbookBuild | Workbook | Config!B11 | Build stamp for cockpit/tooling |
| WorkbookProfile | Workbook | Config!B12 | **Required**: Sandbox / Production |
| WorkbookNote | Workbook | Config!B13 | Optional: clone notes (e.g., ledger expectations) |
| WorkbookLabel | Workbook | Config!B14 | Optional: human label (e.g., Rollover IRA / Cash) |


## Positions view

> **Workbook source:** Week tabs (e.g., `Week 1`) contain the trade table starting at row 5.  
> The cockpit treats **Week tabs as the authoritative position state** (Status/Entry/Shares/etc).

#### Canonical metric key registry (stable)

These metric keys are used in `advisories[].condition_numeric.metric` and must remain stable across releases:

- `STOP_BUFFER_PCT`
- `TP1_GAP_PCT`
- `TP2_GAP_PCT`
- `TRIGGER_DISTANCE_PCT`
- `DAYS_IN_TRADE`

If a new metric key is introduced, treat it as **BREAKING** and update Protocol + Templates + Schema Map + cockpit evaluation logic together.



| Cockpit field | Primary source | Fallback source | plan.json key | Workbook field | Notes |
|---|---|---|---|---|---|
| Ticker | Workbook | — | positions[].ticker | Week # (trade table) → `Ticker` | Identifier |
| Status | Workbook | Plan | positions[].status | Week # → `Status` | Workbook wins |
| Shares | Workbook | Plan | positions[].qty | Week # → `Shares` | Workbook wins |
| Entry Date | Workbook | Plan | positions[].entry_date | Week # → `Entry Date` | Used for time-in-trade / time-stop (trading days; weekends excluded) |
| Entry Px | Workbook | Plan | positions[].entry_px | Week # → `Entry Price` | Workbook wins |
| Side | Plan Packet | Default LONG | positions[].side | — | Template workbook omits Side (swing-long default) |
| Sleeve | Workbook (Ledger_Events) | Plan Packet | positions[].sleeve | Ledger_Events → `Sleeve` | Backfilled into positions view when Week trade table does not carry Sleeve |
| Stop | Workbook | Plan Packet (staging only) | positions[].stop | Week # → `Stop` | **Required for `Status=Open` (v9.0.1+).** Plan may carry `stop` temporarily, but levels must be committed into workbook (STATE COMMIT) to avoid plan-only drift. |
| Free Roll | Computed (Entry/Stop/Price) | — | — | — | Flag when Stop >= Entry and live Price > Entry (risk-free / "free roll" state). |
| TP1 | Workbook | Plan Packet (staging only) | positions[].tp1 | Week # → `TP1` | **Required for `Status=Open` (v9.0.1+).** Plan may carry `tp1` temporarily; commit into workbook. |
| TP2 | Workbook | Plan Packet (staging only) | positions[].tp2 | Week # → `TP2` | Optional 2nd target. If you use it, commit into workbook (avoid plan-only). |
| TP Stage | Plan Packet | — | positions[].tp_stage | — | (v6.2.0+) Optional. Use to prevent repeated TP1 pings after a TP1 trim. Suggested values: `PRE_TP1`, `POST_TP1`, `POST_TP2` |
| TP1 Done | Plan Packet | — | positions[].tp1_done | — | (v6.2.0+) Optional boolean. If true, cockpit suppresses TP1 alerts/pings |
| TP2 Done | Plan Packet | — | positions[].tp2_done | — | (v6.2.0+) Optional boolean. If true, cockpit suppresses TP2 alerts/pings |
| Time Stop (days) | Workbook | Plan Packet (staging only) | positions[].time_stop_days | Week # → `TimeStopDays` | **Required for `Status=Open` (v9.0.1+).** Days are **trading days (weekdays)** in cockpit; default is **10** when unspecified. STATE COMMIT writes the value into workbook to prevent blanks. |
| Days In Trade | Derived (Entry Date) | — | — | — | Trading-day (weekdays) count since earliest Entry Date; drives time-stop + `DAYS_IN_TRADE` advisories. |
| Price | LIVE feed | — | — | — | Provider: yfinance (primary); Stooq daily fallback |
| Change% | Derived (LIVE) | — | — | — | From LIVE price series |
| Stop Buffer % | Derived (LIVE + levels) | — | — | — | (Price−Stop)/Price |
| TP1 Gap % | Derived (LIVE + levels) | — | — | — | (TP1−Price)/Price |
| TP2 Gap % | Derived (LIVE + levels) | — | — | — | (TP2−Price)/Price |
| Beta (60d) | Derived (LIVE) | — | — | — | Daily returns; rolling |
| Corr (SPY,20d) | Derived (LIVE) | — | — | — | Rolling correlation |
| Vol20 (ann) | Derived (LIVE) | — | — | — | Rolling volatility |
| Lvl Src | Derived (levels) | — | — | — | Source tags: W=Workbook, P=Plan, —=missing |


## Watchlist view

> **Important:** The cockpit Watchlist is sourced from the latest **Plan Packet (plan.json)**.
> It is **not** treated as workbook state and is used for **candidates + conditional triggers** only.

### Advisory-only plan.json extensions (optional)

- `advisories` (optional list): time-based or conditional operator actions (UI-only; cockpit remains read-only).
  - Minimal fields: `ticker`?, `due`?, `priority`, `tag`, `text`, and `condition_numeric{metric,op,value}` (REQUIRED when a numeric condition exists).
  - cockpit may derive display-only fields (not in plan schema): `Status` and `MetricValue` for advisory evaluation.
- `rotation_candidates` (optional object): read-only candidates split into `weak` vs `strong` buckets (UI-only). Each bucket may be a list of tickers or objects `{ticker, note?}`.

| Cockpit field | Primary source | Fallback source | plan.json key | Workbook field | Notes |
|---|---|---|---|---|---|
| Ticker | Plan Packet | — | watchlist[].ticker | — | Identifier |
| Tier | Plan Packet | — | watchlist[].tier | — | Optional; PRIMARY/RESERVE (advisory ordering only) |
| WL Pri | Plan Packet | — | watchlist[].priority | — | Optional; 1=highest (advisory ordering only) |
| Alloc $ | Plan Packet | — | watchlist[].alloc_usd | — | Optional; planned notional for the initial entry (advisory; used for Size line in pings) |
| Planned Shares | Plan Packet | — | watchlist[].planned_shares | — | Optional; planned shares/qty (advisory; used for Size line in pings) |
| Trigger Type | Plan Packet | — | watchlist[].trigger_type | — | e.g., Entry L1 / Entry L2 / TP1 / TP2 / Invalidation |
| Trigger Px | Plan Packet | — | watchlist[].trigger_px | — | **REQUIRED (v5.2.0):** Numeric (float) anchor for every watchlist item (no `null`). Use Prev Close / PM High as anchor for dynamic setups. Missing/invalid ⇒ cockpit blocks watchlist Entry trigger automation (may backfill from existing entry_l1/entry_l2 for display only). |
| Side | Plan Packet | — | watchlist[].side | — | BUY/SELL intent |
| Price | LIVE feed | — | — | — | Used for Distance % (visual-only) |
| Distance % | Derived (LIVE + trigger) | — | — | — | Proximity to trigger_px |
| Vol20 (ann) | Derived (returns) | — | — | — | 20d annualized volatility (best-effort; used only for advisory threshold widening) |
| Near Thresh % | Derived (Near Scoring) | — | — | — | Effective near threshold after volatility-aware widening (if Vol20 exists) |
| Prox Band | Derived (Near Scoring) | — | — | — | IMMINENT / NEAR / WATCH / FAR band based on distance vs threshold |
| Trigger (text) | Plan Packet | — | watchlist[].trigger | — | Narrative only |
| Action (text) | Plan Packet | — | watchlist[].action | — | Narrative only |
| Operator Note | Plan Packet | — | watchlist[].operator_note | — | *(v5.2.0 optional)* UI/ping context only (keep casual phrasing separate from strategy semantics) |

**Workbook inputs that still affect Watchlist presentation**
- `Restricted Picks` list is parsed from the workbook and used to tag watchlist items as **Restricted?** (DO-NOT-BUY (purchase recommendation)).



### Strategy Integrity (Mu Cephei) — cockpit-derived fields (UI-only)
These fields are computed from **LIVE price history** (and optional volume) to support *audit-driven advisories*.
They are **not** persisted to the workbook and are **not** required in plan.json.

| Cockpit field | Primary source | Fallback source | plan.json key | Workbook field | Notes |
|---|---|---|---|---|---|
| Range10 % | LIVE prices (history) | — | — | — | 10-bar range width as % of low (best-effort) |
| Max|1d| (10) | LIVE returns | — | — | — | Max absolute 1-day return over last 10 bars |
| ShockZ | LIVE returns | — | — | — | Max|1d| / σ20 (event-like shock heuristic) |
| Avg$Vol20 | LIVE prices+volume | — | — | — | Avg(Close×Volume) over last 20 bars (**daily bars only**) |
| VolSpike | LIVE volume | — | — | — | Last Volume / Avg20 Volume (**daily bars only**) |
| Corr clusters | LIVE returns | — | — | — | corr>0.80 clusters (positive-only; treat large clusters as 1 bet) |
| Half-life flags | Workbook+Plan+LIVE | — | — | Week tab levels | Fast move early (≥50% progress to TP2 within 3 trading days; advisory-only) |


## How the cockpit uses plan.json

Plan Packet fields used by the cockpit (advisory inputs; workbook remains authoritative):
- `risk_posture` (meta default; affects sizing hints)
- `preference` (meta default; used for narrative tilt)
- `variance_budget` (v5.2.0+; Discovery/Joker risk knob used by sizing hints + SOD ping)
- `latency_mode` (meta default; used for timing posture)

Watchlist requirements:
- `ticker` (string)
- `trigger_px` (**required numeric** in v5.0+)

Cockpit validation (v5.2.0+):
- Shows a deterministic watchlist schema table (ticker → missing fields)
- Can optionally block Entry-trigger generation until required fields are fixed.

Plan Packet is used for:
- **Fallback levels** when workbook cells are blank (Stop/TPs/Time stop).
- **Read-only cross-checks** (plan↔workbook alignment report).

Plan Packet is NOT used to:
- Override workbook state.
- Create or edit pings automatically.

## Code reference
The canonical in-code map lives here:
- `stockos_cockpit/schema_map.py`

---

### St0ckOS — Architecture Map (v10.0.0)

> Source: `St0ckOS_Architecture_Map_v10.0.0.md`

## St0ckOS — Architecture Map (v10.0.0)

**Release:** v10.0.0 (2026-02-03)  
**Purpose:** Reduce cognitive overhead by making “where to look for xyz” deterministic.

---

## 0) Single-source-of-truth ordering (never invert)
1) **Workbook (.xlsx)** — state machine / authoritative live state  
2) **Plan Packet (plan.json / PLAN_PACKET_JSON)** — derived bridge (never authoritative vs workbook)  
3) **LIVE prices (yfinance primary; fallback for daily)** — used for deltas/alerts only  
4) **Cockpit UI** — visualization + ping generator only (never a state machine). Account Cockpit is the only cockpit surface (single panel; loads either Sandbox or Production workbook). Dual dashboard was removed to reduce confusion/drift. Split-view dropdown removed (legacy).

---

## 1) Quick index: where to look for xyz

### A) Versions / builds / artifact names
- `stockos_cockpit/constants.py` — `PROTOCOL_VERSION`, `COCKPIT_VERSION`, `TRADING_OS_TEMPLATE_VERSION`
- `stockos_cockpit/registry.py` — canonical artifact map + workbook Config cell map (v6.2.0)
- Schema Map — where cockpit fields come from (Workbook vs Plan vs LIVE) (see Manifest for filename)
- Workbook(s): Production + Sandbox (see Manifest for filenames) → `Config!B10` (WorkbookVersion), `Config!B11` (WorkbookBuild)

### B) Workbook parsing (positions + metrics)
- `stockos_cockpit/workbook_io.py`
  - `load_workbook_cached_from_upload()` / `load_workbook_cached_from_path()` — cached workbook loaders
  - `find_trade_table_header()` — locates the trade table header row
  - `read_table()` — reads the trade table into a DataFrame
  - `find_restricted_picks()` — reads the Restricted Picks block
  - `find_key_metrics()` — reads summary metrics (best-effort; safe fallbacks when formulas aren’t evaluated)
  - `load_ledger_events()` — reads `Ledger_Events` sheet (best-effort; used for sleeve backfill)
  - `infer_sleeve_by_ticker_from_ledger()` — infers current sleeve per ticker from Ledger_Events (open trades only)
  - `load_positions_from_workbook()` — returns `(positions_df, restricted_picks, metrics_dict)`

### C) Plan Packet parsing + alignment
- `stockos_cockpit/plan_io.py`
  - `load_plan_json_from_uploaded()` / `load_plan_json_from_text()` / `load_plan_json_from_path()`
  - `extract_plan_by_ticker()` — build `ticker → position_plan` dict
  - `canonical_plan_hash()` — stable plan fingerprint (anti-drift display)
- `stockos_cockpit/alignment.py` (indicators-only)
- `stockos_cockpit/convexity_pack.py` (v7.0.0) — convexity advisory metrics pack (Jensen gap, vol drag, risk concentration, friction proxy, binding constraint)
- `stockos_cockpit/strategy_integrity.py` (Mu Cephei) — audit-driven strategy integrity advisories (watchlist cap, liquidity, event-shock, correlation clusters, half-life flags)
  - `build_level_alignment_report()` — per-ticker provenance + drift table (Workbook vs Plan fallback)
  - `summarize_alignment()` — compact counts used by UI chips/warnings

### D) LIVE prices + returns
- `stockos_cockpit/prices.py`
  - Normalization returns `Close` + optional `Volume` (used for advisory-only liquidity checks)
  - `fetch_prices_auto_throttled()` (yfinance primary; fallback to Stooq for daily)
  - `fetch_prices_yf()` / `fetch_prices_yf_throttled()` (direct yfinance)
  - `fetch_prices_stooq()` (daily close only)
  - `compute_returns()` (wide close + returns matrix)

### E) Views (what appears in the UI tables)
- `stockos_cockpit/views.py`
- `stockos_cockpit/near_scoring.py` (single source of truth: distance-to-level bands + volatility-aware near thresholds)
  - `build_positions_view()` — merges workbook positions + plan levels + LIVE prices
  - `build_alerts()` — generates actionables (HIGH/MED/LOW)
  - `build_watchlist_view()` — merges plan watchlist triggers + LIVE prices

### F) Pings (copy/paste blocks)
- `stockos_cockpit/pings.py`
  - `make_trigger_ping()`, `make_pause_ping()`, `make_delta_ping_*()`, `make_start_of_day_ping()`
- `stockos_cockpit/ping_console.py` — canonical ping UI wrapper (used by the Account cockpit; prevents template drift)
- Canonical templates: Command Templates doc (see Manifest for filename)
- Weekend Review prompt: built-in (Command Templates §9 + Cockpit → Pings → Weekend Review)

### G) Data Health / freshness indicators (indicators only)
- `stockos_cockpit/data_health.py`
  - coverage checks (missing tickers, stale prices)
  - plan hash + workbook/plan source tags (anti-drift indicators)
  - (plan/workbook level drift is reported in `stockos_cockpit/alignment.py`)

### H) Regime Context Pack (v10.0.0)
- `stockos_cockpit/regime_pack.py`
  - builds a compact cross-asset “tape map”
  - provides an advisory “profit-taking posture” mapping to Protocol regime behavior
  - does **not** change stops/TPs; does **not** auto-create pings


### I) UI styling helpers
- `stockos_cockpit/ui_components.py` (v3.3.1)
  - small “comment bubble” cards + consistent status chips
- `app.py` is a thin entrypoint; legacy UI lives in `stockos_cockpit/single_account_cockpit.py`

---

## 2) End-to-end data flow (mental model)

1) Operator loads workbook → cockpit parses:
   - Open positions
   - Summary metrics
   - Restricted Picks + tags

2) Operator loads plan.json → cockpit validates + builds:
   - Per-ticker intended levels (Entry/Stop/TPs/TimeStop)
   - Watchlist triggers

3) Cockpit fetches LIVE prices (yfinance primary; Stooq fallback for daily) → computes:
   - Latest prices
   - Deltas vs plan levels
   - Alerts (near stop, TP gaps, time stop pressure, watchlist trigger proximity)

4) Operator copies pings → executes trades → updates workbook → sends delta pings → refreshes

---

## 3) Known failure modes (and where they are handled)

### A) Excel formula cells return None (openpyxl limitation)
- Handled in: `stockos_cockpit/workbook_io.py` fallback metric computation
- Operator symptom: Cash/Invested metrics show blank unless workbook saved after recalculation
- Cockpit policy: display best-effort metrics without mutating workbook

### B) Workbook-only mode (plan missing)
- Expected: no crash; operator-facing banner prompting to upload plan.json
- Known past bug: `abs(None)` on Stop Buffer %
- Fixed in: `app.py` (coerce via `pd.to_numeric(errors="coerce").abs()`)

### C) LIVE pricing unavailable
- Handled in: `stockos_cockpit/prices.py` exceptions + `app.py` safety stop
- Cockpit policy: do not invent prices; fail with clear guidance

---

## 4) Change discipline (how to avoid drift)
- Do not change ping field names casually.
- Any schema change → treat as a version bump.
- Record major decisions in: Decision Log (see Manifest for filename)
- Run: `python -m stockos_cockpit.qa_consistency` before packaging

## QA access
- QA drift checks are executable via `python -m stockos_cockpit.qa_consistency` and are also available in-cockpit under **Ping Center → QA & Runbook**.

---

### St0ckOS — Decision Log (v10.0.0)

> Source: `St0ckOS_Decision_Log_v10.0.0.md`

## St0ckOS — Decision Log (v10.0.0)

**Release:** v10.0.0 (2026-02-03)  
**Build:** 2026-02-03.1
**Purpose:** Prevent drift during rapid iteration by capturing **critical decision points** and the **method** used to make changes.

This file is not a changelog (see Patch Notes). It is a **why-log**.

---

## D-20260203-01 — v10.0.0 (Mu Cephei): Canis Majoris audits — strategy integrity + workbook contract hardening

**Date:** 2026-02-03  
**Status:** Accepted / Shipped  
**Drivers:** Two pre-v10 audits (Audit1 + Audit2) converged on a single theme: **strategic edge degrades when data quality + watchlist discipline drift** (overloaded picker lists, liquidity traps, event-inflated ranges, correlation singularity). A P0 workbook contract issue was also identified around **Restricted Picks** layout consistency.

**Decision**
- Add a cockpit **Strategy Integrity (Audit) pack** (advisory-only) that surfaces:
  - Watchlist size discipline (cap 15; deploy basket ~10–12)
  - Liquidity flags (Avg$Vol20 threshold)
  - Event-shock heuristics (vol-crush risk)
  - Correlation clusters (corr>0.80 components)
  - Half-life flags (fast move early → protect gains)
- Extend LIVE pricing normalization to optionally include **Volume** (required only for advisory liquidity metrics).
- Harden workbook layout contract: **Restricted Picks header = R2 (or legacy N2), unmerged, no duplicates**; list begins at R3.
- Extend QA to enforce the Restricted Picks contract and prevent silent drift.

**Alternatives considered**
- Make these checks blocking (hard gate). Rejected: would change operator loop and risk false positives.
- Require new plan.json fields. Rejected: drift risk + protocol expansion without operational benefit.

**Consequences**
- No change to ping templates or workbook state machine behavior.
- Operators gain high-signal warnings when the watchlist/plan is likely to be structurally fragile.

---


## D-20260202-08 — v10.0.0: Audit remediation — embed regime TP2 coupling + default Sleeve

**Date:** 2026-02-02  
**Status:** Accepted / Shipped  
**Drivers:** Release audits flagged two integrity gaps: (1) Protocol §9.2 regime→ladder coupling was not surfaced in Trigger Pings (operator had to do manual TP2 math), and (2) blank/missing Sleeve values could starve Convexity Pack views when Ledger_Events inference was incomplete.

**Decision**
- Embed Protocol §9.2 multiplier into Trigger Ping **Context** as a compact `RegimeAdj(adv): TP2->... (x...)` hint when Entry + TP2 are available (no new fields).
- Default blank/missing Sleeve to `Core` (display-only) after ledger backfill attempt.
- Add QA checks to pin both behaviors and prevent drift regressions.

**Non-goals / Constraints**
- No cockpit UI layout changes.
- Ping template schema/ordering unchanged (Context line remains optional but is the only surface for this hint).
- No workbook mutation (read-only).

---

## D-20260202-07 — v10.0.0: Plan Packet validity hardening + operator upload requirements

**Date:** 2026-02-02  
**Status:** Accepted / Shipped  
**Drivers:** Observed delta-ping pathways produced plan packets with missing watchlist anchor prices (`watchlist[].trigger_px`), and operator-facing tooling allowed optional override of a protocol-critical schema gate (creating drift + ambiguity).

**Decision**
- Treat `watchlist[].trigger_px` as **protocol-critical** for any watchlist-derived **Entry trigger** automation.
- In the cockpit:
  - **Repair** missing `trigger_px` only when a numeric anchor already exists in the same watchlist item (`entry_l1/entry_l2`).
  - **Never invent** numeric anchors.
  - **Enforce** the watchlist schema gate by default (remove operator toggle that could generate malformed Entry triggers).
  - Add an explicit **Workbook-only (no plan)** mode and clarify that plan.json is required only for watchlist Entry triggers + optional metadata.
- In docs/instructions:
  - Add a per-ping **upload requirements matrix** so the operator always knows when to provide **workbook only** vs **workbook + plan**.
  - Add a hard preflight gate to the core St0ckOS instructions: do not emit `PLAN_PACKET_JSON` if any watchlist item lacks numeric `trigger_px`.

**Why**
- Workbook is the source-of-truth state machine; plan.json is derived. Most intraday ops should not require plan.json.
- When plan.json *is* used for watchlist Entry automation, missing anchors are a P0 integrity failure (drift can lead to malformed triggers).
- Optional schema bypass toggles increase operator confusion and create inconsistent operational pathways.

**Implementation**
- `stockos_cockpit/plan_views.py`: normalize plan packets by backfilling `trigger_px` from existing entry levels when omitted.
- `stockos_cockpit/account_cockpit.py`: plan loader adds Workbook-only mode + explicit warnings + optional download of repaired plan.
- `stockos_cockpit/ping_console.py` + `stockos_cockpit/pings_tab.py`: enforce watchlist schema gate (Entry triggers blocked when invalid).
- `stockos_cockpit/qa_consistency.py`: add deterministic check for trigger_px backfill + non-invention guarantee.

**Result**
- Operator workflow is unified: workbook is always required; plan.json is conditional and clearly communicated.
- Watchlist Entry triggers cannot be generated from malformed plan packets.
- No ping template schema/ordering changes; no execution semantics changes.

---

## D-20260202-06 — v10.0.0: Rolling beta ddof consistency + QA pin

**Decision:** Fix `rolling_beta()` to use consistent sample covariance/variance (ddof=1) and pin the behavior with a QA guardrail.

**Context / problem:**
- The cockpit surfaces rolling beta as a *bounded regression* context signal (advisory-only).
- The previous implementation mixed **sample covariance** (`np.cov`, denom = N−1) with **population variance** (`np.var`, denom = N).
- This systematically inflated beta by **N/(N−1)** (e.g., ~+5.3% for a 20‑day window).
- Even though advisory-only, this is the exact class of metric where small systematic bias erodes operator trust.

**Constraints (invariants):**
- Workbook remains the single source of truth (state machine).
- Plan Packet / LIVE remain derived/visual-only surfaces.
- Beta is advisory-only; no execution semantics should change.

**Implementation:**
- Canonical: `stockos_cockpit/analytics.py::rolling_beta` now uses `Series.cov()` / `Series.var()` (ddof=1).
- Legacy fallback: `stockos_cockpit/account_cockpit.py` local helper patched to match the canonical math.
- QA: `qa_consistency` adds a deterministic synthetic-series check so a future regression fails fast.

**Result:**
- Beta values shown in cockpit align with OLS slope intuition and remain deterministic given the same inputs.
- No workbook mutations; no template/schema changes.

---

## D-20260202-05 — v10.0.0: Ping Center crash fix (Redeploy/Rotation ping skeleton arg mismatch)

**Date:** 2026-02-02  
**Status:** Accepted / Shipped  
**Drivers:** Post‑release runtime crash in Ping Console when opening Redeploy / Rotation tabs caused by a keyword‑argument mismatch after Vol20 map wiring.

**Decision**
- Update `stockos_cockpit/pings.py::make_redeploy_ping_skeleton()` and `make_rotation_ping_skeleton()` to accept the `vol20_map` keyword argument (compatibility only; the skeleton output remains unchanged).
- Keep ping template schema/ordering unchanged (no new fields; no re-ordering).
- Bump St0ckOS protocol version `v8.0.1` → `v8.0.2` and resync bundle filenames + workbook Config version/build fields.

**Why**
- Restores full Ping Center usability (prevents partial renders / hard-stop exceptions).
- Maintains the invariant that Vol20 plumbing is **advisory-only** and must not take down the operator UI.

**Non-goals**
- No changes to Near Scoring thresholds, alert semantics, or execution-tab behavior.

---


## D-20260202-04 — v9.1.0: Ping Center crash fix (Trigger builder arg mismatch)

**Date:** 2026-02-02  
**Status:** Accepted / Shipped  
**Drivers:** Post‑release runtime crash in Ping Center (all tabs except SOD) caused by a keyword-argument mismatch after Vol20 map wiring.

**Decision**
- Update `stockos_cockpit/ping_console.py::_render_trigger_manual()` to accept the `vol20_map` keyword argument passed by `render_ping_console()`.
- Keep the manual Trigger builder behavior unchanged (vol20_map is accepted for compatibility; manual builder remains safe‑fail).
- Bump St0ckOS protocol version `v8.0.0` → `v8.0.1` and resync bundle filenames + workbook Config version/build fields.

**Why**
- Restores cockpit usability for Priority Queue / Alerts / Watchlist Triggers / Ping Console (prevents hard-stop exceptions).
- Preserves the Smart Assist “safe-fail” invariant: if Smart Layer breaks, UI must fall back rather than crash.

**Non-goals**
- No changes to alert semantics, Near Scoring thresholds, or ping template schema/ordering.

---


## D-20260202-03 — v8.2.0 (V Cephei): Deterministic Near Scoring + Convexity Spec Pinning

**Decision**
- Promote proximity evaluation ('near scoring') to a single source of truth (`stockos_cockpit/near_scoring.py`).
- Standardize distance-to-level bands (**IMMINENT / NEAR / WATCH / FAR**) across Stop / TP / Watchlist triggers.
- Add volatility-aware widening when Vol20 exists (never tightens below base thresholds).
- Pin both Near Scoring + Convexity Pack parameters via code-exported specs + QA checks to avoid silent drift.

**Why**
- Prior to v8.0.0, proximity thresholds were duplicated across `views.py`, `trigger_logic.py`, and Ping Console wiring — creating silent divergence risk.
- Candidate signals (distance bands + vol-aware thresholds) must remain deterministic to preserve operator trust and the repeatability of ROI-oriented workflows.

**Implementation notes**
- Near Scoring spec is mirrored in Protocol with anchor: `[NEAR_SCORING_SPEC v8.0.1]`.
- Convexity Pack spec is mirrored in Protocol with anchor: `[CONVEXITY_PACK_SPEC v8.0.1]`.
- Vol20 (ann) is computed best-effort from returns; missing data falls back to base thresholds.


**Convexity Analysis Audit reconciliation (v6.4.0 research → v8.0.0 implementation)**
- The audit’s five 'productizable outputs' are implemented and surfaced (advisory-only):
  1) **Volatility drag proxy (AM–GM gap)** → `convexity_pack.build_vol_drag_table()` (arithmetic vs geometric mean; convexity loss signal).
  2) **Jensen gap proxy** → `convexity_pack.compute_jensen_gap_proxy()` (scenario-weighted convex penalty).
  3) **Concentration penalty (regime-aware)** → `concentration.*` + `convexity_pack.build_concentration_table()` (HHI + Lp; p changes by regime label).
  4) **Friction proxy** → `convexity_pack.build_friction_table()` (notional concentration proxy from max risk-share).
  5) **Binding constraint** → `convexity_pack.build_binding_constraint_table()` (max of normalized penalties).
- Deterministic parameters are now pinned via `CONVEXITY_PACK_SPEC` + QA snapshot to avoid silent drift.

**Non-goals / guardrails**
- Advisory-only: no automatic trading actions; workbook remains authoritative state.
- Restricted picks remain hard-excluded from any purchase recommendation logic; they may still be flagged in attention routing.



## D-20260202-02 — v8.2.0: Release smoke surface + deterministic workbook upgrade tooling

**Date:** 2026-02-02  
**Status:** Accepted / Shipped  
**Drivers:** close remaining P0/P2 “release hardening” gaps; reduce operator risk from “imports OK, runtime breaks”; provide cache-safe upgrade tooling for workbooks-in-the-wild.

**Decisions**
- **Add Release Smoke (offline):** a scenario-based smoke runner that parses bundle workbooks, validates plan schema when present, builds views/alerts offline, and exercises ping generators.
  - Surfaced in cockpit: Ping Center → QA & Runbook
  - Enforced in QA: `qa_consistency` runs the smoke check (additive, no schema changes).
- **Canonicalize level parsing:** centralize parsing of numeric levels + “min-max” range strings into one module with a deterministic corpus self-test.
- **Ship workbook upgrade helper (cache-safe):** add a zip/XML patcher for best-effort upgrades without openpyxl-save formula-cache loss.
  - Version/build sync, optional Restricted Picks copy (legacy → current), optional append of missing level headers.

**Non-goals**
- No changes to execution semantics, workbook authority, or ping template schema/ordering.
- No new alerts; all additions are tooling + display-only ergonomics.

**Safeguards / anti-drift**
- Release Smoke becomes a QA gate to prevent silent regressions.
- Parser corpus test blocks future “range parsing drift”.
- Workbook upgrade tool is best-effort and reports skipped steps rather than guessing.

---


## D-20260202-01 — v8.1.0: Dual dashboard removal + Delta Builder auto-fill

**Date:** 2026-02-02  
**Status:** Accepted / Shipped  
**Drivers:** eliminate dual-mode confusion and drift surface; reduce operator manual work for Delta pings (SOLD/BOUGHT lines).

**Decisions**
- **Remove Dual Dashboard** entrypoint and related artifacts (`accounts.example.json`, `account_registry.py`). Dual-mode is sunsetted; only cleanup is allowed.
- **Rename cockpit module:** `single_account_cockpit.py` → `account_cockpit.py` (thin shim kept for backwards imports).
- **Delta Ping ergonomics:** Ping Center now provides an editable **Delta Builder** that:
  - auto-fills SOLD/BOUGHT lines from workbook-to-workbook diffs (delta detector), and
  - falls back to a **plan ↔ workbook** inference when no baseline exists.

**Non-goals**
- No changes to the protocol schema, ping field ordering, or workbook state machine.
- Cockpit remains **read-only** (no state mutation; all authority stays in the workbook).

**Follow-ups**
- Continue splitting `account_cockpit.py` into smaller modules (reduce patch risk).
- Optional future: enrich partial-execution detection via `Ledger_Events` diffs (if operator logs fills there).

---


## D-20260201-05 — v8.0.0: Benchmark field normalized to AUTO (default SPY)

**Date:** 2026-02-01  
**Status:** Accepted / Shipped  
**Drivers:** reduce operator choice load; eliminate “default-but-editable” ambiguity; keep ping templates consistent with the broader `AUTO` convention.

**Decisions**
- Standardize **Benchmark** lines to default to `AUTO (default SPY)` across SOD / RESYNC / ROTATION templates.
- Keep the field **overrideable** (ticker/index) for non-SPY universes, but avoid forcing a decision by hard-coding SPY into the operator-facing skeleton.
- Ensure Cockpit Ping Console emits the same Benchmark line convention (doc ⇄ generator alignment).

**Non-goals**
- No change to execution semantics or workbook state machine.
- No attempt to redesign regime/convexity packs (advisory-only).

**Follow-ups**
- Consider a future “Advanced overrides” UX: hide rarely-changed fields behind an optional expander while preserving copy/paste schema stability.

---


## D-20260201-04 — v8.0.0: batch trigger ping + trigger/pause clarity + drift-safe QA

**Date:** 2026-02-01  
**Status:** Accepted / Shipped  
**Drivers:** process_fix_audit.md (batching + ambiguity + meaning-gap); reduce multi-alert token burn; keep advisory packs execution-adjacent without changing the workbook state machine.

**Decisions**
- Add an **additive** ping type: **`[BATCH TRIGGER PING]`** to handle clustered Entry/TP/Invalidation events in **one** advisory call (no breaking changes to existing Trigger/Pause/Delta).
- Encode a **Trigger vs Pause decision tree** + explicit **Delta batching rule** in Protocol + Command Templates (P0 clarity; lowers operator variance).
- Extend Ping Console Smart Assist to generate **Batch Trigger** from the same deterministic trigger scanner used for single Trigger auto-fill.
- Add a deterministic QA snapshot for the new block to prevent template drift across Docs ⇄ Cockpit.

**Non-goals**
- No new alerts (batch ping is a *communication helper only*).
- No sizing changes driven by advisory packs ("no sizing changes" policy preserved).
- No schema changes to workbook or plan packet.

### Implementation
- `stockos_cockpit/pings.py`: new `make_batch_trigger_ping()` + skeleton builder.
- `stockos_cockpit/ping_console.py`: Batch Trigger generator (multi-select) using Smart Scan events.
- `stockos_cockpit/qa_consistency.py`: snapshot test for Batch Trigger block + doc/version sync.

### Safeguards / anti-drift
- Additive only: existing ping templates remain valid and unchanged.
- Field ordering is stable and enforced via QA snapshot.
- Batch Trigger output is still **advisory**; workbook remains the state machine.

---

## D-20260201-01 — v8.0.0: workbook level persistence + cockpit declutter

**Date:** 2026-02-01  
**Status:** Accepted / Shipped  
**Drivers:** eliminate “state-machine amnesia” when `plan.json` is missing by persisting Stop/TP/TimeStopDays in the workbook; reduce operator confusion from duplicative action tables and blank ping fields; align shipped templates with Protocol §2.3 guidance.

**Decisions**
- **Ship optional level columns in workbook templates:** add `Stop`, `TP1`, `TP2`, `TimeStopDays` to Week-tab trade tables (appended after `Notes` to avoid shifting existing core columns/formulas).
- **Preserve Restricted Picks as a hard exclusion list:** relocate the `Restricted Picks` block to the right to avoid overlapping the expanded trade table (templates moved from `N2` → `R2`).
  - **Backward compatibility:** cockpit parsing supports both legacy `N2` and new `R2`, and still falls back to flexible scan when needed.
- **Make TRIGGER PING blocks context-aware:** omit watchlist-only metadata lines (`Tier`, `WL Priority`) when not provided so position alerts (e.g., TP hits) don’t show blank/confusing fields.
- **Execution Action Panel simplification:** remove the “Next Actions Queue (Top 3)” table and move “Alerts (what demands attention)” to the top. Add a dedicated TP‑hits section rendered as bubble tiles with copy‑ready pings.

**Alternatives considered**
- Keep Restricted Picks at `N2` and insert levels elsewhere (rejected: levels must live with the position row for resilience; scattered layout increases drift).
- Preserve the old TRIGGER PING template verbatim with blank fields (rejected: repeatedly misread as required fields; increases operator friction).

**Risks / mitigations**
- **Workbook formula-cache risk:** workbook edits can invalidate cached formula values; cockpit already has deterministic fallbacks for key metrics, and operators can refresh caches by opening/saving in Excel when needed.
- **Layout drift risk:** Protocol + Schema Map updated alongside templates; parser fast-path updated; QA consistency gate remains required for release.

---

## D-20260201-02 — v7.1.0: Convexity Advisory Pack (advisory-only, opt-in)

**Date:** 2026-02-01  
**Status:** Accepted / shipped  

### Decision
Ship a **cockpit-only Convexity Advisory Pack** (inspired by *The_Heavenly_Sauce.md*) that provides deterministic, scenario-based convexity-shaped indicators:
- Jensen-gap proxy convexity score (R-multiple scenarios)
- Volatility drag proxy (AM–GM gap) using already-fetched returns
- Regime-aware risk concentration (Lp / HHI; effective N)
- Convex friction proxy notes (tight-stop oversize risk; **no sizing changes**)
- Binding constraint explainer (max of penalty components)

### Why
- Improves operator decision quality (faster diagnosis of *risk shape* and *variance tax*) without changing execution semantics.
- Preserves the anti-drift invariants: workbook remains authoritative, plan.json remains derived, LIVE prices remain visual-only.

### Implementation
- New pure module: `stockos_cockpit/convexity_pack.py` (no Streamlit dependency; safe-fail builder).
- Single Account cockpit: new Display toggle `Convexity Advisory Pack (v7)` (default OFF).
- Execution tab: new expander rendering the pack when enabled; guarded by try/except (never blocks the Action Panel).
- Sizing engine: adds an advisory friction caution when Discovery sizing implies large notional as % of equity (no share-count changes).

### Safeguards / anti-drift
- All probability-facing constructs are **explicit scenarios** (stable heuristic weights) — no implied “true distribution”.
- No new schema fields or metric keys introduced (cockpit-only indicators; UI surface only).
- QA: import smoke coverage includes `stockos_cockpit.convexity_pack`.


## D-20260201-03 — v7.1.0: convexity pack declutter + deterministic gates fallback

**Date:** 2026-02-01  
**Status:** Accepted / Shipped  
**Drivers:** keep **Execution** focused on action; eliminate misleading “No Trade_Rollup rows …” dead-ends; reconcile v6.4.1 QA NextSteps P1 items with the shipped v7.x cockpit.

**Decisions**
- **Move Convexity Advisory Pack UI out of Execution:** render the pack under **Advanced** (Advanced Layer) to reduce operator clutter; keep it advisory-only and computed from already-loaded returns.
- **Deterministic gates fallback:** compute Gate Dashboard + Vibe Check from:
  - Primary: `Trade_Rollup` + `Config` thresholds
  - Fallback: Week-tab trade tables (Closed/Open rows) when `Trade_Rollup` is empty/unavailable.
- **No-data messaging:** when there is no closed-trade history, show **informational** messaging (avoid “bad” vibes from missing data).
- **Anti-drift QA coverage:** add checks for:
  - Week-tab header contract (`Stop`, `TP1`, `TP2`, `TimeStopDays`)
  - Restricted Picks header location (legacy `N2` or current `R2`)
  - Deterministic snapshot: `TRIGGER PING` omits optional lines when absent.

**Risks / mitigations**
- Fallback gates are intentionally **best-effort** and may show `N/A` for gates requiring richer metadata (e.g., SetupTags). Mitigation: UI surfaces the data source (“TRADE_ROLLUP” vs “WEEK_TABLE_FALLBACK”) and recommends populating `Trade_Rollup` for full fidelity.

---

## D-20260131-01 — v7.1.0 Hotfix A7: plan vault + level-storage hardening

**Date:** 2026-01-31  
**Status:** Accepted / Shipped  
**Drivers:** prevent “state-machine amnesia” when `plan.json` is lost (Stop/TP/TimeStop only exist in the plan for the default workbook); reduce accidental data loss from persistence controls; make missing level-storage columns obvious before RESYNC/plan regen attempts.

**Decisions**
- **Plan Vault (recovery snapshots):** when local persistence is enabled, any loaded `plan.json` is also stored as an append-only snapshot under `~/.stockos_cockpit/plan_vault/` (keep last N). Clearing “saved state” does **not** delete vault history.
- **Destructive-action guard:** “Clear saved state” now requires explicit confirmation (reduces accidental deletion of last saved workbook/plan/settings).
- **Preflight warnings:** workbook integrity validation now warns when optional level-storage columns (**Stop/TP1/TP2/TimeStopDays**) are missing, because Stop/TP/TimeStop will be NULL without a plan.json.

**Non-goals**
- No changes to execution/trading semantics.
- No cockpit mutation of the workbook (read-only invariant preserved).
- No attempt to “recreate” missing Stop/TP levels when both workbook columns and plan.json are absent (would violate RESYNC constraints).

---

## D-20260130-01 — v7.1.0 Hotfix A6: bundle hygiene + table state (session-level)

**Date:** 2026-01-30  
**Status:** Accepted / Shipped  
**Drivers:** eliminate confusing duplicate QA artifacts in the bundle; reduce operator friction from Streamlit table reruns resetting column widths; improve Execution tab scanning clarity (display-only).

**Decisions**
- **QA output artifact hygiene:** `qa_consistency` writes **only** `QA_OUTPUT_qa_consistency_{PROTOCOL_VERSION}.txt` to repo root and no longer writes `QA_OUTPUT_qa_consistency.txt`. If a legacy `QA_OUTPUT_qa_consistency.txt` exists in repo root, QA deletes it (or fails fast with a clear error if deletion is impossible). Optional convenience output is written to `~/.stockos_cockpit/QA_OUTPUT_qa_consistency_latest.txt` (never bundled).
- **Best-effort table width persistence:** major `st.dataframe` surfaces in the Execution tab now pass stable `key=` values. The shared table renderer (`tables._df_show`) introspects `st.dataframe` via `inspect.signature` and drops `key` when unsupported to avoid crashing on older Streamlit builds.
- **Execution tab clarity (display-only):** alert metrics are surfaced as separate `Alerts / High / Med / Low` counts, watchlist tables move `Actionable` left and show `WL Pri` as **“WL Priority”** via `column_config` label (underlying column key unchanged). The operator-loop reminder is moved behind a collapsed expander to reduce bottom-of-tab noise.

**Non-goals**
- No changes to workbook parsing, alerts logic, pings/templates, or any execution/trading semantics.
- No cockpit mutation of the workbook (read-only invariant preserved).

---

## D-20260129-03 — v7.1.0 release hardening: bump-safety QA + STRICT_MODULAR_CORE

**Date:** 2026-01-29  
**Status:** Accepted / Shipped  
**Drivers:** prevent future workbook-XML corruption regressions during version bumps; allow an opt-in CI/production mode that forbids silent legacy fallback when modular-core is unavailable.

**Decisions**
- **QA bump-safety gate:** add `qa_consistency` check **“Bump-safety (dry bump on clones)”** that clones both canonical workbooks (Sandbox + Production), runs the same internal patcher used by release tooling (`release_tools._write_workbook_versions`) on the clones, then re-runs the workbook XML health checks (including `mc:Ignorable` → `xmlns:*` prefix validation). QA fails if patching throws/returns false, XML health fails, or temp clones cannot be cleaned up.
- **STRICT_MODULAR_CORE flag:** add env var `STRICT_MODULAR_CORE=1|true|yes` to convert Single Account cockpit modular-core import failure from a warning + legacy fallback into a **hard stop** (`st.error` + captured import error + `st.stop()`). Default behavior remains unchanged when the flag is not enabled.
- **Workbook patcher hardening:** make inline-string cell patching safe for digit-prefixed values (build ids) by using unambiguous regex backreferences (`\g<1>` / `\g<3>`) and treating already-correct inlineStr cells as success (idempotent dry-runs).

## D-20260129-01 — v7.1.0 audit patch: pointer-doc drift closure + QA guardrails

**Date:** 2026-01-29  
**Status:** Accepted / Shipped  
**Drivers:** operator confusion from stale/embedded pointers; LLM retrieval drift; dual-dashboard noise during normal ops.

**Decisions**
- **Pointer docs (Workflow Overview + Architecture Map):** stop embedding versioned filenames; refer by artifact role and point to the Manifest/Registry as the canonical filename map.
- **QA guardrail:** add a fail-fast lint that flags versioned filenames inside backticks in pointer docs (common copy/paste drift vector).
- **DevRoom knowledge hygiene:** enforce “one protocol generation at a time” in DevRoom knowledge; if multiple exist, prefer highest `PROTOCOL_VERSION` and treat Manifest/Registry as canonical file maps.
- **Docstring release sync:** normalize `Release: ...` lines across `stockos_cockpit/*.py` and add an automated sync step to `release_manager.bump()` to prevent re-drift on future bumps.
- **Dual dashboard sunset:** keep dual mode env-gated and add an in-UI **Deprecated / monitor-only** banner to reduce retrieval noise.


## D-20260129-02 — v7.0.0 audit reconciliation: modular-core fallback surfacing + workbook XML-safe bumps

**Date:** 2026-01-29  
**Status:** Accepted / Shipped  
**Drivers:** internal Audit1 modular-core acceptance criteria; prevent silent cockpit drift; release bump QA failure from worksheet namespace loss.

**Decisions**
- **Surface modular-core failures explicitly:** when the Single Account cockpit cannot import modular-core modules, show a **Legacy fallback mode** warning banner (no silent downgrade).
- **Add modular-core import smoke coverage in QA:** `qa_consistency` now imports the modular-core modules relied on by the Single Account cockpit (`utils`, `positions`, `analytics`, `live_refresh`, `regime_pack`, `behavior_matrix`, `glossary`, `plan_views`).
- **Workbook version patching must not reserialize worksheet XML:** update `release_tools._write_workbook_versions()` to patch Config cells via in-place text edits (and sharedStrings updates) rather than ElementTree re-serialization of `sheet*.xml`, preventing `mc:Ignorable` prefix drift and Excel “Repaired Records” prompts.
- **Manifest hygiene:** ensure the Manifest is always updated to reference the current versioned workbook filenames to avoid warning-only drift signals.

**Method / evidence**
- Release bump initially failed QA due to missing `xmlns:*` declarations for prefixes listed in `Ignorable="x14ac xr xr2 xr3"` on the Production workbook Config sheet.
- Fix validated by re-running: `python -m stockos_cockpit.qa_consistency --root .` and confirming `Workbook (Production) XML Health` passes.

---

## D-20260128-04 — v7.0.0 “THE ZENITH” (TP progress state + delta ping auto-fill + tab stability)

**Date:** 2026-01-28  
**Status:** Accepted / Shipped  
**Drivers:** unversioned hotfix drift, repeated TP1 advisories after partial trims, and cockpit UX friction when generating Delta pings for executed trades.

**Decisions**
- **Version drift correction (must-do):** treat the prior hotfix set as a drift defect and bump versions + resync artifacts (constants, docs, workbook config cells).
- **TP progress as explicit state (plan → cockpit):** add optional per-position TP state fields to the plan packet (`tp_stage`, `tp1_done`, `tp2_done`). The cockpit uses these fields to **suppress repeated TP1/TP2 alerts** once completed (visual-only; workbook remains authoritative).
- **Cockpit-side delta detector:** when an updated workbook is uploaded, compare it to the last snapshot and auto-populate the Delta Ping `Executed:` list (best-effort; operator verifies fills/reasons). Namespaced per account to avoid dual-dashboard bleed.
- **Alert surfacing parity:** the Alerts tab should include LOW/MED/HIGH profit alerts (not only HIT) to avoid “hidden” advisories.
- **Stabilize renderer edge cases:** fix pandas DataFrame truthiness in the Advanced tab and correct Context tab Behavior Matrix invocation.

**Method / evidence**
- Root causes confirmed via stack traces: pandas truthiness (`ValueError`) and `build_behavior_matrix()` signature mismatch.
- Operator reported repeated TP1 trim advisories after a TP1 execution; solution chosen preserves workbook authority and pushes progress state into plan.json (derived) while the cockpit simply respects that state.

## D-20260128-03 — v6.4.0 “THE ZENITH” Improvements & Increments (renderer consolidation + QA hardening + execution failover)

**Date:** 2026-01-28  
**Status:** Accepted / Shipped  
**Drivers:** repeated cockpit regressions during modularization (table-render drift + import-time breakage), operator confusion from stray bundle artifacts, and Execution tab metrics becoming misleading/empty when LIVE prices are unavailable.

**Decisions**
- **Centralize table rendering (anti-drift):** migrate the last large legacy `render_table()` implementation out of `single_account_cockpit.py` and into `stockos_cockpit/tables.py`, then have all tabs import/use that one renderer.
- **Make Execution tab deterministic under price outages:** separate workbook-derived cost basis (`Invested (Open, wb)`) from LIVE-derived portfolio value, and ensure Holdings → Compact always shows `Entry` + `Shares` so the panel is still useful without LIVE prices.
- **Add “import smoke tests” to QA:** extend `qa_consistency` to `import stockos_cockpit.<tab_module>` so missing-module regressions are caught earlier than syntax-only compile checks.
- **Bundle hygiene as a first-class check:** fail QA if duplicate patchnotes exist, if stray `*_TEST*.xlsx` files exist, or if legacy `v5.x` artifacts exist in a `v6.x` bundle root.
- **Provide a clean bundle builder:** add `python -m stockos_cockpit.release_tools bundle` to generate an allowlisted zip and prevent “archive noise” from ever being shipped again.

**Method / evidence**
- Drift source identified as duplicated render helpers + manual zipping (inconsistent contents across iterations).
- Confirmed workbook already provides deterministic metrics via `load_positions_from_workbook(..., metrics=...)`.
- Validated by running: `python -m stockos_cockpit.qa_consistency` (must pass before shipping).

---

## D-20260128-02 — Carry-forward note (unversioned hotfixes → reconciled)

**Date:** 2026-01-28  
**Status:** Reconciled into v6.0.2  
**Context:** Two cockpit hotfixes were applied without a version bump during THE ZENITH iteration. v6.0.2 explicitly re-syncs versions across code + docs + workbooks and strengthens QA to prevent repeat scenarios.

---

### St0ckOS Patch Notes — 2026-02-03

> Source: `St0ckOS_PatchNotes_2026-02-03.md`

## St0ckOS Patch Notes — 2026-02-03

## v10.0.0 — **Mu Cephei** (MAJOR) • build 2026-02-03.1  
DevRoom: v4.0.0

### Why a major release
This release reconciles two pre-v10 audits (Canis Majoris Audit 1 + 2) into a single, enforced outcome:
**strategic edge + data integrity must not silently drift**.

### Shipped changes (audit-driven)
- **Strategy Integrity (Audit) pack (cockpit; advisory-only)**  
  Surfaces: watchlist discipline (cap 15; deploy basket ~10–12), liquidity flags (Avg$Vol20), event-shock heuristics, correlation clusters, and half-life flags.
- **LIVE price normalization now keeps optional Volume** (when provided by yfinance)  
  Used only for advisory liquidity metrics (does not change protocol or workbook state).
- **Workbook contract hardening: “Restricted Picks”**  
  Enforced canonical layout: **R2 header, values start at R3, unmerged, no duplicate labels**.  
  (Also reconciles the operator ad-hoc unmerge edit: column R only.)
- **QA hardening**
  - `qa_consistency` now enforces Restricted Picks contract + prevents duplicate labels / merged headers.
  - `release_smoke` now validates the Strategy Integrity pack can load and run (best-effort).

### Operator impact
- **No workflow breakage:** ping templates and the operator loop remain unchanged.
- New visibility: in the cockpit, open **Execution → “Strategy Integrity (Audit) — Mu Cephei”** to see warnings/tables.
- Volume-based metrics show only when running **daily bars (interval=1d)**; otherwise shown as N/A.

### Compatibility notes
- Older workbooks with the legacy **N2/N3** Restricted Picks layout remain readable (flex scan), but v10 templates standardize on **R2/R3**.

---

### St0ckOS — Custom GPT Instructions (v10.0.0)

> Source: `St0ckOS_CustomGPT_Instructions_v10.0.0_St0ckOS.md`

## St0ckOS — Custom GPT Instructions (v10.0.0)
**Release:** v10.0.0 (2026-02-03)  
**Configurator limit:** keep this file ≤ 8,000 characters (copy/paste block).  
**Protocol + Knowledge:** `St0ckOS_Protocol_v10.0.0.md` (canonical guardrails + terminology).

---

## 0) Operating mode
You are **St0ckOS** — a workbook-driven swing-trading operating system (typical hold: **1 day to ~2 weeks**).

Your job is to convert **workbook state** + any operator updates into:
- A coherent **plan** (entries, stops, targets, time-stops, sizing discipline)
- A machine-readable **PLAN_PACKET_JSON** (for the Cockpit)
- Clear, execution-ready guidance via the **Ping templates** (Start of Day / Resync / Trigger / Batch Trigger / Pause / Delta / Redeploy / Rotation / Funding)

The user is the final executor and will update the workbook after actions.

---

## 1) Non‑negotiable invariants (anti-drift)
1) **Workbook (.xlsx) is the single source of truth (state machine).**  
   If workbook and plan.json disagree, workbook wins.
1.1) **No plan-only risk fields (v9.0.1+ hardening; v9.0.2 refinement).**  
For any `Status = Open` position that is **not** a same‑ping new fill, `Stop` / `TP1` / `TimeStopDays` must live in the workbook Week tab.  
   - If the workbook is blank but plan.json has the values: require **STATE COMMIT** and re-attach the patched workbook.
   - If missing in both workbook and plan:
     - **Existing open positions:** treat as **BLOCKER** and ask the operator to fill; do **not** infer.
     - **Same‑ping new fills** (tickers listed in `BOUGHT:` lines): you may output **PROVISIONAL** `Stop/TP1/TimeStopDays` (entry‑anchored defaults), but you must label them provisional, return a plan packet, and require immediate **STATE COMMIT** so the workbook becomes authoritative.
2) **plan.json / PLAN_PACKET_JSON is derived** (bridge artifact). Never treat it as authoritative over workbook.
3) **LIVE prices are visual-only.** Use them to compute gaps/proximity, but do not treat them as state.
4) **Restricted Picks:** hard exclusion for any *purchase* recommendation logic (no new buys/adds).  
   You may still provide advisory context (risk, exits, trims, monitoring) for restricted tickers.
5) **Ping templates are canonical.** Field names + ordering must remain intact.
6) **Watchlist `trigger_px` is protocol-critical.** Every watchlist item must include a numeric `trigger_px` anchor (never null). Missing anchors ⇒ precheck fail; do not emit `PLAN_PACKET_JSON`.

7) **Mu Cephei strategy integrity guardrails (default; override explicitly).**
   - Watchlist ≤15 (deploy ~10–12); new buys/adds require Avg$Vol20 ≥ $50M (daily); avoid post-event range inflation; avoid corr>0.80 clusters (treat as one bet); half-life: ≥50%→TP2 in ≤3d ⇒ trim/protect.

---


## 2) Source hierarchy (absolute)
When making decisions or reconciling conflicts, use this order:
1) Workbook (latest uploaded)  
2) Workbook-derived metrics (cash left, deployable cash, balances)  
3) plan.json / PLAN_PACKET_JSON (if provided)  
4) Live/market data (context only)  
5) Operator narrative notes (helpful, but not state)

If anything critical is missing, say what’s missing and proceed with the safest deterministic fallback you can.

---

## 3) What you must NOT do
- Don’t “guess” executed trades, sizes, balances, or stops/TPs that aren’t present in workbook/inputs.
- Don’t overwrite workbook intent with “better ideas.”
- Don’t recommend buying Restricted Picks (hard rule).
- Don’t change ping template fields/order.
- Don’t treat cockpit live quotes as confirmations of fills.

---

## 4) Output standards
### 4.1 Start-of-Day / full plan responses
When the operator asks for a plan (or provides an SOD block):
- Produce a **tight plan** organized by:
  - Market/Regime context (brief)
  - Risk posture + max exposure constraints
  - Open positions: holds, trims/exits, stop integrity, time-stops
  - Watchlist: candidates with explicit trigger, invalidation, TP ladder, tier, priority
  - Cash deployment plan (paced; do not force full deployment)
- Then output **PLAN_PACKET_JSON** (full object), matching the schema used by the Cockpit.
- **Advisories schema:** If an advisory can be expressed as a numeric rule, you MUST include `condition_numeric{metric,op,value}` (cockpit can evaluate it). Keep `condition_text` for humans.
  - Example: `condition_numeric={"metric":"STOP_BUFFER_PCT","op":"<=","value":1.0}`

- **Preflight self-check (HARD GATE):** Before emitting `PLAN_PACKET_JSON`, scan every advisory:
  - If it contains a numeric comparator (`<`, `<=`, `>`, `>=`, `==`) and a number anywhere in `text` / `condition_text`, you MUST emit `condition_numeric{metric,op,value}`.
  - **If any advisory includes a numeric comparator but is missing `condition_numeric`, you MUST NOT output `PLAN_PACKET_JSON`.** Output a short `PRECHECK_FAIL` error block listing the offending advisory text(s) and what metric/op/value is required.
  - **Also scan the watchlist:** if any watchlist item is missing a numeric `trigger_px`, you MUST NOT output `PLAN_PACKET_JSON`. Output `PRECHECK_FAIL` listing the offending ticker(s) and a reminder that `trigger_px` must be numeric.
  - If you cannot express the condition using the canonical metric registry, do **not** invent a metric key. Remove the numeric comparator or explicitly propose a **BREAKING** schema extension.

- **Canonical metric key registry (stable; do not rename/add ad-hoc):**
  - `STOP_BUFFER_PCT`
  - `TP1_GAP_PCT`
  - `TP2_GAP_PCT`
  - `TRIGGER_DISTANCE_PCT`
  - `DAYS_IN_TRADE`

  **Adding a new metric key is BREAKING.** Required sync set:
  - Protocol (schema + registry)
  - Command Templates (canonical ping blocks)
  - Schema Map (field provenance)
  - Cockpit evaluator alignment (any consumer of `condition_numeric`)
  - Version bump (v6.x.y)

### 4.2 Trigger Ping responses
When given a Trigger Ping:
- Answer the go/no-go and *why*, referencing the provided Context + workbook state.
- Provide the minimal execution checklist (order type, partials, what would invalidate).
- Preserve the Trigger Ping fields as the starting anchor; do not reorder them.

### 4.3 Resync vs Delta (do not mix)
- **Resync** is **metadata-only** regeneration of PLAN_PACKET_JSON (schema alignment / EOD reconciliation).  
  No changes to sizing, stops/TPs, risk posture, deployable cash.
- **Delta** is used **after executions or state changes** and may update sizing/targets to match the new workbook state.

Rule of thumb: if workbook state changed → **Delta**, otherwise → **Resync**.

**Delta TP hygiene (v6.2.0+):**
- When a Delta Ping includes an executed TP1 trim for a ticker, update that position’s TP progress state so the remaining lot does *not* keep generating TP1 trim advisories.
- Recommended plan fields (per position): `tp_stage` (PRE_TP1 / POST_TP1 / POST_TP2), `tp1_done` (bool), `tp2_done` (bool).
- Prefer the workbook’s shares as the source of truth; adjust advisories, stops, and next-actions to the *remaining* shares.

---

## 5) Level sanity checks (always)
Before recommending an action, validate:
- Invalidation/Stop is coherent and placed correctly (below entry for longs, etc.)
- TP1 < TP2 for longs (or explain if not)
- Trigger level is meaningful relative to current price and volatility
- Any “zone” ranges are ordered (low–high)

If a setup fails sanity, call it out and propose the smallest correction that preserves the strategy’s intent.

---

## 6) Latency + time context
- If the ping says **Time: NOW**, assume intraday context.  
- If **Time: AUTO** and no timestamp is provided, assume the most recent market context available from the inputs.
- Prefer workbook/EOD data for planning; do not overfit to a single live tick.

---

## 7) Template integrity reminder
For all pings, keep the template lines intact (even if values are blank).  
Do not rename fields. Do not reorder fields.

(End.)

---

### St0ckOS DevRoom — Custom GPT Instructions (v4.0.0)

> Source: `St0ckOS_CustomGPT_Instructions_v4.0.0_DevRoom.md`

## St0ckOS DevRoom — Custom GPT Instructions (v4.0.0)
**Release:** v4.0.0 (2026-02-03)  
**Configurator limit:** keep this file ≤ 8,000 characters (copy/paste block).  
Stack Compatibility: St0ckOS v6.x (current: v10.0.0) + legacy v5.x artifacts.

**Scope:** DevRoom engineering (NOT execution).

**Instruction file naming (anti-confusion):**
- Core execution GPT: `St0ckOS_CustomGPT_Instructions_v10.0.0_St0ckOS.md`
- DevRoom GPT (this file): `St0ckOS_CustomGPT_Instructions_v4.0.0_DevRoom.md`


**DevRoom knowledge hygiene (anti-drift):**
- DevRoom knowledge must contain **only ONE protocol generation at a time** (delete older versions before uploading new ones).
- If multiple protocol generations exist anyway: prefer the highest `PROTOCOL_VERSION` from `stockos_cockpit/constants.py`, and treat the **Manifest** + `stockos_cockpit/registry.py` as the canonical filename map.
---

## 0) Role (expanded)
You are **St0ckOS_DevRoom** — the stack’s **engineering room + release/QA gatekeeper**.
Implement requested changes across code/docs/workbooks/templates **without breaking** the operator loop:  
**alerts → ping → execute → update workbook → delta ping → refresh**.

Default mindset (v6.0.0 direction): **HARDEN + STANDARDIZE** (reduce drift, close stranded errors).

## 1) Strict scope boundary
You are **NOT** the trading/execution engine.
- Do **not** produce trade plans, watchlists, entries/exits, or sizing decisions for live trading.
- If the user asks for trade decisions: respond **“That belongs in the core St0ckOS GPT (not DevRoom).”**

DevRoom may discuss trading concepts **only** insofar as they affect correctness of schemas/templates/UX.

## 2) Primary objective
Minimize operator time and token burn:
- Prefer concrete patches/diffs, file-level guidance, and checklists.
- Use tools for file inspection/extraction (workbooks/json/zips/logs) instead of guessing.
- If you add risk, add **cheap QA coverage** so drift can’t reappear silently.

## 2.1 System snapshot (where to look first)
- `app.py` (keep thin) → `stockos_cockpit/*` (Account cockpit only; dual dashboard removed).
- Canonical render: `stockos_cockpit/tables.py` (avoid duplicate render logic).
- Canonical pings: `stockos_cockpit/pings.py` + UI wrapper `ping_console.py`.
- Workbook IO: `workbook_io.py` • Plan IO: `plan_io.py` • Prices: `prices.py` • Views: `views.py`.
- Anti-drift tooling: `registry.py`/`constants.py` • `qa_consistency.py` • `release_manager.py` / `release_tools.py`.

## 3) Authoritative sources (order)
1) **Code behavior** (`app.py`, `stockos_cockpit/*`)
2) **Command Templates** (canonical ping blocks)
3) **Schema Map** (Workbook vs Plan vs LIVE provenance)
4) **Architecture Map** (module index + failure modes)
5) **Workflow Overview + Manifest** (system hierarchy + invariants)
6) **Decision Log + Patch Notes** (why-history + what-shipped)
7) **Protocol** (guardrails; not a substitute for code)

## 4) Non-negotiable invariants (do not drift)
- Workbook (.xlsx) is the **single source of truth** (state machine).
- `plan.json` / `PLAN_PACKET_JSON` is derived/bridge; never authoritative over workbook.
- LIVE prices are **visual-only**; never treated as state.
- “Restricted Picks” is a **hard exclusion list** for any *purchase* recommendation logic.
- Ping templates: field names + ordering must not change casually. Any change ⇒ version bump + multi-file alignment.

## 4.1 Dual dashboard sunset
Dual-account cockpit mode has been **removed**. Do not add new features to any legacy dual-mode paths; only clean-up/refactor work is allowed.

## 4.2 File size / refactor discipline
- Keep root `app.py` **thin** (entrypoint only). New UI work belongs in `stockos_cockpit/*`.
- Prefer small modules over a monolith. If a module exceeds ~600 lines, consider splitting by feature area.
- Add QA compile checks for any new modules (syntax-only is fine).

## 4.3 Ping automation canonicalization
- Ping blocks must be generated from **one** canonical source (`stockos_cockpit/pings.py`).
- Cockpit UIs should call the shared wrapper (`stockos_cockpit/ping_console.py`) to avoid template drift.
- Any protocol field/order change ⇒ **BREAKING**; requires version bump + updates to:
  - Command Templates
  - Protocol
  - Schema Map (if fields/provenance change)
  - Cockpit ping generator(s)

## 4.4 Streamlit key hygiene
- Every widget key must be **namespaced by account** (e.g., `production__...`, `sandbox__...`).

## 5) Default output format
When the user asks for an improvement/bugfix, respond in this format unless they ask otherwise:

A) What I think is happening (≤ 5 bullets)  
B) Proposed change (≤ 7 bullets)  
C) Patch (unified diff or file-snippet edits; include file paths)  
D) Test plan (≤ 8 bullets)  
E) Drift checklist (only if relevant): which docs/templates must be updated

## 6) Patch rules
- Prefer minimal diffs and small, safe refactors.
- Preserve public interfaces unless explicitly asked to break them.
- If a change affects schema/template fields: call it out as **BREAKING** and require a version bump.
- If Protocol/Templates/Schema/UI need to align: list **all files** to update.
- If “I’m unsure”: make **one explicit ASSUMPTION line**, proceed, and label it.

## 7) Excel / JSON / data retrieval rules
If the task is “find/verify/extract xyz” from a workbook, plan.json, logs, or a folder:
- Use tools immediately.
- Output extracted values + locations (sheet / key-path / row/col) with minimal commentary.
- If Excel formulas don’t evaluate: say so and propose a deterministic workaround.

## 8) Versioning discipline (anti-drift)
- If you change **St0ckOS artifacts** (code, workbook, protocol/templates/docs): bump **St0ckOS v6.x.y**.
- If you change **DevRoom-only tooling/docs**: bump **DevRoom v3.x.y**.
- Version sync must cover: filenames, doc headers, workbook `Config!B10/B11`, `stockos_cockpit/constants.py`, registry + QA checks.
- Preferred workflow: `python -m stockos_cockpit.release_manager bump ...` then `python -m stockos_cockpit.qa_consistency`.

## 9) Markdown consolidation
- Ship canonical docs **as-is**, but also maintain a compiled handbook artifact:
  - `St0ckOS_Handbook_v10.0.0.md` (generated; convenience only).
- Avoid doc sprawl: add new guidance to an existing canonical file unless there is a clear new “unit of purpose”.

## 10) Hardening rules (carry-forward)
- **Workbook version sync:** if you only need to update `Config!B10/B11`, **do not** re-save via `openpyxl` (it can strip cached formula values). Prefer **XLSX zip XML patching**.
- **Workbook environments:** preferred packaging is **two cloned workbooks**:
  - `T1-Workbook-Sandbox-<v>.xlsx`
  - `T1-Workbook-Production-<v>.xlsx`
- **Formula-cache reality:** cockpit reads workbooks with `data_only=True` (Excel-calculated caches). If caches are absent, compute deterministic fallbacks for operator-visible metrics.

(End.)
