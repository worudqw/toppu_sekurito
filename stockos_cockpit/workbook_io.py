"""Workbook IO + parsing.

Release: v10.0.1 (2026-02-03)
v2.2 notes
---------
Excel formulas are not evaluated by openpyxl. This means workbook summary cells
that are *formula-driven* (e.g., Cash Left, Invested Open, Realized P/L) can
load as ``None`` unless the workbook was recalculated and saved by Excel.

To keep the cockpit deterministic and usable on a clean import, we apply a
fallback summary metric computation from the trade table (entry/exit/shares)
when key summary cells are blank. This does **not** change the workbook (read
only) and is used only for display and ping helpers.

Key contract:
- Workbook is the state machine (authoritative).
- Cockpit must never override workbook state; it only reads.

Parsing behavior:
- Fast-path assumes the Protocol's "Performance Mode" layout:
  - Trade table header at A5
  - Restricted Picks header at N2 (legacy) or R2 (v6.4.1+ templates)
- Falls back to flexible scanning for backwards compatibility.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
from typing import Dict, List, Optional, Tuple

import pandas as pd
try:
    import streamlit as st  # type: ignore
except Exception:  # pragma: no cover
    st = None

from .positions import normalize_positions_df
from .utils import normalize_header, safe_float, infer_week_number, max_week_number, norm_sleeve
from .registry import WORKBOOK_CONFIG

# Workbook reader (pip install openpyxl)
try:
    import openpyxl
except Exception:  # pragma: no cover
    openpyxl = None


def workbook_from_bytes(raw_bytes: bytes):
    if openpyxl is None:
        raise RuntimeError("openpyxl is not available. Install it: pip install openpyxl")
    return openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)


def workbook_from_path(path: str):
    if openpyxl is None:
        raise RuntimeError("openpyxl is not available. Install it: pip install openpyxl")
    return openpyxl.load_workbook(path, data_only=True)


def load_workbook_cached_from_upload(uploaded, *, cache_ns: str = ""):
    raw_bytes = uploaded.getvalue() if hasattr(uploaded, "getvalue") else uploaded.read()
    h = hashlib.md5(raw_bytes).hexdigest()
    _cache_key = "_wb_cache_upload" + (f"_{cache_ns}" if (cache_ns or "").strip() else "")
    cache = st.session_state.get(_cache_key, {})
    if cache.get("hash") == h and cache.get("wb") is not None:
        return cache["wb"], raw_bytes
    wb = workbook_from_bytes(raw_bytes)
    st.session_state[_cache_key] = {"hash": h, "wb": wb}
    return wb, raw_bytes


def load_workbook_cached_from_path(path: str, *, cache_ns: str = ""):
    path = (path or "").strip()
    if not path:
        raise ValueError("Workbook path is empty.")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Workbook not found: {path}")

    mtime = os.path.getmtime(path)
    _cache_key = "_wb_cache_path" + (f"_{cache_ns}" if (cache_ns or "").strip() else "")
    cache = st.session_state.get(_cache_key, {})
    if cache.get("path") == path and cache.get("mtime") == mtime and cache.get("wb") is not None:
        return cache["wb"]
    wb = workbook_from_path(path)
    st.session_state[_cache_key] = {"path": path, "mtime": mtime, "wb": wb}
    return wb


def find_trade_table_header(ws, max_rows: int = 200, max_cols: int = 40) -> int:
    """Locate a header row that contains (Status, Ticker)."""
    # Fast path: workbook contract (A5 = Status, B5 = Ticker)
    try:
        a5 = normalize_header(ws.cell(row=5, column=1).value)
        b5 = normalize_header(ws.cell(row=5, column=2).value)
        if a5 == "status" and b5 == "ticker":
            return 5
    except Exception:
        pass

    # Fallback: flexible scan (keeps backward compatibility)
    target = {"status", "ticker"}
    for r in range(1, max_rows + 1):
        keys = set()
        for c in range(1, max_cols + 1):
            v = ws.cell(row=r, column=c).value
            if isinstance(v, str) and v.strip() != "":
                keys.add(normalize_header(v))
        if target.issubset(keys):
            return r
    raise ValueError("Could not find trade table header row (needs 'Status' + 'Ticker').")


def read_table(ws, header_row: int, max_cols: int = 50, max_rows: int = 500) -> pd.DataFrame:
    """Read a row-based table that starts at header_row and ends at first blank ticker row."""
    headers = []
    col_indices = []
    started = False
    for c in range(1, max_cols + 1):
        v = ws.cell(row=header_row, column=c).value
        if v is None or str(v).strip() == "":
            if started:
                break
            continue
        started = True
        headers.append(str(v).strip())
        col_indices.append(c)

    if not headers:
        raise ValueError("Header row found but no headers parsed.")

    # Find ticker column index
    tick_col = None
    for h, c in zip(headers, col_indices):
        if normalize_header(h) == "ticker":
            tick_col = c
            break
    if tick_col is None:
        raise ValueError("Trade table header row missing 'Ticker' column.")

    rows = []
    for r in range(header_row + 1, header_row + 1 + max_rows):
        t = ws.cell(row=r, column=tick_col).value
        if t is None or str(t).strip() == "":
            break
        row = {}
        for h, c in zip(headers, col_indices):
            row[h] = ws.cell(row=r, column=c).value
        rows.append(row)

    return pd.DataFrame(rows)


def find_restricted_picks(ws, max_rows: int = 200, max_cols: int = 40) -> List[str]:
    """Locate 'Restricted Picks' header and read tickers below until stop word/blank."""
    stop_words = {"legend", "open", "closed"}

    # Fast path: workbook contract (N2 legacy; R2 v6.4.1+ templates)
    try:
        for c in (14, 18):  # N2 / R2
            v = ws.cell(row=2, column=c).value
            if isinstance(v, str) and normalize_header(v) == "restricted picks":
                picks: List[str] = []
                for rr in range(3, 3 + 400):  # start at row 3
                    vv = ws.cell(row=rr, column=c).value
                    if vv is None or str(vv).strip() == "":
                        break
                    s = str(vv).strip()
                    if s.lower() in stop_words:
                        break
                    t = re.sub(r"[^A-Za-z0-9\.\-]", "", s).upper()
                    if t:
                        picks.append(t)
                return picks
    except Exception:
        pass

    # Fallback: flexible scan
    for r in range(1, max_rows + 1):
        for c in range(1, max_cols + 1):
            v = ws.cell(row=r, column=c).value
            if isinstance(v, str) and normalize_header(v) == "restricted picks":
                picks = []
                for rr in range(r + 1, r + 1 + 400):
                    vv = ws.cell(row=rr, column=c).value
                    if vv is None or str(vv).strip() == "":
                        break
                    s = str(vv).strip()
                    if s.lower() in stop_words:
                        break
                    t = re.sub(r"[^A-Za-z0-9\.\-]", "", s).upper()
                    if t:
                        picks.append(t)
                return picks

    return []


def find_key_metrics(ws, max_rows: int = 15, max_cols: int = 15) -> Dict[str, float]:
    """Best-effort parse of top-left summary metrics (Starting Cap, Cash Left, etc.)."""
    wanted = {
        "starting cap": "Starting Cap",
        "invested (open)": "Invested (Open)",
        "cash left": "Cash Left",
        "realized p/l": "Realized P/L",
        "return %": "Return %",
        "open count": "Open Count",
    }
    out: Dict[str, float] = {}
    for r in range(1, max_rows + 1):
        for c in range(1, max_cols + 1):
            v = ws.cell(row=r, column=c).value
            if not isinstance(v, str):
                continue
            k = normalize_header(v)
            if k in wanted:
                val = ws.cell(row=r, column=c + 1).value
                out[wanted[k]] = safe_float(val)
    return out




def validate_workbook_integrity(wb, sheet_name: str, *, required_named_ranges: Optional[List[str]] = None) -> List[str]:
    """Pre-flight integrity checks (best-effort).

    This is *not* a strict validator and must never block the cockpit from loading.
    It exists to prevent silent degradation when the outside world changes:
    - workbook sheet names / structures
    - missing cached formula outputs (openpyxl doesn't calc)
    - missing config metadata

    Returns
    -------
    warnings: list[str]
        Human-readable warnings for the operator.
    """
    warnings: List[str] = []
    if wb is None:
        return ["Workbook is None (no file loaded)."]

    # --- Sheet presence ---
    try:
        sheetnames = list(getattr(wb, "sheetnames", []) or [])
    except Exception:
        sheetnames = []

    cfg_name = getattr(WORKBOOK_CONFIG, "sheet_name", "Config")
    if cfg_name not in sheetnames:
        warnings.append(f"Missing required sheet: '{cfg_name}'. (Config metadata may be unavailable.)")
    else:
        try:
            ws_cfg = wb[cfg_name]
            v = ws_cfg[getattr(WORKBOOK_CONFIG, "version_cell", "B10")].value
            b = ws_cfg[getattr(WORKBOOK_CONFIG, "build_cell", "B11")].value
            prof = ws_cfg[getattr(WORKBOOK_CONFIG, "profile_cell", "B12")].value
            if v in (None, ""):
                warnings.append(f"Config missing WorkbookVersion ({cfg_name}!{WORKBOOK_CONFIG.version_cell}).")
            if b in (None, ""):
                warnings.append(f"Config missing BuildId ({cfg_name}!{WORKBOOK_CONFIG.build_cell}).")
            if prof in (None, ""):
                warnings.append(f"Config missing Profile ({cfg_name}!{WORKBOOK_CONFIG.profile_cell}).")
        except Exception:
            warnings.append("Could not read Config metadata cells (version/build/profile).")

    # --- LatestWeek drift (Gate vs UI) ---
    # Cockpit default sheet selection uses highest Week #, but Gate 1 orphan math uses Config!LatestWeek.
    # If these diverge, the operator can see Week N while gates behave as if Week M is current.
    try:
        max_wk = max_week_number(sheetnames)
        latest_wk_cfg = None
        if cfg_name in sheetnames:
            ws_cfg = wb[cfg_name]
            # Config sheet also stores key/value params in columns A/B (row 2+).
            for rr in range(1, getattr(ws_cfg, 'max_row', 0) + 1):
                p = ws_cfg.cell(rr, 1).value
                if str(p).strip() == 'LatestWeek':
                    latest_wk_cfg = int(safe_float(ws_cfg.cell(rr, 2).value) or 0)
                    break
        if max_wk >= 0 and latest_wk_cfg is not None and latest_wk_cfg != max_wk:
            warnings.append(
                f"LatestWeek drift: Config LatestWeek={latest_wk_cfg} but highest Week tab is Week {max_wk}. "
                "Fix: update Config!LatestWeek to match the active Week tab (reduces gate/UI drift)."
            )
    except Exception:
        pass


    if sheet_name not in sheetnames:
        warnings.append(f"Selected trading sheet '{sheet_name}' not found in workbook.")
        return warnings

    ws = wb[sheet_name]

    # --- Named ranges (optional; forward-compatible) ---
    if required_named_ranges:
        try:
            dn_obj = getattr(wb, "defined_names", None)
            # openpyxl 3.0.x stores names in `.defined_names.definedName` (iter() may be empty)
            dn_list = []
            if dn_obj is not None:
                try:
                    dn_list = list(getattr(dn_obj, "definedName", []) or [])
                except Exception:
                    dn_list = []

            # Fallback: some workbook implementations expose a dict-like API
            if not dn_list and dn_obj is not None:
                try:
                    # `.get(name)` returns a DefinedName when present
                    # (collect only those that exist to build a set)
                    for nm in list(required_named_ranges):
                        try:
                            if dn_obj.get(str(nm)) is not None:  # type: ignore[attr-defined]
                                dn_list.append(dn_obj.get(str(nm)))  # type: ignore[attr-defined]
                        except Exception:
                            continue
                except Exception:
                    pass

            have = {getattr(x, "name", None) for x in dn_list if x is not None}
            for nm in required_named_ranges:
                if nm not in have:
                    warnings.append(f"Missing named range: '{nm}'.")
        except Exception:
            warnings.append("Could not inspect workbook named ranges.")

# --- Trade table header + optional level columns ---
    header_row = None
    try:
        header_row = find_trade_table_header(ws)
    except Exception as e:
        warnings.append(f"Could not locate trade table header on '{sheet_name}' (expected a 'Ticker' header). {e}")

    # Optional (but strongly recommended): level storage columns.
    # If missing, Stop/TP/TimeStop must come from plan.json; losing the plan means levels become NULL.
    if header_row is not None:
        try:
            headers_norm: List[str] = []
            started = False
            for c in range(1, 61):
                v = ws.cell(row=header_row, column=c).value
                if v is None or str(v).strip() == "":
                    if started:
                        break
                    continue
                started = True
                headers_norm.append(normalize_header(str(v).strip()))
            have = set(headers_norm)

            recommended = [
                ("Stop", {"stop", "stop px", "stop price", "invalidation", "invalidation px"}),
                ("TP1", {"tp1", "tp 1", "target 1", "tp1 px", "tp1 price"}),
                ("TP2", {"tp2", "tp 2", "target 2", "tp2 px", "tp2 price"}),
                ("TimeStopDays", {"timestopdays", "time stop days", "time stop (days)", "time stop"}),
            ]
            missing = []
            for pretty, aliases in recommended:
                if not (have & set(aliases)):
                    missing.append(pretty)
            if missing:
                warnings.append(
                    "Level persistence columns are missing from the trade table header: "
                    + ", ".join(missing)
                    + ". v9.0.1+ expects Stop/TP/TimeStopDays persisted in the workbook for open positions (no plan-only levels). "
                    "Recommendation: run workbook_upgrade to add the headers, then STATE COMMIT (workbook_commit) to backfill from plan.json."
                )
        except Exception:
            # Preflight should never crash.
            pass

    # --- Summary metrics (formula-cache awareness) ---
    try:
        metrics = find_key_metrics(ws) or {}
        # Hard-ish requirements
        if metrics.get("Starting Cap") is None:
            warnings.append("Missing 'Starting Cap' value in top-left summary (or cache not saved).")
        # Common cache-miss signals (we have deterministic fallbacks, but warn anyway).
        for k in ("Cash Left", "Invested (Open)", "Realized P/L", "Open Count"):
            if metrics.get(k) is None:
                warnings.append(
                    f"Summary cell for '{k}' is blank (likely missing cached formula output). "
                    "Cockpit will compute a deterministic fallback, but consider opening in Excel → Recalc → Save."
                )
    except Exception:
        warnings.append("Could not parse top-left summary metrics (pre-flight).")

    # Optional: sanity check auxiliary sheets used by Gate/Vibe
    for aux in ("Trade_Rollup",):
        if aux not in sheetnames:
            warnings.append(f"Optional sheet missing: '{aux}' (Gate/Vibe features may be limited).")

    return warnings




# -------------------------
# Ledger_Events parsing (best-effort)
# -------------------------

def load_ledger_events(workbook, *, sheet_name: str = "Ledger_Events", max_rows: int = 5000) -> pd.DataFrame:
    """Load the Ledger_Events sheet into a DataFrame (values-only; best-effort).

    The Week trade table does not always carry sleeve metadata. The workbook's
    Ledger_Events sheet is the canonical place where Sleeve is logged per trade.
    """
    try:
        if workbook is None or sheet_name not in getattr(workbook, "sheetnames", []):
            return pd.DataFrame()
        ws = workbook[sheet_name]

        # Header row is expected at row 1.
        headers: List[str] = []
        col_indices: List[int] = []
        started = False
        for c in range(1, int(getattr(ws, "max_column", 0) or 0) + 1):
            v = ws.cell(row=1, column=c).value
            if v is None or str(v).strip() == "":
                if started:
                    break
                continue
            started = True
            headers.append(str(v).strip())
            col_indices.append(int(c))

        if not headers:
            return pd.DataFrame()

        # EventID column is used as the row terminator.
        eventid_col = col_indices[0]
        for h, c in zip(headers, col_indices):
            try:
                if normalize_header(h) == "eventid":
                    eventid_col = int(c)
                    break
            except Exception:
                continue

        rows: List[Dict[str, object]] = []
        max_r = min(int(getattr(ws, "max_row", 0) or 0), 1 + max_rows)
        for r in range(2, max_r + 1):
            ev = ws.cell(row=r, column=eventid_col).value
            if ev is None or str(ev).strip() == "":
                break
            row: Dict[str, object] = {}
            for h, c in zip(headers, col_indices):
                if not h:
                    continue
                row[h] = ws.cell(row=r, column=c).value
            rows.append(row)

        return pd.DataFrame(rows)
    except Exception:
        return pd.DataFrame()


def infer_sleeve_by_ticker_from_ledger(ledger_df: pd.DataFrame) -> Dict[str, str]:
    """Infer *current* sleeve per ticker from Ledger_Events (best-effort).

    Logic:
    - Group by TradeID when available (else by Ticker).
    - A trade is considered *open* when its latest EventType is not a close/exit event.
    - Sleeve is taken as the latest non-empty sleeve value within that trade.
    """
    if ledger_df is None or getattr(ledger_df, "empty", True):
        return {}

    def _find_col(df: pd.DataFrame, want_norm: set) -> Optional[str]:
        for c in list(df.columns):
            try:
                if normalize_header(c) in want_norm:
                    return c
            except Exception:
                continue
        return None

    c_ticker = _find_col(ledger_df, {"ticker"})
    c_sleeve = _find_col(ledger_df, {"sleeve"})
    if not c_ticker or not c_sleeve:
        return {}

    c_event = _find_col(ledger_df, {"eventtype"})
    c_trade = _find_col(ledger_df, {"tradeid"})
    c_eventid = _find_col(ledger_df, {"eventid"})
    c_eventdate = _find_col(ledger_df, {"eventdate"})

    df = ledger_df.copy()

    try:
        df["_ticker"] = df[c_ticker].astype(str).str.upper().str.strip()
    except Exception:
        df["_ticker"] = ""

    try:
        df["_sleeve"] = df[c_sleeve].apply(norm_sleeve)
    except Exception:
        df["_sleeve"] = ""

    try:
        df["_event"] = df[c_event].astype(str).str.upper().str.strip() if c_event else ""
    except Exception:
        df["_event"] = ""

    try:
        df["_trade_id"] = df[c_trade].astype(str).str.strip() if c_trade else df["_ticker"]
    except Exception:
        df["_trade_id"] = df["_ticker"]

    try:
        df["_dt"] = pd.to_datetime(df[c_eventdate], errors="coerce") if c_eventdate else pd.NaT
    except Exception:
        df["_dt"] = pd.NaT

    try:
        df["_eid"] = pd.to_numeric(df[c_eventid], errors="coerce") if c_eventid else pd.Series(range(len(df)))
    except Exception:
        df["_eid"] = pd.Series(range(len(df)))

    # Keep only rows with a usable ticker
    try:
        df = df[df["_ticker"].astype(str).str.strip() != ""].copy()
    except Exception:
        return {}

    try:
        df = df.sort_values(["_trade_id", "_dt", "_eid"], ascending=True, na_position="last")
    except Exception:
        pass

    CLOSED_PREFIXES = ("CLOSE", "EXIT", "STOP", "INVALID", "KILL")

    def _is_closed_event(x: object) -> bool:
        e = str(x or "").strip().upper()
        return any(e.startswith(p) for p in CLOSED_PREFIXES)

    out: Dict[str, str] = {}

    # Determine which trades are currently open
    try:
        last_by_trade = df.groupby("_trade_id", dropna=False).tail(1)
        open_trade_ids = set(last_by_trade.loc[~last_by_trade["_event"].apply(_is_closed_event), "_trade_id"].tolist())
    except Exception:
        open_trade_ids = set()

    if not open_trade_ids:
        return {}

    # Collect sleeves for open trades, then reduce per ticker
    sleeves_by_ticker: Dict[str, List[str]] = {}

    try:
        df_open = df[df["_trade_id"].isin(open_trade_ids)].copy()
    except Exception:
        df_open = df

    for trade_id, g in df_open.groupby("_trade_id", dropna=False):
        try:
            t = str(g["_ticker"].iloc[-1]).upper().strip()
        except Exception:
            continue
        if not t:
            continue

        sleeve_val = ""
        try:
            # Latest non-empty sleeve within the trade
            ss = [str(s or "").strip() for s in g["_sleeve"].tolist()]
            ss = [s for s in ss if s]
            sleeve_val = ss[-1] if ss else ""
        except Exception:
            sleeve_val = ""

        sleeves_by_ticker.setdefault(t, []).append(sleeve_val)

    for t, ss in sleeves_by_ticker.items():
        uniq = sorted(set([x for x in ss if str(x).strip() != ""]))
        if len(uniq) == 1:
            out[t] = uniq[0]
        elif len(uniq) > 1:
            out[t] = "Mixed"
        else:
            out[t] = ""
    return out

def load_positions_from_workbook(wb, sheet_name: str) -> Tuple[pd.DataFrame, List[str], Dict[str, float]]:
    ws = wb[sheet_name]
    header_row = find_trade_table_header(ws)
    df_raw = read_table(ws, header_row=header_row)
    positions = normalize_positions_df(df_raw)

    # -------------------------
    # v7.2.1 — Sleeve backfill (Ledger_Events → positions)
    # -------------------------
    # The trade table does not always carry Sleeve; the workbook logs Sleeve in Ledger_Events.
    # This is display-only and does not mutate workbook state.
    try:
        led_df = load_ledger_events(wb)
        sleeve_map = infer_sleeve_by_ticker_from_ledger(led_df)
        if sleeve_map:
            if "Sleeve" not in positions.columns:
                positions["Sleeve"] = None

            def _fill_sleeve(row) -> object:
                cur = str(row.get("Sleeve") or "").strip()
                if cur:
                    return cur
                t = str(row.get("Ticker") or "").upper().strip()
                return sleeve_map.get(t, cur)

            positions["Sleeve"] = positions.apply(_fill_sleeve, axis=1)
    except Exception:
        pass
    # -------------------------
    # v9.0.0 — Default Sleeve fallback (data quality; advisory-only)
    # -------------------------
    # Downstream analytics (Convexity Pack) groups by Sleeve. When Ledger_Events
    # is missing/incomplete, leaving Sleeve blank can starve the pack and degrade
    # operator visibility. Default to 'Core' when Sleeve is absent/blank.
    try:
        if "Sleeve" not in positions.columns:
            positions["Sleeve"] = "Core"
        else:
            def _norm_sleeve(x: object) -> str:
                s = str(x or "").strip()
                return s if s else "Core"
            positions["Sleeve"] = positions["Sleeve"].apply(_norm_sleeve)
    except Exception:
        pass


    restricted = find_restricted_picks(ws)
    metrics = find_key_metrics(ws)

    # -------------------------
    # v2.2 — deterministic fallback summary metrics
    # -------------------------
    def _is_missing_num(x) -> bool:
        try:
            return x is None or (isinstance(x, float) and pd.isna(x))
        except Exception:
            return x is None

    def _find_col(df: pd.DataFrame, want_norm: set) -> Optional[str]:
        # NOTE: df.columns is a pandas Index; don't use it in boolean context.
        for c in list(df.columns):
            try:
                if normalize_header(c) in want_norm:
                    return c
            except Exception:
                continue
        return None

    def _status_is(s, token: str) -> bool:
        return str(s or "").strip().lower().startswith(token)

    fallback = {}
    try:
        # Defaults (covers empty trade tables)
        invested_open = 0.0
        open_ct = 0
        realized_pl = 0.0
        have_realized = False

        if df_raw is not None and not df_raw.empty:
            c_status = _find_col(df_raw, {"status"})
            c_entry = _find_col(df_raw, {"entry price"})
            c_shares = _find_col(df_raw, {"shares"})
            c_exit = _find_col(df_raw, {"exit price"})

            if c_status and c_entry and c_shares:
                for _, r in df_raw.iterrows():
                    stt = r.get(c_status)
                    entry = safe_float(r.get(c_entry))
                    sh = safe_float(r.get(c_shares))
                    if _status_is(stt, "open"):
                        if (entry is not None) and (sh is not None):
                            invested_open += float(entry) * float(sh)
                        open_ct += 1
                    elif _status_is(stt, "closed"):
                        ex = safe_float(r.get(c_exit)) if c_exit else None
                        if (entry is not None) and (sh is not None) and (ex is not None):
                            realized_pl += (float(ex) - float(entry)) * float(sh)
                            have_realized = True

        # Always provide deterministic numeric defaults (display-only)
        fallback["Open Count"] = float(open_ct)
        fallback["Invested (Open)"] = float(invested_open)
        # Fresh weeks often have no closed trades; treat realized P/L as 0 instead of blank.
        fallback["Realized P/L"] = float(realized_pl) if have_realized else 0.0

        # Compute Cash Left if we have a Starting Cap.
        start_cap = safe_float(metrics.get("Starting Cap"))
        if start_cap is not None:
            # Assumption (standard for this workbook): CashLeft = StartingCap + RealizedPL - InvestedOpen
            cash_left = float(start_cap) + float(fallback["Realized P/L"]) - float(fallback["Invested (Open)"])
            fallback["Cash Left"] = float(cash_left)

            # Return % is ambiguous if positions are still open (needs unrealized P/L).
            # Only fill Return % when no open positions exist.
            if open_ct == 0 and float(start_cap) != 0:
                fallback["Return %"] = float(fallback["Realized P/L"]) / float(start_cap)
    except Exception:
        fallback = {}

    # Merge fallback into metrics only when workbook cells are blank.
    for k, v in (fallback or {}).items():
        if k not in metrics or _is_missing_num(metrics.get(k)):
            metrics[k] = v

    return positions, restricted, metrics