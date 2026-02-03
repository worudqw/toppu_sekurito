"""St0ckOS — Consistency / QA checks (non-runtime).

Release: v10.0.1 (2026-02-03)
Purpose:
- Provide a fast, operator-safe verification that version metadata + artifact references
  are consistent across the distributed bundle.

Non-goals:
- This module is NOT imported by the cockpit runtime.
- This module does NOT validate market logic or execution decisions.
"""

from __future__ import annotations

import os
import sys
sys.dont_write_bytecode = True  # prevent __pycache__ during QA run
import re
import sys

# Avoid writing __pycache__/.pyc when running QA checks.
sys.dont_write_bytecode = True
from dataclasses import dataclass
from typing import List, Optional

import glob
import py_compile
import zipfile
from pathlib import Path

import pandas as pd

try:
    import openpyxl  # type: ignore
except Exception:  # pragma: no cover
    openpyxl = None

from .constants import PROTOCOL_VERSION, COCKPIT_VERSION, TRADING_OS_TEMPLATE_VERSION, DEVROOM_VERSION
from .registry import artifact_filenames


@dataclass
class CheckResult:
    ok: bool
    name: str
    detail: str = ""


def _repo_root() -> str:
    # stockos_cockpit/qa_consistency.py → repo root is parent of package folder
    return os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))

def _clean_bytecode(root: str) -> None:
    """Remove __pycache__/ and *.pyc to keep packaging checks deterministic."""
    for dirpath, dirnames, filenames in os.walk(root):
        # Remove __pycache__ directories
        for d in list(dirnames):
            if d == "__pycache__":
                try:
                    import shutil
                    shutil.rmtree(os.path.join(dirpath, d), ignore_errors=True)
                except Exception:
                    pass

        # Remove stray bytecode files
        for fn in filenames:
            if fn.endswith(".pyc"):
                try:
                    os.remove(os.path.join(dirpath, fn))
                except Exception:
                    pass



def _read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _check_file_exists(rel_path: str) -> CheckResult:
    root = Path(_repo_root())
    _clean_bytecode(root)
    p = os.path.join(root, rel_path)
    if os.path.exists(p):
        return CheckResult(True, f"Exists: {rel_path}")
    return CheckResult(False, f"Missing: {rel_path}", f"Expected at: {p}")


def _check_app_fallback_versions() -> CheckResult:
    root = Path(_repo_root())
    _clean_bytecode(root)
    app_path = os.path.join(root, "app.py")
    if not os.path.exists(app_path):
        return CheckResult(False, "app.py present", "app.py not found at repo root")
    txt = _read_text(app_path)

    # We do NOT import app.py (Streamlit side effects). We only ensure the fallback constants match package constants.
    m_v = re.search(r'PROTOCOL_VERSION\s*=\s*"([^"]+)"', txt)
    m_c = re.search(r'COCKPIT_VERSION\s*=\s*"([^"]+)"', txt)
    if not m_v or not m_c:
        return CheckResult(False, "app.py fallback constants", "Could not locate PROTOCOL_VERSION/COCKPIT_VERSION assignments")

    # app.py contains multiple mentions (import + fallback). We compare only the literal assignments found (first match).
    app_proto = m_v.group(1).strip()
    app_cockpit = m_c.group(1).strip()

    if app_proto != PROTOCOL_VERSION or app_cockpit != COCKPIT_VERSION:
        return CheckResult(
            False,
            "Version consistency: app.py ↔ package constants",
            f"app.py PROTOCOL_VERSION={app_proto}, COCKPIT_VERSION={app_cockpit} but package has "
            f"PROTOCOL_VERSION={PROTOCOL_VERSION}, COCKPIT_VERSION={COCKPIT_VERSION}",
        )
    return CheckResult(True, "Version consistency: app.py ↔ package constants", f"{PROTOCOL_VERSION} / {COCKPIT_VERSION}")


def _check_docs_versions() -> List[CheckResult]:
    root = Path(_repo_root())
    _clean_bytecode(root)
    v = re.escape(PROTOCOL_VERSION)
    artifacts = artifact_filenames()
    expected = [
        (artifacts.get('protocol', f"St0ckOS_Protocol_{PROTOCOL_VERSION}.md"), rf"Version:\s*{v}"),
        (artifacts.get('templates', f"St0ckOS_Command_Templates_{PROTOCOL_VERSION}.md"), rf"\*\*Release:\*\*\s*{v}"),
        (artifacts.get('workflow', f"St0ckOS_Workflow_Overview_{PROTOCOL_VERSION}.md"), rf"\*\*Release:\*\*\s*{v}"),
        (artifacts.get('manifest', f"St0ckOS_Manifest_{PROTOCOL_VERSION}.md"), rf"\*\*Release:\*\*\s*{v}"),
        (artifacts.get('customgpt', f"St0ckOS_CustomGPT_Instructions_{PROTOCOL_VERSION}_St0ckOS.md"), v),
        (artifacts.get('architecture_map', f"St0ckOS_Architecture_Map_{PROTOCOL_VERSION}.md"), rf"\*\*Release:\*\*\s*{v}"),
        (artifacts.get('schema_map', f"St0ckOS_Schema_Map_{PROTOCOL_VERSION}.md"), rf"\*\*Release:\*\*\s*{v}"),
        (artifacts.get('handbook', f"St0ckOS_Handbook_{PROTOCOL_VERSION}.md"), rf"\*\*Release:\*\*\s*{v}"),
        (artifacts.get('emergency_handbook_md', f"St0ckOS_Emergency_Handbook_{PROTOCOL_VERSION}.md"), rf"St0ckOS\s+v?{v}"),
        (artifacts.get('decision_log', f"St0ckOS_Decision_Log_{PROTOCOL_VERSION}.md"), rf"\*\*Release:\*\*\s*{v}"),
        (artifacts.get('qa_nextsteps', f"QA_Engineering_NextSteps_{PROTOCOL_VERSION}.md"), rf"\*\*Release:\*\*\s*{v}"),
        (artifacts.get('innovation_nextsteps', f"Innovation_Engineering_NextSteps_{PROTOCOL_VERSION}.md"), rf"\*\*Release:\*\*\s*{v}"),
        (artifacts.get('patch_notes', 'St0ckOS_PatchNotes_2026-01-27.md'), v),
    ]

    # DevRoom docs are versioned independently (DEVROOM_VERSION) but shipped in the same bundle.
    dv = re.escape(DEVROOM_VERSION)
    devroom_fname = artifacts.get('customgpt_devroom', '')
    if devroom_fname:
        expected.append((devroom_fname, dv))

    out: List[CheckResult] = []
    for fname, pat in expected:
        p = os.path.join(root, fname)
        if not os.path.exists(p):
            out.append(CheckResult(False, f"Doc exists: {fname}", "Missing"))
            continue
        txt = _read_text(p)
        if re.search(pat, txt, flags=re.IGNORECASE | re.MULTILINE):
            out.append(CheckResult(True, f"Doc version ok: {fname}"))
        else:
            out.append(CheckResult(False, f"Doc version ok: {fname}", f"Pattern not found: {pat}"))
    return out

def _check_customgpt_char_budget(limit: int = 8000, warn_at: int = 7900) -> List[CheckResult]:
    """Ensure Custom GPT instruction blocks fit the configurator character budget.

    The Custom GPT configurator has a hard limit (~8,000 characters) per instruction block.
    If we exceed it, the operator can't paste the file without manual trimming (drift risk).
    """
    root = Path(_repo_root())
    artifacts = artifact_filenames()

    # These are the copy/paste instruction artifacts
    candidates: List[str] = []
    if artifacts.get("customgpt"):
        candidates.append(artifacts["customgpt"])
    if artifacts.get("customgpt_devroom"):
        candidates.append(artifacts["customgpt_devroom"])

    out: List[CheckResult] = []
    for fname in candidates:
        p = os.path.join(root, fname)
        if not os.path.exists(p):
            out.append(CheckResult(False, f"CustomGPT instructions exist: {fname}", "Missing"))
            continue

        n = len(_read_text(p))
        if n > limit:
            out.append(
                CheckResult(
                    False,
                    f"CustomGPT char limit: {fname}",
                    f"{n} chars > {limit}. Trim required (configurator hard limit).",
                )
            )
        elif n > warn_at:
            out.append(CheckResult(True, f"⚠️ CustomGPT char budget: {fname}", f"{n} chars (warn>{warn_at})."))
        else:
            out.append(CheckResult(True, f"CustomGPT char budget: {fname}", f"{n} chars ≤ {limit}."))
    return out






def _check_manifest_artifact_version_refs() -> CheckResult:
    """Warn when the Manifest references older artifact versions.

    Why this matters
    ----------------
    The Manifest is the operator's map of what's inside the bundle. If it references
    older versioned filenames, that's usually drift (or a copy/paste artifact).

    This is a *warning* (non-failing) lint: we return ok=True but include detail when found.
    """
    try:
        root = Path(_repo_root())
        artifacts = artifact_filenames()
        mf = artifacts.get("manifest", f"St0ckOS_Manifest_{PROTOCOL_VERSION}.md")
        p = os.path.join(root, mf)
        if not os.path.exists(p):
            return CheckResult(False, "Manifest version refs", f"Missing manifest: {mf}")

        txt = _read_text(p)
        refs = re.findall(r"`([^`]+)`", txt or "")
        bad = []
        for r in refs:
            vers = re.findall(r"\bv\d+\.\d+\.\d+\b", r)
            if not vers:
                continue

            expected = DEVROOM_VERSION if ("DevRoom" in r or "_DevRoom" in r) else PROTOCOL_VERSION
            # If a versioned reference exists, it should include the expected version.
            if expected not in vers:
                bad.append(f"{r}  (found={sorted(set(vers))} expected={expected})")

        if bad:
            detail = "Manifest contains versioned references that do not match current versions:\n- " + "\n- ".join(bad[:25])
            if len(bad) > 25:
                detail += f"\n... (+{len(bad)-25} more)"
            return CheckResult(True, "⚠️ Manifest version refs (warn)", detail)

        return CheckResult(True, "Manifest version refs", "")
    except Exception as e:
        # Warnings should never crash QA; treat as ok with detail.
        return CheckResult(True, "⚠️ Manifest version refs (warn)", f"Failed to lint manifest refs: {e}")


def _check_pointer_docs_backticked_versioned_refs() -> CheckResult:
    """Fail-fast: pointer docs should not contain versioned filenames inside backticks.

    Why this matters
    ----------------
    The Workflow Overview + Architecture Map are *pointer docs* embedded into the
    Handbook and frequently copy/pasted. Versioned filenames inside backticks are a
    common drift vector because they survive protocol bumps and create operator confusion.

    Scope / false-positive guard
    ----------------------------
    - We scan ONLY content inside backticks.
    - We flag ONLY filename-shaped tokens:
      - St0ckOS_*_vX.Y.Z.md
      - T1-Workbook-*-vX.Y.Z.xlsx
    """
    try:
        root = Path(_repo_root())
        artifacts = artifact_filenames()

        targets = [
            artifacts.get("workflow", f"St0ckOS_Workflow_Overview_{PROTOCOL_VERSION}.md"),
            artifacts.get("architecture_map", f"St0ckOS_Architecture_Map_{PROTOCOL_VERSION}.md"),
        ]

        md_pat = re.compile(r"St0ckOS_[A-Za-z0-9_]+_v\d+\.\d+\.\d+\.md")
        wb_pat = re.compile(r"T1-Workbook-[A-Za-z0-9_-]+-v\d+\.\d+\.\d+\.xlsx")

        bad: List[str] = []
        for fname in targets:
            p = (root / fname).resolve()
            if not p.exists():
                bad.append(f"Missing pointer doc: {fname}")
                continue

            txt = _read_text(str(p)) or ""
            for seg in re.findall(r"`([^`]+)`", txt):
                for hit in md_pat.findall(seg):
                    bad.append(f"{fname}: `{hit}`")
                for hit in wb_pat.findall(seg):
                    bad.append(f"{fname}: `{hit}`")

        if bad:
            detail = "\n".join(bad[:40])
            if len(bad) > 40:
                detail += f"\n... (+{len(bad)-40} more)"
            return CheckResult(False, "Pointer docs: no versioned backticked filenames", detail)

        return CheckResult(True, "Pointer docs: no versioned backticked filenames", "")
    except Exception as e:
        return CheckResult(False, "Pointer docs: no versioned backticked filenames", str(e))



