import streamlit as st

# Sticky global UI state (persists across reruns / file uploads)
if "global_autorefresh" not in st.session_state:
    st.session_state["global_autorefresh"] = True

# =========================================================
# St0ckOS Cockpit — Entry Point (thin)
# Release: v10.0.1 (2026-02-03.2)
# =========================================================
try:
    from stockos_cockpit.constants import (
        PROTOCOL_VERSION,
        COCKPIT_VERSION,
        DEFAULT_BENCHMARK,
        TRADING_OS_TEMPLATE_VERSION,
    )
except Exception:
    # Safe fallback if package import fails (keeps cockpit usable).
    PROTOCOL_VERSION = "v10.0.1"
    COCKPIT_VERSION = "2026-02-03.2"
    DEFAULT_BENCHMARK = "SPY"
    TRADING_OS_TEMPLATE_VERSION = PROTOCOL_VERSION


st.set_page_config(page_title="St0ckOS Cockpit", layout="wide")


def _read_bundle_workbook_versions():
    """Lightweight startup check: compare bundle workbook version vs constants.PROTOCOL_VERSION.

    This is an operator safety gate (P0 banner) to catch release drift:
    - constants.PROTOCOL_VERSION
    - workbook Config!B10 WorkbookVersion

    Best-effort only. If openpyxl is unavailable or workbooks are missing, we silently skip.
    """
    try:
        import openpyxl  # type: ignore
    except Exception:
        return []

    try:
        from pathlib import Path
        from stockos_cockpit.registry import WORKBOOK_CONFIG
    except Exception:
        return []

    root = Path(__file__).resolve().parent
    candidates = sorted(root.glob("T1-Workbook-*.xlsx"))

    # Prefer the expected filenames (when present)
    preferred = [p for p in candidates if PROTOCOL_VERSION in p.name]
    if preferred:
        candidates = preferred

    out = []
    for p in candidates[:4]:
        try:
            wb = openpyxl.load_workbook(p, data_only=True)
            if WORKBOOK_CONFIG.sheet_name not in wb.sheetnames:
                continue
            ws = wb[WORKBOOK_CONFIG.sheet_name]
            v = ws[WORKBOOK_CONFIG.version_cell].value
            b = ws[WORKBOOK_CONFIG.build_cell].value
            out.append((p.name, str(v).strip() if v is not None else None, str(b).strip() if b is not None else None))
        except Exception:
            continue
    return out


# P0 Warning Banner (startup safety gate)
try:
    metas = _read_bundle_workbook_versions()
    mismatches = [(fn, v, b) for (fn, v, b) in metas if v and v != PROTOCOL_VERSION]
    if mismatches:
        lines = []
        for fn, v, b in mismatches:
            lines.append(f"- {fn}: Config!B10={v} (Build={b})")
        st.error(
            "⚠️ P0 — PROTOCOL DRIFT DETECTED\n\n"
            f"`constants.PROTOCOL_VERSION` = **{PROTOCOL_VERSION}**\n\n"
            "Workbook template version mismatch (bundle templates must match protocol):\n"
            + "\n".join(lines)
            + "\n\nFix: run `python -m stockos_cockpit.release_manager bump vX.Y.Z` (or patch workbook Config!B10/B11).",
            icon="⚠️",
        )
except Exception:
    # Best-effort only: never block the cockpit.
    pass


# Install optional UI enhancements (safe, best-effort)
try:
    from stockos_cockpit.views import install_asset_frame

    install_asset_frame()
except Exception:
    pass


# Sidebar: build info (single-view by default)
st.sidebar.caption(f"Protocol: {PROTOCOL_VERSION}  |  Build: {COCKPIT_VERSION}")

# ---------------------------------------------------------
# Split View Sunset (THE ZENITH hotfix)
from stockos_cockpit.account_cockpit import run_account_cockpit

run_account_cockpit()