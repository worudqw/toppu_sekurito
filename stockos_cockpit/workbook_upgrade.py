"""Deterministic workbook upgrade helper (XLSX-zip patching; cache-safe).

Release: v10.0.1 (2026-02-03)
Goal
----
Provide a safe, deterministic upgrade path for older workbooks without re-saving via openpyxl
(which can strip cached formula results).

What it can do (best-effort)
----------------------------
- Patch Config!B10/B11 version/build (via the existing XML-safe patcher).
- Optionally copy the Week-tab "Restricted Picks" block from legacy N2/N3 -> R2/R3 (inlineStr insertion).
- Optionally append missing level-storage headers (Stop/TP1/TP2/TimeStopDays) to the Week-tab trade header row.

Limits / philosophy
-------------------
- This does *not* insert columns in the middle of an existing table (too risky for formulas).
  It appends missing headers at the end of the header row when possible.
- Styling is not preserved for inserted cells (values only). Open/save in Excel if you want consistent formatting.
- If a required row is absent from the sheet XML, that patch step is skipped and reported.

This tool is intended for operators and release hardening; it is not used by the cockpit runtime.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import re
import zipfile
import shutil

import openpyxl
from openpyxl.utils import get_column_letter

from .release_tools import _write_workbook_versions


@dataclass
class UpgradeStep:
    name: str
    ok: bool
    detail: str = ""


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
        if name and tgt:
            # targets are relative to xl/
            if not tgt.startswith("worksheets/"):
                continue
            out[name] = "xl/" + tgt
    return out


def _upsert_inline_str_in_row(xml: str, row_num: int, cell_ref: str, text: str) -> Tuple[str, bool]:
    """Insert an inlineStr cell into an existing row without reserializing the sheet."""
    if f'r="{cell_ref}"' in xml:
        return xml, True

    row_pat = re.compile(rf'(<(?:[A-Za-z0-9_]+:)?row\b[^>]*\br="{row_num}"[^>]*>)(.*?)(</(?:[A-Za-z0-9_]+:)?row>)', re.DOTALL)
    m = row_pat.search(xml)
    if not m:
        return xml, False

    open_tag, inner, close_tag = m.group(1), m.group(2), m.group(3)
    # Insert near the end of the row (safe). Inline strings avoid sharedStrings edits.
    safe = (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )
    cell = f'<c r="{cell_ref}" t="inlineStr"><is><t>{safe}</t></is></c>'
    inner2 = inner + cell
    xml2 = xml[: m.start(2)] + inner2 + xml[m.end(2) :]
    return xml2, True


def upgrade_workbook(
    *,
    input_path: Path,
    output_path: Path,
    target_version: str,
    build: str,
    copy_restricted_picks: bool = True,
    append_level_headers: bool = True,
) -> Tuple[int, List[UpgradeStep]]:
    steps: List[UpgradeStep] = []
    if not input_path.exists():
        return 1, [UpgradeStep("Input workbook exists", False, str(input_path))]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(input_path, output_path)

    # 1) version/build patch (cache-safe)
    ok_v = _write_workbook_versions(output_path, target_version, build)
    steps.append(UpgradeStep("Patch Config version/build", bool(ok_v), f"{target_version} | {build}"))
    if not ok_v:
        return 1, steps

    # 2) read for planning (openpyxl read-only)
    try:
        wb = openpyxl.load_workbook(output_path, data_only=False)
        steps.append(UpgradeStep("Read workbook (openpyxl)", True, f"sheets={len(wb.sheetnames)}"))
    except Exception as e:
        steps.append(UpgradeStep("Read workbook (openpyxl)", False, str(e)))
        return 1, steps

    # 3) plan patches per sheet via zip edit (inlineStr insert)
    try:
        with zipfile.ZipFile(output_path, "r") as zin:
            sheet_map = _sheet_name_to_xml_path(zin)
            names = set(zin.namelist())

            # collect xml patches: path -> new xml string
            patched_xml: Dict[str, str] = {}

            # Restricted Picks copy: only for Week* sheets.
            if copy_restricted_picks:
                for sh_name in wb.sheetnames:
                    if not sh_name.lower().startswith("week"):
                        continue
                    ws = wb[sh_name]
                    # legacy header locations
                    legacy = (ws["N2"].value or "").strip() if isinstance(ws["N2"].value, str) else ws["N2"].value
                    if str(legacy).strip().lower() != "restricted picks":
                        continue

                    # read legacy list under N2
                    vals: List[str] = []
                    r = 3
                    while r < 250:
                        v = ws[f"N{r}"].value
                        if v is None or str(v).strip() == "":
                            break
                        vals.append(str(v).strip().upper())
                        r += 1

                    xml_path = sheet_map.get(sh_name)
                    if not xml_path or xml_path not in names:
                        steps.append(UpgradeStep(f"Restricted Picks copy: {sh_name}", False, "sheet xml not found"))
                        continue

                    xml = zin.read(xml_path).decode("utf-8")
                    xml, ok1 = _upsert_inline_str_in_row(xml, 2, "R2", "Restricted Picks")
                    ok_all = ok1
                    for i, t in enumerate(vals, start=3):
                        xml, okv = _upsert_inline_str_in_row(xml, i, f"R{i}", t)
                        ok_all = ok_all and okv
                    if ok_all:
                        patched_xml[xml_path] = xml
                        steps.append(UpgradeStep(f"Restricted Picks copy: {sh_name}", True, f"{len(vals)} tickers"))
                    else:
                        steps.append(UpgradeStep(f"Restricted Picks copy: {sh_name}", False, "row missing in xml (skipped)"))

            # Append level headers: only if missing (do not reshuffle existing columns)
            if append_level_headers:
                want = ["Stop", "TP1", "TP2", "TimeStopDays"]
                for sh_name in wb.sheetnames:
                    if not sh_name.lower().startswith("week"):
                        continue
                    ws = wb[sh_name]
                    # Header row heuristic: row 5
                    headers = []
                    max_col = ws.max_column
                    for c in range(1, max_col + 1):
                        v = ws.cell(row=5, column=c).value
                        if v is None:
                            continue
                        headers.append(str(v).strip())
                    missing = [h for h in want if h not in headers]
                    if not missing:
                        continue

                    # append at the end of the populated header span
                    last_col = 1
                    for c in range(1, max_col + 1):
                        v = ws.cell(row=5, column=c).value
                        if v is not None and str(v).strip() != "":
                            last_col = c
                    # place headers in subsequent columns
                    start_col = last_col + 1
                    xml_path = sheet_map.get(sh_name)
                    if not xml_path or xml_path not in names:
                        steps.append(UpgradeStep(f"Append level headers: {sh_name}", False, "sheet xml not found"))
                        continue
                    xml = patched_xml.get(xml_path) or zin.read(xml_path).decode("utf-8")

                    ok_all = True
                    for j, h in enumerate(missing):
                        col = get_column_letter(start_col + j)
                        ref = f"{col}5"
                        xml, okc = _upsert_inline_str_in_row(xml, 5, ref, h)
                        ok_all = ok_all and okc

                    if ok_all:
                        patched_xml[xml_path] = xml
                        steps.append(UpgradeStep(f"Append level headers: {sh_name}", True, ", ".join(missing)))
                    else:
                        steps.append(UpgradeStep(f"Append level headers: {sh_name}", False, "row missing in xml (skipped)"))

        # write patched zip (atomic via tmp)
        if patched_xml:
            tmp = output_path.with_suffix(".tmp.xlsx")
            with zipfile.ZipFile(output_path, "r") as zin, zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zout:
                for info in zin.infolist():
                    data = zin.read(info.filename)
                    if info.filename in patched_xml:
                        data = patched_xml[info.filename].encode("utf-8")
                    zout.writestr(info, data)
            tmp.replace(output_path)
            steps.append(UpgradeStep("Write patched workbook", True, f"patched sheets={len(patched_xml)}"))
        else:
            steps.append(UpgradeStep("Write patched workbook", True, "no sheet patches needed"))
    except Exception as e:
        steps.append(UpgradeStep("Patch Week sheets", False, f"{e}"))
        return 1, steps

    rc = 0 if all(s.ok for s in steps) else 1
    return rc, steps


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Deterministic St0ckOS workbook upgrade helper.")
    ap.add_argument("input", help="Input workbook (.xlsx)")
    ap.add_argument("output", help="Output workbook (.xlsx)")
    ap.add_argument("--target", required=True, help="Target version string (e.g., v7.2.0)")
    ap.add_argument("--build", required=True, help="Build string (e.g., 2026-02-02.2)")
    ap.add_argument("--no-copy-restricted", action="store_true", help="Do not copy Restricted Picks N2->R2")
    ap.add_argument("--no-append-level-headers", action="store_true", help="Do not append Stop/TP headers")
    args = ap.parse_args()

    rc, steps = upgrade_workbook(
        input_path=Path(args.input),
        output_path=Path(args.output),
        target_version=str(args.target),
        build=str(args.build),
        copy_restricted_picks=not args.no_copy_restricted,
        append_level_headers=not args.no_append_level_headers,
    )

    ok = sum(1 for s in steps if s.ok)
    bad = sum(1 for s in steps if not s.ok)
    print(f"Workbook upgrade: {ok} OK, {bad} FAIL")
    for s in steps:
        flag = "✅" if s.ok else "❌"
        det = f" — {s.detail}" if s.detail else ""
        print(f"{flag} {s.name}{det}")
    raise SystemExit(rc)


if __name__ == "__main__":
    main()
