"""Workbook state commit helper (cache-safe XLSX zip patching).

Release: v10.0.1 (2026-02-03)
Purpose
-------
Close a common drift path:

- Workbook (.xlsx) is the state machine (source of truth).
- plan.json / PLAN_PACKET_JSON is a derived bridge.

In rapid iteration, Stop/TP/TimeStopDays often lived *only* in plan.json, leaving the
Week-tab persistence columns blank. That works until plan.json is omitted in a ping,
at which point risk fields become NULL and the workflow degrades.

This module provides a deterministic "commit" step:

    plan.json levels → (fill blanks) → workbook Week trade table columns

Design constraints
------------------
- Cache-safe: avoids openpyxl save (which can strip cached formula outputs).
- Non-destructive: by default, fills ONLY blank cells (workbook still wins conflicts).
- Scoped: edits only Week-tab Stop/TP/TimeStopDays cells; does not reshuffle columns.

CLI usage
---------
python -m stockos_cockpit.workbook_commit --workbook <.xlsx> --plan <plan.json> --out <.xlsx>

The cockpit may also call this to offer a "Download patched workbook" button.
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import argparse
import re
import zipfile

import openpyxl
from openpyxl.utils import get_column_letter

from .plan_io import extract_plan_by_ticker
from .utils import infer_week_number, normalize_header, safe_float


# -------------------------
# XLSX patch primitives
# -------------------------

def _sheet_name_to_xml_path(zin: zipfile.ZipFile) -> Dict[str, str]:
    """Map sheetName -> xl/worksheets/sheetN.xml path."""
    import xml.etree.ElementTree as ET

    names = set(zin.namelist())
    if "xl/workbook.xml" not in names or "xl/_rels/workbook.xml.rels" not in names:
        return {}

    wb_root = ET.fromstring(zin.read("xl/workbook.xml"))
    rel_root = ET.fromstring(zin.read("xl/_rels/workbook.xml.rels"))

    ns_wb = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    ns_rel = {"r": "http://schemas.openxmlformats.org/package/2006/relationships"}

    # rId -> target
    rid_to_target: Dict[str, str] = {}
    for rel in rel_root.findall("r:Relationship", ns_rel):
        rid = rel.attrib.get("Id", "")
        tgt = rel.attrib.get("Target", "")
        if rid and tgt:
            rid_to_target[rid] = tgt

    out: Dict[str, str] = {}
    sheets = wb_root.find("m:sheets", ns_wb)
    if sheets is None:
        return out

    for sh in sheets.findall("m:sheet", ns_wb):
        name = sh.attrib.get("name", "")
        rid = sh.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id", "")
        tgt = rid_to_target.get(rid, "")

        # Excel sometimes stores absolute targets like "/xl/worksheets/sheet1.xml".
        tgt_norm = (tgt or "").lstrip("/")

        if not name or not tgt_norm:
            continue

        if tgt_norm.startswith("xl/worksheets/"):
            out[name] = tgt_norm
        elif tgt_norm.startswith("worksheets/"):
            out[name] = "xl/" + tgt_norm

    return out


def _remove_t_attr(open_tag: str) -> str:
    """Remove Excel cell type attribute t="..." so numeric values aren't mis-typed."""
    return re.sub(r'\s+t="[^"]*"', "", open_tag)


