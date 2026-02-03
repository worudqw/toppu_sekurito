# St0ckOS — Decision Log (v10.0.1)

**Release:** v10.0.1 (2026-02-03)  
**Build:** 2026-02-03.2
**Purpose:** Prevent drift during rapid iteration by capturing **critical decision points** and the **method** used to make changes.

This file is not a changelog (see Patch Notes). It is a **why-log**.

---
## D-20260203-02 — Strategy Integrity Flags are computed on daily bars and drive a real cockpit gate (not just display)

**Date:** 2026-02-03  
**Status:** Accepted / Shipped  
**Driver:** Operator feedback: Strategy Integrity “Flags” column was blank across watchlist rows, and the pack risked being treated as “UI-only advisory” instead of applied logic.

**Decision**
- Compute integrity metrics on **daily (1d) bars** even when the cockpit is running intraday intervals.
- Normalize per-row Flags to be **non-empty** (`OK` when no codes), and annotate correlation membership per ticker.
- Apply Integrity outputs in the operator loop by adding a **toggleable integrity gate** in **PINGS → Watchlist Triggers**:
  - Default hides `ILLQ`/`EVENT` candidates from auto-generated Entry triggers.
  - Operator can override via toggle (keeps workflow flexible).

**Why**
- Audit semantics (liquidity + shock windows) are **day-based**; using intraday bars silently invalidates thresholds.
- “Empty Flags” is indistinguishable from “no risk,” which is a data-quality failure mode.
- A gate in the ping-generation path makes the math **operationally relevant** without mutating workbook state.

**Implementation notes**
- Execution tab Strategy Integrity expander fetches/caches 1d bars when needed.
- `release_smoke` now includes a synthetic liquidity test to prevent regression.

---


## D-20260203-01 — v10.0.1 (Mu Cephei): Canis Majoris audits — strategy integrity + workbook contract hardening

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


## D-20260202-08 — v10.0.1: Audit remediation — embed regime TP2 coupling + default Sleeve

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

## D-20260202-07 — v10.0.1: Plan Packet validity hardening + operator upload requirements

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

## D-20260202-06 — v10.0.1: Rolling beta ddof consistency + QA pin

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

## D-20260202-05 — v10.0.1: Ping Center crash fix (Redeploy/Rotation ping skeleton arg mismatch)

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
