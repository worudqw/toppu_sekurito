# St0ckOS Patch Notes — 2026-02-03

## v10.0.1 — **Mu Cephei** (PATCH) • build 2026-02-03.2  
DevRoom: v4.0.0

### What changed (hotfix)
- **Strategy Integrity now runs on daily bars (1d) automatically** (even when the cockpit interval is intraday), so Liquidity/Event/Correlation/Range windows match audit intent.
- **“Flags” is no longer blank**: each watchlist row shows `OK` or codes (`ILLQ`, `EVENT`, `CORR`, `ACCEL`, `NOVOL`) and now includes **Corr Cluster** + **Cluster Size** columns for fast correlation review.
- **Integrity is applied (not just displayed):** **PINGS → Watchlist Triggers** now has a **toggleable Integrity gate** that hides `ILLQ`/`EVENT` candidates from auto-generated Entry triggers by default (operator can override).
- **QA hardening:** `release_smoke` adds a synthetic liquidity test to prevent “empty Flags” regressions.

### Operator impact
- You can open **Execution → Strategy Integrity (Audit) — Mu Cephei** and immediately see per-ticker Flags (no need to force `interval=1d`).
- In **PINGS → Watchlist Triggers**, fewer Entry triggers may appear if they are `ILLQ`/`EVENT` flagged; use the Integrity gate toggle to include them.

### Compatibility notes
- No ping template field/order changes.
- Workbook remains SSOT; workbooks + docs are version-synced to **v10.0.1**.
