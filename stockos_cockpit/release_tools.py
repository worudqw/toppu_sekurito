"""Bundle release helpers (CLI).

Release: v10.0.1 (2026-02-03)
Goal
----
Reduce release friction + drift by keeping the most error-prone steps in one place:
- protocol-versioned artifact renames (docs + workbook)
- doc header sync (Release/version/date)
- workbook Config sync (Config!B10 version, Config!B11 build)
- optional: generate a consolidated handbook markdown from the canonical docs

Non-goals
---------
- This is not a git tool.
- This does not validate market logic or execution decisions.

Usage
-----
python -m stockos_cockpit.release_tools bump v3.4.2 --date 2026-01-26 --build 2026-01-26.3
python -m stockos_cockpit.release_tools assemble-handbook --out St0ckOS_Handbook_v3.4.2.md
python -m stockos_cockpit.release_tools report --out St0ckOS_Release_Report.md
"""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple, Optional

from .constants import COCKPIT_VERSION, DEVROOM_VERSION, PROTOCOL_VERSION
from .registry import WORKBOOK_CONFIG, artifact_filenames
from . import qa_consistency


def _repo_root() -> Path:
    # package/.. is the bundle root
    return Path(__file__).resolve().parents[1]


def _maybe_openpyxl():
    try:
        import openpyxl  # type: ignore
    except Exception:
        return None
    return openpyxl


def _read_workbook_versions(workbook_path: Path) -> Tuple[str | None, str | None]:
    openpyxl = _maybe_openpyxl()
    if openpyxl is None or not workbook_path.exists():
        return None, None

    try:
        wb = openpyxl.load_workbook(workbook_path, data_only=True)
        if WORKBOOK_CONFIG.sheet_name not in wb.sheetnames:
            return None, None
        ws = wb[WORKBOOK_CONFIG.sheet_name]
        v = ws[WORKBOOK_CONFIG.version_cell].value
        b = ws[WORKBOOK_CONFIG.build_cell].value
        return (str(v) if v is not None else None, str(b) if b is not None else None)
    except Exception:
        return None, None