def _check_no_versioned_decision_log_refs() -> List[CheckResult]:
    """Fail-fast: prevent hardcoded versioned Decision Log filenames in operator templates.

    Scope (narrow; deterministic)
    ----------------------------
    We only scan:
    - Bundle-root `St0ckOS_Command_Templates_*.md`
    - `stockos_cockpit/pings.py`

    We flag only this exact token pattern:
    - `St0ckOS_Decision_Log_vX.Y.Z.md`

    Rationale
    ---------
    The Decision Log filename is versioned at release time. Templates should point operators to
    the Manifest/Registry for the current filename instead of hardcoding a stale one.
    """
    try:
        root = Path(_repo_root())
        _clean_bytecode(root)

        pat = re.compile(r"St0ckOS_Decision_Log_v\d+\.\d+\.\d+\.md")

        out: List[CheckResult] = []

        # 1) Command Templates markdown(s)
        tmpl_files = sorted(root.glob("St0ckOS_Command_Templates_*.md"))
        if not tmpl_files:
            out.append(CheckResult(False, "Decision Log refs: templates versionless", "No St0ckOS_Command_Templates_*.md found"))
        else:
            bad: List[str] = []
            for p in tmpl_files:
                txt = _read_text(str(p)) or ""
                hits = sorted(set(pat.findall(txt)))
                if hits:
                    bad.append(f"{p.name}: {', '.join(hits)}")
            if bad:
                out.append(CheckResult(False, "Decision Log refs: templates versionless", "\n".join(bad)))
            else:
                out.append(CheckResult(True, "Decision Log refs: templates versionless", ""))

        # 2) stockos_cockpit/pings.py (Weekend Review prompt lives here)
        pings_py = (root / "stockos_cockpit" / "pings.py").resolve()
        if not pings_py.exists():
            out.append(CheckResult(False, "Decision Log refs: pings.py versionless", f"Missing: {pings_py}"))
        else:
            txt = _read_text(str(pings_py)) or ""
            hits = sorted(set(pat.findall(txt)))
            if hits:
                out.append(CheckResult(False, "Decision Log refs: pings.py versionless", ", ".join(hits)))
            else:
                out.append(CheckResult(True, "Decision Log refs: pings.py versionless", ""))

        return out
    except Exception as e:
        return [CheckResult(False, "Decision Log refs: templates/pings versionless", str(e))]

def _check_stale_embedded_protocol_refs() -> List[CheckResult]:
    """Fail-fast: stale embedded protocol refs that survive header-only updates.

    Scope (tight; deterministic)
    ---------------------------
    - Core CustomGPT instructions: any `St0ckOS_Protocol_vX.Y.Z.md` tokens must match PROTOCOL_VERSION.
    - DevRoom CustomGPT instructions:
      - `(current: vX.Y.Z)` marker must match PROTOCOL_VERSION.
      - any `St0ckOS_*_vX.Y.Z*` tokens (excluding `_DevRoom.md`) must match PROTOCOL_VERSION.
    - Command Templates + Protocol: any `TRADING OS vX.Y.Z` tags must match TRADING_OS_TEMPLATE_VERSION.
    """
    root = Path(_repo_root())
    artifacts = artifact_filenames()

    out: List[CheckResult] = []

    def _load(rel_path: str) -> Optional[str]:
        p = (root / rel_path).resolve()
        if not p.exists():
            out.append(CheckResult(False, f"Embedded refs: doc exists: {rel_path}", "Missing"))
            return None
        try:
            return _read_text(str(p))
        except Exception as e:
            out.append(CheckResult(False, f"Embedded refs: read {rel_path}", f"Read failed: {e}"))
            return None

    # --- Core CustomGPT instructions: protocol filename refs ---
    core_fname = artifacts.get("customgpt", f"St0ckOS_CustomGPT_Instructions_{PROTOCOL_VERSION}_St0ckOS.md")
    core_txt = _load(core_fname)
    if core_txt is not None:
        toks = re.findall(r"St0ckOS_Protocol_v\d+\.\d+\.\d+\.md", core_txt)
        bad = []
        for t in toks:
            m = re.search(r"v\d+\.\d+\.\d+", t)
            if m and m.group(0) != PROTOCOL_VERSION:
                bad.append(t)
        if bad:
            sample = ", ".join(sorted(set(bad))[:12])
            out.append(
                CheckResult(
                    False,
                    "Embedded refs: core instructions protocol filename matches PROTOCOL_VERSION",
                    f"Found: {sample} | expected: {PROTOCOL_VERSION}",
                )
            )
        else:
            out.append(
                CheckResult(True, "Embedded refs: core instructions protocol filename matches PROTOCOL_VERSION", "")
            )

    # --- DevRoom CustomGPT instructions: current marker + protocol artifact tokens ---
    devroom_fname = artifacts.get("customgpt_devroom", f"St0ckOS_CustomGPT_Instructions_{DEVROOM_VERSION}_DevRoom.md")
    devroom_txt = _load(devroom_fname)
    if devroom_txt is not None:
        # (current: vX.Y.Z) marker
        cur_hits = re.findall(r"\(current:\s*(v\d+\.\d+\.\d+)\)", devroom_txt, flags=re.IGNORECASE)
        if not cur_hits:
            out.append(
                CheckResult(False, "Embedded refs: DevRoom '(current: vX.Y.Z)' marker present", "Marker not found")
            )
        else:
            bad_cur = sorted({h for h in cur_hits if h != PROTOCOL_VERSION})
            if bad_cur:
                out.append(
                    CheckResult(
                        False,
                        "Embedded refs: DevRoom '(current: ...)' matches PROTOCOL_VERSION",
                        f"Found: {bad_cur} | expected: {PROTOCOL_VERSION}",
                    )
                )
            else:
                out.append(CheckResult(True, "Embedded refs: DevRoom '(current: ...)' matches PROTOCOL_VERSION", ""))

        # Versioned protocol artifact filename refs (excluding the DevRoom instruction file itself).
        file_toks = re.findall(r"St0ckOS_[A-Za-z0-9_]+_v\d+\.\d+\.\d+[^`\s]*", devroom_txt)
        prot_toks = [t for t in file_toks if ("DevRoom" not in t and "_DevRoom" not in t)]
        bad = []
        for t in prot_toks:
            m = re.search(r"v\d+\.\d+\.\d+", t)
            if m and m.group(0) != PROTOCOL_VERSION:
                bad.append(t)
        if bad:
            sample = ", ".join(sorted(set(bad))[:12])
            out.append(
                CheckResult(
                    False,
                    "Embedded refs: DevRoom protocol artifact filenames match PROTOCOL_VERSION",
                    f"Found: {sample} | expected: {PROTOCOL_VERSION}",
                )
            )
        else:
            out.append(CheckResult(True, "Embedded refs: DevRoom protocol artifact filenames match PROTOCOL_VERSION", ""))

    # --- TRADING OS template tags (Command Templates + Protocol) ---
    for key, label in [("templates", "Command Templates"), ("protocol", "Protocol")]:
        fname = artifacts.get(key)
        if not fname:
            continue
        txt = _load(fname)
        if txt is None:
            continue
        tags = re.findall(r"TRADING OS v\d+\.\d+\.\d+", txt)
        bad = []
        for t in tags:
            m = re.search(r"v\d+\.\d+\.\d+", t)
            if m and m.group(0) != TRADING_OS_TEMPLATE_VERSION:
                bad.append(t)
        if bad:
            sample = ", ".join(sorted(set(bad))[:12])
            out.append(
                CheckResult(
                    False,
                    f"Embedded refs: {label} TRADING OS tags match TRADING_OS_TEMPLATE_VERSION",
                    f"Found: {sample} | expected: {TRADING_OS_TEMPLATE_VERSION}",
                )
            )
        else:
            out.append(
                CheckResult(True, f"Embedded refs: {label} TRADING OS tags match TRADING_OS_TEMPLATE_VERSION", "")
            )

    return out
def _check_workbooks_version() -> List[CheckResult]:
    """Verify workbook Config version/build for all shipped workbook templates."""
    if openpyxl is None:
        return [CheckResult(False, "Workbook version (openpyxl available)", "openpyxl not installed")]

    root = Path(_repo_root())
    _clean_bytecode(root)
    artifacts = artifact_filenames()

    wb_items = [
        ("Workbook (Sandbox)", artifacts.get("workbook", f"T1-Workbook-Sandbox-{PROTOCOL_VERSION}.xlsx")),
        ("Workbook (Production)", artifacts.get("workbook_production", f"T1-Workbook-Production-{PROTOCOL_VERSION}.xlsx")),
    ]

    out: List[CheckResult] = []
    for label, fname in wb_items:
        wb_path = os.path.join(root, fname)
        if not os.path.exists(wb_path):
            out.append(CheckResult(False, f"{label} exists", f"{fname} not found"))
            continue

        try:
            wb = openpyxl.load_workbook(wb_path, data_only=True)
        except Exception as e:
            out.append(CheckResult(False, f"{label} readable", f"openpyxl failed: {e}"))
            continue

        if "Config" not in wb.sheetnames:
            out.append(CheckResult(False, f"{label} Config sheet", "Config sheet missing"))
            continue

        ws = wb["Config"]
        v = ws["B10"].value
        b = ws["B11"].value

        if str(v).strip() != PROTOCOL_VERSION:
            out.append(CheckResult(False, f"{label} WorkbookVersion matches PROTOCOL_VERSION", f"Config!B10={v} vs {PROTOCOL_VERSION}"))
            continue

        # Build is informational; ensure it is non-empty
        if b is None or str(b).strip() == "":
            out.append(CheckResult(False, f"{label} WorkbookBuild present", "Config!B11 is blank"))
            continue

        out.append(CheckResult(True, f"{label} version/build ok", f"{v} / {b}"))

    return out





