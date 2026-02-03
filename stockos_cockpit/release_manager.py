"""St0ckOS — Release Manager (governance + automated safety).

Release: v10.0.1 (2026-02-03)
Purpose
-------
Provide a safer, higher-level release bump command that enforces *bundle consistency*
without coupling DevRoom versioning to the St0ckOS protocol version.

Key invariants
--------------
- St0ckOS Protocol artifacts are versioned as v4.x.y (product lifecycle).
- DevRoom instruction bundle is versioned independently as v1.x.y (tooling lifecycle).
- Workbook (.xlsx) remains the single source of truth; cockpit must not mutate state.

This module intentionally wraps `stockos_cockpit.release_tools` and adds:
- decoupled header syncing for DevRoom docs
- an automatic QA safety gate (runs qa_consistency after bump)
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Iterable, Tuple, Optional

from .constants import COCKPIT_VERSION, DEVROOM_VERSION, PROTOCOL_VERSION
from .registry import artifact_filenames
from . import release_tools


_VERSION_RE = re.compile(r"^v\d+\.\d+\.\d+$")


def _repo_root() -> Path:
    # stockos_cockpit/release_manager.py → repo root is parent of package folder
    return Path(__file__).resolve().parents[1]


def _normalize_version(v: str) -> str:
    v = (v or "").strip()
    if not v:
        raise ValueError("target_version is empty")
    if not v.startswith("v"):
        v = "v" + v
    if not _VERSION_RE.match(v):
        raise ValueError(f"Invalid version format: {v!r}. Expected like 'v4.1.0'.")
    return v


def _update_md_header(md_path: Path, *, version: str, date_yyyy_mm_dd: str, build_id: Optional[str] = None) -> bool:
    """Best-effort: update only the first ~60 lines to avoid rewriting history."""
    try:
        raw = md_path.read_text(encoding="utf-8").splitlines()
    except Exception:
        return False

    changed = False
    head_n = min(60, len(raw))
    for i in range(head_n):
        before = raw[i]
        after = before

        # Version tags: only touch lines that are clearly header-ish to reduce accidental rewrites.
        if "Release" in before or before.startswith("#") or before.startswith("**Release") or before.startswith("Version:"):
            after = re.sub(r"\bv\d+\.\d+\.\d+\b", version, after)

        # Release date (only if line looks like a release header)
        if "Release" in before:
            after = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", date_yyyy_mm_dd, after)

        # Build id (header-ish lines only)
        if build_id and ("Build" in before or before.startswith("**Build") or "Build:" in before):
            after = re.sub(r"\b\d{4}-\d{2}-\d{2}\.\d+\b", build_id, after)

        if after != before:
            raw[i] = after
            changed = True

    if changed:
        try:
            md_path.write_text("\n".join(raw).rstrip() + "\n", encoding="utf-8")
        except Exception:
            return False
    return True




def _update_py_release_line(py_path: Path, *, version: str) -> bool:
    """Best-effort: update a top-of-file `Release: vX.Y.Z` line in a .py file.

    Notes
    -----
    - We only scan the first ~80 lines to avoid rewriting history or embedded docs.
    - This is a drift-reducer for LLM tooling; it has no runtime impact.
    """
    try:
        raw = py_path.read_text(encoding="utf-8").splitlines()
    except Exception:
        return False

    changed = False
    head_n = min(80, len(raw))
    for i in range(head_n):
        before = raw[i]
        if before.lstrip().startswith("Release: v"):
            after = re.sub(r"(Release:\s*)v\d+\.\d+\.\d+\b", rf"\g<1>{version}", before)
            if after != before:
                raw[i] = after
                changed = True

    if changed:
        try:
            py_path.write_text("\n".join(raw) + "\n", encoding="utf-8")
        except Exception:
            return False

    return changed


def _sync_python_release_lines(root: Path, *, version: str) -> int:
    """Sync `Release: ...` lines across `stockos_cockpit/*.py` (best-effort)."""
    n = 0
    pkg = (root / "stockos_cockpit").resolve()
    for p in sorted(pkg.glob("*.py")):
        if _update_py_release_line(p, version=version):
            n += 1
    return n

def _rename_if_exists(src: Path, dst: Path) -> bool:
    try:
        if not src.exists():
            return False
        if dst.exists():
            return False
        src.rename(dst)
        return True
    except Exception:
        return False


def _iter_markdowns(root: Path) -> Iterable[Path]:
    # Only bundle-root markdowns are considered canonical docs.
    # (We avoid editing random markdowns inside venvs, caches, etc.)
    return sorted([p for p in root.glob("*.md") if p.is_file()])


def bump(target_version: str) -> int:
    """Bump St0ckOS protocol artifacts to `target_version` with an automated QA gate.

    Steps
    -----
    1) Rename protocol-versioned artifacts (docs + workbooks) + sync workbook Config + update constants
       + sync markdown headers via `release_tools.bump(...)` (DevRoom stays decoupled via DEVROOM_VERSION).
    2) Run `qa_consistency` as a safety gate; return its exit code
    """
    root = _repo_root()
    v = _normalize_version(target_version)

    # Use UTC date for reproducibility across machines.
    rel_date = datetime.utcnow().strftime("%Y-%m-%d")

    # Build identifier: auto-increment for the day (keeps builds monotonic and human-readable).
    # Format: YYYY-MM-DD.N
    build_id = None
    try:
        parts = str(COCKPIT_VERSION).split(".")
        if len(parts) == 2 and parts[0] == rel_date and parts[1].isdigit():
            build_id = f"{rel_date}.{int(parts[1]) + 1}"
    except Exception:
        build_id = None
    if not build_id:
        build_id = f"{rel_date}.1"

    print(f"[release_manager] bump: {PROTOCOL_VERSION} → {v} (devroom={DEVROOM_VERSION}) root={root}")

    # 1) Delegate the risky bits (xlsx patching + file renames + python constants updates).
    #    Use release_tools' smarter header updater (keeps DevRoom version decoupled).
    release_tools.bump(
        v,
        date_yyyy_mm_dd=rel_date,
        build=build_id,
        edit_headers=True,
        sync_workbook=True,
        make_handbook=False,
        devroom_version=DEVROOM_VERSION,
    )

    # 2) Safety gate: run QA in a fresh interpreter so it picks up updated constants.
    print("\n[release_manager] running qa_consistency (safety gate)...\n")
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "stockos_cockpit.qa_consistency"],
            cwd=str(root),
            capture_output=True,
            text=True,
        )
        print(proc.stdout.rstrip())
        if proc.stderr:
            print(proc.stderr.rstrip(), file=sys.stderr)

        if proc.returncode != 0:
            print(
                "\n⚠️  P0 — QA consistency failed after bump.\n"
                "Do NOT ship this bundle until fixed.\n"
                "Most common causes: doc headers not updated, missing renamed artifacts, workbook Config mismatch.\n",
                file=sys.stderr,
            )
        return int(proc.returncode)
    except Exception as e:
        print(f"QA run failed: {e}", file=sys.stderr)
        return 2


def main() -> None:
    ap = argparse.ArgumentParser(description="St0ckOS Release Manager (safe bump + QA gate)")
    sub = ap.add_subparsers(dest="cmd")

    p_bump = sub.add_parser("bump", help="Bump protocol artifacts to a new version and run QA gate")
    p_bump.add_argument("target_version", help="Target protocol version (e.g. v4.1.0)")

    args = ap.parse_args()

    if args.cmd == "bump":
        code = bump(str(args.target_version))
        raise SystemExit(code)

    ap.print_help()
    raise SystemExit(1)


if __name__ == "__main__":  # pragma: no cover
    main()