def _write_workbook_versions(workbook_path: Path, version: str, build: str, extra_cells: Dict[str, str] | None = None) -> bool:
    """Patch Config version/build cells in-place without re-saving via openpyxl.

    Why:
    - openpyxl cannot evaluate formulas and (when saving) commonly strips cached
      formula results, which makes ``data_only=True`` reads return ``None`` in the cockpit.
    - For St0ckOS, we want the workbook to remain Excel-first, but also keep the
      cockpit deterministic on a clean import.

    Implementation (v6.2.1 hotfix)
    ------------------------------
    Avoid full ElementTree re-serialization of worksheet XML.

    Excel worksheet XML frequently contains an `mc:Ignorable` prefix list (e.g.
    `x14ac xr xr2 xr3`) that must remain consistent with the worksheet's `xmlns:*`
    declarations. `xml.etree.ElementTree` does not preserve unused namespace
    declarations and can re-prefix namespaces (ns0/ns1/...), which produces sheets
    that trigger Excel "Repaired Records" prompts.

    Strategy:
    - Parse only `xl/workbook.xml` + `xl/_rels/workbook.xml.rels` to locate the Config sheet path.
    - Patch the Config sheet *text* in-place (regex) for inline/general cells.
    - For shared-string cells (`t="s"`), leave the sheet untouched and patch the
      referenced entry in `xl/sharedStrings.xml` instead.
    """
    if not workbook_path.exists():
        return False

    # Namespaces
    NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    NS_REL_OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    def _qn(ns: str, tag: str) -> str:
        return f"{{{ns}}}{tag}"

    try:
        import zipfile
        import xml.etree.ElementTree as ET
        import re
        from xml.sax.saxutils import escape as _xml_escape
    except Exception:
        return False

    tmp_path = workbook_path.with_suffix(workbook_path.suffix + ".tmp")

    try:
        with zipfile.ZipFile(workbook_path, "r") as zin:
            names = set(zin.namelist())
            if "xl/workbook.xml" not in names or "xl/_rels/workbook.xml.rels" not in names:
                return False

            wb_root = ET.fromstring(zin.read("xl/workbook.xml"))
            rel_root = ET.fromstring(zin.read("xl/_rels/workbook.xml.rels"))

            # 1) Find Config sheet relationship Id (r:id)
            cfg_rid = None
            for sh in wb_root.iter():
                if sh.tag != _qn(NS_MAIN, "sheet"):
                    continue
                if str(sh.attrib.get("name", "")).strip() == WORKBOOK_CONFIG.sheet_name:
                    cfg_rid = sh.attrib.get(_qn(NS_REL_OFFICE, "id"))
                    break
            if not cfg_rid:
                return False

            # 2) Map relationship Id -> sheet xml target
            target = None
            for rel in rel_root.iter():
                if rel.tag.endswith("Relationship") and rel.attrib.get("Id") == cfg_rid:
                    target = rel.attrib.get("Target")
                    break
            if not target:
                return False

            t = target.lstrip("/")
            sheet_path = t if t.startswith("xl/") else ("xl/" + t)
            if sheet_path not in names:
                return False

            sheet_xml = zin.read(sheet_path).decode("utf-8", errors="replace")

            want: Dict[str, str] = {
                WORKBOOK_CONFIG.version_cell: str(version),
                WORKBOOK_CONFIG.build_cell: str(build),
            }
            if extra_cells:
                for k, v in (extra_cells or {}).items():
                    if k and v is not None:
                        want[str(k).strip()] = str(v)

            # Track shared-string indices referenced by the target cells.
            cell_to_ss_index: Dict[str, int] = {}

            def _patch_cell(xml: str, ref: str, value: str) -> Tuple[str, bool]:
                """Patch one cell block in-place without reserializing the entire sheet."""
                # Capture: <c ... r="B10" ...> ... </c>
                pat = re.compile(rf'(<(?:[A-Za-z0-9_]+:)?c\b[^>]*\br="{re.escape(ref)}"[^>]*>)(.*?)(</(?:[A-Za-z0-9_]+:)?c>)', re.DOTALL)
                m = pat.search(xml)
                if not m:
                    return xml, False

                open_tag, inner, close_tag = m.group(1), m.group(2), m.group(3)

                m_t = re.search(r'\bt="([^"]+)"', open_tag)
                c_type = (m_t.group(1) if m_t else "").strip()

                # Shared string: update sharedStrings.xml at the referenced index; do NOT rewrite the sheet.
                if c_type == "s":
                    m_v = re.search(r"<(?:[A-Za-z0-9_]+:)?v>(\d+)</(?:[A-Za-z0-9_]+:)?v>", inner)
                    if not m_v:
                        return xml, False
                    try:
                        cell_to_ss_index[ref] = int(m_v.group(1))
                    except Exception:
                        return xml, False
                    return xml, True

                esc = _xml_escape(str(value))

                m_pref = re.match(r"<([A-Za-z0-9_]+:)?c\b", open_tag)
                tag_pfx = (m_pref.group(1) if m_pref and m_pref.group(1) else "")

                # Inline string: update first <t> inside the cell.
                if c_type == "inlineStr":
                    # Idempotence: treat "already correct" as success (dry-run safety).
                    m_txt = re.search(
                        r"<(?:[A-Za-z0-9_]+:)?t[^>]*>(.*?)</(?:[A-Za-z0-9_]+:)?t>",
                        inner,
                        flags=re.DOTALL,
                    )
                    if m_txt:
                        current = m_txt.group(1)
                        if current == esc:
                            return xml, True

                    inner2 = re.sub(
                        r"(<(?:[A-Za-z0-9_]+:)?t[^>]*>)(.*?)(</(?:[A-Za-z0-9_]+:)?t>)",
                        r"\g<1>" + esc + r"\g<3>",
                        inner,
                        count=1,
                        flags=re.DOTALL,
                    )
                    if inner2 == inner:
                        return xml, False
                    new_cell = open_tag + inner2 + close_tag
                    return xml[: m.start()] + new_cell + xml[m.end() :], True


                # General / numeric: patch <v>, or create it if missing.
                if re.search(r"<(?:[A-Za-z0-9_]+:)?v>.*?</(?:[A-Za-z0-9_]+:)?v>", inner, flags=re.DOTALL):
                    inner2 = re.sub(r"(<(?:[A-Za-z0-9_]+:)?v>)(.*?)(</(?:[A-Za-z0-9_]+:)?v>)", r"\g<1>" + esc + r"\g<3>", inner, count=1, flags=re.DOTALL)
                else:
                    inner2 = inner + f"<{tag_pfx}v>{esc}</{tag_pfx}v>"
                new_cell = open_tag + inner2 + close_tag
                return xml[: m.start()] + new_cell + xml[m.end() :], True

            # Apply patches
            updated_sheet = sheet_xml
            for ref, val in want.items():
                updated_sheet, ok = _patch_cell(updated_sheet, ref, val)
                if not ok:
                    return False

            # Patch sharedStrings if needed
            updated_shared: bytes | None = None
            shared_path = "xl/sharedStrings.xml"
            if cell_to_ss_index:
                if shared_path not in names:
                    return False
                shared_root = ET.fromstring(zin.read(shared_path))
                si_nodes = [n for n in shared_root if n.tag == _qn(NS_MAIN, "si")]

                def _set_si_text(si, text: str) -> None:
                    t = si.find(_qn(NS_MAIN, "t"))
                    if t is not None:
                        t.text = text
                        return
                    for t2 in si.iter():
                        if t2.tag == _qn(NS_MAIN, "t"):
                            t2.text = text
                            return
                    ET.SubElement(si, _qn(NS_MAIN, "t")).text = text

                for ref, idx in cell_to_ss_index.items():
                    if idx < 0 or idx >= len(si_nodes):
                        return False
                    _set_si_text(si_nodes[idx], want[ref])

                updated_shared = ET.tostring(shared_root, encoding="utf-8", xml_declaration=True)

            # 6) Write new XLSX (copy-through) with patched parts
            with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
                for info in zin.infolist():
                    data = zin.read(info.filename)
                    if info.filename == sheet_path:
                        data = updated_sheet.encode("utf-8")
                    elif updated_shared is not None and info.filename == shared_path:
                        data = updated_shared
                    zout.writestr(info, data)

        # Atomic replace
        tmp_path.replace(workbook_path)
        return True
    except Exception:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except Exception:
            pass
        return False



