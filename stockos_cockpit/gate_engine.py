"""Gate Engine (computed from workbook; deterministic).

Release: v10.0.1 (2026-02-03)
The workbook ships an Excel Gate_Dashboard sheet, but cached formula values are not
always available when read by openpyxl (`data_only=True`). This module provides a
deterministic fallback that computes gate metrics from:

Primary:
- Trade_Rollup sheet (closed/open trades)
- Config sheet thresholds (Gate1_*, Gate2_*, ...)

Fallback (when Trade_Rollup is missing/empty):
- Week-tab trade tables (Status=Open/Closed)
  - This keeps the cockpit usable even when the operator has not adopted
    Ledger_Events logging yet, or when formula caches are unavailable.

Used for:
- Advanced hygiene panel
- "Execution Vibe Check" micro-visual (serious + fun)

Hard rule
---------
Workbook (.xlsx) is the state machine (authoritative).
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple, List

import pandas as pd

from .utils import infer_week_number, max_week_number, normalize_header


def load_config_params(workbook) -> Dict[str, Any]:
    """Load Config parameters into a dict (best-effort)."""
    cfg: Dict[str, Any] = {}
    try:
        if workbook is None or "Config" not in workbook.sheetnames:
            return cfg
        ws = workbook["Config"]
        for rr in range(2, ws.max_row + 1):
            p = ws.cell(rr, 1).value
            v = ws.cell(rr, 2).value
            if p:
                cfg[str(p)] = v
    except Exception:
        return cfg
    return cfg


def load_trade_rollup(workbook) -> pd.DataFrame:
    """Load Trade_Rollup into a DataFrame (best-effort)."""
    if workbook is None or "Trade_Rollup" not in workbook.sheetnames:
        return pd.DataFrame()
    ws = workbook["Trade_Rollup"]
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    rows = []
    for rr in range(2, ws.max_row + 1):
        trade_id = ws.cell(rr, 1).value
        if not trade_id:
            continue
        row: Dict[str, Any] = {}
        for c, h in enumerate(headers, start=1):
            row[str(h)] = ws.cell(rr, c).value
        rows.append(row)
    return pd.DataFrame(rows)


def _find_col(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
    """Best-effort: find a column in df matching any candidate header (normalized)."""
    if df is None or df.empty:
        return None
    want = {normalize_header(x) for x in (candidates or []) if x}
    for c in df.columns:
        if normalize_header(c) in want:
            return c
    return None


def _load_week_trade_table(workbook, sheet_name: str) -> pd.DataFrame:
    """Load a Week # trade table using the workbook parser (best-effort)."""
    if workbook is None:
        return pd.DataFrame()
    if not sheet_name or sheet_name not in getattr(workbook, "sheetnames", []):
        return pd.DataFrame()

    try:
        from .workbook_io import find_trade_table_header, read_table  # local import to avoid heavy deps
        ws = workbook[sheet_name]
        header_row = find_trade_table_header(ws)
        df = read_table(ws, header_row=header_row)
    except Exception:
        return pd.DataFrame()

    if df is None or df.empty:
        return pd.DataFrame()

    # Normalize header strings (keep original human headers, but trimmed)
    try:
        df = df.rename(columns={c: str(c).strip() for c in df.columns})
    except Exception:
        pass

    return df