def _check_workbooks_latestweek_sync() -> List[CheckResult]:
    """Verify Config LatestWeek matches the highest Week # tab (prevents gate/UI drift)."""
    if openpyxl is None:
        return [CheckResult(False, "Workbook LatestWeek sync (openpyxl available)", "openpyxl not installed")]

    from .utils import max_week_number

    root = Path(_repo_root())
    artifacts = artifact_filenames()
    wb_items = [
        ("Workbook (Sandbox)", artifacts.get("workbook", f"T1-Workbook-Sandbox-{PROTOCOL_VERSION}.xlsx")),
        ("Workbook (Production)", artifacts.get("workbook_production", f"T1-Workbook-Production-{PROTOCOL_VERSION}.xlsx")),
    ]

    out: List[CheckResult] = []
    for label, fn in wb_items:
        xlsx_path = (root / fn).resolve()
        if not xlsx_path.exists():
            out.append(CheckResult(False, label + " LatestWeek sync", f"Missing workbook: {xlsx_path}"))
            continue
        try:
            wb = openpyxl.load_workbook(xlsx_path, data_only=True)
            max_wk = max_week_number(list(getattr(wb, "sheetnames", []) or []))
            latest_wk = None
            if "Config" in wb.sheetnames:
                ws = wb["Config"]
                for rr in range(1, ws.max_row + 1):
                    p = ws.cell(rr, 1).value
                    if str(p).strip() == "LatestWeek":
                        latest_wk = int(float(ws.cell(rr, 2).value or 0))
                        break
            if max_wk >= 0 and (latest_wk is not None) and latest_wk != max_wk:
                out.append(
                    CheckResult(
                        False,
                        label + " LatestWeek sync",
                        f"Config LatestWeek={latest_wk} but highest Week tab is Week {max_wk}.",
                    )
                )
            else:
                out.append(CheckResult(True, label + " LatestWeek sync", "OK"))
        except Exception as e:
            out.append(CheckResult(False, label + " LatestWeek sync", f"Failed: {type(e).__name__}: {e}"))
    return out



def _check_workbooks_week_table_contract() -> List[CheckResult]:
    """Verify Week-tab trade table headers include level persistence columns + Restricted Picks header is findable.

    This is a deterministic *template* integrity gate.
    It prevents silent protocol drift where the cockpit expects Stop/TP columns but shipped workbooks omit them.

    Requirements (v6.4.1+ templates)
    -------------------------------
    - Week trade table header row contains: Stop, TP1, TP2, TimeStopDays
    - Each Week sheet has a 'Restricted Picks' header at either:
        - N2 (legacy) or
        - R2 (v6.4.1+ relocation)
    """
    if openpyxl is None:
        return [CheckResult(False, "Workbook Week-table contract (openpyxl available)", "openpyxl not installed")]

    from .workbook_io import find_trade_table_header
    from .utils import normalize_header, infer_week_number

    root = Path(_repo_root())
    artifacts = artifact_filenames()

    wb_items = [
        ("Workbook (Sandbox)", artifacts.get("workbook", f"T1-Workbook-Sandbox-{PROTOCOL_VERSION}.xlsx")),
        ("Workbook (Production)", artifacts.get("workbook_production", f"T1-Workbook-Production-{PROTOCOL_VERSION}.xlsx")),
    ]

    required_cols = {"stop", "tp1", "tp2", "timestopdays"}

    out: List[CheckResult] = []
    for label, fname in wb_items:
        wb_path = (root / fname).resolve()
        if not wb_path.exists():
            out.append(CheckResult(False, f"{label} Week-table contract", f"Missing workbook: {fname}"))
            continue

        try:
            wb = openpyxl.load_workbook(wb_path, data_only=True)
        except Exception as e:
            out.append(CheckResult(False, f"{label} Week-table contract", f"openpyxl failed: {e}"))
            continue

        week_sheets = [sh for sh in (wb.sheetnames or []) if infer_week_number(sh) >= 0]
        if not week_sheets:
            out.append(CheckResult(False, f"{label} Week-table contract", "No Week # sheets found"))
            continue

        missing_any: List[str] = []
        missing_rp: List[str] = []

        for sh in week_sheets:
            try:
                ws = wb[sh]
            except Exception:
                continue

            # Check required headers
            try:
                header_row = find_trade_table_header(ws)
                headers = []
                for c in range(1, min(60, ws.max_column) + 1):
                    v = ws.cell(row=header_row, column=c).value
                    if v is None or str(v).strip() == "":
                        # stop once the header table ends (after it started)
                        if headers:
                            break
                        continue
                    headers.append(normalize_header(v))
                have = set(headers)
                missing = sorted(required_cols - have)
                if missing:
                    missing_any.append(f"{sh}: missing {', '.join(missing)}")
            except Exception as e:
                missing_any.append(f"{sh}: failed header parse ({type(e).__name__}: {e})")            # Check Restricted Picks header contract (Audit P0)
            try:
                # Bounded scan for duplicates (keeps QA fast + deterministic)
                hits = []
                max_r = min(200, int(getattr(ws, "max_row", 0) or 0))
                max_c = min(30, int(getattr(ws, "max_column", 0) or 0))
                for rr in range(1, max_r + 1):
                    for cc in range(1, max_c + 1):
                        vv = ws.cell(row=rr, column=cc).value
                        if isinstance(vv, str) and normalize_header(vv) == "restricted picks":
                            hits.append((rr, cc))

                n2 = ws.cell(row=2, column=14).value  # N2 (legacy)
                r2 = ws.cell(row=2, column=18).value  # R2 (canonical)
                has_n2 = isinstance(n2, str) and normalize_header(n2) == "restricted picks"
                has_r2 = isinstance(r2, str) and normalize_header(r2) == "restricted picks"

                if not (has_n2 or has_r2):
                    missing_rp.append(f"{sh}: header not found at N2 or R2")
                else:
                    # No duplicate labels elsewhere (prevents parsing ambiguity)
                    if len(hits) != 1:
                        missing_rp.append(f"{sh}: duplicate 'Restricted Picks' labels found ({len(hits)})")

                    # Header must not be merged (operator-view drift guard)
                    coord = "R2" if has_r2 else "N2"
                    try:
                        for rng in (ws.merged_cells.ranges if hasattr(ws, "merged_cells") else []):
                            if coord in rng:
                                missing_rp.append(f"{sh}: Restricted Picks header cell {coord} is merged (must be unmerged)")
                                break
                    except Exception:
                        pass
            except Exception as e:
                missing_rp.append(f"{sh}: Restricted Picks check failed ({type(e).__name__}: {e})")

        if missing_any or missing_rp:
            detail = " | ".join((missing_any + missing_rp)[:12])
            out.append(CheckResult(False, f"{label} Week-table contract", detail))
        else:
            out.append(CheckResult(True, f"{label} Week-table contract", "OK"))

    return out


def _check_trigger_ping_optional_lines() -> CheckResult:
    """Deterministic ping snapshots: ensure optional watchlist metadata lines are omitted when absent."""
    try:
        from .pings import make_trigger_ping

        base_kwargs = dict(
            ticker="AAPL",
            triggered="TP1 HIT",
            account_mode="Sandbox",
            dashboard_mode="Single",
            time_mode="LOCAL",
            current_price=None,
            trigger_px=None,
            size="",
            context="",
            risk_posture="AUTO",
            preference="AUTO",
            latency_mode="AUTO",
            quote_scope="AUTO",
        )

        # Position alert context: tier + wl_priority absent -> lines should be omitted
        p1 = make_trigger_ping(tier=None, wl_priority=None, **base_kwargs)
        if "Tier:" in p1 or "WL Priority:" in p1:
            return CheckResult(False, "Ping snapshot: omit blank watchlist fields", f"Unexpected Tier/WL lines:\n{p1}")

        # Watchlist trigger context: tier + wl_priority present -> lines must exist
        p2 = make_trigger_ping(tier="H1", wl_priority=3, **base_kwargs)
        if ("Tier: H1" not in p2) or ("WL Priority: 3" not in p2):
            return CheckResult(False, "Ping snapshot: include watchlist fields when present", f"Missing Tier/WL lines:\n{p2}")

        # Optional numeric lines are omitted when blank
        if "Current Price:" in p1 or "Trigger Px:" in p1 or "Size:" in p1 or "Context:" in p1:
            return CheckResult(False, "Ping snapshot: omit blank optional fields", f"Unexpected optional line(s):\n{p1}")

        return CheckResult(True, "Ping snapshot: trigger ping optional lines", "")
    except Exception as e:
        return CheckResult(False, "Ping snapshot: trigger ping optional lines", str(e))






def _check_plan_normalization_trigger_px_backfill() -> CheckResult:
    """Ensure plan normalization repairs missing watchlist trigger_px when entry levels exist.

    Guardrails
    ----------
    - We may *copy* an existing numeric level (e.g., entry_l1/entry_l2) into trigger_px
      when the generator emitted the level but omitted trigger_px.
    - We must never *invent* a trigger_px when no numeric anchor exists.
    """
    try:
        from .plan_views import normalize_plan_packet
        from .utils import safe_float

        # Backfill from entry_l1
        plan = {"watchlist": [{"ticker": "XYZ", "trigger": "Entry L1", "entry_l1": 123.45}]}
        norm = normalize_plan_packet(plan)
        wl = norm.get("watchlist") or []
        got = safe_float((wl[0] or {}).get("trigger_px")) if wl else None
        if got is None:
            return CheckResult(
                False,
                "Plan normalization: watchlist trigger_px backfill",
                f"Expected trigger_px to be present after normalization. Got watchlist={wl}",
            )
        if abs(float(got) - 123.45) > 1e-6:
            return CheckResult(
                False,
                "Plan normalization: watchlist trigger_px backfill",
                f"trigger_px mismatch: expected 123.45 got {got}",
            )

        # No invention when entry levels are missing
        plan2 = {"watchlist": [{"ticker": "XYZ"}]}
        norm2 = normalize_plan_packet(plan2)
        wl2 = norm2.get("watchlist") or []
        got2 = safe_float((wl2[0] or {}).get("trigger_px")) if wl2 else None
        if got2 is not None:
            return CheckResult(
                False,
                "Plan normalization: watchlist trigger_px backfill",
                f"Unexpected trigger_px invented: {got2}",
            )

        return CheckResult(True, "Plan normalization: watchlist trigger_px backfill", "OK")
    except Exception as e:
        return CheckResult(False, "Plan normalization: watchlist trigger_px backfill", str(e))

def _check_batch_trigger_ping_snapshot() -> CheckResult:
    """Deterministic ping snapshots: ensure Batch Trigger is stable and omits blank optional fields."""
    try:
        from .pings import make_batch_trigger_ping

        items = [
            # Watchlist-style entry (tier + wl_priority)
            {
                "ticker": "AAPL",
                "triggered": "Entry L1",
                "current_price": 100.12,
                "trigger_px": 99.50,
                "tier": "H1",
                "wl_priority": 3,
                "size": "Core $500 (5 sh)",
                "context": "test",
            },
            # Position-style TP hit (no tier / wl pri / size)
            {
                "ticker": "MSFT",
                "triggered": "TP1",
                "current_price": 350.00,
                "trigger_px": 345.00,
                "context": "",
            },
        ]

        p = make_batch_trigger_ping(
            items=items,
            account_mode="Sandbox",
            dashboard_mode="Single",
            time_mode="LOCAL",
            risk_posture="AUTO",
            preference="AUTO",
            latency_mode="AUTO",
            quote_scope="AUTO",
        )

        if "[BATCH TRIGGER PING]" not in p:
            return CheckResult(False, "Ping snapshot: batch trigger header", f"Missing header:\n{p}")

        if "Items:" not in p:
            return CheckResult(False, "Ping snapshot: batch trigger items label", f"Missing Items:\n{p}")

        # Ensure required columns exist for both tickers
        if "- AAPL | Entry L1" not in p or "- MSFT | TP1" not in p:
            return CheckResult(False, "Ping snapshot: batch trigger item lines", f"Missing item line(s):\n{p}")

        # Ensure watchlist metadata appears only when present
        if "Tier: H1" not in p or "WL Priority: 3" not in p:
            return CheckResult(False, "Ping snapshot: batch trigger includes watchlist metadata", f"Missing Tier/WL on watchlist item:\n{p}")

        # MSFT line should not contain Tier/WL tokens
        # (We check globally; acceptable if AAPL has them, but MSFT should not.)
        for ln in p.splitlines():
            if ln.strip().startswith("- MSFT"):
                if "Tier:" in ln or "WL Priority:" in ln:
                    return CheckResult(False, "Ping snapshot: batch trigger omits blank watchlist metadata", f"Unexpected Tier/WL on MSFT line:\n{ln}")

        return CheckResult(True, "Ping snapshot: batch trigger ping", "")
    except Exception as e:
        return CheckResult(False, "Ping snapshot: batch trigger ping", str(e))