def _update_doc_header(
    md_path: Path,
    version: str,
    date_yyyy_mm_dd: str,
    build_id: Optional[str] = None,
    *,
    devroom_version: Optional[str] = None,
) -> bool:
    """Best-effort header sync for versioned markdown files.

    We intentionally touch only the first ~120 lines to avoid rewriting history.

    Rules
    -----
    - St0ckOS protocol artifacts are versioned together via `version` (vX.Y.Z).
    - DevRoom docs are versioned independently (DEVROOM_VERSION) but shipped in the same bundle.
    - Patch notes and manifests may contain *both* versions; update each in-place.
    """
    try:
        raw = md_path.read_text(encoding="utf-8").splitlines()
    except Exception:
        return False

    changed = False
    head_n = min(120, len(raw))
    fname = md_path.name
    is_devroom_doc = ("_DevRoom" in fname) or ("DevRoom" in fname and "CustomGPT_Instructions" in fname)

    # Pattern for protocol-versioned artifact tokens like `St0ckOS_Protocol_v6.2.2.md`.
    # Used to keep embedded filename refs aligned during bumps (DevRoom doc excludes its own file).
    _st0ckos_versioned_token_pat = re.compile(r"(St0ckOS_[^`\s]*?)v(\d+\.\d+\.\d+)([^`\s]*)")

    for i in range(head_n):
        before = raw[i]
        after = before

        # Build id (protocol build only)
        if build_id and re.search(r"\bbuild\b", before, flags=re.IGNORECASE):
            after = re.sub(r"\b\d{4}-\d{2}-\d{2}\.\d+\b", build_id, after)

        # Release date (only if line looks like a release header)
        if "Release" in before:
            after = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", date_yyyy_mm_dd, after)

        # Version tags
        if is_devroom_doc:
            # DevRoom doc: update DevRoom version + keep the "(current: vX.Y.Z)" St0ckOS marker aligned.
            if devroom_version and (("DevRoom" in before) or ("Release" in before) or ("Instruction Bundle Version" in before) or before.startswith("#")):
                after = re.sub(r"v\d+\.\d+\.\d+", devroom_version, after)

            # Keep St0ckOS "current:" pointer aligned to the protocol version we are bumping to.
            after = re.sub(r"(current:\s*)v\d+\.\d+\.\d+\b", rf"\1{version}", after, flags=re.IGNORECASE)

            # Also update embedded *protocol* artifact filename refs (e.g., `St0ckOS_Protocol_vX.Y.Z.md`)
            # to the protocol version we are bumping to. Do NOT rewrite the DevRoom instruction filename.
            if "St0ckOS_" in after:
                def _tok_repl(m):
                    tok = m.group(0)
                    if "DevRoom" in tok or "_DevRoom" in tok:
                        return tok
                    return f"{m.group(1)}{version}{m.group(3)}"
                after = _st0ckos_versioned_token_pat.sub(_tok_repl, after)

        else:
            # Protocol docs / Patch Notes / Manifest: update protocol version, but don't touch DevRoom lines.
            should_update_protocol = (
                ("Release" in before)
                or before.startswith("#")
                or ("Version:" in before)
                or ("**St0ckOS:**" in before)
                or ("St0ckOS:" in before)
                or ("TRADING OS" in before)
                or ("St0ckOS_" in before)
                or ("T1-Workbook" in before)
                or ("PROTOCOL_VERSION" in before)
                or ("QA_Engineering_NextSteps" in before)
                or ("Innovation_Engineering_NextSteps" in before)
            )
            if should_update_protocol:
                # Always update explicit St0ckOS version markers (e.g., "St0ckOS v6.2.2").
                after = re.sub(r"(St0ckOS\s+)v\d+\.\d+\.\d+\b", rf"\g<1>{version}", after)

                # Update protocol-versioned artifact tokens (St0ckOS_*_vX.Y.Z*), excluding DevRoom tokens.
                if "St0ckOS_" in after:
                    def _proto_tok_repl(m):
                        tok = m.group(0)
                        if "DevRoom" in tok or "_DevRoom" in tok:
                            return tok
                        return f"{m.group(1)}{version}{m.group(3)}"
                    after = _st0ckos_versioned_token_pat.sub(_proto_tok_repl, after)

                # If the line is not about DevRoom, it is safe to update remaining vX.Y.Z tokens.
                if ("DevRoom" not in before) and ("DEVROOM" not in before):
                    after = re.sub(r"v\d+\.\d+\.\d+", version, after)

            if devroom_version:
                # Update textual DevRoom markers without clobbering St0ckOS version.
                after = re.sub(r"(DevRoom\s+)v\d+\.\d+\.\d+\b", rf"\g<1>{devroom_version}", after)
                after = re.sub(r"(DEVROOM\s+)v\d+\.\d+\.\d+\b", rf"\g<1>{devroom_version}", after)

                # Update DevRoom instruction filename tokens (St0ckOS_*_vX.Y.Z*_DevRoom.md).
                if "DevRoom" in after or "_DevRoom" in after:
                    def _devroom_tok_repl(m):
                        tok = m.group(0)
                        if "DevRoom" not in tok and "_DevRoom" not in tok:
                            return tok
                        return f"{m.group(1)}{devroom_version}{m.group(3)}"
                    after = _st0ckos_versioned_token_pat.sub(_devroom_tok_repl, after)

        if after != before:
            raw[i] = after
            changed = True


    # P0 drift closure: some embedded version tags live below the header (e.g., TRADING OS template tags).
    # Keep these aligned without doing a broad whole-file version rewrite.
    if (not is_devroom_doc) and (("Protocol" in fname) or ("Command_Templates" in fname)):
        for j in range(len(raw)):
            b = raw[j]
            a = re.sub(r"(TRADING OS\s*)v\d+\.\d+\.\d+\b", rf"\g<1>{version}", b)
            if a != b:
                raw[j] = a
                changed = True
    if changed:
        try:
            md_path.write_text("\n".join(raw).rstrip() + "\n", encoding="utf-8")
        except Exception:
            return False
    return True



