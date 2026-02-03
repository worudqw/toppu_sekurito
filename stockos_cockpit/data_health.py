"""Data health & freshness indicators.

Release: v10.0.1 (2026-02-03)
Goal:
- Prevent stale/partial data from *looking* valid.
- Provide a small, explicit pipeline: collect signals → score → display.

Non-goal:
- Do NOT change trading logic, alert semantics, or protocol fields.
  This module is indicators-only.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, asdict
from datetime import datetime, date
from typing import Any, Dict, List, Optional

import pandas as pd

from .plan_io import canonical_plan_hash
from .utils import safe_float


def _file_age_seconds(path: str, now_ts: Optional[float] = None) -> Optional[float]:
    try:
        if not path or not os.path.exists(path):
            return None
        now_ts = float(now_ts) if now_ts is not None else datetime.now().timestamp()
        return now_ts - os.path.getmtime(path)
    except Exception:
        return None


def _hash_bytes(raw: Optional[bytes]) -> Optional[str]:
    if not raw:
        return None
    try:
        return hashlib.md5(raw).hexdigest()
    except Exception:
        return None


def _parse_date_maybe(x) -> Optional[date]:
    if x is None or str(x).strip() == "":
        return None
    try:
        return pd.to_datetime(x).date()
    except Exception:
        return None


def _parse_datetime_maybe(x) -> Optional[datetime]:
    if x is None or str(x).strip() == "":
        return None
    try:
        ts = pd.to_datetime(x)
        if isinstance(ts, pd.Timestamp):
            return ts.to_pydatetime()
        return ts
    except Exception:
        return None


@dataclass
class DataHealth:
    status: str  # OK / WARN / BAD
    warnings: List[str]

    workbook_source: str
    workbook_hash: Optional[str]
    workbook_file_age_s: Optional[float]

    plan_source: str
    plan_as_of: Optional[str]
    plan_age_days: Optional[int]
    plan_hash: Optional[str]
    plan_file_age_s: Optional[float]

    prices_mode: str  # LIVE (yfinance)
    interval: str
    prices_as_of: Optional[str]
    prices_age_min: Optional[float]
    coverage_pct: Optional[float]
    missing_tickers: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_data_health(
    *,
    workbook_source: str,
    workbook_bytes: Optional[bytes],
    workbook_path: Optional[str],
    plan_source: str,
    plan: Dict[str, Any],
    plan_raw_text: Optional[str],
    plan_path: Optional[str],
    prices_mode: str,
    interval: str,
    market_open_hint: Optional[bool],
    refresh_seconds: Optional[int],
    expected_tickers: List[str],
    latest_prices: Dict[str, float],
    price_long: Optional[pd.DataFrame],
) -> DataHealth:
    """Collect + score a minimal set of health/freshness signals."""
    warnings: List[str] = []

    now = datetime.now()
    today = now.date()

    # Workbook
    wb_hash = _hash_bytes(workbook_bytes)
    wb_file_age_s = _file_age_seconds(workbook_path, now_ts=now.timestamp()) if workbook_path else None

    if workbook_source.lower().startswith("use last saved") and (wb_file_age_s is not None):
        # 6h is a reasonable reminder; doesn't block execution.
        if wb_file_age_s > 6 * 3600:
            warnings.append(f"Workbook is from persistence and is ~{wb_file_age_s/3600:.1f}h old (double-check it's current).")

    # Plan freshness
    plan_as_of_date = _parse_date_maybe(plan.get("as_of"))
    plan_age_days = None
    if plan_as_of_date is not None:
        plan_age_days = (today - plan_as_of_date).days
        if plan_age_days >= 2:
            warnings.append(f"Plan 'as_of' is {plan_as_of_date} ({plan_age_days} days old).")

    plan_file_age_s = _file_age_seconds(plan_path, now_ts=now.timestamp()) if plan_path else None
    if plan_source.lower().startswith("use last saved") and (plan_file_age_s is not None):
        if plan_file_age_s > 6 * 3600:
            warnings.append(f"Plan is from persistence and is ~{plan_file_age_s/3600:.1f}h old (double-check it's current).")


    # Protocol integrity (v5.0): watchlist items must include numeric trigger_px
    missing_trigger_px: List[str] = []
    try:
        for it in plan.get("watchlist", []) or []:
            if not isinstance(it, dict):
                continue
            t = str(it.get("ticker") or "").upper().strip()
            if not t:
                continue
            trig = safe_float(it.get("trigger_px"))
            if trig is None or trig <= 0:
                missing_trigger_px.append(t)
    except Exception:
        missing_trigger_px = []

    if missing_trigger_px:
        warnings.append(
            f"Protocol v5.0: watchlist items missing numeric trigger_px ({', '.join(missing_trigger_px[:10])}{'…' if len(missing_trigger_px)>10 else ''})."
        )

    # Prefer plan-provided hash; else compute a canonical hash (stable across formatting)
    plan_hash = None
    try:
        if isinstance(plan.get("plan_hash"), str) and plan.get("plan_hash").strip():
            plan_hash = plan.get("plan_hash").strip()
        elif isinstance(plan, dict) and plan:
            plan_hash = canonical_plan_hash(plan)
        elif plan_raw_text:
            plan_hash = hashlib.md5(plan_raw_text.encode("utf-8")).hexdigest()
    except Exception:
        plan_hash = None

    # Price provider / mode warnings
    pm = str(prices_mode or "").lower()
    if ("stooq" in pm) or ("fallback" in pm):
        warnings.append("Price feed fallback active: Stooq daily close (may be delayed). Prefer yfinance when available.")

    # Prices freshness
    prices_as_of = None
    prices_age_min = None

    if price_long is not None and not price_long.empty and "Date" in price_long.columns:
        dt_max = _parse_datetime_maybe(price_long["Date"].max())
        if dt_max is not None:
            prices_as_of = dt_max.isoformat(sep=" ", timespec="seconds")
            prices_age_min = (now - dt_max).total_seconds() / 60.0

    # Coverage
    exp = [str(t).upper().strip() for t in (expected_tickers or []) if str(t).strip()]
    exp_set = set(exp)
    got_set = set([str(t).upper().strip() for t in (latest_prices or {}).keys() if str(t).strip()])
    missing = sorted(list(exp_set - got_set))

    coverage_pct = None
    if len(exp_set) > 0:
        coverage_pct = 100.0 * (len(exp_set) - len(missing)) / len(exp_set)
        if coverage_pct < 100.0:
            warnings.append(
                f"Quote coverage is {coverage_pct:.0f}% (missing: {', '.join(missing[:10])}{'…' if len(missing)>10 else ''})."
            )
        if coverage_pct == 0:
            warnings.append("Quote coverage is 0% (no latest prices for expected tickers).")

    # Interval-aware staleness heuristics (indicators only)
    interval_lc = str(interval or "").lower().strip()
    if prices_as_of is None:
        warnings.append("No price bars loaded yet (cannot assess freshness).")

    else:
        # Daily bars: compare date component, not minutes
        if interval_lc.endswith("d"):
            as_of_date = _parse_date_maybe(prices_as_of)
            if as_of_date is not None:
                # Only warn if data is older than yesterday
                if (today - as_of_date).days >= 2:
                    warnings.append(f"Daily bars look stale: last bar date is {as_of_date}.")

        # Intraday bars: compare minutes
        if interval_lc.endswith("m") or interval_lc.endswith("h"):
            if prices_age_min is not None:
                # Use refresh_seconds if provided, else a conservative 10 min heuristic
                target_min = 10.0
                if refresh_seconds:
                    target_min = max(2.0, (float(refresh_seconds) / 60.0) * 2.5)

                if prices_age_min > target_min and market_open_hint is True:
                    warnings.append(
                        f"Intraday bars are ~{prices_age_min:.1f} min old (expected ~{target_min:.1f} min while market is open).")

    # Overall status
    status = "OK"
    if warnings:
        status = "WARN"
    if any("0%" in w for w in warnings) and any("coverage" in w.lower() for w in warnings):
        status = "BAD"

    return DataHealth(
        status=status,
        warnings=warnings,
        workbook_source=workbook_source or "",
        workbook_hash=wb_hash,
        workbook_file_age_s=wb_file_age_s,
        plan_source=plan_source or "",
        plan_as_of=str(plan.get("as_of") or "") or None,
        plan_age_days=plan_age_days,
        plan_hash=plan_hash,
        plan_file_age_s=plan_file_age_s,
        prices_mode=prices_mode,
        interval=interval,
        prices_as_of=prices_as_of,
        prices_age_min=prices_age_min,
        coverage_pct=coverage_pct,
        missing_tickers=missing,
    )
