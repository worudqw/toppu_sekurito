"""Time / market session helpers.

Release: v10.0.1 (2026-02-03)
Notes:
- us_market_open_now() uses simple weekday + 9:30–16:00 ET logic.
- It does NOT account for market holidays / half-days (kept minimal-risk).
"""

from __future__ import annotations

from datetime import datetime
from datetime import time as dt_time

try:
    from zoneinfo import ZoneInfo  # py3.9+
except Exception:  # pragma: no cover
    ZoneInfo = None


def interval_to_seconds(interval: str) -> int:
    s = str(interval).strip().lower()
    if s.endswith("m") and s[:-1].isdigit():
        return int(s[:-1]) * 60
    if s.endswith("h") and s[:-1].isdigit():
        return int(s[:-1]) * 60 * 60
    if s.endswith("d") and s[:-1].isdigit():
        return int(s[:-1]) * 24 * 60 * 60
    return 60  # fallback


def us_market_open_now() -> bool:
    """US equities regular trading hours (RTH): weekdays 9:30–16:00 ET.

    Degrades gracefully:
    - If ZoneInfo is unavailable, returns True (keeps cockpit usable).
    """
    if ZoneInfo is None:
        return True  # degrade gracefully if zoneinfo missing

    now_et = datetime.now(tz=ZoneInfo("America/New_York"))
    if now_et.weekday() >= 5:
        return False

    t = now_et.time()
    return (t >= dt_time(9, 30)) and (t < dt_time(16, 0))


def now_str_local() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def now_et_str() -> str:
    if ZoneInfo is None:
        return now_str_local()
    return datetime.now(tz=ZoneInfo("America/New_York")).strftime("%Y-%m-%d %H:%M:%S %Z")