def _update_python_versions(root: Path, version: str, build: str, devroom_version: Optional[str] = None) -> None:
    """Best-effort sync of in-code version constants."""
    # constants.py
    const_path = root / "stockos_cockpit" / "constants.py"
    if const_path.exists():
        raw = const_path.read_text(encoding="utf-8")
        raw = re.sub(r'^PROTOCOL_VERSION\s*=\s*".*?"\s*$', f'PROTOCOL_VERSION = "{version}"', raw, flags=re.M)
        raw = re.sub(r'^COCKPIT_VERSION\s*=\s*".*?"\s*$', f'COCKPIT_VERSION = "{build}"', raw, flags=re.M)
        raw = re.sub(r'^TRADING_OS_TEMPLATE_VERSION\s*=\s*".*?"\s*$', f'TRADING_OS_TEMPLATE_VERSION = "{version}"', raw, flags=re.M)
        if devroom_version:
            raw = re.sub(r'^DEVROOM_VERSION\s*=\s*".*?"\s*$', f'DEVROOM_VERSION = "{devroom_version}"', raw, flags=re.M)
        const_path.write_text(raw, encoding="utf-8")

    # package __version__
    init_path = root / "stockos_cockpit" / "__init__.py"
    if init_path.exists():
        raw = init_path.read_text(encoding="utf-8")
        raw = re.sub(r'^__version__\s*=\s*".*?"\s*$', f'__version__ = "{version}"', raw, flags=re.M)
        init_path.write_text(raw, encoding="utf-8")

    # app.py fallback constants (keep cockpit usable if imports fail)
    app_path = root / "app.py"
    if app_path.exists():
        raw = app_path.read_text(encoding="utf-8")
        raw = re.sub(r'PROTOCOL_VERSION\s*=\s*"v\d+\.\d+\.\d+"', f'PROTOCOL_VERSION = "{version}"', raw)
        raw = re.sub(r'COCKPIT_VERSION\s*=\s*"[0-9\-]+\.[0-9]+"', f'COCKPIT_VERSION = "{build}"', raw)
        app_path.write_text(raw, encoding="utf-8")


