"""Unified action queue engine (alerts + watchlist) — deterministic ranking.

Release: v10.0.1 (2026-02-03)
Scope
-----
- Indicators + copy/paste ping convenience only.
- Does NOT mutate workbook/plan.
- Does NOT generate BUY-trigger pings for Restricted Picks.

Why this exists
---------------
Both the EXECUTION tab and PINGS tab need the *same* deterministic queue to avoid:
- divergent ranking semantics
- inconsistent restricted-pick enforcement
- duplicated ping generation logic

Hard rules
----------
- Workbook (.xlsx) is authoritative state.
- Plan Packet JSON is fallback only.
- Live prices are visual-only (never treated as state).
- Restricted Picks is a hard exclusion list for any BUY recommendation logic.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .pings import make_pause_ping, make_trigger_ping
from .sizing_text import build_size_text
from .levels import parse_level_min
from .utils import safe_float


# -------------------------
# Ranking semantics (deterministic)
# -------------------------

_ALERT_RANK: List[Tuple[str, int, str, str]] = [
    # (substring match in Alert, rank, act, triggered)
    ("STOP BROKEN", 10, "CUT RISK", "Stop"),
    ("NEAR STOP", 20, "DEFEND", "Stop"),
    ("MISSING STOP", 30, "ADD STOP", "Stop"),
    ("TP2 CLEARED", 110, "EXIT", "TP2"),
    ("TP2 HIT", 120, "EXIT/TRIM", "TP2"),
    ("TP2 ZONE", 130, "TRIM", "TP2"),
    ("TP1 CLEARED", 140, "EXIT", "TP1"),
    ("TP1 HIT", 150, "TRIM", "TP1"),
    ("TP1 ZONE", 160, "TRIM", "TP1"),
    ("TP2 NEAR", 170, "PREP EXIT", "TP2"),
    ("TP1 NEAR", 180, "PREP TRIM", "TP1"),
    ("TIME STOP DUE", 210, "ROTATE", "TimeStop"),
    ("TIME STOP SOON", 220, "PREP ROTATE", "TimeStop"),
    ("NO PRICE", 310, "DATA", "Update"),
]

# Watchlist triggers come after position alerts.
_WATCHLIST_BASE_RANK = 400
_WATCHLIST_BLOCKED_BASE_RANK = 900


def _parse_level_min(x: object) -> Optional[float]:
    """Back-compat wrapper around the canonical level parser (stockos_cockpit.levels)."""
    return parse_level_min(x)

def _norm_bool_flag(x: object) -> bool:
    try:
        if isinstance(x, bool):
            return bool(x)
    except Exception:
        pass
    s = str(x or "").strip().upper()
    return s in {"Y", "YES", "TRUE", "1"}


def _is_restricted_ticker(ticker: str, *, row_flag: object = None, restricted_picks: List[str] | None = None) -> bool:
    t = str(ticker or "").upper().strip()
    if not t:
        return False

    if _norm_bool_flag(row_flag):
        return True

    rp = restricted_picks or []
    try:
        rp_set = {str(x).upper().strip() for x in rp if str(x).strip()}
    except Exception:
        rp_set = set()

    return t in rp_set


def _lookup_pos_row(pos_view: Optional[pd.DataFrame], ticker: str) -> Dict[str, Any]:
    if pos_view is None or getattr(pos_view, "empty", True):
        return {}
    try:
        pv = pos_view[pos_view["Ticker"].astype(str).str.upper().str.strip() == str(ticker).upper().strip()]
        if pv.empty:
            return {}
        return pv.iloc[0].to_dict()
    except Exception:
        return {}


def _alert_rank(alert: str) -> Tuple[int, str, str]:
    a = str(alert or "").upper().strip()
    for sub, rank, act, triggered in _ALERT_RANK:
        if sub in a:
            return rank, act, triggered
    # Unknown/other alerts stay visible but de-prioritized.
    return 500, "REVIEW", "Update"


def _watchlist_rank(
    *,
    wl_priority: Optional[int],
    tier: str,
    distance_pct: Optional[float],
    restricted: bool,
) -> int:
    base = _WATCHLIST_BLOCKED_BASE_RANK if restricted else _WATCHLIST_BASE_RANK
    pri = int(wl_priority) if isinstance(wl_priority, int) else 999
    tier_norm = str(tier or "").upper().strip()
    tier_bump = 0
    if tier_norm == "PRIMARY":
        tier_bump = 0
    elif tier_norm == "RESERVE":
        tier_bump = 50
    else:
        tier_bump = 10

    dist = safe_float(distance_pct)
    dist_bump = 0
    try:
        # closer triggers bubble up slightly within the same priority
        if dist is not None:
            dist_bump = int(min(max(dist * 10, 0), 80))
    except Exception:
        dist_bump = 0

    return int(base + pri + tier_bump + dist_bump)


@dataclass(frozen=True)
class QueueItem:
    rank: int
    priority: str
    source: str
    ticker: str
    event: str
    act: str
    detail: str

    triggered: str
    tier: str = ""
    current_px: Optional[float] = None
    trigger_px: Optional[float] = None
    distance_pct: Optional[float] = None

    # Watchlist planning hints (optional)
    alloc_usd: Any = None
    planned_shares: Any = None

    # Safety
    restricted: bool = False
    blocked_reason: str = ""


def build_unified_queue(
    *,
    alerts: Any,
    pos_view: Optional[pd.DataFrame],
    wl_view: Any,
    restricted_picks: List[str],
    include_watchlist: bool = True,
    include_reserve: bool = False,
    include_blocked_watchlist: bool = True,
    max_items: int = 25,
) -> pd.DataFrame:
    """Build a deterministic queue DataFrame for operator action.

    Parameters
    ----------
    alerts:
        Alerts DataFrame from `views.build_alerts` (Priority/Ticker/Alert/Detail).
    pos_view:
        Positions view (contains Price/Stop/TP1/TP2/etc) — used to enrich alert rows with levels.
    wl_view:
        Watchlist view DataFrame (Bucket/CANDIDATE, Actionable, Trigger Px, etc).
    restricted_picks:
        List of restricted tickers from workbook.
    """
    items: List[QueueItem] = []

    # -------------------------
    # Alerts (positions)
    # -------------------------
    if alerts is not None and not getattr(alerts, "empty", True):
        try:
            for _, r in alerts.iterrows():
                ticker = str(r.get("Ticker") or "").upper().strip()
                if not ticker:
                    continue
                alert = str(r.get("Alert") or "").strip()
                detail = str(r.get("Detail") or r.get("Status") or "").strip()
                pri = str(r.get("Priority") or "").strip() or "—"

                rank, act, triggered = _alert_rank(alert)

                # Enrich with position row (price + relevant trigger level)
                prow = _lookup_pos_row(pos_view, ticker)
                px = safe_float(prow.get("Price")) if prow else None

                trigger_px = None
                a_up = str(alert or "").upper()
                if ("STOP" in a_up) and ("MISSING" not in a_up):
                    trigger_px = _parse_level_min(prow.get("Stop")) if prow else None
                elif "TP1" in a_up:
                    trigger_px = _parse_level_min(prow.get("TP1")) if prow else None
                elif "TP2" in a_up:
                    trigger_px = _parse_level_min(prow.get("TP2")) if prow else None

                items.append(
                    QueueItem(
                        rank=int(rank),
                        priority=pri,
                        source="ALERT",
                        ticker=ticker,
                        event=alert or "Alert",
                        act=act,
                        detail=detail,
                        triggered=triggered,
                        tier="",
                        current_px=px,
                        trigger_px=trigger_px,
                        distance_pct=None,
                        restricted=False,
                    )
                )
        except Exception:
            pass

    # -------------------------
    # Watchlist triggers
    # -------------------------
    if include_watchlist and wl_view is not None and not getattr(wl_view, "empty", True):
        try:
            wl = wl_view.copy()
            if "Bucket" in wl.columns:
                wl = wl[wl["Bucket"] == "CANDIDATE"].copy()
            if "Actionable" in wl.columns:
                wl = wl[wl["Actionable"] == True].copy()  # noqa: E712

            if (not include_reserve) and ("Tier" in wl.columns):
                wl = wl[wl["Tier"].astype(str).str.upper().str.strip() != "RESERVE"].copy()

            for _, r in wl.iterrows():
                ticker = str(r.get("Ticker") or "").upper().strip()
                if not ticker:
                    continue

                tier = str(r.get("Tier") or "").strip()
                pri_raw = r.get("WL Pri")
                try:
                    pri = int(float(pri_raw)) if pri_raw not in (None, "") else None
                except Exception:
                    pri = None

                px = safe_float(r.get("Price"))
                trig_px = safe_float(r.get("Trigger Px"))
                dist = safe_float(r.get("Distance %"))
                trig_type = str(r.get("Trigger Type") or "Entry").strip()
                status = str(r.get("Action") or r.get("Trigger") or "").strip()

                restricted = _is_restricted_ticker(
                    ticker,
                    row_flag=r.get("Restricted?"),
                    restricted_picks=restricted_picks,
                )

                if restricted and (not include_blocked_watchlist):
                    continue

                rank = _watchlist_rank(wl_priority=pri, tier=tier, distance_pct=dist, restricted=restricted)

                items.append(
                    QueueItem(
                        rank=int(rank),
                        priority=str(pri) if pri is not None else "—",
                        source=("WATCHLIST (BLOCKED)" if restricted else "WATCHLIST"),
                        ticker=ticker,
                        event=trig_type or "Entry",
                        act=("BLOCKED" if restricted else "TRIGGER"),
                        detail=(status or "Watchlist trigger in proximity"),
                        triggered=(trig_type or "Entry").strip(),
                        tier=tier,
                        current_px=px,
                        trigger_px=trig_px,
                        distance_pct=dist,
                        alloc_usd=r.get("Alloc $"),
                        planned_shares=r.get("Planned Shares"),
                        restricted=restricted,
                        blocked_reason=("Restricted pick — do not buy." if restricted else ""),
                    )
                )
        except Exception:
            pass

    if not items:
        return pd.DataFrame(columns=[f.name for f in QueueItem.__dataclass_fields__.values()])

    df = pd.DataFrame([i.__dict__ for i in items])

    # Deterministic sort and rank
    try:
        df = df.sort_values(["rank", "source", "ticker"], ascending=[True, True, True]).reset_index(drop=True)
        df.insert(0, "Rank", range(1, len(df) + 1))
        # Disambiguate priority semantics (alerts vs watchlist).
        # - Alerts: priority is HIGH / MED / LOW (severity).
        # - Watchlist: priority is WL Pri (1 = highest), if provided.
        try:
            df["Severity"] = ""
            df["WL Pri"] = ""
            src = df.get("source").astype(str) if "source" in df.columns else None
            if src is not None:
                is_alert = src == "ALERT"
                is_wl = src.str.startswith("WATCHLIST")
            else:
                is_alert = pd.Series([False] * len(df))
                is_wl = pd.Series([False] * len(df))

            if "priority" in df.columns:
                df.loc[is_alert, "Severity"] = df.loc[is_alert, "priority"].astype(str).str.upper().str.strip()
                df.loc[is_wl, "WL Pri"] = df.loc[is_wl, "priority"].astype(str).str.strip()

            # Bucket rank within severity (helps operators reason about "HIGH #1, #2..." etc.)
            df["SeverityRank"] = ""
            try:
                m = is_alert & df["Severity"].isin(["HIGH", "MED", "LOW"])
                if m.any():
                    df.loc[m, "SeverityRank"] = df.loc[m].groupby("Severity").cumcount() + 1
            except Exception:
                pass

            # Friendly label: H1 / M1 / L1 for alerts; WL{n} for watchlist if n is present.
            df["PriLabel"] = ""
            try:
                m = is_alert & df["Severity"].isin(["HIGH", "MED", "LOW"]) & (df["SeverityRank"].astype(str).str.strip() != "")
                df.loc[m, "PriLabel"] = df.loc[m].apply(lambda r: f"{str(r['Severity'])[0]}{int(r['SeverityRank'])}", axis=1)
            except Exception:
                pass
            try:
                m2 = is_wl & (df["WL Pri"].astype(str).str.strip() != "") & (df["WL Pri"].astype(str).str.strip() != "—")
                if m2.any():
                    df.loc[m2, "PriLabel"] = df.loc[m2].apply(lambda r: f"WL{str(r['WL Pri']).strip()}", axis=1)
            except Exception:
                pass
        except Exception:
            pass

    except Exception:
        pass

    try:
        df = df.head(int(max_items))
    except Exception:
        pass

    return df


def _size_str_held(pos_row: Dict[str, Any]) -> str:
    parts: List[str] = []
    try:
        sh = safe_float(pos_row.get("Shares"))
        if sh is not None:
            parts.append(f"Held {float(sh):.0f} sh")
    except Exception:
        pass
    try:
        val = safe_float(pos_row.get("Value"))
        if val is not None:
            parts.append(f"Value ~${float(val):,.0f}")
    except Exception:
        pass
    return " | ".join([p for p in parts if p])


def build_queue_ping_blocks(
    *,
    queue_df: pd.DataFrame,
    pos_view: Optional[pd.DataFrame],
    metrics: Dict[str, Any],
    account_mode: str,
    dashboard_mode: str,
    time_mode: str,
) -> List[Dict[str, Any]]:
    """Return copy-ready ping blocks for each row of a queue DataFrame.

    Returns
    -------
    blocks: list[dict]
        Each dict contains:
        - title
        - ticker
        - source
        - trigger_ping (may be "")
        - pause_ping (may be "")
        - blocked (bool)
        - blocked_reason (str)
    """
    blocks: List[Dict[str, Any]] = []
    if queue_df is None or queue_df.empty:
        return blocks

    for i, r in queue_df.reset_index(drop=True).iterrows():
        ticker = str(r.get("ticker") or r.get("Ticker") or "").upper().strip()
        source = str(r.get("source") or r.get("Source") or "").strip()
        event = str(r.get("event") or r.get("Event") or "").strip()
        act = str(r.get("act") or r.get("Act") or "").strip()
        triggered = str(r.get("triggered") or r.get("Triggered") or "Update").strip()

        cur_px = r.get("current_px") if "current_px" in r else r.get("CurrentPx")
        trig_px = r.get("trigger_px") if "trigger_px" in r else r.get("TriggerPx")
        tier = r.get("tier") if "tier" in r else r.get("Tier")
        pri = r.get("priority") if "priority" in r else r.get("Priority")

        blocked = bool(r.get("restricted") or r.get("blocked_reason"))
        blocked_reason = str(r.get("blocked_reason") or "").strip()

        # Size line
        size = ""
        # Prefer planned sizing for watchlist rows
        alloc_usd = r.get("alloc_usd") if "alloc_usd" in r else r.get("AllocUSD")
        planned_shares = r.get("planned_shares") if "planned_shares" in r else r.get("PlannedShares")
        try:
            size = build_size_text(
                metrics=metrics or {},
                alloc_usd=alloc_usd,
                planned_shares=planned_shares,
                price_anchor=trig_px if trig_px not in (None, "") else cur_px,
            )
        except Exception:
            size = ""

        # Fall back to held sizing for alerts
        if (not str(size).strip()) and (pos_view is not None) and (not getattr(pos_view, "empty", True)):
            prow = _lookup_pos_row(pos_view, ticker)
            if prow:
                size = _size_str_held(prow)

        # Context line
        detail = str(r.get("detail") or r.get("Detail") or "").strip()
        ctx_txt = f"{source}: {event}"
        if act:
            ctx_txt += f" | Act={act}"
        if detail:
            ctx_txt += f" | {detail}"

        trigger_ping = ""
        pause_ping = ""

        # -------------------------
        # Restricted picks enforcement
        # -------------------------
        if blocked and source.startswith("WATCHLIST"):
            # NEVER generate BUY trigger pings for restricted tickers.
            trigger_ping = ""
            pause_ping = make_pause_ping(
                ticker=ticker,
                current_price=cur_px if isinstance(cur_px, (int, float)) else safe_float(cur_px),
                size=size,
                intent="DO NOT BUY",
                reason=blocked_reason or "Restricted pick — do not buy.",
                what_seeing=ctx_txt,
                question="Confirm restriction and stand down (no entry).",
                account_mode=account_mode,
                dashboard_mode=dashboard_mode,
                time_mode=time_mode,
            )
        else:
            trigger_ping = make_trigger_ping(
                ticker=ticker,
                triggered=triggered,
                account_mode=account_mode,
                dashboard_mode=dashboard_mode,
                time_mode=time_mode,
                current_price=cur_px if isinstance(cur_px, (int, float)) else safe_float(cur_px),
                trigger_px=trig_px if isinstance(trig_px, (int, float)) else safe_float(trig_px),
                tier=tier,
                wl_priority=int(pri) if str(pri).strip().isdigit() else None,
                size=size,
                context=ctx_txt,
            )

            if source.startswith("WATCHLIST"):
                pause_ping = make_pause_ping(
                    ticker=ticker,
                    current_price=cur_px if isinstance(cur_px, (int, float)) else safe_float(cur_px),
                    size=size,
                    intent="BUY",
                    reason="Watchlist trigger in proximity",
                    what_seeing=ctx_txt,
                    question="Proceed or stand down?",
                    account_mode=account_mode,
                    dashboard_mode=dashboard_mode,
                    time_mode=time_mode,
                )

        title_bits = [str(source).strip(), ticker, event]
        if trig_px not in (None, ""):
            try:
                title_bits.append(f"@ {float(trig_px):.2f}")
            except Exception:
                pass
        title = " — ".join([b for b in title_bits if b])

        blocks.append(
            {
                "title": title,
                "ticker": ticker,
                "source": source,
                "trigger_ping": trigger_ping,
                "pause_ping": pause_ping,
                "blocked": blocked and source.startswith("WATCHLIST"),
                "blocked_reason": blocked_reason,
            }
        )

    return blocks
