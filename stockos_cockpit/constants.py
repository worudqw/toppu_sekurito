"""St0ckOS Cockpit constants.
Release: v10.0.1 (2026-02-03)
Notes
-----
- PROTOCOL_VERSION is the canonical version string used by:
  - docs headers + filenames
  - template headers in generated ping blocks
  - bundle QA checks
- COCKPIT_VERSION is a build identifier (date-based) used for operator debugging.

Hard rule
---------
Workbook (.xlsx) is the single source of truth (state machine).
"""

# =========================
# Bundle identity
# =========================

# Protocol version (docs + templates)
PROTOCOL_VERSION = "v10.0.1"
# Build identifier (date-based; operator debugging)
COCKPIT_VERSION = "2026-02-03.2"
# =========================
# Defaults
# =========================

# Plan / dashboard defaults
DEFAULT_BENCHMARK = "SPY"

# Keep command templates stable by default (anti-drift).
# This value is ONLY used in generated ping blocks that include an explicit version tag.
TRADING_OS_TEMPLATE_VERSION = "v10.0.1"
# =========================
# DevRoom knowledge pack
# =========================

# DevRoom CustomGPT instruction bundle version (docs only; not used by cockpit runtime).
DEVROOM_VERSION = "v4.0.0"