def _update_python_release_headers(root: Path, *, version: str, date_yyyy_mm_dd: str, build_id: str | None = None) -> None:
    """Best-effort sync of python module release headers.

    Why this exists
    ---------------
    `release_tools.bump()` already syncs filenames, markdown headers, workbook Config cells,
    and constants — but historically left some python docstring "Release:" headers stale.
    This function makes the docstring headers track the bundle release automatically.

    Scope
    -----
    - stockos_cockpit/*.py docstrings: `Release: vX.Y.Z (YYYY-MM-DD)`
    - app.py comment header: `# Release: vX.Y.Z (YYYY-MM-DD.N)` (build id)
    """
    try:
        pkg_dir = root / "stockos_cockpit"
        py_paths = []
        if pkg_dir.exists():
            py_paths += sorted([p for p in pkg_dir.glob("*.py") if p.is_file()])
        app_py = root / "app.py"
        if app_py.exists():
            py_paths.append(app_py)

        for p in py_paths:
            try:
                raw = p.read_text(encoding="utf-8")
            except Exception:
                continue

            changed = False
            # Docstring release header (common)
            raw2 = re.sub(
                r"(?m)^(Release:\s*)v\d+\.\d+\.\d+\s*\(\d{4}-\d{2}-\d{2}(?:\.\d+)?\)\s*$",
                rf"\1{version} ({date_yyyy_mm_dd})",
                raw,
            )
            if raw2 != raw:
                raw = raw2
                changed = True

            # app.py top comment header (uses build id)
            if p.name == "app.py" and build_id:
                raw2 = re.sub(
                    r"(?m)^(#\s*Release:\s*)v\d+\.\d+\.\d+\s*\([0-9\-]+\.[0-9]+\)\s*$",
                    rf"\1{version} ({build_id})",
                    raw,
                )
                if raw2 != raw:
                    raw = raw2
                    changed = True

            if changed:
                try:
                    p.write_text(raw, encoding="utf-8")
                except Exception:
                    pass
    except Exception:
        # Best-effort only; never crash bump.
        return

