# St0ckOS Emergency Handbook (Single Page)

**Release:** St0ckOS v10.0.1 • DevRoom v4.0.0 • build 2026-02-03.2  
**Purpose:** What to do when something breaks (fast, deterministic, low drama).

---

## The golden workflow (still the only thing you “trust”)
1) Upload the **Workbook (.xlsx)** to the cockpit (authoritative state).  
2) Generate / load the **Plan Packet (plan.json / PLAN_PACKET_JSON)** (derived bridge).  
3) Execute using cockpit surfaces (alerts / pings / checklists).  
4) Update the workbook (fills, notes, stops, time-stops).  
5) Repeat daily until EOD review closes the loop.

If anything conflicts: **Workbook wins.** Plan packet is *display + guidance only*.

---

## If the cockpit hard-crashes on load
1) Read the **traceback** and note:
   - file + line number
   - exception name (NameError / KeyError / JSONDecodeError / etc.)
2) Quick isolate:
   - If the traceback points to **`stockos_cockpit/single_account_cockpit.py`**: it’s usually UI glue or missing variable.
   - If it points to **`stockos_cockpit/*`** modules: it’s a contained subsystem (prices / schema / pings / views).
3) Recover immediately:
   - Disable optional panels (Advanced toggles) if available.
   - Turn **Auto-refresh OFF** (prevents repeat crash loops).
4) Verify version sync (drift is the #1 culprit):
   - `stockos_cockpit/constants.py` must match doc/workbook versions.
   - Workbook `Config!B10/B11` should match the release.
5) Run the built-in QA checks:
   - `python -m stockos_cockpit.qa_consistency`

---

## If Plan Packet won’t load / schema mismatch
Symptoms: “Plan load error”, missing keys, advisories not rendering, watchlist empty.

1) Confirm you’re using the **same version family**:
   - Workbook version must match Protocol/Schema/Command Templates.
2) Regenerate the plan packet from the workbook (best practice):
   - Don’t “hand edit” JSON unless you’re fixing a single obvious typo.
3) Advisory numeric conditions:
   - If your advisory has a numeric rule, ensure it includes:
     - `condition_text` (human)
     - `condition_numeric{metric,op,value}` (machine)
4) If the plan packet is old or partial:
   - Load workbook-only mode, execute conservatively, then regenerate plan.

---

## If LIVE prices look stale or “stuck”
1) Check the provider label (yfinance / stooq fallback) and interval.  
2) If market is closed and you’re on intraday (not `1d`), auto-refresh is expected to pause.  
3) Turn Auto-refresh OFF → Manual refresh once → Turn back ON.  
4) If it persists:
   - Increase refresh cadence (e.g., 30s → 60s)
   - Verify internet / provider availability

Remember: LIVE is **visual-only**. It must never change workbook state.

---

## If alerts look wrong (but the workbook is correct)
1) Confirm: Stop/TP/Time-stop columns have valid numeric values in workbook caches.  
2) If you recently edited the workbook outside Excel:
   - Open in Excel → Save → re-upload (restores cached formula values).
3) If drift warnings appear:
   - Regenerate the plan packet (plan is derived; workbook is truth).

---

## If pings look wrong / drifted
1) Pings must come from **one canonical generator**:
   - `stockos_cockpit/pings.py` (+ wrapper `ping_console.py`)
2) If you changed any ping field names/order:
   - This is a **BREAKING** change → requires version bump + multi-file alignment.

---

## If Dual Account mode acts weird (cache bleed)
1) Ensure every Streamlit widget key is namespaced by account.  
2) Ensure caches are namespaced by account in `st.session_state`.  
3) Sandbox should default to MANUAL refresh.

---

## What to capture for a bug report (minimum)
- Screenshot of the traceback
- Versions:
  - `stockos_cockpit/constants.py` (Protocol + DevRoom + build)
- The workbook filename + plan filename
- What you clicked right before it broke

---

## Recovery mindset (operator)
- If uncertain: reduce speed, reduce exposure, follow the golden workflow.
- If something is “smart but fragile”: disable it until it’s stable.
