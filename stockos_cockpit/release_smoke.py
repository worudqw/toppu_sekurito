"""Release smoke checks (scenario-driven, no trading logic).

Release: v10.0.1 (2026-02-03)
Goal
----
Complement `qa_consistency` (drift/metadata checks) with a lightweight scenario smoke:
- parse workbook(s)
- validate plan schema (if provided)
- build views + alerts (offline-safe)
- exercise ping generators (skeletons + a minimal trigger)

This is intentionally conservative:
- No live price fetching (no network dependency)
- No trading recommendations
- No workbook writes
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import json
import re
import traceback

import numpy as np
import pandas as pd

from . import workbook_io, plan_io, views, pings, watchlist_validation
from .constants import PROTOCOL_VERSION, COCKPIT_VERSION, DEFAULT_BENCHMARK


@dataclass
class SmokeStep:
    name: str
    ok: bool
    detail: str = ""


def _find_bundle_workbooks(root: Path) -> List[Path]:
    cands = sorted(root.glob("T1-Workbook-*.xlsx"))
    # Prefer current protocol version when present
    preferred = [p for p in cands if PROTOCOL_VERSION in p.name]
    return preferred if preferred else cands



def _pick_latest_week_tab(sheetnames: List[str]) -> Optional[str]:
    """Pick the highest Week N sheet when present; otherwise pick the first sheet that starts with 'Week'."""
    best_n = -1
    best_name: Optional[str] = None
    for name in (sheetnames or []):
        m = re.match(r"^Week\s+(\d+)\s*$", str(name).strip(), flags=re.IGNORECASE)
        if m:
            try:
                n = int(m.group(1))
                if n > best_n:
                    best_n = n
                    best_name = name
            except Exception:
                continue
    if best_name:
        return best_name
    for name in (sheetnames or []):
        if str(name).strip().lower().startswith("week"):
            return name
    return sheetnames[0] if sheetnames else None


def _read_workbook_profile(wb) -> str:
    try:
        from .registry import WORKBOOK_CONFIG
        cfg = WORKBOOK_CONFIG.sheet_name
        if cfg in wb.sheetnames:
            ws = wb[cfg]
            v = ws[WORKBOOK_CONFIG.profile_cell].value
            s = str(v).strip() if v is not None else ""
            if s:
                return s
    except Exception:
        pass
    return "Sandbox"

def _ensure_plan_obj(plan_obj: Optional[Dict[str, Any]], workbook_profile: str) -> Dict[str, Any]:
    """Return a minimally valid Plan Packet object.

    Notes
    -----
    - When no plan is provided, we inject a tiny synthetic watchlist item so watchlist validation is exercised.
    - When a plan is provided (file/in-memory), we do NOT mutate its watchlist content.
    """
    is_synthetic = plan_obj is None
    out: Dict[str, Any] = dict(plan_obj or {})
    out.setdefault("as_of", str(pd.Timestamp.utcnow().date()))
    out.setdefault("account_mode", workbook_profile or "Sandbox")
    out.setdefault("protocol_version", PROTOCOL_VERSION)
    out.setdefault("benchmark", DEFAULT_BENCHMARK)
    out.setdefault("positions", out.get("positions") or [])

    if is_synthetic:
        out.setdefault(
            "watchlist",
            [
                {
                    "ticker": str(DEFAULT_BENCHMARK).upper(),
                    "trigger": "Synthetic fixture (smoke)",
                    "action": "None",
                    "trigger_type": "Entry L1",
                    "trigger_px": 100.0,
                }
            ],
        )
    else:
        out.setdefault("watchlist", out.get("watchlist") or [])
    return out

def run(
    *,
    root: str | Path = ".",
    plan_path: Optional[str | Path] = None,
    plan_obj: Optional[Dict[str, Any]] = None,
    quiet: bool = False,
) -> Tuple[int, List[SmokeStep]]:
    """Run release smoke checks.

    Returns
    -------
    (exit_code, steps)
    """
    rootp = Path(root).resolve()
    steps: List[SmokeStep] = []

    # 0) imports (cheap)
    steps.append(SmokeStep("Import core modules", True, f"Protocol={PROTOCOL_VERSION} Build={COCKPIT_VERSION}"))

    # 1) load plan (optional)
    loaded_plan: Optional[Dict[str, Any]] = None
    if plan_obj is not None:
        loaded_plan = dict(plan_obj)
        steps.append(SmokeStep("Plan input (in-memory)", True, "Provided by caller"))
    elif plan_path is not None:
        try:
            txt = Path(plan_path).read_text(encoding="utf-8")
            loaded_plan = json.loads(txt)
            steps.append(SmokeStep("Plan input (file)", True, str(plan_path)))
        except Exception as e:
            steps.append(SmokeStep("Plan input (file)", False, f"{e}"))
            loaded_plan = None
    else:
        steps.append(SmokeStep("Plan input", True, "None (using minimal synthetic plan)"))

    # 2) locate workbooks
    wbs = _find_bundle_workbooks(rootp)
    if not wbs:
        steps.append(SmokeStep("Locate workbooks", False, f"No T1-Workbook-*.xlsx found under {rootp}"))
        return 1, steps
    steps.append(SmokeStep("Locate workbooks", True, f"{len(wbs)} found"))

    # 3) parse each workbook
    any_fail = False
    for wb_path in wbs[:4]:
        label = wb_path.name
        try:
            wb = workbook_io.workbook_from_path(wb_path)
            week_tab = _pick_latest_week_tab(getattr(wb, "sheetnames", []) or [])
            if not week_tab:
                raise RuntimeError("No sheets found (cannot pick Week tab).")
            positions_df, restricted, metrics = workbook_io.load_positions_from_workbook(wb, week_tab)
            profile = _read_workbook_profile(wb)
            steps.append(SmokeStep(f"Workbook parse: {label}", True, f"Tab={week_tab} Open={len(positions_df)} Restricted={len(restricted)} Profile={profile}"))
        except Exception as e:

            any_fail = True
            steps.append(SmokeStep(f"Workbook parse: {label}", False, f"{e}"))
            continue

        # 4) plan schema validation (best-effort)
        try:
            plan = _ensure_plan_obj(loaded_plan, profile)
            # plan_io helpers
            plan_by = plan_io.extract_plan_by_ticker(plan)
            # watchlist validation
            wl_df, wl_ok = watchlist_validation.validate_watchlist_items(plan.get("watchlist"))
            if not wl_ok:
                steps.append(SmokeStep(f"Plan watchlist validation: {label}", False, "Missing fields in watchlist"))
                any_fail = True
            else:
                steps.append(SmokeStep(f"Plan watchlist validation: {label}", True, "OK"))
        except Exception as e:
            any_fail = True
            steps.append(SmokeStep(f"Plan validation: {label}", False, f"{e}"))
            continue

        # 5) build views + alerts (offline-safe)
        try:
            # offline-safe: empty prices/returns
            latest_prices: Dict[str, float] = {}
            spy_returns = pd.Series(dtype=float, name=DEFAULT_BENCHMARK)
            all_returns = pd.DataFrame()
            pos_open = positions_df if isinstance(positions_df, pd.DataFrame) else pd.DataFrame()
            pos_view = views.build_positions_view(
                positions_open=pos_open,
                plan_by_ticker=plan_by,
                latest_prices=latest_prices,
                spy_returns=spy_returns,
                all_returns=all_returns,
            )
            alerts = views.build_alerts(pos_view, near_pct=0.5)
            steps.append(SmokeStep(f"Views+alerts: {label}", True, f"pos_view={len(pos_view)} alerts={len(alerts)}"))
        except Exception as e:
            any_fail = True
            steps.append(SmokeStep(f"Views+alerts: {label}", False, f"{e}"))
            continue

        # 5b) strategy integrity pack (advisory-only)
        try:
            from .strategy_integrity import compute_strategy_integrity

            integrity = compute_strategy_integrity(
                watchlist=plan.get("watchlist"),
                price_long=pd.DataFrame(),
                rets=pd.DataFrame(),
                pos_view=pos_view,
                latest_prices=latest_prices,
                interval="1d",
            )
            ok = bool(integrity) and isinstance(getattr(integrity, "status", None), str)
            steps.append(SmokeStep(f"Strategy integrity pack: {label}", ok, getattr(integrity, "status", None)))
            if not ok:
                any_fail = True
        except Exception as e:
            any_fail = True
            steps.append(SmokeStep(f"Strategy integrity pack: {label}", False, f"{e}"))

        
        # 5c) strategy integrity flags sanity (synthetic 1d bars with Volume)
        try:
            from .strategy_integrity import compute_strategy_integrity
            from .prices import compute_returns

            dates = pd.date_range(end=pd.Timestamp.utcnow().normalize(), periods=25, freq="B")
            frames = []
            for tkr, vol in [("ILLQ", 100_000), ("LIQ", 10_000_000)]:
                frames.append(pd.DataFrame({"Date": dates, "Ticker": tkr, "Close": 10.0, "Volume": float(vol)}))
            price_long = pd.concat(frames, ignore_index=True)

            _, rets = compute_returns(price_long)
            integ = compute_strategy_integrity(
                watchlist=[{"ticker": "ILLQ"}, {"ticker": "LIQ"}],
                price_long=price_long,
                rets=rets,
                pos_view=pd.DataFrame(),
                latest_prices={},
                interval="1d",
            )

            df = getattr(integ, "watchlist_audit", None)
            illq_flag = ""
            try:
                if df is not None and not getattr(df, "empty", True):
                    illq_flag = str(df[df["Ticker"] == "ILLQ"]["Flags"].iloc[0])
            except Exception:
                illq_flag = ""

            ok = ("ILLQ" in str(illq_flag).upper())
            steps.append(SmokeStep(f"Strategy integrity flags: {label}", ok, illq_flag))
            if not ok:
                any_fail = True
        except Exception as e:
            any_fail = True
            steps.append(SmokeStep(f"Strategy integrity flags: {label}", False, f"{e}"))

# 6) ping generators (skeletons)
        try:
            s = pings.make_start_of_day_block(account_mode=profile, dashboard_mode="ON", benchmark="AUTO (default SPY)")
            t = pings.make_trigger_ping_skeleton(account_mode=profile, dashboard_mode="ON", time_mode="AUTO", latency_mode="AUTO", quote_scope="AUTO")
            d = pings.make_delta_ping_skeleton(account_mode=profile, dashboard_mode="ON", time_mode="AUTO", latency_mode="AUTO", quote_scope="AUTO")
            ok = all(isinstance(x, str) and x.strip() for x in [s, t, d]) and PROTOCOL_VERSION in s
            steps.append(SmokeStep(f"Ping generators: {label}", ok, "SOD/Trigger/Delta"))
            if not ok:
                any_fail = True
        except Exception as e:
            any_fail = True
            steps.append(SmokeStep(f"Ping generators: {label}", False, f"{e}"))

    rc = 1 if any_fail else 0
    if not quiet:
        print_report(steps)
    return rc, steps


def print_report(steps: List[SmokeStep]) -> None:
    ok = sum(1 for s in steps if s.ok)
    bad = sum(1 for s in steps if not s.ok)
    print(f"Release Smoke — Protocol {PROTOCOL_VERSION} | Build {COCKPIT_VERSION}")
    print(f"Steps: {ok} OK, {bad} FAIL")
    for s in steps:
        flag = "✅" if s.ok else "❌"
        det = f" — {s.detail}" if s.detail else ""
        print(f"{flag} {s.name}{det}")


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description="St0ckOS release smoke checks (offline-safe).")
    ap.add_argument("--root", default=".", help="Bundle root (where workbooks live)")
    ap.add_argument("--plan", default=None, help="Optional plan.json path")
    args = ap.parse_args()
    rc, _ = run(root=args.root, plan_path=args.plan)
    raise SystemExit(rc)


if __name__ == "__main__":
    main()