def assemble_handbook(
    out_path: str | None = None,
    protocol_version: str | None = None,
    devroom_version: str | None = None,
    patch_notes_filename: str | None = None,
) -> str:
    """Generate a consolidated handbook markdown.

    Notes
    -----
    - Canonical docs remain the source of truth; this is a compiled convenience artifact.
    - Uses artifact filenames from the registry so it stays version-aware.
    """
    root = _repo_root()
    v = (protocol_version or PROTOCOL_VERSION).strip()
    _ = (devroom_version or DEVROOM_VERSION).strip()
    artifacts = artifact_filenames(v)

    if devroom_version:
        artifacts["customgpt_devroom"] = f"St0ckOS_CustomGPT_Instructions_{devroom_version}_DevRoom.md"

    patch_notes = patch_notes_filename or artifacts.get("patch_notes")
    order = [
        artifacts.get("manifest"),
        artifacts.get("workflow"),
        artifacts.get("protocol"),
        artifacts.get("templates"),
        artifacts.get("schema_map"),
        artifacts.get("architecture_map"),
        artifacts.get("decision_log"),
        patch_notes,
        artifacts.get("customgpt"),
        artifacts.get("customgpt_devroom"),
    ]
    order = [x for x in order if x]

    def _title(md: str, fallback: str) -> str:
        for line in md.splitlines():
            if line.startswith("#"):
                return line.lstrip("#").strip()
        return fallback

    toc: List[str] = []
    sections: List[str] = []
    for fname in order:
        p = root / fname
        if not p.exists():
            continue
        raw = p.read_text(encoding="utf-8").strip()
        title = _title(raw, fname)
        anchor = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        toc.append(f"- [{title}](#{anchor})  *(source: `{fname}`)*")

        # Demote H1 → H2 inside handbook
        lines = raw.splitlines()
        if lines and lines[0].startswith("# "):
            lines[0] = "## " + lines[0][2:]
        compiled = "\n".join(lines).strip()

        sections.append(
            f"\n\n---\n\n### {title}\n\n> Source: `{fname}`\n\n{compiled}"
        )

    handbook = (
        f"# St0ckOS Handbook ({v})\n\n"
        f"**Release:** {v} ({datetime.utcnow().strftime('%Y-%m-%d')})\n\n"
        "This is a **compiled, all-in-one** view generated from the canonical St0ckOS markdown artifacts.\n"
        "Canonical files remain the source of truth; this file exists to reduce management overhead.\n\n"
        "## Table of contents\n"
        + "\n".join(toc)
        + "".join(sections)
        + "\n"
    )

    if out_path:
        out_file = (root / out_path).resolve()
    else:
        out_file = root / f"St0ckOS_Handbook_{v}.md"
    out_file.write_text(handbook, encoding="utf-8")
    return handbook


