# St0ckOS — Workflow Overview & System Hierarchy (v10.0.1)

**Release:** v10.0.1 (2026-02-03)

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
