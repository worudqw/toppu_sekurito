# St0ckOS Schema Map — v10.0.1

**Release:** v10.0.1 (2026-02-03)  
**Build:** 2026-02-03.2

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
