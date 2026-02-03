# QA Engineering Next Steps (v10.0.1)

**Release:** v10.0.1 (2026-02-03) • build 2026-02-03.2  
**Inputs reconciled:** Patch Notes (`St0ckOS_PatchNotes_2026-02-02.md`) + Decision Log (`St0ckOS_Decision_Log_v10.0.1.md`) + Innovation NextSteps (`Innovation_Engineering_NextSteps_v10.0.1.md`)

## Status summary (as of v10.0.1)
- ✅ **QA gate is now “real” (offline-safe):** `qa_consistency` runs syntax checks, import smoke, doc/version drift checks, workbook Config validation, and `release_smoke` (scenario smoke).
- ✅ **Spec drift prevention is pinned:** Near Scoring + Convexity Pack specs are machine-readable constants and QA-enforced via Protocol anchors (`[NEAR_SCORING_SPEC v8.1.0]`, `[CONVEXITY_PACK_SPEC v8.1.0]`).
- ✅ **New in v8.1.0:** rolling beta ddof consistency check (prevents subtle regression in a trust-sensitive metric).
- ✅ **New in v8.1.0:** Delta Detector “no delta on identical snapshots” deterministic smoke.
- ✅ **New in v8.1.0:** CI-ready one-command wrapper `python -m stockos_cockpit.ci_gate` (prints PASS/FAIL and exits non-zero on failure).
- ✅ **Smoke plan coverage improved:** `release_smoke` injects one tiny synthetic watchlist item when no plan.json is provided so watchlist validation is exercised.
- ✅ **New in v8.2.0:** Plan Packet watchlist normalization backfills missing `trigger_px` from existing entry levels (no invention) + QA check added to prevent regressions.
- ✅ **New in v8.2.0:** Watchlist Entry triggers are hard-gated in cockpit when `trigger_px` is missing/invalid (reduced operator optionality; anti-drift).
- ✅ **New in v9.0.0:** Advisory evaluator resolves canonical metric keys (`DAYS_IN_TRADE`, `TRIGGER_DISTANCE_PCT`, etc.) + QA pin added so time-stop/rotate handoffs don’t degrade to `UNKNOWN` silently.

---

## Remaining QA backlog (keep small; avoid drift)

### P0 — must-have (before any schema/template changes)
- **None.**  
  (Any future schema/template change is **BREAKING** and must ship with a version bump + Protocol/Templates/Schema Map alignment + new QA pins.)

### P1 — recommended (before larger cockpit feature growth)
- **None (closed in v8.1.0).**

### P2 — optional (only if operator pain shows up)
- “Drift sentinel” for advisory UI: fail QA if advisory packs render inside Execution surfaces (string/marker scan).
- Workbooks-in-the-wild upgrade verification: run `workbook_upgrade.py` on a legacy sample set and store its reports.

---

## Anti-drift rules (QA-owned)
- Any change to **template field names/order** or any required `PLAN_PACKET_JSON` keys is **BREAKING**:
  - must bump versions
  - update Protocol + Templates + Schema Map
  - update cockpit generators/parsers in lockstep
- Keep the bundle clean:
  - ship only the current version’s `QA_OUTPUT_qa_consistency_*.txt`
  - avoid stray legacy diff files unless explicitly curated as “auditable diffs”
