"""St0ckOS — Central registry (anti-drift).

Release: v10.0.1 (2026-02-03)
Purpose
-------
Keep the most drift-prone *names* in one place:
- artifact filenames
- workbook Config cell locations
- stable default context tickers

Non-goals
---------
- This is not a state machine.
- This is not a configuration system for trading logic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from .constants import PROTOCOL_VERSION, DEVROOM_VERSION, COCKPIT_VERSION, TRADING_OS_TEMPLATE_VERSION, DEFAULT_BENCHMARK


@dataclass(frozen=True)
class WorkbookConfigCells:
    sheet_name: str = "Config"
    version_cell: str = "B10"  # Config!WorkbookVersion
    build_cell: str = "B11"    # Config!WorkbookBuild
    profile_cell: str = "B12"  # Config!WorkbookProfile (Sandbox|Production) — REQUIRED v3.5+
    note_cell: str = "B13"     # Optional: human note about the workbook clone / expectations
    label_cell: str = "B14"    # Optional: human label (e.g., "Rollover IRA", "Cash")



WORKBOOK_CONFIG = WorkbookConfigCells()


def artifact_filenames(protocol_version: str | None = None) -> Dict[str, str]:
    """Canonical filenames shipped in a production bundle.

    Notes
    -----
    - `protocol_version` defaults to the in-code PROTOCOL_VERSION to keep call sites simple.
    - DevRoom knowledge artifacts are versioned independently (DEVROOM_VERSION).
    """
    v = (protocol_version or PROTOCOL_VERSION).strip()
    return {
        "protocol": f"St0ckOS_Protocol_{v}.md",
        "templates": f"St0ckOS_Command_Templates_{v}.md",
        "workflow": f"St0ckOS_Workflow_Overview_{v}.md",
        "manifest": f"St0ckOS_Manifest_{v}.md",
        "customgpt": f"St0ckOS_CustomGPT_Instructions_{v}_St0ckOS.md",
        "customgpt_devroom": f"St0ckOS_CustomGPT_Instructions_{DEVROOM_VERSION}_DevRoom.md",
        "architecture_map": f"St0ckOS_Architecture_Map_{v}.md",
        "schema_map": f"St0ckOS_Schema_Map_{v}.md",
        "handbook": f"St0ckOS_Handbook_{v}.md",
        "emergency_handbook_md": f"St0ckOS_Emergency_Handbook_{v}.md",
        "emergency_handbook_pdf": f"St0ckOS_Emergency_Handbook_{v}.pdf",
        "decision_log": f"St0ckOS_Decision_Log_{v}.md",
        "qa_nextsteps": f"QA_Engineering_NextSteps_{v}.md",
        "innovation_nextsteps": f"Innovation_Engineering_NextSteps_{v}.md",
        "workbook": f"T1-Workbook-Sandbox-{v}.xlsx",
        "workbook_production": f"T1-Workbook-Production-{v}.xlsx",
        "patch_notes": "St0ckOS_PatchNotes_2026-02-03.md",
        "app": "app.py",
        "requirements": "requirements.txt",
    }


# =========================
# Workbook contract: named ranges (integrity checks)
# =========================
# NOTE: These are *workbook template* expectations. They are used only for
# deterministic integrity warnings — never to mutate state.
#
# The bundle ships two workbook clones (Sandbox + Production). We keep the
# required list small so it stays stable and low-maintenance.

REQUIRED_NAMED_RANGES_COMMON: List[str] = [
    # Config metadata (global; used for drift detection / operator safety banners)
    "St0ckOS_WorkbookVersion",   # -> Config!B10
    "St0ckOS_WorkbookBuild",     # -> Config!B11
    "St0ckOS_WorkbookProfile",   # -> Config!B12
    "St0ckOS_AccountLabel",      # -> Config!B14 (optional value, but name should exist)
]


def required_named_ranges_for_profile(profile: str | None = None) -> List[str]:
    """Return the required workbook named ranges for a given profile.

    Parameters
    ----------
    profile:
        Workbook profile string from Config!B12 (e.g., "Sandbox" or "Production").

    Returns
    -------
    list[str]
        Small list of expected defined names. Missing names become *warnings* only.
    """
    p = str(profile or "").strip().lower()
    base = list(REQUIRED_NAMED_RANGES_COMMON)

    # Future-proofing hook: allow profile-specific requirements if we ever add them.
    if p.startswith("prod"):
        return base
    if p.startswith("sand"):
        return base

    return base


def default_context_pack_tickers(include_sectors: bool = False) -> List[str]:
    """Stable, bounded list of tickers for Regime Context Pack.

    Notes
    -----
    - This is deliberately small and ETF-heavy to reduce data fragility.
    - The pack is advisory only and should never be treated as authoritative
      versus workbook/plan.
    """
    core = [
        DEFAULT_BENCHMARK,  # SPY
        "QQQ",
        "IWM",
        "RSP",   # equal-weight SPY proxy (participation)
        "^VIX",  # volatility proxy
        "TLT",   # long duration
        "IEF",   # intermediate duration
        "HYG",   # high yield credit
        "GLD",   # gold
        "USO",   # oil proxy
    ]

    if not include_sectors:
        return core

    sectors = [
        "XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLU", "XLB", "XLRE"
    ]
    return core + sectors