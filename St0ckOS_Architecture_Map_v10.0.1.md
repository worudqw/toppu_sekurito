# St0ckOS — Architecture Map (v10.0.1)

**Release:** v10.0.1 (2026-02-03)  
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

### H) Regime Context Pack (v10.0.1)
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