def _workbook_xml_health_report(xlsx_path: str, label: str) -> List[CheckResult]:
    """Run the lightweight XLSX XML sanity checks for a single workbook path.

    Notes
    -----
    This is intentionally NOT full OOXML validation. It catches a common failure mode where
    worksheet XML includes an `mc:Ignorable` prefix list but forgets to declare the
    corresponding `xmlns:*` prefixes — which can trigger Excel "Repaired Records" prompts.
    """
    results: List[CheckResult] = []

    if not os.path.exists(xlsx_path):
        results.append(CheckResult(False, label + " XML Health", f"Missing workbook: {xlsx_path}"))
        return results

    try:
        with zipfile.ZipFile(xlsx_path, "r") as zf:
            # 1) workbook.xml should not advertise recovery
            try:
                wb_xml = zf.read("xl/workbook.xml").decode("utf-8", errors="replace")
                if "fileRecoveryPr" in wb_xml:
                    results.append(
                        CheckResult(
                            False,
                            label + " workbook.xml",
                            "workbook.xml contains <fileRecoveryPr> (Excel may have repaired this file).",
                        )
                    )
            except Exception:
                pass

            # 2) worksheets: validate Ignorable prefixes are declared
            ws_members = [n for n in zf.namelist() if n.startswith("xl/worksheets/") and n.endswith(".xml")]
            bad: List[str] = []
            for member in ws_members:
                xml = zf.read(member).decode("utf-8", errors="replace")
                m = re.search(r'Ignorable="([^"]+)"', xml)
                if not m:
                    continue
                prefixes = [p.strip() for p in m.group(1).split() if p.strip()]
                # Only check the root element header where xmlns declarations live
                header = xml[:800]
                missing = [p for p in prefixes if f"xmlns:{p}=" not in header]
                if missing:
                    bad.append(f"{member}: missing xmlns for {', '.join(missing)}")

            if bad:
                results.append(
                    CheckResult(
                        False,
                        label + " worksheet XML",
                        "Potential Excel repair risk:\n" + "\n".join(bad[:8]),
                    )
                )
            else:
                results.append(CheckResult(True, label + " XML Health", "OK"))
    except Exception as e:
        results.append(CheckResult(False, label + " XML Health", f"Failed to inspect XLSX XML: {e}"))

    return results


def _check_bump_safety_dry_bump_on_clones() -> CheckResult:
    """Dry-run workbook version patching on cloned workbooks and validate XML health end-to-end.

    This is a regression guard for `release_tools._write_workbook_versions(...)`.
    It ensures we never mutate shipped workbooks during QA, while still verifying that
    the patcher produces XML that passes the same health checks we apply to the bundle.
    """
    name = "Bump-safety (dry bump on clones)"
    root = Path(_repo_root())
    artifacts = artifact_filenames()

    wb_items = [
        ("Workbook (Sandbox)", artifacts.get("workbook")),
        ("Workbook (Production)", artifacts.get("workbook_production")),
    ]

    sources: List[tuple[str, Path]] = []
    missing: List[str] = []
    for label, rel_path in wb_items:
        if not rel_path:
            missing.append(f"{label}: registry returned empty filename")
            continue
        p = (root / rel_path).resolve()
        if not p.exists():
            missing.append(f"{label}: missing workbook: {rel_path}")
            continue
        sources.append((label, p))

    if missing:
        return CheckResult(False, name, "\n".join(missing))

    import tempfile
    import shutil

    temp_dir = tempfile.mkdtemp(prefix="stockos_bump_safety_")
    ok_all = True
    problems: List[str] = []
    clones: List[tuple[str, Path]] = []

    try:
        # 1) Clone workbooks (never mutate shipped originals)
        for label, src in sources:
            dst = (Path(temp_dir) / src.name).resolve()
            shutil.copy2(src, dst)
            clones.append((label, dst))

        # 2) Patch clones using the *same* internal patcher used by release tooling
        try:
            from . import release_tools as _release_tools  # import here to avoid cycles
        except Exception as e:
            ok_all = False
            problems.append(f"Import failed: release_tools ({type(e).__name__}: {e})")
        else:
            for label, clone_path in clones:
                try:
                    ok = _release_tools._write_workbook_versions(
                        clone_path,
                        version=PROTOCOL_VERSION,
                        build=COCKPIT_VERSION,
                    )
                    if not ok:
                        ok_all = False
                        problems.append(f"Patcher returned False: {clone_path.name}")
                except Exception as e:
                    ok_all = False
                    problems.append(f"Patcher threw ({clone_path.name}): {type(e).__name__}: {e}")

        # 3) Validate XML health on clones after patching
        for label, clone_path in clones:
            for r in _workbook_xml_health_report(str(clone_path), label + " (clone)"):
                if not r.ok:
                    ok_all = False
                    if r.detail:
                        problems.append(f"{r.name}: {r.detail}")
                    else:
                        problems.append(f"{r.name}: failed")

    except Exception as e:
        ok_all = False
        problems.append(f"Unexpected error: {type(e).__name__}: {e}")

    finally:
        # 4) Always clean up clones
        cleanup_ok = True
        try:
            shutil.rmtree(temp_dir, ignore_errors=False)
        except Exception as e:
            cleanup_ok = False
            problems.append(f"Cleanup error: {type(e).__name__}: {e}")

        if os.path.exists(temp_dir):
            cleanup_ok = False
            problems.append(f"Cleanup failed: temp dir still exists: {temp_dir}")

        if not cleanup_ok:
            ok_all = False

    if ok_all:
        return CheckResult(True, name, "OK")

    detail = "\n".join(problems[:30]).strip()
    if len(problems) > 30:
        detail += f"\n... (+{len(problems) - 30} more)"
    return CheckResult(False, name, detail or "Failure (no details)")


def _check_workbook_xml_health() -> List[CheckResult]:
    """Quick XLSX XML sanity checks to prevent Excel "Repaired Records" prompts."""
    root = Path(_repo_root())
    artifacts = artifact_filenames()

    workbooks = [
        ("Workbook (Sandbox)", artifacts.get("workbook")),
        ("Workbook (Production)", artifacts.get("workbook_production")),
    ]

    results: List[CheckResult] = []
    for label, rel_path in workbooks:
        if not rel_path:
            continue
        path = os.path.join(root, rel_path)
        results.extend(_workbook_xml_health_report(path, label))

    return results




def _check_workbook_commit_levels_xml_health() -> CheckResult:
    """Regression guard: workbook_commit must never produce corrupted XLSX (invalid XML).

    This is intentionally **not** a trading-logic check. We only verify:
    - the commit step produces a loadable workbook (XML is well-formed)
    - at least one open row with blank Stop/TP1/TimeStopDays can be filled
    """
    name = "Workbook commit levels (XML health)"
    try:
        from io import BytesIO
        from .workbook_commit import commit_levels_from_plan_bytes
        from .utils import normalize_header, infer_week_number
        from .workbook_io import find_trade_table_header

        root = Path(_repo_root())
        artifacts = artifact_filenames()

        problems: List[str] = []

        for label, rel_path in [
            ("Workbook (Sandbox)", artifacts.get("workbook")),
            ("Workbook (Production)", artifacts.get("workbook_production")),
        ]:
            if not rel_path:
                continue

            path = os.path.join(root, rel_path)
            raw = Path(path).read_bytes()

            # Inspect the raw workbook to pick deterministic open-row ticker(s) to patch.
            try:
                wb_raw = openpyxl.load_workbook(BytesIO(raw), data_only=False)
            except Exception as e:
                problems.append(f"{label}: failed to load raw workbook ({e})")
                continue

            targets: List[Dict[str, object]] = []

            for sh_name in wb_raw.sheetnames:
                if infer_week_number(sh_name) < 0:
                    continue

                ws = wb_raw[sh_name]
                try:
                    header_row = find_trade_table_header(ws)
                except Exception:
                    continue

                # Header map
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

                c_status = col_map.get("status")
                c_ticker = col_map.get("ticker")
                c_stop = col_map.get("stop")
                c_tp1 = col_map.get("tp1")
                c_ts = col_map.get("timestopdays")
                if not (c_status and c_ticker and c_stop and c_tp1 and c_ts):
                    continue

                # Pick up to 2 targets from the earliest open rows with blank cells.
                for r in range(header_row + 1, min(header_row + 140, ws.max_row + 1)):
                    stt = str(ws.cell(row=r, column=c_status).value or "").lower().strip()
                    if not stt.startswith("open"):
                        continue
                    t = str(ws.cell(row=r, column=c_ticker).value or "").upper().strip()
                    if not t:
                        continue

                    raw_stop = ws.cell(row=r, column=c_stop).value
                    raw_tp1 = ws.cell(row=r, column=c_tp1).value
                    raw_ts = ws.cell(row=r, column=c_ts).value

                    if raw_stop is None or raw_tp1 is None or raw_ts is None:
                        targets.append(
                            {
                                "sheet": sh_name,
                                "row": r,
                                "ticker": t,
                                "stop_blank": raw_stop is None,
                                "tp1_blank": raw_tp1 is None,
                                "ts_blank": raw_ts is None,
                            }
                        )

                    if len(targets) >= 2:
                        break

                if len(targets) >= 2:
                    break

            if not targets:
                problems.append(f"{label}: no open rows with blank level cells found (unexpected for template)")
                continue

            # Build a toy plan using the discovered tickers (values arbitrary; structural test only).
            plan_positions: List[Dict[str, object]] = []
            for i, tgt in enumerate(targets):
                # Make the numbers distinctive per target.
                stop = 111.11 + (i * 10.0)
                tp1 = 222.22 + (i * 10.0)
                tp2 = 333.33 + (i * 10.0)
                plan_positions.append(
                    {
                        "ticker": str(tgt["ticker"]),
                        "stop": stop,
                        "tp1": tp1,
                        "tp2": tp2,
                        "time_stop_days": 10,
                    }
                )
            plan = {"positions": plan_positions}

            out_bytes, rep = commit_levels_from_plan_bytes(raw, plan, default_time_stop_days=10)
            if not rep.get("patched"):
                problems.append(f"{label}: not patched (rep={rep})")
                continue

            # Load patched workbook (parses XML); any mismatch tag will raise here.
            try:
                wb = openpyxl.load_workbook(BytesIO(out_bytes), data_only=False)
            except Exception as e:
                problems.append(f"{label}: patched workbook failed to load ({e})")
                continue

            # Verify: the specific target rows now have values in previously-blank fields.
            for i, tgt in enumerate(targets):
                sh_name = str(tgt["sheet"])
                if sh_name not in wb.sheetnames:
                    problems.append(f"{label}: missing expected sheet after patch: {sh_name}")
                    continue
                ws = wb[sh_name]
                try:
                    header_row = find_trade_table_header(ws)
                except Exception as e:
                    problems.append(f"{label}: cannot find header row after patch in {sh_name} ({e})")
                    continue

                # Rebuild header map in the patched workbook
                col_map2: Dict[str, int] = {}
                max_col = min(80, ws.max_column or 80)
                started = False
                for c in range(1, max_col + 1):
                    v = ws.cell(row=header_row, column=c).value
                    if v is None or str(v).strip() == "":
                        if started:
                            break
                        continue
                    started = True
                    col_map2[normalize_header(str(v).strip())] = c

                c_status = col_map2.get("status")
                c_ticker = col_map2.get("ticker")
                c_stop = col_map2.get("stop")
                c_tp1 = col_map2.get("tp1")
                c_ts = col_map2.get("timestopdays")
                if not (c_status and c_ticker and c_stop and c_tp1 and c_ts):
                    problems.append(f"{label}: missing expected columns after patch in {sh_name}")
                    continue

                r = int(tgt["row"])
                # Basic sanity: same ticker still on the row.
                t_after = str(ws.cell(row=r, column=c_ticker).value or "").upper().strip()
                if t_after != str(tgt["ticker"]).upper().strip():
                    problems.append(f"{label}: target row ticker moved/changed in {sh_name} r{r} ({t_after} != {tgt['ticker']})")
                    continue

                if tgt.get("stop_blank") and ws.cell(row=r, column=c_stop).value is None:
                    problems.append(f"{label}: Stop still blank after commit for {t_after} ({sh_name} r{r})")
                if tgt.get("tp1_blank") and ws.cell(row=r, column=c_tp1).value is None:
                    problems.append(f"{label}: TP1 still blank after commit for {t_after} ({sh_name} r{r})")
                if tgt.get("ts_blank") and ws.cell(row=r, column=c_ts).value is None:
                    problems.append(f"{label}: TimeStopDays still blank after commit for {t_after} ({sh_name} r{r})")

        if problems:
            return CheckResult(False, name, " ; ".join(problems))
        return CheckResult(True, name, "OK")
    except Exception as e:
        return CheckResult(False, name, str(e))


