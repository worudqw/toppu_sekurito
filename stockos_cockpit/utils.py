"""Shared utilities (pure-ish helpers).

Release: v10.0.1 (2026-02-03)
Notes
-----
- Keep helpers deterministic and side-effect free where possible.
- Workbook (.xlsx) remains the state machine (authoritative).
- These helpers exist to reduce copy/paste drift across cockpit modules.
"""

from __future__ import annotations

import re
from datetime import date as _date
from typing import Any, Dict, List, Optional

# Week tab helpers (anti-drift: keep Week # selection deterministic)
_WEEK_RE = re.compile(r"\bweek\s*(\d+)\b", re.IGNORECASE)

def infer_week_number(name: str) -> int:
    """Extract week number from a tab name like 'Week 2' (returns -1 if not found)."""
    if not name:
        return -1
    m = _WEEK_RE.search(str(name))
    return int(m.group(1)) if m else -1

def max_week_number(sheetnames: List[str]) -> int:
    """Return the max Week # in a workbook's sheetnames (returns -1 if none)."""
    nums = [infer_week_number(s) for s in (sheetnames or [])]
    nums = [n for n in nums if n >= 0]
    return max(nums) if nums else -1


import numpy as np
import pandas as pd

# Trading-day helpers (deterministic; weekdays-only approximation)
def trading_days_between(start: _date, end: _date, *, clamp_nonnegative: bool = True) -> Optional[int]:
    """Return business-day count between start (inclusive) and end (exclusive).

    Notes
    -----
    - Deterministic approximation of "trading days" (weekdays only; does not model market holidays).
    - Used for time stops and DAYS_IN_TRADE advisory metrics (UI-only).
    """
    try:
        if start is None or end is None:
            return None
        s = np.datetime64(start)
        e = np.datetime64(end)
        n = int(np.busday_count(s, e))
        if clamp_nonnegative and n < 0:
            return 0
        return n
    except Exception:
        return None


def trading_days_since(start: _date, as_of: Optional[_date] = None) -> Optional[int]:
    """Return trading-day count from start date to as_of (default: today)."""
    try:
        end = as_of or _date.today()
        return trading_days_between(start, end)
    except Exception:
        return None



_NUM_RE = re.compile(r"^[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$")


def safe_float(x: object) -> Optional[float]:
    """Best-effort float conversion.

    Returns None on blanks/NaN/None/unparseable.

    v4.4 hardening
    --------------
    - Accepts common *string* numeric formats that otherwise break silently:
      - "$123.45" → 123.45
      - "1,234.56" → 1234.56
      - "(123.45)" → -123.45
      - "12.3%" → 12.3  (no implicit /100 conversion; caller owns semantics)
    - Remains strict enough to avoid scraping numbers from arbitrary text.
    """
    try:
        if x is None:
            return None

        # bool is a subclass of int; treat as non-numeric input for safety.
        if isinstance(x, bool):
            return None

        if isinstance(x, (int, float, np.number)):
            v = float(x)
            if isinstance(v, float) and np.isnan(v):
                return None
            return v

        s = str(x).strip()
        if s == "":
            return None

        if s.lower() in {"nan", "none", "null"}:
            return None

        neg = False
        if s.startswith("(") and s.endswith(")"):
            neg = True
            s = s[1:-1].strip()

        # Common adornments
        s = s.replace(",", "")
        s = re.sub(r"^[\$€£]", "", s)
        s = re.sub(r"[\$€£]$", "", s).strip()

        if s.endswith("%"):
            s = s[:-1].strip()

        if not _NUM_RE.match(s):
            return None

        v = float(s)
        if isinstance(v, float) and np.isnan(v):
            return None
        if neg:
            v = -v
        return v
    except Exception:
        return None


def safe_int(x: object) -> Optional[int]:
    """Best-effort int conversion (blank/NaN safe)."""
    v = safe_float(x)
    if v is None:
        return None
    try:
        return int(float(v))
    except Exception:
        return None


def normalize_header(x: str) -> str:
    s = str(x or "").strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s


def is_auto_token(x: Optional[str]) -> bool:
    if x is None:
        return True
    s = str(x).strip()
    if s == "":
        return True
    return s.upper() in {"AUTO", "LATEST"}


def parse_first_float(text: str) -> Optional[float]:
    """Best-effort: extract the first float from a string (e.g., 'Entry L1 @ 123.45')."""
    try:
        if text is None:
            return None
        m = re.search(r"(-?\d+(?:\.\d+)?)", str(text))
        if not m:
            return None
        return float(m.group(1))
    except Exception:
        return None


def infer_trigger_type(trigger_text: str) -> str:
    """Map freeform trigger text → cockpit-compatible Trigger Ping type."""
    s = str(trigger_text or "").upper()
    # Order matters (more specific first)
    if "ENTRY L2" in s:
        return "Entry L2"
    if "ENTRY L1" in s:
        return "Entry L1"
    if "TP2" in s:
        return "TP2"
    if "TP1" in s:
        return "TP1"
    if "INVALID" in s or "STOP" in s:
        return "Invalidation"
    return "Entry L1"


def norm_tier(x: object) -> str:
    """Normalize watchlist tier tokens (PRIMARY/RESERVE)."""
    s = str(x or "").upper().strip()
    if s in {"PRIMARY", "PRI", "P"}:
        return "PRIMARY"
    if s in {"RESERVE", "RES", "R"}:
        return "RESERVE"
    return ""


def norm_sleeve(x: object) -> str:
    """Normalize sleeve taxonomy.

    Canonical sleeves (v4.4):
    - Core
    - Conviction
    - Hedge (additive; backward compatible)

    Unknown sleeves are preserved as Title Case.
    """
    s = str(x or "").strip()
    if s == "":
        return ""
    u = s.upper().strip()

    if u in {"CONVICTION", "CONV"}:
        return "Conviction"
    if u in {"CORE"}:
        return "Core"
    if u in {"HEDGE", "HED"}:
        return "Hedge"
    if u in {"MIXED"}:
        return "Mixed"
    return s.title()


def infer_trigger_px(item: Dict[str, Any], trigger_type: Optional[str] = None) -> Optional[float]:
    """Strict trigger level extraction (Protocol-aligned).

    Protocol v4.3+ contract: `trigger_px` is REQUIRED for watchlist items.
    This helper intentionally does **not** fall back to entry_l1/entry_l2 because
    that permissiveness can mask lazy/ambiguous plans.
    """
    if not isinstance(item, dict):
        return None
    # trigger_type is currently unused but retained for future extensibility.
    return safe_float(item.get("trigger_px"))


def pick_num(d: Dict[str, Any], keys: List[str]) -> Optional[float]:
    """Best-effort extract of a numeric field from a dict.

    Supports:
    - Flat keys
    - Common nested containers (plan.json tolerant)
    """
    if not isinstance(d, dict):
        return None

    try:
        for k in keys:
            if k in d:
                v = safe_float(d.get(k))
                if v is not None:
                    return v

        for nk in ("sizing", "size", "allocation", "alloc", "risk", "levels", "trade", "setup"):
            sub = d.get(nk)
            if isinstance(sub, dict):
                for k in keys:
                    if k in sub:
                        v = safe_float(sub.get(k))
                        if v is not None:
                            return v
    except Exception:
        return None

    return None
