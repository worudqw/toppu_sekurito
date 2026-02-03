# Innovation Engineering — Next Steps (v10.0.1)

**Release:** v10.0.1 (2026-02-03) • build 2026-02-03.2  
**Scope:** engineering + cross-disciplinary research (determinism, idempotence, measurement) — *advisory-only; no trading/execution logic*

---

## Status summary (reconciled to v7.x → v8.x reality)
- ✅ **Context lenses shipped (v7.0–v7.1):** Convexity Advisory Pack + Regime/Behavior surfaces are cockpit-only and never mutate workbook state.
- ✅ **Workbook-first hardening shipped (v7.2):** deterministic workbook upgrade tooling + canonical level parser + offline release smoke.
- ✅ **Near Scoring shipped (v8.0.x):** deterministic proximity bands + volatility-aware widening; spec-pinned in code and anchored in Protocol.
- ✅ **New in v8.1.0:** rolling beta math is now ddof-consistent (sample cov/var), eliminating a subtle systematic bias in a trust-sensitive “bounded regression” metric.

---

## v10.0.1 delta (this release)
- **Operator clarity / reduced optionality:** Explicit *Workbook-only (no plan)* mode; plan.json treated as conditional (required only for watchlist Entry triggers + optional metadata).
- **Plan Packet validity hardening:** cockpit repairs missing watchlist `trigger_px` from existing `entry_l1/entry_l2` (no invention) and blocks watchlist Entry triggers when anchors remain missing/invalid.
- **Protocol alignment:** hard preflight gate added to core instructions (no `PLAN_PACKET_JSON` if watchlist anchors are invalid).
- **QA guardrail:** deterministic check added for trigger_px backfill + non-invention guarantee.
- **Operational handoff hardening (runner/time-stop):** cockpit now (1) defaults missing `TimeStopDays` to **10** (Protocol default; advisory-only) and (2) can *evaluate* advisories using canonical metrics like `DAYS_IN_TRADE` + `TRIGGER_DISTANCE_PCT` so "rotate/time-stop" guidance can surface as **TRIGGERED** instead of silently `UNKNOWN`.


## Reconciliation audit (Innovation backlog → v10.0.1 pack)

### P0 — DETERMINISM / IDEMPOTENCE (must-have)
1) **Deterministic workbook upgrade path**  
   - ✅ Shipped (v7.2.0): `stockos_cockpit/workbook_upgrade.py` (cache-safe XLSX zip patcher; avoids openpyxl-save cache loss)
2) **Robust level parsing + normalization**  
   - ✅ Shipped (v7.2.0): `stockos_cockpit/levels.py` (+ QA corpus test)
3) **Bounded regression / correlation context metrics**  
   - ✅ Shipped (v7.x) and hardened (v8.1.0): rolling correlation/beta remain advisory-only and deterministic.

### P1 — OPERATOR TIME REDUCTION (non-execution)
- ✅ Priority Queue “compress detail text” (display-only) shipped (v7.2.0).
- ✅ Near Scoring banding shipped (v8.0.x); optional follow-ups (still advisory-only):
  - Extend banding into Priority Queue ranking without changing thresholds.
  - Add a single explicit “distance score” column for stable sorting.

---

## Next recommended Innovation targets (post-v10.0.1)
- **P1:** tighten copy consistency (alerts/queue/pings) so proximity messaging stays uniform (advisory-only).
- **P1:** “why compression” (1-line rationale extraction) for dense alerts — must remain advisory-only.
- **P2:** deterministic state-diff ledger framing (Ledger_Events-first upgrade path) to reduce manual delta drafting time.