def _upsert_cell_in_row(xml: str, row_num: int, cell_ref: str, cell_xml: str) -> Tuple[str, bool]:
    """Upsert a <c ...> cell XML fragment into an existing row without reserializing the sheet.

    Important: Excel emits both self-closing cells (<c .../>) and full cells (<c ...>...</c>).
    Our regex MUST NOT treat a self-closing cell as a full cell; otherwise it can "consume"
    the next cell's </c> tag and corrupt the worksheet XML.
    """
    # 1) Update existing cell (self-closing) — MUST come first (anti-corruption hardening).
    pat_self = re.compile(rf'(<c\b[^>]*\br="{re.escape(cell_ref)}"[^>]*)\s*/>')
    m = pat_self.search(xml)
    if m:
        open_tag = _remove_t_attr(m.group(1))
        repl = f"{open_tag}>{cell_xml}</c>"
        xml2 = xml[: m.start(1)] + repl + xml[m.end(0) :]
        return xml2, True

    # 2) Update existing cell (non-self-closing)
    pat_full = re.compile(
        rf'(<c\b[^>]*\br="{re.escape(cell_ref)}"[^>]*?)(?<!/)>(.*?)(</c>)',
        re.DOTALL,
    )
    m = pat_full.search(xml)
    if m:
        # Defensive: if a malformed tag slips through, do not risk corrupting the sheet.
        if (m.group(1) or "").rstrip().endswith("/"):
            return xml, False

        open_tag = _remove_t_attr(m.group(1)) + ">"
        inner = m.group(2) or ""

        # If this cell is a formula, skip (do not overwrite formulas).
        if "<f" in inner:
            return xml, False

        xml2 = xml[: m.start(1)] + open_tag + cell_xml + m.group(3) + xml[m.end(3) :]
        return xml2, True

    # 3) Insert a new cell into an existing row
    row_pat = re.compile(
        rf'(<(?:[A-Za-z0-9_]+:)?row\b[^>]*\br="{row_num}"[^>]*>)(.*?)(</(?:[A-Za-z0-9_]+:)?row>)',
        re.DOTALL,
    )
    m = row_pat.search(xml)
    if not m:
        return xml, False

    # NOTE: Excel does not require strict cell ordering inside a row, but we keep it stable-ish:
    # append at the end of the row's inner XML.
    cell = f'<c r="{cell_ref}">{cell_xml}</c>'
    inner2 = (m.group(2) or "") + cell
    xml2 = xml[: m.start(2)] + inner2 + xml[m.end(2) :]
    return xml2, True



def _num_to_v(num: float) -> str:
    """Format numeric for Excel <v> with stable precision (double-safe)."""
    try:
        return format(float(num), ".15g")
    except Exception:
        return str(num)


def _safe_int(x: object) -> Optional[int]:
    try:
        if x is None:
            return None
        if isinstance(x, bool):
            return None
        if isinstance(x, int):
            return int(x)
        if isinstance(x, float):
            if x != x:
                return None
            return int(x)
        s = str(x).strip()
        if not s:
            return None
        return int(float(s))
    except Exception:
        return None


# -------------------------
# Commit planner
# -------------------------

@dataclass
class _Patch:
    sheet_name: str
    xml_path: str
    row_num: int
    cell_ref: str
    cell_xml: str
    ticker: str
    field: str


def _plan_float(p: Dict, keys: List[str]) -> Optional[float]:
    for k in keys:
        v = safe_float(p.get(k))
        if v is not None:
            return v
    return None


def _plan_int(p: Dict, keys: List[str]) -> Optional[int]:
    for k in keys:
        v = _safe_int(p.get(k))
        if v is not None:
            return v
    return None


def _status_is_open(x: object) -> bool:
    return str(x or "").strip().lower().startswith("open")


def _col_idx(headers_norm: List[str], aliases_norm: List[str]) -> Optional[int]:
    """Return 1-based column index in the sheet for any alias, scanning within header row."""
    for want in aliases_norm:
        try:
            return headers_norm.index(want) + 1
        except ValueError:
            continue
    return None