def _build_rollup_from_week_tables(workbook, *, selected_sheet: str | None = None) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Build a minimal Trade_Rollup-like DF from Week-tab trade tables.

    Returns
    -------
    (rollup_df, debug)

    Notes
    -----
    This is a *fallback* only. When the real Trade_Rollup sheet is populated, it remains
    the canonical gate input because it can incorporate Ledger_Events + richer metadata.
    """
    debug: Dict[str, Any] = {
        "rollup_source": "WEEK_TABLE_FALLBACK",
        "week_sheets_scanned": 0,
        "week_sheets_used": [],
    }

    if workbook is None:
        return pd.DataFrame(), debug

    # Identify Week tabs
    week_pairs: List[Tuple[int, str]] = []
    try:
        for sh in getattr(workbook, "sheetnames", []) or []:
            wk = infer_week_number(sh)
            if wk >= 0:
                week_pairs.append((wk, sh))
    except Exception:
        week_pairs = []

    week_pairs = sorted(week_pairs, key=lambda x: x[0])
    if not week_pairs:
        return pd.DataFrame(), debug

    # Determine latest week (selected sheet > max sheet number)
    latest_week = max_week_number([p[1] for p in week_pairs])
    if selected_sheet and selected_sheet in getattr(workbook, "sheetnames", []):
        wk_sel = infer_week_number(str(selected_sheet))
        if wk_sel >= 0:
            latest_week = wk_sel

    debug["latest_week_inferred"] = latest_week if latest_week >= 0 else None

    # Scan tables
    open_last_seen: Dict[str, int] = {}
    closed_rows: List[Dict[str, Any]] = []

    any_setup_tag = False

    for wk, sh in week_pairs:
        df = _load_week_trade_table(workbook, sh)
        if df.empty:
            continue

        debug["week_sheets_scanned"] = int(debug.get("week_sheets_scanned", 0) or 0) + 1
        debug["week_sheets_used"].append(sh)

        c_status = _find_col(df, ["Status"])
        c_ticker = _find_col(df, ["Ticker"])
        if not (c_status and c_ticker):
            continue

        c_pl = _find_col(df, ["P/L $", "P&L $", "P/L", "RealizedPnl", "Realized Pnl"])
        c_entry = _find_col(df, ["Entry Price", "Entry Px", "Entry"])
        c_exit = _find_col(df, ["Exit Price", "Exit Px", "Exit"])
        c_shares = _find_col(df, ["Shares", "Qty", "Quantity"])
        c_setup = _find_col(df, ["SetupTag", "Setup Tag", "Setup", "Tag"])
        if c_setup:
            any_setup_tag = True

        try:
            status_ser = df[c_status].astype(str).str.strip().str.upper()
        except Exception:
            continue

        # OPEN rows update last-seen
        try:
            is_open = status_ser == "OPEN"
            df_open = df[is_open].copy()
        except Exception:
            df_open = pd.DataFrame()

        if not df_open.empty:
            try:
                for t in df_open[c_ticker].tolist():
                    if t is None or str(t).strip() == "":
                        continue
                    tick = str(t).strip().upper()
                    prev = open_last_seen.get(tick, -1)
                    open_last_seen[tick] = max(prev, int(wk))
            except Exception:
                pass

        # CLOSED rows contribute to realized metrics
        try:
            is_closed = status_ser == "CLOSED"
            df_closed = df[is_closed].copy()
        except Exception:
            df_closed = pd.DataFrame()

        if df_closed.empty:
            continue

        for _, row in df_closed.iterrows():
            t = row.get(c_ticker) if c_ticker else None
            if t is None or str(t).strip() == "":
                continue
            tick = str(t).strip().upper()

            pnl_val = None

            # Prefer explicit P/L if present
            if c_pl:
                try:
                    pnl_val = float(pd.to_numeric(pd.Series([row.get(c_pl)]), errors="coerce").iloc[0])
                except Exception:
                    pnl_val = None

            # Compute from entry/exit/shares if needed
            if pnl_val is None and (c_entry and c_exit and c_shares):
                try:
                    entry = float(pd.to_numeric(pd.Series([row.get(c_entry)]), errors="coerce").iloc[0])
                    exit_ = float(pd.to_numeric(pd.Series([row.get(c_exit)]), errors="coerce").iloc[0])
                    sh = float(pd.to_numeric(pd.Series([row.get(c_shares)]), errors="coerce").iloc[0])
                    if pd.notna(entry) and pd.notna(exit_) and pd.notna(sh):
                        pnl_val = (exit_ - entry) * sh
                except Exception:
                    pnl_val = None

            row_out: Dict[str, Any] = {
                "Ticker": tick,
                "Status": "Closed",
                "RealizedPnl": pnl_val,
                "WeekClosed": int(wk),
                "WeekLastSeen": int(wk),
            }
            if any_setup_tag:
                row_out["SetupTag"] = row.get(c_setup) if c_setup else None
            closed_rows.append(row_out)

    # Open rows (one per ticker; last-seen week)
    open_rows: List[Dict[str, Any]] = []
    for tick, wk_last in sorted(open_last_seen.items(), key=lambda x: x[0]):
        row_out: Dict[str, Any] = {
            "Ticker": tick,
            "Status": "Open",
            "RealizedPnl": None,
            "WeekClosed": None,
            "WeekLastSeen": int(wk_last) if wk_last is not None else None,
        }
        if any_setup_tag:
            row_out["SetupTag"] = None
        open_rows.append(row_out)

    roll = pd.DataFrame(open_rows + closed_rows)
    debug["week_open_tickers"] = int(len(open_last_seen))
    debug["week_closed_rows"] = int(len(closed_rows))
    debug["setup_tag_available_in_week_tables"] = bool(any_setup_tag)

    return roll, debug


def compute_gate_dashboard(
    workbook,
    *,
    selected_sheet: str | None = None,
    scope: str | None = None,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Compute gate dashboard table from workbook (Trade_Rollup + Config, with Week-tab fallback).

    selected_sheet:
        Optional Week tab name. Used as a hint for the *latest week* when computing Gate 1
        orphan logic (WeekLastSeen < LatestWeek).

    scope:
        Which closed-trade window to score gates on:
        - "LATEST_WEEK" (default): closed trades where WeekClosed == latest week
        - "ALL": all closed trades in the rollup

        Notes:
        - Orphan detection always uses the latest week (scope does not apply).
        - This scope impacts payoff/max-loss/repeatability stats so Execution Vibe Check is not
          dominated by stale history.

    Returns
    -------
    (gates_df, debug)
    """
    cfg = load_config_params(workbook)
    tr = load_trade_rollup(workbook)

    debug: Dict[str, Any] = {
        "closed_ct": 0,
        "open_ct": 0,
        "rollup_source": "TRADE_ROLLUP",
    }

    # Fallback: build a minimal rollup from Week tables when Trade_Rollup is empty (common on clean templates).
    if tr is None or tr.empty:
        tr2, dbg2 = _build_rollup_from_week_tables(workbook, selected_sheet=selected_sheet)
        if isinstance(dbg2, dict):
            debug.update(dbg2)
        tr = tr2
        debug["rollup_source"] = str(debug.get("rollup_source") or "WEEK_TABLE_FALLBACK")

    if tr is None or tr.empty:
        # Still nothing to compute.
        return pd.DataFrame(columns=["Gate", "Metric", "Value", "Threshold", "Pass?"]), debug

    tr = tr.copy()
    tr["Status_norm"] = tr.get("Status", "").astype(str).str.strip().str.lower()

    closed_all = tr[tr["Status_norm"] == "closed"].copy()
    open_ = tr[tr["Status_norm"] == "open"].copy()

    # Gate 1 — Orphans requires a notion of latest week (WeekLastSeen < LatestWeek)
    latest_week_cfg = int(cfg.get("LatestWeek", 0) or 0)
    latest_week_sel = infer_week_number(str(selected_sheet)) if selected_sheet else -1
    latest_week_book = max_week_number(list(getattr(workbook, "sheetnames", []) or [])) if workbook is not None else -1
    latest_week = latest_week_sel if latest_week_sel >= 0 else (latest_week_cfg if latest_week_cfg > 0 else latest_week_book)

    debug["latest_week_cfg"] = latest_week_cfg if latest_week_cfg else None
    debug["latest_week_selected"] = latest_week_sel if latest_week_sel >= 0 else None
    debug["latest_week_book"] = latest_week_book if latest_week_book >= 0 else None
    debug["latest_week_used"] = latest_week if latest_week and latest_week > 0 else None

    # Scope normalization (closed-trade window for gates 2–4)
    scope_norm = str(scope or "LATEST_WEEK").strip().upper()
    if scope_norm in {"ALL", "ALL_TIME", "HISTORY"}:
        scope_norm = "ALL"
    else:
        scope_norm = "LATEST_WEEK"
    debug["scope"] = scope_norm

    closed = closed_all
    if scope_norm == "LATEST_WEEK" and (latest_week and latest_week > 0) and ("WeekClosed" in closed_all.columns):
        try:
            wk = pd.to_numeric(closed_all["WeekClosed"], errors="coerce")
            closed = closed_all[wk == float(latest_week)].copy()
        except Exception:
            closed = closed_all

    debug["closed_ct"] = int(len(closed))
    debug["closed_ct_all"] = int(len(closed_all))
    debug["open_ct"] = int(len(open_))

    def _num(s: pd.Series) -> pd.Series:
        return pd.to_numeric(s, errors="coerce")

    realized = _num(closed.get("RealizedPnl", pd.Series(dtype=float))).dropna()

    # Gate 1 — Orphans
    orphans = None
    try:
        if latest_week and (not open_.empty) and ("WeekLastSeen" in open_.columns):
            wk_last = _num(open_.get("WeekLastSeen", pd.Series(dtype=float)))
            orphans = int((wk_last < latest_week).sum())
    except Exception:
        orphans = None

    # Gate 2 — Tag completeness (requires SetupTag; evaluated on scoped closed trades)
    closed_ct = int(len(closed))
    tag_completeness: Optional[float] = None
    missing_tag: Optional[int] = None
    if closed_ct > 0 and ("SetupTag" in closed.columns):
        try:
            setup_raw = closed["SetupTag"]
            setup_str = setup_raw.astype(str).str.strip().str.lower()
            missing_mask = setup_raw.isna() | setup_str.isin(["", "none", "nan"])
            missing_tag = int(missing_mask.sum())
            tag_completeness = (closed_ct - missing_tag) / closed_ct if closed_ct > 0 else None
        except Exception:
            tag_completeness = None
            missing_tag = None
    else:
        # If SetupTag isn't present in the data source, this gate is not computable yet.
        tag_completeness = None
        missing_tag = None

    # Gate 2 — Open risk-field compliance (Stop + TP1 + TimeStopDays present in latest Week tab)
    open_compliance: Optional[float] = None
    open_missing_levels: Optional[int] = None
    open_total_levels: Optional[int] = None
    try:
        wk_sheet = None
        for sh in list(getattr(workbook, "sheetnames", []) or []):
            if infer_week_number(str(sh)) == int(latest_week or 0):
                wk_sheet = str(sh)
                break

        if wk_sheet:
            wdf = _load_week_trade_table(workbook, wk_sheet)
            status_col = _find_col(wdf, ["Status"])
            stop_col = _find_col(wdf, ["Stop"])
            tp1_col = _find_col(wdf, ["TP1"])
            ts_col = _find_col(wdf, ["TimeStopDays", "Time Stop Days", "TimeStop"])
            if status_col:
                st_norm = wdf[status_col].astype(str).str.strip().str.lower()
                open_rows = wdf[st_norm == "open"].copy()
                open_total_levels = int(len(open_rows))

                def _blank(x: object) -> bool:
                    if x is None:
                        return True
                    try:
                        if isinstance(x, float) and pd.isna(x):
                            return True
                    except Exception:
                        pass
                    s = str(x).strip().lower()
                    return s in {"", "none", "nan"}

                def _ts_ok(x: object) -> bool:
                    if _blank(x):
                        return False
                    try:
                        float(x)
                        return True
                    except Exception:
                        return False

                if open_total_levels > 0 and stop_col and tp1_col and ts_col:
                    miss = (
                        open_rows[stop_col].apply(_blank)
                        | open_rows[tp1_col].apply(_blank)
                        | (~open_rows[ts_col].apply(_ts_ok))
                    )
                    open_missing_levels = int(miss.sum())
                    open_compliance = (open_total_levels - open_missing_levels) / open_total_levels
                elif open_total_levels == 0:
                    open_compliance = None
                else:
                    # Required columns not found; keep N/A to avoid invented values.
                    open_compliance = None
    except Exception:
        open_compliance = None
        open_missing_levels = None
        open_total_levels = None

    # Gate 3/4 — Stats on realized pnl series (scoped)
    payoff: Optional[float] = None
    max_loss: Optional[float] = None
    total_pnl: Optional[float] = None
    best_contrib: Optional[float] = None
    top3_contrib: Optional[float] = None
    win_rate: Optional[float] = None
    avg_win_val: Optional[float] = None
    avg_loss_val: Optional[float] = None

    if closed_ct > 0 and (not realized.empty):
        try:
            total = realized.sum()
            if pd.notna(total):
                total_pnl = float(total)
        except Exception:
            total_pnl = None

        try:
            avg_win = realized[realized > 0].mean()
            avg_loss = realized[realized < 0].mean()
            if pd.notna(avg_win):
                avg_win_val = float(avg_win)
            if pd.notna(avg_loss):
                avg_loss_val = float(avg_loss)
            if pd.notna(avg_win) and pd.notna(avg_loss) and avg_loss != 0:
                payoff = float(avg_win / abs(avg_loss))
        except Exception:
            payoff = None

        try:
            ml = realized.min()
            if pd.notna(ml):
                max_loss = float(ml)
        except Exception:
            max_loss = None

        try:
            wins = int((realized > 0).sum())
            losses = int((realized < 0).sum())
            denom = wins + losses
            win_rate = (wins / denom) if denom > 0 else None
        except Exception:
            win_rate = None

        # Gate 4 contribution metrics are only meaningful when total pnl is positive.
        try:
            if total_pnl is not None and total_pnl > 0:
                best = realized.max()
                if pd.notna(best) and float(best) > 0:
                    best_contrib = float(best / total_pnl)

                top3 = realized[realized > 0].nlargest(3).sum()
                if pd.notna(top3) and float(top3) > 0:
                    top3_contrib = float(top3 / total_pnl)
        except Exception:
            best_contrib = None
            top3_contrib = None

    # Thresholds
    th_orphans = cfg.get("Gate1_Orphans_Max", None)
    th_tag = cfg.get("Gate2_TagCompleteness_Min", None)
    th_comp = cfg.get("Gate2_Compliance_Min", None)
    th_payoff = cfg.get("Gate3_Payoff_Min", None)
    th_maxloss = cfg.get("Gate3_MaxLoss_Min", None)
    th_best = cfg.get("Gate4_BestTradeContrib_Max", None)
    th_top3 = cfg.get("Gate4_Top3Contrib_Max", None)

    def _pass(metric_val, threshold, mode: str) -> str:
        if metric_val is None or threshold is None or threshold == "":
            return "N/A"
        try:
            tv = float(threshold)
        except Exception:
            return "N/A"
        if mode == "<=":
            return "PASS" if float(metric_val) <= tv else "FAIL"
        if mode == ">=":
            return "PASS" if float(metric_val) >= tv else "FAIL"
        return "N/A"

    gates_view = pd.DataFrame(
        [
            ["Gate 1 — Data Integrity", "Orphan open trades", orphans, th_orphans, _pass(orphans, th_orphans, "<=")],
            ["Gate 1 — Data Integrity", "Closed trades missing SetupTag (count)", missing_tag, None, None],
            ["Gate 2 — Process Stability", "SetupTag completeness (closed trades %)", tag_completeness, th_tag, _pass(tag_completeness, th_tag, ">=")],
            ["Gate 2 — Process Stability", "Open risk fields filled (Stop+TP1+TimeStopDays %)", open_compliance, th_comp, _pass(open_compliance, th_comp, ">=")],
            ["Gate 3 — Risk Shape", "Payoff ratio (AvgWin/abs(AvgLoss))", payoff, th_payoff, _pass(payoff, th_payoff, ">=")],
            ["Gate 3 — Risk Shape", "Max single-trade loss ($)", max_loss, th_maxloss, _pass(max_loss, th_maxloss, ">=")],
            ["Gate 4 — Repeatability", "Best trade contribution (Best/Total)", best_contrib, th_best, _pass(best_contrib, th_best, "<=")],
            ["Gate 4 — Repeatability", "Top3 winners contribution (Top3/Total)", top3_contrib, th_top3, _pass(top3_contrib, th_top3, "<=")],
            ["Info", "Win rate (closed trades)", win_rate, None, None],
            ["Info", "Avg win ($)", avg_win_val, None, None],
            ["Info", "Avg loss ($)", avg_loss_val, None, None],
            ["Info", "Total realized P&L ($)", total_pnl, None, None],
        ],
        columns=["Gate", "Metric", "Value", "Threshold", "Pass?"],
    )

    debug.update(
        {
            "orphans": orphans,
            "tag_completeness": tag_completeness,
            "missing_tag": missing_tag,
            "open_compliance": open_compliance,
            "open_missing_levels": open_missing_levels,
            "open_total_levels": open_total_levels,
            "payoff": payoff,
            "max_loss": max_loss,
            "best_contrib": best_contrib,
            "top3_contrib": top3_contrib,
            "win_rate": win_rate,
            "avg_win": avg_win_val,
            "avg_loss": avg_loss_val,
            "total_pnl": total_pnl,
        }
    )

    return gates_view, debug