def _check_python_syntax() -> CheckResult:
    """Syntax-only compile check for all Python sources in the repo.

    This intentionally does *not* import modules (no side effects); it just runs `py_compile`
    to catch obvious syntax errors early in releases.
    """
    root = Path(_repo_root())
    errs: List[str] = []

    skip_dirs = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "dist",
        "build",
        ".mypy_cache",
        ".pytest_cache",
    }

    targets: List[Path] = []
    for p in root.rglob("*.py"):
        if any(part in skip_dirs for part in p.parts):
            continue
        targets.append(p)

    for p in sorted(targets):
        try:
            py_compile.compile(str(p), doraise=True)
        except Exception as e:
            try:
                rel = str(p.relative_to(root))
            except Exception:
                rel = str(p)
            errs.append(f"{rel}: {e}")

    ok = len(errs) == 0
    if ok:
        details = f"Python syntax OK (compiled {len(targets)} files)."
    else:
        shown = errs[:20]
        tail = "" if len(errs) <= 20 else f"\n... ({len(errs) - 20} more)"
        details = "Python syntax errors:\n" + "\n".join(shown) + tail

    return CheckResult(ok, "Python syntax (py_compile)", details)


def _check_no_pycache() -> CheckResult:
    root = Path(_repo_root())
    _clean_bytecode(root)
    bad: List[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        # skip hidden state folder if present
        dirnames[:] = [d for d in dirnames if d != ".stockos_cockpit"]
        if "__pycache__" in dirnames:
            bad.append(os.path.join(dirpath, "__pycache__"))
        for fn in filenames:
            if fn.endswith(".pyc"):
                bad.append(os.path.join(dirpath, fn))
    if bad:
        return CheckResult(False, "Packaging hygiene (no __pycache__/.pyc)", "\n".join(bad[:25]))
    return CheckResult(True, "Packaging hygiene (no __pycache__/.pyc)")







def _check_no_globals_gating_account_cockpit() -> CheckResult:
    """P0 guard: prevent regression of the globals() gating bug in account_cockpit.py."""
    try:
        root = Path(_repo_root())
        p = root / "stockos_cockpit" / "account_cockpit.py"
        if not p.exists():
            return CheckResult(False, "P0 guard: no globals() gating (account_cockpit)", "File missing")
        txt = p.read_text(encoding="utf-8", errors="ignore")
        banned = [
            '("compute_data_health" in globals())',
            '("build_level_alignment_report" in globals())',
            '("summarize_alignment" in globals())',
        ]
        hits = [s for s in banned if s in txt]
        if hits:
            return CheckResult(
                False,
                "P0 guard: no globals() gating (account_cockpit)",
                "Found banned patterns:\n" + "\n".join(hits),
            )
        return CheckResult(True, "P0 guard: no globals() gating (account_cockpit)")
    except Exception as e:
        return CheckResult(False, "P0 guard: no globals() gating (account_cockpit)", str(e))


def _check_canonical_spec_sentence() -> List[CheckResult]:
    """Assert the canonical spec sentence exists verbatim in the canonical docs.

    This is an anti-drift guardrail: the system-definition sentence is a common
    place where future edits can silently reintroduce ambiguity or overclaim.
    """
    try:
        from .spec_text import CANONICAL_SPEC_SENTENCE
    except Exception as e:
        return [CheckResult(False, "Canonical spec sentence present in docs", f"Could not import spec_text: {e}")]

    artifacts = artifact_filenames()
    required = [
        artifacts.get("workflow", f"St0ckOS_Workflow_Overview_{PROTOCOL_VERSION}.md"),
        artifacts.get("protocol", f"St0ckOS_Protocol_{PROTOCOL_VERSION}.md"),
        artifacts.get("manifest", f"St0ckOS_Manifest_{PROTOCOL_VERSION}.md"),
    ]

    out: List[CheckResult] = []
    for fn in required:
        try:
            root = _repo_root()
            p = Path(root) / fn
            if not p.exists():
                out.append(CheckResult(False, f"Canonical spec sentence in {fn}", "File missing"))
                continue
            txt = p.read_text(encoding="utf-8", errors="ignore")
            ok = (CANONICAL_SPEC_SENTENCE in txt)
            out.append(CheckResult(ok, f"Canonical spec sentence in {fn}", "" if ok else "Exact sentence not found"))
        except Exception as e:
            out.append(CheckResult(False, f"Canonical spec sentence in {fn}", str(e)))

    return out

def _check_emergency_handbook() -> List[CheckResult]:
    """Ensure the Emergency Handbook artifacts are shipped.

    This closes the audit-identified 'false sense of safety' gap by making the
    handbook presence a QA-enforced invariant.
    """
    artifacts = artifact_filenames()
    md = artifacts.get("emergency_handbook_md", f"St0ckOS_Emergency_Handbook_{PROTOCOL_VERSION}.md")
    pdf = artifacts.get("emergency_handbook_pdf", f"St0ckOS_Emergency_Handbook_{PROTOCOL_VERSION}.pdf")

    out: List[CheckResult] = []
    out.append(_check_file_exists(md))
    out.append(_check_file_exists(pdf))
    return out




def _check_ping_center_surfaces_emergency_handbook() -> List[CheckResult]:
    """Static QA: ensure Ping Center code references the Emergency Handbook surface.

    UI-level verification is hard in a non-runtime QA script, but we can at least
    enforce that the Ping Center renderer contains the Emergency Handbook block.
    """
    root = Path(_repo_root())
    p = os.path.join(root, "stockos_cockpit", "pings_tab.py")
    if not os.path.exists(p):
        return [CheckResult(False, "Ping Center surfaces Emergency Handbook", "Missing stockos_cockpit/pings_tab.py")]

    try:
        txt = _read_text(p)
    except Exception as e:
        return [CheckResult(False, "Ping Center surfaces Emergency Handbook", f"Could not read pings_tab.py: {e}")]

    needles = [
        "Emergency Handbook",
        "St0ckOS_Emergency_Handbook_",
        "download_button",
    ]
    missing = [n for n in needles if n not in txt]
    if missing:
        return [
            CheckResult(
                False,
                "Ping Center surfaces Emergency Handbook",
                "Missing expected markers in pings_tab.py: " + ", ".join(missing),
            )
        ]
    return [CheckResult(True, "Ping Center surfaces Emergency Handbook", "")]



def _check_python_syntax() -> CheckResult:
    """Compile all .py files to catch syntax errors early."""
    root = Path(_repo_root())
    try:
        for path in glob.glob(os.path.join(root, "**", "*.py"), recursive=True):
            try:
                py_compile.compile(path, doraise=True)
            except Exception as e:
                return CheckResult(False, "Python syntax", f"{os.path.relpath(path, root)}: {e}")
        return CheckResult(True, "Python syntax", "")
    except Exception as e:
        return CheckResult(False, "Python syntax", str(e))


def _check_ping_signatures() -> CheckResult:
    """Ensure ping generator function signatures include latency_mode + quote_scope."""
    try:
        import inspect
        from . import pings

        for name, obj in pings.__dict__.items():
            if not callable(obj):
                continue
            if getattr(obj, "__module__", None) != pings.__name__:
                continue
            if not name.startswith("make_"):
                continue

            sig = inspect.signature(obj)
            params = sig.parameters
            if "latency_mode" not in params or "quote_scope" not in params:
                return CheckResult(
                    False,
                    "Ping signatures",
                    f"{name}{sig} missing latency_mode/quote_scope",
                )
        return CheckResult(True, "Ping signatures", "")
    except Exception as e:
        return CheckResult(False, "Ping signatures", str(e))


def _check_yf_multiindex_flattener() -> CheckResult:
    """Guard against yfinance DataFrame shape regressions (MultiIndex flattening)."""
    try:
        import pandas as pd
        from .prices import normalize_yf_download_to_long

        idx = pd.date_range("2026-01-01", periods=2, freq="D")

        # Case 1: (Ticker, Field)
        cols1 = pd.MultiIndex.from_product([["AAPL", "MSFT"], ["Open", "Close"]])
        df1 = pd.DataFrame([[1, 2, 3, 4], [5, 6, 7, 8]], index=idx, columns=cols1)
        long1 = normalize_yf_download_to_long(df1, ["AAPL", "MSFT"])
        if long1.empty or set(long1.columns) != {"Date", "Ticker", "Close"}:
            return CheckResult(False, "YF flattener", "Unexpected long format for (Ticker,Field).")

        # Case 2: (Field, Ticker)
        cols2 = pd.MultiIndex.from_product([["Close"], ["AAPL", "MSFT"]])
        df2 = pd.DataFrame([[10, 20], [11, 21]], index=idx, columns=cols2)
        long2 = normalize_yf_download_to_long(df2, ["AAPL", "MSFT"])
        if long2.empty or long2["Ticker"].nunique() != 2:
            return CheckResult(False, "YF flattener", "Unexpected long format for (Field,Ticker).")

        # Spot-check values
        aapl_close = long2[long2["Ticker"] == "AAPL"].sort_values("Date")["Close"].tolist()
        if aapl_close != [10, 11]:
            return CheckResult(False, "YF flattener", f"AAPL Close mismatch: {aapl_close}")

        return CheckResult(True, "YF flattener", "")
    except Exception as e:
        return CheckResult(False, "YF flattener", str(e))



def _check_rolling_beta_ddof_consistency() -> CheckResult:
    """Guardrail: rolling_beta uses consistent sample covariance/variance (ddof=1).

    Why:
    - Beta is interpreted as the OLS slope of asset returns vs benchmark returns.
    - Mixing sample covariance (N-1) with population variance (N) inflates beta by N/(N-1).
    """
    try:
        import numpy as np
        import pandas as pd
        from .analytics import rolling_beta

        # Deterministic synthetic series: asset = 2 * spy (exact beta = 2.0)
        spy = pd.Series([i / 1000.0 for i in range(1, 41)], name="SPY_RET")
        asset = spy * 2.0
        window = 20

        got = float(rolling_beta(asset, spy, window))

        sub = pd.concat([asset, spy], axis=1).dropna().iloc[-window:]
        exp = float(sub.iloc[:, 0].cov(sub.iloc[:, 1]) / sub.iloc[:, 1].var())

        if not np.isfinite(got) or not np.isfinite(exp):
            return CheckResult(False, "Rolling beta ddof consistency", f"Non-finite beta (got={got}, exp={exp})")

        # Tight tolerance: this is purely deterministic arithmetic.
        if abs(got - exp) > 1e-12:
            return CheckResult(False, "Rolling beta ddof consistency", f"expected {exp:.12f}, got {got:.12f}")

        return CheckResult(True, "Rolling beta ddof consistency", f"beta={got:.6f}")
    except Exception as e:
        return CheckResult(False, "Rolling beta ddof consistency", str(e))


def _check_delta_detector_no_delta_on_identical() -> CheckResult:
    """Deterministic smoke: delta detector should produce no events on identical snapshots."""
    try:
        import pandas as pd
        from .delta_detector import compute_trade_table_delta

        df = pd.DataFrame(
            [
                {
                    "Status": "OPEN",
                    "Ticker": "AAPL",
                    "Shares": 10,
                    "EntryDate": "2026-01-02",
                    "EntryPrice": 100.0,
                    "ExitDate": "",
                    "ExitPrice": "",
                },
                {
                    "Status": "CLOSED",
                    "Ticker": "MSFT",
                    "Shares": 5,
                    "EntryDate": "2026-01-02",
                    "EntryPrice": 200.0,
                    "ExitDate": "2026-01-10",
                    "ExitPrice": 210.0,
                },
            ]
        )

        out = compute_trade_table_delta(df.copy(), df.copy())
        events = out.get("events") or []
        if events:
            return CheckResult(False, "Delta detector (no-delta)", f"Expected 0 events, got {len(events)}")
        summary = str(out.get("summary") or "")
        if "No executed deltas" not in summary:
            return CheckResult(False, "Delta detector (no-delta)", f"Unexpected summary: {summary}")
        return CheckResult(True, "Delta detector (no-delta)", "OK")
    except Exception as e:
        return CheckResult(False, "Delta detector (no-delta)", str(e))



def _check_delta_detector_split_row_no_false_buy() -> CheckResult:
    """Deterministic smoke: split-row partials should not emit a false BOUGHT event for the runner row."""
    try:
        import pandas as pd
        from .delta_detector import compute_trade_table_delta

        # Baseline: one OPEN row (200 sh)
        prev = pd.DataFrame(
            [
                {
                    "Status": "OPEN",
                    "Ticker": "AAPL",
                    "Shares": 200,
                    "EntryDate": "2026-01-02",
                    "EntryPrice": 100.0,
                    "ExitDate": "",
                    "ExitPrice": "",
                }
            ]
        )

        # After partial trim (split-row):
        # - one CLOSED row for realized portion (100 sh @ 110)
        # - one OPEN runner row for remaining shares (100 sh)
        curr = pd.DataFrame(
            [
                {
                    "Status": "CLOSED",
                    "Ticker": "AAPL",
                    "Shares": 100,
                    "EntryDate": "2026-01-02",
                    "EntryPrice": 100.0,
                    "ExitDate": "2026-01-10",
                    "ExitPrice": 110.0,
                },
                {
                    "Status": "OPEN",
                    "Ticker": "AAPL",
                    "Shares": 100,
                    "EntryDate": "2026-01-02",
                    "EntryPrice": 100.0,
                    "ExitDate": "",
                    "ExitPrice": "",
                },
            ]
        )

        out = compute_trade_table_delta(prev.copy(), curr.copy())
        events = out.get("events") or []
        sold = [e for e in events if e.get("action") == "SOLD"]
        bought = [e for e in events if e.get("action") == "BOUGHT"]

        if len(sold) != 1:
            return CheckResult(False, "Delta detector (split-row no-false-buy)", f"Expected 1 SOLD, got {len(sold)} | events={events}")
        if bought:
            return CheckResult(False, "Delta detector (split-row no-false-buy)", f"Expected 0 BOUGHT, got {len(bought)} | events={events}")

        try:
            q = float(sold[0].get("qty") or 0.0)
            px = sold[0].get("price")
            if abs(q - 100.0) > 1e-6:
                return CheckResult(False, "Delta detector (split-row no-false-buy)", f"Unexpected SOLD qty={q}")
            if px is None or abs(float(px) - 110.0) > 1e-6:
                return CheckResult(False, "Delta detector (split-row no-false-buy)", f"Unexpected SOLD price={px}")
        except Exception:
            pass

        return CheckResult(True, "Delta detector (split-row no-false-buy)", "OK")
    except Exception as e:
        return CheckResult(False, "Delta detector (split-row no-false-buy)", str(e))


def _check_delta_detector_fill_entry_price_no_event() -> CheckResult:
    """Deterministic smoke: filling missing EntryPrice/EntryDate should not be treated as an executed trade."""
    try:
        import pandas as pd
        from .delta_detector import compute_trade_table_delta

        prev = pd.DataFrame(
            [
                {
                    "Status": "OPEN",
                    "Ticker": "AAPL",
                    "Shares": 10,
                    "EntryDate": "2026-01-02",
                    "EntryPrice": None,  # missing in baseline
                    "ExitDate": "",
                    "ExitPrice": "",
                }
            ]
        )

        curr = pd.DataFrame(
            [
                {
                    "Status": "OPEN",
                    "Ticker": "AAPL",
                    "Shares": 10,  # unchanged shares
                    "EntryDate": "2026-01-02",
                    "EntryPrice": 100.0,  # filled later
                    "ExitDate": "",
                    "ExitPrice": "",
                }
            ]
        )

        out = compute_trade_table_delta(prev.copy(), curr.copy())
        events = out.get("events") or []
        if events:
            return CheckResult(False, "Delta detector (fill entry no-event)", f"Expected 0 events, got {len(events)} | events={events}")

        summary = str(out.get("summary") or "")
        if "No executed deltas" not in summary:
            return CheckResult(False, "Delta detector (fill entry no-event)", f"Unexpected summary: {summary}")

        return CheckResult(True, "Delta detector (fill entry no-event)", "OK")
    except Exception as e:
        return CheckResult(False, "Delta detector (fill entry no-event)", str(e))


def _check_split_row_integrity() -> CheckResult:
    """Split-row partials: ensure shares aggregate correctly for same-ticker open rows."""
    if openpyxl is None:
        return CheckResult(True, "Split-row integrity", "openpyxl not installed; skipped.")
    try:
        from openpyxl import Workbook
        from .workbook_io import load_positions_from_workbook
        from .utils import safe_float

        wb = Workbook()
        ws = wb.active
        ws.title = "Week 1"

        # Header row contract: A5=Status, B5=Ticker
        headers = ["Status", "Ticker", "Entry Price", "Shares"]
        for c, h in enumerate(headers, start=1):
            ws.cell(row=5, column=c).value = h

        # Two open rows for same ticker
        ws.cell(row=6, column=1).value = "Open"
        ws.cell(row=6, column=2).value = "AAPL"
        ws.cell(row=6, column=3).value = 100
        ws.cell(row=6, column=4).value = 10

        ws.cell(row=7, column=1).value = "Open"
        ws.cell(row=7, column=2).value = "AAPL"
        ws.cell(row=7, column=3).value = 102
        ws.cell(row=7, column=4).value = 5

        positions, _restricted, _metrics = load_positions_from_workbook(wb, "Week 1")
        if positions is None or positions.empty:
            return CheckResult(False, "Split-row integrity", "No positions parsed from sample workbook.")

        pos_open = positions[positions["Status"].astype(str).str.lower().str.startswith("open")]
        sh = [safe_float(x) or 0.0 for x in pos_open["Shares"].tolist()]
        if sum(sh) != 15.0:
            return CheckResult(False, "Split-row integrity", f"Expected 15 shares; got {sum(sh)}.")
        return CheckResult(True, "Split-row integrity", "")
    except Exception as e:
        return CheckResult(False, "Split-row integrity", str(e))



def _check_split_row_aggregation_view() -> CheckResult:
    """Validate that Positions view aggregates split-row runners into a single row."""
    try:
        import pandas as pd
        from stockos_cockpit.views import build_positions_view

        # Two open rows for the same ticker (typical 'runner split row' pattern)
        positions_open = pd.DataFrame(
            [
                {"Ticker": "XYZ", "Shares": 10, "EntryPrice": 100, "Stop": 95, "TP1": None, "TP2": None},
                {"Ticker": "XYZ", "Shares": 5, "EntryPrice": 110, "Stop": 105, "TP1": None, "TP2": None},
            ]
        )

        out = build_positions_view(
            positions_open,
            plan_by_ticker={},
            latest_prices={"XYZ": 120},
            spy_returns=pd.Series(dtype=float),
            all_returns=pd.DataFrame(),
        )

        rows = out[out["Ticker"] == "XYZ"] if ("Ticker" in out.columns) else out
        if len(rows) != 1:
            return CheckResult(False, "Split-row aggregation (view)", f"Expected 1 aggregated row for XYZ, got {len(rows)}.")

        r0 = rows.iloc[0]
        shares = float(r0.get("Shares", 0) or 0)
        expected_shares = 15.0
        if abs(shares - expected_shares) > 1e-9:
            return CheckResult(False, "Split-row aggregation (view)", f"Shares mismatch: expected {expected_shares}, got {shares}.")

        entry = float(r0.get("Entry", 0) or 0)
        expected_entry = (10 * 100 + 5 * 110) / 15
        if abs(entry - expected_entry) > 1e-6:
            return CheckResult(False, "Split-row aggregation (view)", f"Weighted entry mismatch: expected {expected_entry}, got {entry}.")

        stop_str = str(r0.get("Stop", ""))
        if ("95" not in stop_str) or ("105" not in stop_str):
            return CheckResult(False, "Split-row aggregation (view)", f"Stop column did not preserve both stops: '{stop_str}'.")

        return CheckResult(True, "Split-row aggregation (view)", "")
    except Exception as e:
        return CheckResult(False, "Split-row aggregation (view)", str(e))

def _check_sleeve_normalization() -> CheckResult:
    """Detect sleeve taxonomy drift (e.g., new sleeves not handled by UI normalization)."""
    try:
        from .utils import norm_sleeve
        if norm_sleeve("core") != "Core":
            return CheckResult(False, "Sleeve normalization", "core → Core mapping failed.")
        if norm_sleeve("CONVICTION") != "Conviction":
            return CheckResult(False, "Sleeve normalization", "conviction → Conviction mapping failed.")
        # Additive sleeve (v4.4+)
        if norm_sleeve("HEDGE") != "Hedge":
            return CheckResult(False, "Sleeve normalization", "hedge → Hedge mapping failed.")
        # Unknown sleeves should not collapse to empty
        if norm_sleeve("alpha") != "Alpha":
            return CheckResult(False, "Sleeve normalization", "unknown sleeve title-case preservation failed.")
        return CheckResult(True, "Sleeve normalization", "")
    except Exception as e:
        return CheckResult(False, "Sleeve normalization", str(e))




def _check_tab_imports_smoke() -> List[CheckResult]:
    """Import smoke test for extracted tab modules.

    Why:
    - Syntax-only compile checks can miss import-time dependency errors.
    - During modularization, missing/renamed modules have been a recurring regression.
    """
    import importlib

    modules = [
        "stockos_cockpit.tables",
        "stockos_cockpit.execution_tab",
        "stockos_cockpit.pings_tab",
        "stockos_cockpit.context_tab",
        "stockos_cockpit.advanced_tab",
    ]

    out: List[CheckResult] = []
    for mod in modules:
        try:
            importlib.import_module(mod)
            out.append(CheckResult(True, f"Import smoke: {mod}", ""))
        except ModuleNotFoundError as e:
            # Streamlit may not be installed in minimal QA environments; skip rather than fail.
            if getattr(e, "name", "") == "streamlit" or "streamlit" in str(e):
                out.append(CheckResult(True, f"Import smoke: {mod}", "SKIPPED (streamlit not installed in this QA env)"))
            else:
                out.append(CheckResult(False, f"Import smoke: {mod}", str(e)))
        except Exception as e:
            out.append(CheckResult(False, f"Import smoke: {mod}", str(e)))
    return out

def _check_modular_core_imports_smoke() -> List[CheckResult]:
    """Import smoke test for modular-core modules used by Account cockpit.

    Why:
    - Account cockpit attempts to import "modular core" modules at runtime.
    - If those imports fail, the cockpit can fall back to legacy in-file implementations.
    - This check reduces the chance of a silent fallback shipping in a release bundle.
    """
    import importlib

    modules = [
        "stockos_cockpit.utils",
        "stockos_cockpit.positions",
        "stockos_cockpit.analytics",
        "stockos_cockpit.live_refresh",
        "stockos_cockpit.regime_pack",
        "stockos_cockpit.behavior_matrix",
        "stockos_cockpit.glossary",
        "stockos_cockpit.plan_views",
        "stockos_cockpit.convexity_pack",
    ]

    out: List[CheckResult] = []
    for mod in modules:
        try:
            importlib.import_module(mod)
            out.append(CheckResult(True, f"Import smoke: {mod}", ""))
        except ModuleNotFoundError as e:
            # Streamlit may not be installed in minimal QA environments; skip rather than fail.
            if getattr(e, "name", "") == "streamlit" or "streamlit" in str(e):
                out.append(CheckResult(True, f"Import smoke: {mod}", "SKIPPED (streamlit not installed in this QA env)"))
            else:
                out.append(CheckResult(False, f"Import smoke: {mod}", str(e)))
        except Exception as e:
            out.append(CheckResult(False, f"Import smoke: {mod}", str(e)))
    return out


def _check_entrypoint_imports_smoke() -> List[CheckResult]:
    """Import smoke test for cockpit entrypoint modules.

    Why:
    - Catch import-time errors in entrypoints (e.g., back-compat alias wiring).
    - Entry modules should be importable without Streamlit installed; imports happen inside run_*().
    """
    import importlib

    modules = [
        "stockos_cockpit.account_cockpit",
        "stockos_cockpit.single_account_cockpit",
    ]

    out: List[CheckResult] = []
    for mod in modules:
        try:
            importlib.import_module(mod)
            out.append(CheckResult(True, f"Import smoke: {mod}", ""))
        except Exception as e:
            out.append(CheckResult(False, f"Import smoke: {mod}", str(e)))
    return out



def _check_bundle_hygiene() -> List[CheckResult]:
    """Detect stray top-level artifacts that commonly break releases.

    This check is intentionally conservative and targets patterns we've seen:
    - duplicate patchnotes files in the same bundle
    - stray *_TEST.xlsx workbooks accidentally shipped
    - legacy v5.x handbook artifacts inside a v6.x bundle
    """
    root = Path(_repo_root())
    out: List[CheckResult] = []

    # 1) Patch notes duplicates
    try:
        import glob
        patch_files = sorted(glob.glob(str(root / "St0ckOS_PatchNotes_*.md")))
        if len(patch_files) > 1:
            names = ", ".join([Path(p).name for p in patch_files])
            out.append(CheckResult(False, "Bundle hygiene: single patchnotes", f"Found multiple patchnotes files: {names}"))
        else:
            out.append(CheckResult(True, "Bundle hygiene: single patchnotes", ""))
    except Exception as e:
        out.append(CheckResult(False, "Bundle hygiene: single patchnotes", str(e)))

    # 2) Stray TEST workbooks
    try:
        import glob
        test_wbs = sorted(glob.glob(str(root / "*TEST*.xlsx"))) + sorted(glob.glob(str(root / "*_TEST*.xlsx")))
        test_wbs = sorted({Path(p).name for p in test_wbs})
        if test_wbs:
            out.append(CheckResult(False, "Bundle hygiene: no TEST workbooks", "Stray workbook(s): " + ", ".join(test_wbs)))
        else:
            out.append(CheckResult(True, "Bundle hygiene: no TEST workbooks", ""))
    except Exception as e:
        out.append(CheckResult(False, "Bundle hygiene: no TEST workbooks", str(e)))

    # 3) Legacy v5.x artifacts in a v6.x bundle (hard-fail)
    try:
        import glob, re
        legacy = []
        for p in glob.glob(str(root / "*v5.*")) + glob.glob(str(root / "*v5.*.*")):
            legacy.append(Path(p).name)
        # Also catch a common stray: "Handbook" without version tag
        for p in [root / "Handbook", root / "Handbook.md", root / "St0ckOS_Handbook.md"]:
            if p.exists():
                legacy.append(p.name)
        legacy = sorted(set(legacy))
        if legacy:
            out.append(CheckResult(False, "Bundle hygiene: no legacy v5.x artifacts", ", ".join(legacy)))
        else:
            out.append(CheckResult(True, "Bundle hygiene: no legacy v5.x artifacts", ""))
    except Exception as e:
        out.append(CheckResult(False, "Bundle hygiene: no legacy v5.x artifacts", str(e)))

    return out



def _check_level_parser_self_test() -> CheckResult:
    try:
        from stockos_cockpit import levels
        ok, rep = levels.self_test()
        return CheckResult(bool(ok), "Level parser corpus", rep if not ok else "OK")
    except Exception as e:
        return CheckResult(False, "Level parser corpus", f"Import/self-test failed: {e}")


def _check_release_smoke_offline() -> CheckResult:
    """Run the offline release smoke checks against bundle templates (best-effort)."""
    try:
        from stockos_cockpit import release_smoke
        root = _repo_root()
        rc, steps = release_smoke.run(root=root, quiet=True)
        if rc == 0:
            return CheckResult(True, "Release smoke (offline)", "OK")
        # include up to 3 failures
        fails = [s for s in steps if not getattr(s, "ok", True)]
        det = "; ".join([f"{f.name}: {f.detail}" for f in fails[:3]])
        return CheckResult(False, "Release smoke (offline)", det or "FAILED")
    except Exception as e:
        return CheckResult(False, "Release smoke (offline)", f"{e}")


def _check_near_scoring_spec_snapshot() -> List[CheckResult]:
    """Guardrail: deterministic 'near scoring' numbers + doc anchoring.

    Why:
    - Thresholds drift silently when copied across alert/trigger paths.
    - This check pins the spec values and enforces a Protocol anchor tag.
    """
    out: List[CheckResult] = []
    try:
        from stockos_cockpit import near_scoring

        spec = getattr(near_scoring, "NEAR_SCORING_SPEC", None) or {}
        ok = True
        details: List[str] = []

        def _eq(path: str, got: object, exp: object):
            nonlocal ok
            if got != exp:
                ok = False
                details.append(f"{path} expected {exp} got {got}")

        _eq("spec_version", spec.get("spec_version"), PROTOCOL_VERSION)
        _eq("defaults.near_stop_pct", (spec.get("defaults") or {}).get("near_stop_pct"), 0.50)
        _eq("defaults.near_trigger_pct", (spec.get("defaults") or {}).get("near_trigger_pct"), 0.75)
        _eq("vol_window_days", spec.get("vol_window_days"), 20)
        _eq("trading_days_per_year", spec.get("trading_days_per_year"), 252)

        va = spec.get("volatility_aware") or {}
        _eq("volatility_aware.stop.vol_mult", (va.get("stop") or {}).get("vol_mult"), 0.25)
        _eq("volatility_aware.stop.cap_pct", (va.get("stop") or {}).get("cap_pct"), 2.00)
        _eq("volatility_aware.tp.vol_mult", (va.get("tp") or {}).get("vol_mult"), 0.40)
        _eq("volatility_aware.tp.cap_pct", (va.get("tp") or {}).get("cap_pct"), 2.50)
        _eq("volatility_aware.watchlist.vol_mult", (va.get("watchlist") or {}).get("vol_mult"), 0.40)
        _eq("volatility_aware.watchlist.cap_pct", (va.get("watchlist") or {}).get("cap_pct"), 2.50)

        bm = spec.get("band_multipliers") or {}
        _eq("band_multipliers.IMMINENT", bm.get("IMMINENT"), 0.33)
        _eq("band_multipliers.NEAR", bm.get("NEAR"), 1.00)
        _eq("band_multipliers.WATCH", bm.get("WATCH"), 2.00)

        out.append(CheckResult(ok, "Near scoring spec (values)", "; ".join(details) if details else "OK"))
    except Exception as e:
        out.append(CheckResult(False, "Near scoring spec (values)", str(e)))

    # Protocol anchor tag (prevents doc drift)
    try:
        root = Path(_repo_root())
        proto = root / f"St0ckOS_Protocol_{PROTOCOL_VERSION}.md"
        anchor = f"[NEAR_SCORING_SPEC {PROTOCOL_VERSION}]"
        if proto.exists():
            txt = proto.read_text(encoding="utf-8", errors="ignore")
            if anchor in txt:
                out.append(CheckResult(True, "Near scoring spec (Protocol anchor)", ""))
            else:
                out.append(CheckResult(False, "Near scoring spec (Protocol anchor)", f"Missing Protocol anchor tag: {anchor}"))
        else:
            out.append(CheckResult(False, "Near scoring spec (Protocol anchor)", f"Missing Protocol file: {proto.name}"))
    except Exception as e:
        out.append(CheckResult(False, "Near scoring spec (Protocol anchor)", str(e)))

    return out


def _check_convexity_pack_spec_snapshot() -> List[CheckResult]:
    """Guardrail: convexity pack thresholds + scenario weights are drift-sensitive."""
    out: List[CheckResult] = []
    try:
        from stockos_cockpit import convexity_pack

        spec = getattr(convexity_pack, "CONVEXITY_PACK_SPEC", None) or {}
        ok = True
        details: List[str] = []

        def _eq(path: str, got: object, exp: object):
            nonlocal ok
            if got != exp:
                ok = False
                details.append(f"{path} expected {exp} got {got}")

        _eq("spec_version", spec.get("spec_version"), PROTOCOL_VERSION)

        w = spec.get("scenario_weights") or {}
        _eq("scenario_weights.loss", w.get("loss"), 0.55)
        _eq("scenario_weights.tp1", w.get("tp1"), 0.30)
        _eq("scenario_weights.tp2", w.get("tp2"), 0.15)

        nt = spec.get("norm_thresholds") or {}
        conc = nt.get("concentration_hhi") or {}
        drag = nt.get("vol_drag") or {}
        fr = nt.get("friction") or {}

        _eq("norm_thresholds.concentration_hhi.lo", conc.get("lo"), 0.15)
        _eq("norm_thresholds.concentration_hhi.hi", conc.get("hi"), 0.30)
        _eq("norm_thresholds.vol_drag.lo", drag.get("lo"), 0.05)
        _eq("norm_thresholds.vol_drag.hi", drag.get("hi"), 0.15)
        _eq("norm_thresholds.friction.lo", fr.get("lo"), 0.20)
        _eq("norm_thresholds.friction.hi", fr.get("hi"), 0.45)

        out.append(CheckResult(ok, "Convexity pack spec (values)", "; ".join(details) if details else "OK"))
    except Exception as e:
        out.append(CheckResult(False, "Convexity pack spec (values)", str(e)))

    # Optional Protocol anchor tag (soft enforcement)
    try:
        root = Path(_repo_root())
        proto = root / f"St0ckOS_Protocol_{PROTOCOL_VERSION}.md"
        anchor = f"[CONVEXITY_PACK_SPEC {PROTOCOL_VERSION}]"
        if proto.exists():
            txt = proto.read_text(encoding="utf-8", errors="ignore")
            if anchor in txt:
                out.append(CheckResult(True, "Convexity pack spec (Protocol anchor)", ""))
            else:
                out.append(CheckResult(True, "⚠️ Convexity pack spec (Protocol anchor)", f"Missing optional anchor tag: {anchor}"))
        else:
            out.append(CheckResult(True, "⚠️ Convexity pack spec (Protocol anchor)", f"Missing Protocol file: {proto.name}"))
    except Exception:
        pass

    return out

def _check_regime_tp2_ping_hint() -> List[CheckResult]:
    """Guardrail: Protocol §9.2 regime ladder coupling is embedded into trigger pings.

    Why:
    - Removes manual TP2 math under time pressure (operational excellence).
    - Keeps advisory-only semantics (does not mutate workbook or plan).
    """
    out: List[CheckResult] = []
    try:
        from types import SimpleNamespace
        from stockos_cockpit.pings import make_trigger_ping

        # Defense posture → TP2 multiplier 0.75x (Protocol §9.2).
        regime = SimpleNamespace(
            posture_label="Defense-leaning (advisory)",
            regime_label="Risk-Off / Defensive (heuristic)",
        )

        ping = make_trigger_ping(
            ticker="TEST",
            triggered="TP1",
            account_mode="Sandbox",
            dashboard_mode="Single",
            time_mode="AUTO",
            current_price=105.0,
            trigger_px=105.0,
            context="",
            regime_context=regime,
            entry_px=100.0,
            tp2_px=110.0,
        )

        ok = ("RegimeAdj(adv):" in ping) and ("TP2->107.50" in ping) and ("x0.75" in ping)
        out.append(CheckResult(ok, "Regime TP2 ladder coupling (ping)", "OK" if ok else ping))
    except Exception as e:
        out.append(CheckResult(False, "Regime TP2 ladder coupling (ping)", str(e)))

    return out


def _check_default_sleeve_fallback() -> List[CheckResult]:
    """Guardrail: positions Sleeve is never blank (defaults to Core)."""
    out: List[CheckResult] = []
    try:
        import openpyxl
        from pathlib import Path
        from stockos_cockpit.workbook_io import load_positions_from_workbook
        from stockos_cockpit.registry import artifact_filenames

        root = Path(_repo_root())
        wb_path = root / artifact_filenames().get("workbook", "")
        if (not wb_path.exists()) or (not wb_path.name.endswith(".xlsx")):
            out.append(CheckResult(True, "⚠️ Default Sleeve fallback", f"Missing workbook: {wb_path.name}"))
            return out

        wb = openpyxl.load_workbook(wb_path, data_only=True)
        df, _, _ = load_positions_from_workbook(wb, "Week 1")
        if df is None or df.empty:
            out.append(CheckResult(True, "Default Sleeve fallback", "No rows; skipped"))
            return out
        if "Sleeve" not in df.columns:
            out.append(CheckResult(False, "Default Sleeve fallback", "Missing Sleeve column after load"))
            return out

        tick = df["Ticker"].astype(str).str.strip() if "Ticker" in df.columns else pd.Series([], dtype=str)
        slee = df["Sleeve"].astype(str).str.strip()
        bad_ct = int(((tick != "") & (slee == "")).sum()) if len(df) else 0
        ok = (bad_ct == 0)
        out.append(CheckResult(ok, "Default Sleeve fallback", "OK" if ok else f"Blank Sleeves: {bad_ct}"))
    except Exception as e:
        out.append(CheckResult(False, "Default Sleeve fallback", str(e)))

    return out


def _check_advisory_canonical_metric_eval() -> List[CheckResult]:
    """Guardrail: advisories can evaluate canonical metric keys (no silent 'UNKNOWN').

    Why this matters
    ----------------
    Delta/Plan operational handoffs often arrive as structured advisories (plan.json).
    If canonical metrics like DAYS_IN_TRADE / TRIGGER_DISTANCE_PCT fail to resolve,
    the cockpit silently downgrades them to UNKNOWN and the operator loses the handoff.
    """
    out: List[CheckResult] = []
    try:
        from stockos_cockpit.views import build_advisories_view

        pos_view = pd.DataFrame(
            [
                {
                    "Ticker": "AAPL",
                    "Days In Trade": 3,
                    "Price": 100.0,
                    "P/L %": 1.0,
                    "Stop Buffer %": 2.0,
                    "TP2 Gap %": 5.0,
                }
            ]
        )
        wl_view = pd.DataFrame(
            [
                {
                    "Ticker": "MSFT",
                    "Distance %": 0.40,  # already percent
                    "Trigger Px": 300.0,
                    "Price": 298.8,
                }
            ]
        )

        advisories = [
            {
                "priority": "HIGH",
                "ticker": "AAPL",
                "tag": "rotation",
                "text": "Runner time stop: if stalled, rotate.",
                "condition_numeric": {"metric": "DAYS_IN_TRADE", "op": ">=", "value": 3},
            },
            {
                "priority": "HIGH",
                "ticker": "MSFT",
                "tag": "entry",
                "text": "Trigger when within 0.5% of trigger.",
                "condition_numeric": {"metric": "TRIGGER_DISTANCE_PCT", "op": "<=", "value": 0.5},
            },
        ]

        df = build_advisories_view(advisories, pos_view=pos_view, wl_view=wl_view, price_map=None)

        # AAPL should trigger (3 >= 3)
        try:
            s_aapl = str(df.loc[df["Ticker"] == "AAPL", "Status"].iloc[0])
            mv_aapl = df.loc[df["Ticker"] == "AAPL", "MetricValue"].iloc[0]
            ok_aapl = (s_aapl == "TRIGGERED") and (mv_aapl is not None)
        except Exception:
            ok_aapl = False
        out.append(CheckResult(bool(ok_aapl), "Advisories eval: DAYS_IN_TRADE", "OK" if ok_aapl else str(df)))

        # MSFT should trigger (0.40 <= 0.5)
        try:
            s_msft = str(df.loc[df["Ticker"] == "MSFT", "Status"].iloc[0])
            mv_msft = df.loc[df["Ticker"] == "MSFT", "MetricValue"].iloc[0]
            ok_msft = (s_msft == "TRIGGERED") and (mv_msft is not None)
        except Exception:
            ok_msft = False
        out.append(CheckResult(bool(ok_msft), "Advisories eval: TRIGGER_DISTANCE_PCT", "OK" if ok_msft else str(df)))

    except Exception as e:
        out.append(CheckResult(False, "Advisories eval: canonical metrics", str(e)))

    return out



def run() -> int:
    results: List[CheckResult] = []
    results.append(_check_python_syntax())
    results.extend(_check_tab_imports_smoke())
    results.extend(_check_modular_core_imports_smoke())
    results.extend(_check_entrypoint_imports_smoke())
    results.append(_check_level_parser_self_test())
    results.append(_check_release_smoke_offline())
    results.append(_check_app_fallback_versions())
    results.extend(_check_docs_versions())
    results.extend(_check_stale_embedded_protocol_refs())
    results.extend(_check_canonical_spec_sentence())
    results.extend(_check_near_scoring_spec_snapshot())
    results.extend(_check_convexity_pack_spec_snapshot())
    results.extend(_check_regime_tp2_ping_hint())
    results.extend(_check_default_sleeve_fallback())
    results.extend(_check_advisory_canonical_metric_eval())
    results.extend(_check_emergency_handbook())
    results.extend(_check_ping_center_surfaces_emergency_handbook())
    results.extend(_check_customgpt_char_budget())
    results.append(_check_manifest_artifact_version_refs())
    results.append(_check_pointer_docs_backticked_versioned_refs())
    results.extend(_check_no_versioned_decision_log_refs())
    results.extend(_check_workbooks_version())
    results.extend(_check_workbooks_latestweek_sync())
    results.extend(_check_workbooks_week_table_contract())
    results.append(_check_workbook_commit_levels_xml_health())
    results.append(_check_bump_safety_dry_bump_on_clones())
    results.extend(_check_workbook_xml_health())
    results.append(_check_split_row_integrity())
    results.append(_check_split_row_aggregation_view())
    results.append(_check_yf_multiindex_flattener())
    results.append(_check_rolling_beta_ddof_consistency())
    results.append(_check_delta_detector_no_delta_on_identical())
    results.append(_check_delta_detector_split_row_no_false_buy())
    results.append(_check_delta_detector_fill_entry_price_no_event())
    results.append(_check_ping_signatures())
    results.append(_check_trigger_ping_optional_lines())
    results.append(_check_plan_normalization_trigger_px_backfill())
    results.append(_check_batch_trigger_ping_snapshot())
    results.append(_check_sleeve_normalization())
    results.extend(_check_bundle_hygiene())
    results.append(_check_no_globals_gating_account_cockpit())
    results.append(_check_no_pycache())

    ok_all = all(r.ok for r in results)

    header = f"St0ckOS QA Consistency — {PROTOCOL_VERSION} / cockpit {COCKPIT_VERSION} / templates {TRADING_OS_TEMPLATE_VERSION}"
    out_lines: List[str] = [header, ""]
    for r in results:
        mark = "✅" if r.ok else "❌"
        out_lines.append(f"{mark} {r.name}")
        if r.detail and (not r.ok or r.name.startswith("⚠️")):
            out_lines.append(f"   {r.detail}")

    output = "\n".join(out_lines).rstrip() + "\n"
    print(output, end="")

    # ---------------------------------------------------------------------
    # QA output artifact hygiene (repo-root)
    # ---------------------------------------------------------------------
    # Repo root must contain ONLY ONE canonical QA output for this protocol version:
    #   QA_OUTPUT_qa_consistency_{PROTOCOL_VERSION}.txt
    #
    # We intentionally do NOT write `QA_OUTPUT_qa_consistency.txt` to repo root.
    # If a legacy copy exists, delete it (or fail-fast if deletion is impossible).
    hygiene_ok = True
    try:
        root = Path(_repo_root())

        legacy = root / "QA_OUTPUT_qa_consistency.txt"
        if legacy.exists():
            try:
                legacy.unlink()
            except Exception as e:
                hygiene_ok = False
                print(
                    f"❌ QA output hygiene: could not delete legacy repo-root file {legacy.name}: {e}",
                    file=sys.stderr,
                )

        versioned = root / f"QA_OUTPUT_qa_consistency_{PROTOCOL_VERSION}.txt"
        try:
            versioned.write_text(output, encoding="utf-8")
        except Exception as e:
            hygiene_ok = False
            print(
                f"❌ QA output hygiene: could not write repo-root file {versioned.name}: {e}",
                file=sys.stderr,
            )

        # Optional convenience copy (NOT part of bundle): ~/.stockos_cockpit/QA_OUTPUT_qa_consistency_latest.txt
        try:
            local_dir = Path.home() / ".stockos_cockpit"
            local_dir.mkdir(parents=True, exist_ok=True)
            (local_dir / "QA_OUTPUT_qa_consistency_latest.txt").write_text(output, encoding="utf-8")
        except Exception:
            pass
    except Exception:
        hygiene_ok = False

    return 0 if (ok_all and hygiene_ok) else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(run())