def plan_level_commits(
    *,
    wb: "openpyxl.Workbook",
    plan: Dict,
    sheet_map: Dict[str, str],
    default_time_stop_days: int = 10,
    allow_override: bool = False,
) -> Tuple[List[_Patch], Dict]:
    """Compute required cell patches + a human report (does not write)."""
    from .workbook_io import find_trade_table_header

    plan_by_ticker = extract_plan_by_ticker(plan or {})
    patches: List[_Patch] = []

    missing_in_plan: List[str] = []
    missing_after: List[str] = []
    drift_conflicts: List[str] = []

    open_ct = 0

    # Aliases (normalized)
    a_status = ["status"]
    a_ticker = ["ticker"]
    a_stop = ["stop", "stop px", "stop price", "invalidation", "invalidation px"]
    a_tp1 = ["tp1", "tp 1", "target 1", "tp1 px", "tp1 price"]
    a_tp2 = ["tp2", "tp 2", "target 2", "tp2 px", "tp2 price"]
    a_ts = ["timestopdays", "time stop days", "time stop (days)", "time stop"]

    for sh_name in wb.sheetnames:
        if infer_week_number(sh_name) < 0:
            continue
        ws = wb[sh_name]
        try:
            header_row = find_trade_table_header(ws)
        except Exception:
            continue

        # Build normalized header map (header_norm -> 1-based column index).
        col_map: Dict[str, int] = {}
        max_col = min(80, ws.max_column or 80)
        started = False
        for c in range(1, max_col + 1):
            v = ws.cell(row=header_row, column=c).value
            if v is None or str(v).strip() == "":
                if started:
                    break
                continue
            started = True
            col_map[normalize_header(str(v).strip())] = c

        def _find_col(aliases: List[str]) -> Optional[int]:
            for a in aliases:
                cc = col_map.get(normalize_header(a))
                if cc:
                    return int(cc)
            return None

        # Locate required columns
        c_status = _find_col(a_status)
        c_ticker = _find_col(a_ticker)
        c_stop = _find_col(a_stop)
        c_tp1 = _find_col(a_tp1)
        c_tp2 = _find_col(a_tp2)
        c_ts = _find_col(a_ts)

        # If we can't find the table, skip.
        if not c_status or not c_ticker:
            continue

        # For commit, we require these columns to exist.
        if not (c_stop and c_tp1 and c_ts):
            # We'll still scan, but we can't patch without columns. Report it.
            continue

        # Iterate table rows (bounded)
        for r in range(header_row + 1, min(header_row + 300, ws.max_row + 1)):
            t = str(ws.cell(row=r, column=c_ticker).value or "").upper().strip()
            if not t:
                # stop after table ends (once we hit a few empty tickers)
                # heuristic: break after first blank row post-start
                if r > header_row + 3:
                    break
                continue

            stt = ws.cell(row=r, column=c_status).value
            if not _status_is_open(stt):
                continue

            open_ct += 1

            # Workbook existing values
            wb_stop = safe_float(ws.cell(row=r, column=c_stop).value) if c_stop else None
            wb_tp1 = safe_float(ws.cell(row=r, column=c_tp1).value) if c_tp1 else None
            wb_tp2 = safe_float(ws.cell(row=r, column=c_tp2).value) if c_tp2 else None
            wb_ts = _safe_int(ws.cell(row=r, column=c_ts).value) if c_ts else None

            p = plan_by_ticker.get(t, {}) or {}
            if not p:
                missing_in_plan.append(t)

            pl_stop = _plan_float(p, ["stop", "Stop", "stop_px", "stop_price", "invalidation", "invalidation_px"])
            pl_tp1 = _plan_float(p, ["tp1", "TP1", "tp1_px", "tp1_price", "target1"])
            pl_tp2 = _plan_float(p, ["tp2", "TP2", "tp2_px", "tp2_price", "target2"])
            pl_ts = _plan_int(p, ["time_stop_days", "TimeStopDays", "time_stop", "time_stop_days"])

            # Plan→Workbook: fill blanks only (unless override)
            def _need_patch(cur, new) -> bool:
                if new is None:
                    return False
                if cur is None:
                    return True
                if allow_override:
                    try:
                        return float(cur) != float(new)
                    except Exception:
                        return True
                return False

            # STOP (required)
            if _need_patch(wb_stop, pl_stop):
                col = get_column_letter(c_stop)
                cell_ref = f"{col}{r}"
                xml_path = sheet_map.get(sh_name, "")
                patches.append(_Patch(sh_name, xml_path, r, cell_ref, f"<v>{_num_to_v(float(pl_stop))}</v>", t, "Stop"))
            elif wb_stop is not None and pl_stop is not None and float(wb_stop) != float(pl_stop):
                drift_conflicts.append(t)

            # TP1 (required)
            if _need_patch(wb_tp1, pl_tp1):
                col = get_column_letter(c_tp1)
                cell_ref = f"{col}{r}"
                xml_path = sheet_map.get(sh_name, "")
                patches.append(_Patch(sh_name, xml_path, r, cell_ref, f"<v>{_num_to_v(float(pl_tp1))}</v>", t, "TP1"))

            # TP2 (optional: only fill if plan provides)
            if c_tp2 and _need_patch(wb_tp2, pl_tp2):
                col = get_column_letter(c_tp2)
                cell_ref = f"{col}{r}"
                xml_path = sheet_map.get(sh_name, "")
                patches.append(_Patch(sh_name, xml_path, r, cell_ref, f"<v>{_num_to_v(float(pl_tp2))}</v>", t, "TP2"))

            # TimeStopDays (required; default if missing in both)
            ts_target = pl_ts if pl_ts is not None else int(default_time_stop_days)
            if _need_patch(wb_ts, ts_target):
                col = get_column_letter(c_ts)
                cell_ref = f"{col}{r}"
                xml_path = sheet_map.get(sh_name, "")
                patches.append(_Patch(sh_name, xml_path, r, cell_ref, f"<v>{int(ts_target)}</v>", t, "TimeStopDays"))

            # Missing after considering plan/default (blockers)
            if (wb_stop is None and pl_stop is None) or (wb_tp1 is None and pl_tp1 is None):
                missing_after.append(t)

    # Summary report
    report = {
        "open_positions": int(open_ct),
        "patches_planned": int(len(patches)),
        "tickers_missing_in_plan": sorted(list(set(missing_in_plan))),
        "tickers_missing_required_levels": sorted(list(set(missing_after))),
        "tickers_with_workbook_plan_conflict": sorted(list(set(drift_conflicts))),
    }
    return patches, report