def generate_release_report(out_path: str | None = None) -> str:
    root = _repo_root()
    artifacts = artifact_filenames()

    lines: list[str] = []
    lines.append(f"# St0ckOS Release Report — {PROTOCOL_VERSION} ({COCKPIT_VERSION})")
    lines.append("")
    lines.append(f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
    lines.append("")

    lines.append("## Versions")
    lines.append(f"- Protocol: **{PROTOCOL_VERSION}**")
    lines.append(f"- Cockpit build: **{COCKPIT_VERSION}**")
    lines.append("")

    lines.append("## Artifact inventory")
    for key, fname in artifacts.items():
        p = root / fname
        lines.append(f"- {key}: `{fname}` — {'OK' if p.exists() else '**MISSING**'}")
    lines.append("")

    # Workbook templates (Sandbox + Production)
    wb_files = [
        artifacts.get("workbook", f"T1-Workbook-Sandbox-{PROTOCOL_VERSION}.xlsx"),
        artifacts.get("workbook_production", f"T1-Workbook-Production-{PROTOCOL_VERSION}.xlsx"),
    ]

    lines.append("## Workbook Config header")
    any_wb = False
    for wb_name in [x for x in wb_files if x]:
        wb_path = root / wb_name
        if not wb_path.exists():
            lines.append(f"- File: `{wb_name}` — **MISSING**")
            continue
        any_wb = True
        wb_v, wb_b = _read_workbook_versions(wb_path)
        lines.append(f"- File: `{wb_path.name}`")
        lines.append(f"  - Config!{WORKBOOK_CONFIG.version_cell}: `{wb_v}`")
        lines.append(f"  - Config!{WORKBOOK_CONFIG.build_cell}: `{wb_b}`")
    if not any_wb:
        lines.append("- No workbook templates present in bundle.")
    lines.append("")

    lines.append("## QA Consistency")
    try:
        cap = io.StringIO()
        with contextlib.redirect_stdout(cap):
            code = qa_consistency.run()
        qa_out = cap.getvalue().strip()
        lines.append(f"- Exit code: `{code}`")
        lines.append("")
        lines.append("```text")
        lines.append(qa_out)
        lines.append("```")
    except Exception as e:
        lines.append(f"QA run failed: {e}")

    report = "\n".join(lines)

    if out_path:
        out_file = (root / out_path).resolve()
        out_file.write_text(report, encoding="utf-8")

    return report


def bump(
    version: str,
    date_yyyy_mm_dd: str | None = None,
    build: str | None = None,
    *,
    edit_headers: bool = True,
    sync_workbook: bool = True,
    make_handbook: bool = True,
    devroom_version: str | None = None,
) -> None:
    """Bump protocol version across filenames + (optionally) headers + workbook config."""
    root = _repo_root()

    current = PROTOCOL_VERSION
    old = artifact_filenames(current)
    new = artifact_filenames(version)

    current_devroom = DEVROOM_VERSION
    if devroom_version:
        devroom_version = str(devroom_version).strip()
    # Override DevRoom artifact naming when requested (DevRoom is versioned independently)
    if devroom_version and devroom_version != current_devroom:
        old['customgpt_devroom'] = f"St0ckOS_CustomGPT_Instructions_{current_devroom}_DevRoom.md"
        new['customgpt_devroom'] = f"St0ckOS_CustomGPT_Instructions_{devroom_version}_DevRoom.md"

    rel_date = date_yyyy_mm_dd or datetime.utcnow().strftime("%Y-%m-%d")
    build_id = build or COCKPIT_VERSION

    print(f"Bumping artifacts: {current} → {version} (root={root})")

    # 1) Rename versioned artifacts
    for key, old_name in old.items():
        new_name = new.get(key)
        if not new_name or old_name == new_name:
            continue

        src = root / old_name
        dst = root / new_name

        if not src.exists():
            continue
        if dst.exists():
            continue  # don't overwrite

        try:
            os.rename(src, dst)
            print(f"  renamed [{key}] {src.name} → {dst.name}")
        except Exception as e:
            print(f"  failed  [{key}] {src.name} → {dst.name}: {e}")

    # 2) Sync markdown headers (best-effort)
    if edit_headers:
        # Use the already-computed `new` mapping so DevRoom overrides (if any) apply.
        for key, fname in new.items():
            if not isinstance(fname, str) or (not fname.endswith(".md")):
                continue
            p = root / fname
            if p.exists():
                _update_doc_header(
                    p,
                    version=version,
                    date_yyyy_mm_dd=rel_date,
                    build_id=build_id,
                    devroom_version=devroom_version,
                )

    # 3) Sync workbook config (Config!B10/B11)
    if sync_workbook:
        # Keep both Sandbox + Production workbook templates aligned to the bundle version.
        arts = artifact_filenames(version)
        wb_names = [
            arts.get("workbook", f"T1-Workbook-Sandbox-{version}.xlsx"),
            arts.get("workbook_production", f"T1-Workbook-Production-{version}.xlsx"),
        ]

        seen = set()
        for wb_name in [x for x in wb_names if x]:
            if wb_name in seen:
                continue
            seen.add(wb_name)

            wb_path = root / wb_name
            ok = _write_workbook_versions(wb_path, version=version, build=build_id)
            if ok:
                print(
                    f"  workbook Config synced: {wb_name} "
                    f"({WORKBOOK_CONFIG.version_cell}/{WORKBOOK_CONFIG.build_cell})"
                )
            else:
                print(f"  workbook Config sync skipped/failed: {wb_name} (file not found or patch failed)")

    # 4) Sync in-code constants (best-effort)
    _update_python_versions(root, version=version, build=build_id, devroom_version=devroom_version)

    # 4b) Sync python docstring release headers (best-effort; anti-drift)
    _update_python_release_headers(root, version=version, date_yyyy_mm_dd=rel_date, build_id=build_id)

    # 5) Optional: generate handbook
    if make_handbook:
        try:
            assemble_handbook(out_path=None, protocol_version=version)
            print("  handbook generated")
        except Exception:
            print("  handbook generation skipped/failed")




def build_bundle_zip(
    out_path: str | None = None,
    *,
    protocol_version: str | None = None,
    devroom_version: str | None = None,
    codename: str | None = None,
) -> str:
    """Create a clean, allowlisted release zip (prevents stray artifacts).

    Motivation
    ----------
    Manual zipping during iteration has repeatedly caused "archive noise":
    - stray *_TEST.xlsx workbooks
    - legacy v5.x handbook artifacts
    - duplicate patchnotes files

    This builder uses the registry allowlist + the python package directory only.
    """
    root = _repo_root()
    v = (protocol_version or PROTOCOL_VERSION).strip()
    dv = (devroom_version or DEVROOM_VERSION).strip()
    artifacts = artifact_filenames(v)

    # When DevRoom is bumped independently, allow the caller to override the filename.
    if devroom_version:
        artifacts["customgpt_devroom"] = f"St0ckOS_CustomGPT_Instructions_{dv}_DevRoom.md"

    # Canonical top-level files (non-sensitive)
    top_level = [
        "app.py",
        "requirements.txt",
        "stockos_cockpit.bat",
        "accounts.example.json",
    ]

    allow: set[str] = set()
    for f in top_level:
        allow.add(f)

    for _, fname in artifacts.items():
        if fname:
            allow.add(str(fname))

    # Ensure both workbook templates are included even if registry keys are missing.
    allow.add(artifacts.get("workbook", f"T1-Workbook-Sandbox-{v}.xlsx"))
    allow.add(artifacts.get("workbook_production", f"T1-Workbook-Production-{v}.xlsx"))

    # Output name
    if out_path:
        out_file = (root / out_path).resolve()
    else:
        tag = f"_BUNDLE_{str(codename).strip().upper()}" if codename else "_BUNDLE"
        out_file = (root / f"St0ckOS_{v}{tag}.zip").resolve()

    # Build zip
    import zipfile

    def _should_skip(p: Path) -> bool:
        parts = set(p.parts)
        if "__pycache__" in parts:
            return True
        if p.suffix.lower() in {".pyc", ".pyo"}:
            return True
        if p.name.startswith(".DS_Store") or p.name.startswith("._"):
            return True
        return False

    with zipfile.ZipFile(out_file, "w", compression=zipfile.ZIP_DEFLATED) as z:
        # 1) Top-level allowlisted artifacts
        for name in sorted(allow):
            p = root / name
            if not p.exists() or p.is_dir():
                continue
            if _should_skip(p):
                continue
            z.write(p, arcname=p.relative_to(root))

        # 2) Python package (required to run)
        pkg = root / "stockos_cockpit"
        if pkg.exists() and pkg.is_dir():
            for p in pkg.rglob("*"):
                if not p.is_file():
                    continue
                if _should_skip(p):
                    continue
                z.write(p, arcname=p.relative_to(root))

    return str(out_file)

def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")

    p_bump = sub.add_parser("bump")
    p_bump.add_argument("version")
    p_bump.add_argument("--date", default=None, help="Release date (YYYY-MM-DD) used for doc headers.")
    p_bump.add_argument("--build", default=None, help="Build identifier for workbook Config!B11.")
    p_bump.add_argument("--devroom", default=None, help="Also bump DevRoom version (vX.Y.Z) and rename the DevRoom instruction doc.")
    p_bump.add_argument("--no-edit", action="store_true", help="Do not edit markdown headers.")
    p_bump.add_argument("--no-workbook", action="store_true", help="Do not sync workbook Config cells.")
    p_bump.add_argument("--no-handbook", action="store_true", help="Do not generate handbook.")

    p_asm = sub.add_parser("assemble-handbook")
    p_asm.add_argument("--out", default=None, help="Write handbook to this path (relative to bundle root).")

    p_report = sub.add_parser("report")
    p_report.add_argument("--out", default=None, help="Write report to this path (relative to bundle root).")

    p_bundle = sub.add_parser("bundle")
    p_bundle.add_argument("--out", default=None, help="Write the zip to this path (relative to bundle root).")
    p_bundle.add_argument("--codename", default=None, help="Optional codename appended to default filename.")
    p_bundle.add_argument("--version", default=None, help="Protocol version to bundle (default: current constants).")
    p_bundle.add_argument("--devroom", default=None, help="DevRoom version override for filename (optional).")

    args = ap.parse_args()
    if args.cmd == "bump":
        bump(
            args.version,
            date_yyyy_mm_dd=args.date,
            build=args.build,
            edit_headers=not args.no_edit,
            sync_workbook=not args.no_workbook,
            make_handbook=not args.no_handbook,
            devroom_version=args.devroom,
        )
    elif args.cmd == "assemble-handbook":
        txt = assemble_handbook(out_path=args.out)
        print(f"Wrote handbook (chars={len(txt)}).")
    elif args.cmd == "report":
        rep = generate_release_report(args.out)
        print(rep)
    elif args.cmd == "bundle":
        out = build_bundle_zip(out_path=args.out, protocol_version=args.version, devroom_version=args.devroom, codename=args.codename)
        print(f"Wrote bundle: {out}")
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
