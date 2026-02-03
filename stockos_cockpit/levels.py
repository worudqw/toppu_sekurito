"""Level parsing helpers (canonical, drift-resistant).

Release: v10.0.1 (2026-02-03)
Goal
----
Provide one tiny, well-tested parser for numeric levels that appear across the stack:
- floats/ints (already numeric)
- numeric strings ("123.45")
- range strings ("140-155", "140 – 155")  -> (min, max)
- safe handling of blanks and non-numerics ("", "N/A")

Notes
-----
- This is *not* a trading model component.
- Intended for UI + alert math + ping generation helpers only.
"""

from __future__ import annotations

from typing import Optional, Tuple
import re

import numpy as np
import pandas as pd

from .utils import safe_float


_RANGE_RE = re.compile(r"^\s*([0-9]*\.?[0-9]+)\s*[-–]\s*([0-9]*\.?[0-9]+)\s*$")


def parse_level_min(x: object) -> Optional[float]:
    """Parse a numeric level or a 'min-max' string; returns the min bound.

    Examples
    --------
    - 123.4 -> 123.4
    - "123.4" -> 123.4
    - "140-155" -> 140.0
    - "140 – 155" -> 140.0
    """
    if x is None:
        return None

    try:
        if isinstance(x, (int, float, np.number)):
            if pd.isna(x):
                return None
            return float(x)
    except Exception:
        pass

    s = str(x).strip()
    if not s:
        return None

    m = _RANGE_RE.match(s)
    if m:
        try:
            return float(m.group(1))
        except Exception:
            return None

    return safe_float(s)


def parse_level_range(x: object) -> Tuple[Optional[float], Optional[float]]:
    """Parse a numeric level or a 'min-max' string.

    Returns
    -------
    (min_level, max_level)

    Notes
    -----
    For scalar inputs, returns (value, None).
    """
    if x is None:
        return None, None

    try:
        if isinstance(x, (int, float, np.number)):
            if pd.isna(x):
                return None, None
            return float(x), None
    except Exception:
        pass

    s = str(x).strip()
    if not s:
        return None, None

    m = _RANGE_RE.match(s)
    if m:
        try:
            a = float(m.group(1))
            b = float(m.group(2))
            return (min(a, b), max(a, b))
        except Exception:
            return None, None

    v = safe_float(s)
    return v, None


# ---- tiny corpus (used by QA smoke) ----
_LEVEL_PARSE_CORPUS = [
    (None, None, (None, None)),
    ("", None, (None, None)),
    ("  ", None, (None, None)),
    ("N/A", None, (None, None)),
    (123, 123.0, (123.0, None)),
    (123.4, 123.4, (123.4, None)),
    ("123.4", 123.4, (123.4, None)),
    ("140-155", 140.0, (140.0, 155.0)),
    ("155-140", 155.0, (140.0, 155.0)),  # min() normalization
    ("140 – 155", 140.0, (140.0, 155.0)),
]


def self_test() -> Tuple[bool, str]:
    """Run a small deterministic corpus test for the parser.

    Returns
    -------
    (ok, report_str)
    """
    fails = []
    for x, exp_min, exp_rng in _LEVEL_PARSE_CORPUS:
        got_min = parse_level_min(x)
        got_rng = parse_level_range(x)

        if exp_min is None:
            if got_min is not None:
                fails.append((x, "min", exp_min, got_min))
        else:
            if got_min is None or abs(got_min - exp_min) > 1e-9:
                fails.append((x, "min", exp_min, got_min))

        exp_a, exp_b = exp_rng
        got_a, got_b = got_rng

        if exp_a is None:
            if got_a is not None:
                fails.append((x, "range.min", exp_a, got_a))
        else:
            if got_a is None or abs(got_a - exp_a) > 1e-9:
                fails.append((x, "range.min", exp_a, got_a))

        if exp_b is None:
            if got_b is not None:
                fails.append((x, "range.max", exp_b, got_b))
        else:
            if got_b is None or abs(got_b - exp_b) > 1e-9:
                fails.append((x, "range.max", exp_b, got_b))

    if not fails:
        return True, "OK"

    lines = ["FAILS:"]
    for x, k, exp, got in fails[:25]:
        lines.append(f"- {k}: input={x!r} expected={exp!r} got={got!r}")
    return False, "\n".join(lines)