def commit_levels_from_plan_bytes(
    workbook_bytes: bytes,
    plan: Dict,
    *,
    default_time_stop_days: int = 10,
    allow_override: bool = False,
) -> Tuple[bytes, Dict]:
    """Return (patched_workbook_bytes, report)."""
    if not workbook_bytes:
        return workbook_bytes, {"error": "workbook_bytes is empty"}
    if plan is None:
        plan = {}

    # 1) Parse workbook (read-only)
    wb = openpyxl.load_workbook(BytesIO(workbook_bytes), data_only=False)

    # 2) Plan patches
    with zipfile.ZipFile(BytesIO(workbook_bytes), "r") as zin:
        sheet_map = _sheet_name_to_xml_path(zin)
        patches, report = plan_level_commits(
            wb=wb,
            plan=plan,
            sheet_map=sheet_map,
            default_time_stop_days=default_time_stop_days,
            allow_override=allow_override,
        )
        if not patches:
            report["patched"] = False
            return workbook_bytes, report

        # Group patches by sheet xml
        patched_xml: Dict[str, str] = {}
        applied: List[Patch] = []
        skipped_no_xml_path: List[str] = []

        for p in patches:
            if not p.xml_path:
                skipped_no_xml_path.append(p.ticker)
                continue

            xml = patched_xml.get(p.xml_path) or zin.read(p.xml_path).decode("utf-8")
            xml2, ok = _upsert_cell_in_row(xml, p.row_num, p.cell_ref, p.cell_xml)
            if ok:
                patched_xml[p.xml_path] = xml2
                applied.append(p)

        report["patches_applied"] = int(len(applied))
        report["tickers_skipped_no_xml_path"] = sorted(list(set(skipped_no_xml_path)))

        if not applied:
            # Do not rewrite the XLSX if nothing was actually applied.
            report["patched"] = False
            report["patched_cells"] = 0
            report["patched_tickers"] = []
            report["error"] = report.get("error") or "No patches applied (sheet XML mapping failed or all target cells were formulas)."
            return workbook_bytes, report

        # 3) Write new workbook bytes (atomic in-memory)
        out = BytesIO()
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                data = zin.read(info.filename)
                if info.filename in patched_xml:
                    data = patched_xml[info.filename].encode("utf-8")
                zout.writestr(info, data)

    report["patched"] = True
    report["patched_cells"] = int(len(applied))
    report["patched_tickers"] = sorted(list({p.ticker for p in applied}))
    return out.getvalue(), report



def commit_levels_from_plan_paths(
    *,
    workbook_path: Path,
    plan_path: Path,
    output_path: Path,
    default_time_stop_days: int = 10,
    allow_override: bool = False,
) -> Dict:
    """File-based wrapper. Writes output_path and returns the report."""
    raw = workbook_path.read_bytes()
    import json
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    out_bytes, report = commit_levels_from_plan_bytes(
        raw,
        plan,
        default_time_stop_days=default_time_stop_days,
        allow_override=allow_override,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(out_bytes)
    return report


def _cli() -> int:
    ap = argparse.ArgumentParser(description="Commit plan.json Stop/TP/TimeStopDays into workbook Week tabs (cache-safe).")
    ap.add_argument("--workbook", required=True, help="Path to workbook .xlsx")
    ap.add_argument("--plan", required=True, help="Path to plan.json")
    ap.add_argument("--out", required=True, help="Output path for patched workbook .xlsx")
    ap.add_argument("--default-time-stop-days", type=int, default=10, help="Default TimeStopDays when missing in both WB and plan")
    ap.add_argument("--allow-override", action="store_true", help="If set: overwrite workbook values when they differ from plan (NOT recommended)")
    args = ap.parse_args()

    try:
        rep = commit_levels_from_plan_paths(
            workbook_path=Path(args.workbook),
            plan_path=Path(args.plan),
            output_path=Path(args.out),
            default_time_stop_days=int(args.default_time_stop_days),
            allow_override=bool(args.allow_override),
        )
        print(rep)
        return 0
    except Exception as e:
        print(f"ERROR: {e}")
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(_cli())