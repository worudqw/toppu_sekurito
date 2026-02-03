# St0ckOS — Artifact Manifest (v10.0.1)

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
  - `PROTOCOL_VERSION = "v10.0.1"` (see `stockos_cockpit/constants.py`)
- Any new files introduced under v5.4.1 must carry consistent versioning metadata (doc header or release line).
