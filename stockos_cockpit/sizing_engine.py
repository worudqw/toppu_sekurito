"""Sizing Engine (cockpit, advisory).

Release: v10.0.1 (2026-02-03)
Objective
---------
Replace mental math with deterministic sizing hints derived from:
- RegimePackResult (risk multiplier)
- Workbook metrics (Deployable Cash / NAV)

Hard rules
----------
- Advisory only: never mutates workbook/plan.
- Never auto-trades or emits orders.
- If required inputs are missing, degrade gracefully and explain via notes.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import floor
from typing import Dict, List, Optional

from .utils import safe_float

try:  # Optional import to avoid hard dependency cycles in type checking.
    from .regime_pack import RegimePackResult  # noqa: F401
except Exception:  # pragma: no cover
    RegimePackResult = object  # type: ignore


# -------------------------
# Data models
# -------------------------

@dataclass(frozen=True)
class SleeveSize:
    """Sizing recommendation for one sleeve."""
    sleeve: str  # "Core" | "Conviction"
    pct_deployable: float  # effective percent applied (after risk multiplier)
    safe_usd: float  # safe notional ($)
    max_shares: Optional[float]  # float shares (fractional-friendly)
    max_shares_whole: Optional[int]  # integer shares (whole-share friendly)



@dataclass(frozen=True)
class DiscoverySize:
    """Loss-containment sizing for Discovery/Joker trades (advisory).

    Notes
    -----
    - Uses a risk budget (USD) and the per-share risk (|Entry - Stop|) to compute shares.
    - If Stop is missing, Discovery trades are treated as **not sizeable** (0 shares).
    - This is advisory-only; it never mutates workbook/plan.
    """
    risk_budget_usd: float
    entry: Optional[float]
    stop: Optional[float]
    per_share_risk: Optional[float]
    max_shares: float
    max_shares_whole: int
    notes: List[str]

    def has_inputs(self) -> bool:
        return (self.entry is not None) or (self.stop is not None)

@dataclass(frozen=True)
class RecommendedSize:
    """Sizing recommendation bundle (Core + Conviction)."""
    risk_multiplier: float
    risk_posture: str  # Aggressive | Normal | Defensive | AUTO (normalized)
    deployable_cash: Optional[float]
    nav: Optional[float]
    core: SleeveSize
    conviction: SleeveSize
    discovery: DiscoverySize
    notes: List[str]

    def one_liner(self) -> str:
        """Compact, copy/paste-friendly text for ping templates."""
        # Neutral / safe-fail path: show a deterministic 'No Rec' token instead of
        # noisy zeros. This keeps the cockpit UI stable when inputs are missing.
        try:
            if self.deployable_cash is None or float(self.deployable_cash) <= 0:
                return "No Rec"
        except Exception:
            return "No Rec"

        rm = self.risk_multiplier
        bits: List[str] = []
        bits.append(f"RM {rm:.2f}x")
        bits.append(f"Core ${self.core.safe_usd:,.0f}")
        if self.core.max_shares_whole is not None:
            bits.append(f"({self.core.max_shares_whole} sh)")
        bits.append(f"Conv ${self.conviction.safe_usd:,.0f}")
        if self.conviction.max_shares_whole is not None:
            bits.append(f"({self.conviction.max_shares_whole} sh)")

        # Discovery sizing (loss containment). Only show when caller provided entry/stop inputs.
        try:
            disc = self.discovery
            if disc is not None and disc.has_inputs():
                bits.append(f"Disc {int(disc.max_shares_whole)} sh")
        except Exception:
            pass

        return " ".join(bits)
# -------------------------
# Helpers
# -------------------------

def risk_multiplier_from_regime(regime_label: Optional[str]) -> float:
    """Map RegimePackResult.regime_label to a conservative risk multiplier.

    Audit note (hardening)
    ----------------------
    Regime names are *human-facing* and may evolve in the Protocol (e.g., "Risk-Off" → "Bear Market").
    We therefore use keyword matching plus a conservative fallback so renames don't silently default
    to the most aggressive multiplier.

    Defaults
    --------
    - Unknown / missing regimes default conservative (0.85x).
    - This function affects sizing suggestions only; it never mutates workbook state.
    """
    s = str(regime_label or "").upper()
    s = s.replace("_", " ").replace("-", " ")

    risk_off = (
        "RISK OFF",
        "DEFENSIVE",
        "BEAR",
        "BEARISH",
        "BEAR MARKET",
        "DRAWDOWN",
        "CRASH",
        "PANIC",
        "DELEVER",
        "SELL OFF",
    )
    squeeze = (
        "SQUEEZE",
        "MANIA",
        "EUPHORIA",
        "PARABOLIC",
        "MELT UP",
    )
    chop = (
        "CHOP",
        "RANGE",
        "SIDEWAYS",
        "MEAN REVERT",
        "MEAN-REVERT",
    )
    risk_on = (
        "RISK ON",
        "BULL",
        "BULLISH",
        "UPTREND",
        "TREND",
        "MOMENTUM",
    )

    if any(k in s for k in risk_off):
        return 0.50
    if any(k in s for k in squeeze):
        return 0.80
    if any(k in s for k in chop):
        return 0.90
    if any(k in s for k in risk_on):
        return 1.00

    # Conservative fallback for unrecognized labels
    return 0.85


def normalize_risk_posture(risk_posture: str) -> str:
    s = str(risk_posture or "").strip().upper()
    if s in {"AUTO", ""}:
        # Protocol default: AUTO → Aggressive (system baseline).
        return "AGGRESSIVE"
    if s.startswith("AGG"):
        return "AGGRESSIVE"
    if s.startswith("NOR"):
        return "NORMAL"
    if s.startswith("DEF"):
        return "DEFENSIVE"
    return "AGGRESSIVE"


def _first_metric(metrics: Dict[str, object], keys: List[str]) -> Optional[float]:
    for k in keys:
        if k in (metrics or {}):
            v = safe_float(metrics.get(k))
            if v is not None:
                return float(v)
    return None


def extract_deployable_cash(metrics: Dict[str, object]) -> Optional[float]:
    """Best-effort 'Deployable Cash' extraction from workbook metrics."""
    return _first_metric(
        metrics or {},
        [
            "Deployable Cash",
            "Deployable Cash (wb)",
            "Cash Left",
            "Cash Available",
            "Cash",
        ],
    )


def extract_nav(metrics: Dict[str, object]) -> Optional[float]:
    """Best-effort NAV extraction.

    Notes
    -----
    The v3.x workbook template does not include a NAV cell by default. When NAV is absent:
    - we fall back to Starting Cap (+ Realized P/L if available)
    - if still missing, fall back to Deployable Cash
    """
    nav = _first_metric(metrics or {}, ["NAV", "Account NAV", "Net Asset Value"])
    if nav is not None:
        return nav

    starting = _first_metric(metrics or {}, ["Starting Cap", "Starting Capital"])
    realized = _first_metric(metrics or {}, ["Realized P/L", "Realized PL", "Realized"])
    if starting is not None and realized is not None:
        return float(starting) + float(realized)
    if starting is not None:
        return float(starting)

    # final fallback
    return extract_deployable_cash(metrics or {})



def extract_risk_unit_usd(metrics: Dict[str, object]) -> Optional[float]:
    """Best-effort per-trade risk unit extraction (USD).

    This is optional and depends on workbook/template support. If absent, Discovery sizing
    falls back to a fixed cap (2.5% of equity).
    """
    return _first_metric(
        metrics or {},
        [
            "Risk Unit",
            "Risk Unit ($)",
            "RiskUnit",
            "RiskUnitUSD",
            "R",
            "R ($)",
            "Risk Budget",
            "Per-Trade Risk",
            "Per-Trade Risk ($)",
        ],
    )



def parse_variance_budget(value: object) -> Dict[str, object]:
    """Parse Variance Budget into sizing controls.

    Protocol intent (v5.0.1+)
    ------------------------
    Variance Budget is a first-class *Discovery/Joker* risk knob. It governs the
    max loss budget used by Discovery sizing:

        Shares = RiskBudgetUSD / |Entry - Stop|

    Inputs supported
    ----------------
    - Enum strings: AUTO, LOCKED, TIGHT, NORMAL, WIDE
    - Numeric:
        * <= 5  → treated as an R-multiplier (e.g., 0.5 = half-R, 1 = 1R, 2 = 2R)
        * >  5  → treated as an explicit USD risk budget (capped by equity % cap)

    Returns
    -------
    dict with keys:
      - label: normalized label for display ("AUTO"/"LOCKED"/"1.0R"/"$250")
      - mult: float multiplier applied to both Risk Unit and equity cap (default 1.0)
      - usd: optional explicit USD risk budget override
      - notes: list[str] sizing notes
    """
    notes: List[str] = []
    # Defaults
    out: Dict[str, object] = {"label": "AUTO", "mult": 1.0, "usd": None, "notes": notes}

    if value is None or str(value).strip() == "":
        return out

    # String enums
    if isinstance(value, str):
        s = value.strip().upper()
        if not s or s == "AUTO":
            return out
        if s in {"LOCKED", "OFF", "NONE", "0"}:
            out["label"] = "LOCKED"
            out["mult"] = 0.0
            notes.append("Variance Budget LOCKED → Discovery sizing disabled.")
            return out
        if s in {"TIGHT", "LOW"}:
            out["label"] = "TIGHT"
            out["mult"] = 0.5
            notes.append("Variance Budget TIGHT (0.5R) → smaller Discovery loss budget.")
            return out
        if s in {"NORMAL", "STANDARD"}:
            out["label"] = "NORMAL"
            out["mult"] = 1.0
            return out
        if s in {"WIDE", "HIGH"}:
            out["label"] = "WIDE"
            out["mult"] = 1.5
            notes.append("Variance Budget WIDE (1.5R) → larger Discovery loss budget (still capped).")
            return out

        # Try numeric string (R-mult or USD)
        try:
            value = float(s)
        except Exception:
            # Unknown string → keep AUTO but note
            notes.append(f"Unknown Variance Budget {s!r} → using AUTO.")
            return out

    # Numeric
    try:
        x = float(value)  # type: ignore[arg-type]
    except Exception:
        notes.append("Variance Budget invalid type → using AUTO.")
        return out

    if x < 0:
        notes.append("Variance Budget < 0 → using AUTO.")
        return out

    if x <= 5.0:
        out["label"] = f"{x:.2f}R".replace(".00R", "R")
        out["mult"] = float(x)
        if x == 0:
            notes.append("Variance Budget 0R → Discovery sizing disabled.")
        return out

    # USD override
    out["label"] = f"${x:,.0f}"
    out["usd"] = float(x)
    out["mult"] = 1.0
    notes.append("Variance Budget provided as USD → treated as explicit max-loss cap (still equity-capped).")
    return out

def _mk_discovery_size(
    *,
    equity: Optional[float],
    deployable_cash: Optional[float],
    entry_price: Optional[float],
    stop_price: Optional[float],
    risk_unit_usd: Optional[float],
    cap_pct_equity: float = 0.025,
    variance_budget_mult: float = 1.0,
    variance_budget_usd: Optional[float] = None,
) -> DiscoverySize:
    """Compute Discovery/Joker sizing by loss containment (variance budget).

    Formula
    -------
    Shares = risk_budget_usd / |Entry - Stop|

    Risk budget
    ----------
    risk_budget_usd = min(user_risk_unit_usd, equity * cap_pct_equity)
    If user_risk_unit_usd is missing, uses equity * cap_pct_equity.
    """
    notes: List[str] = []

    eq = safe_float(equity)
    dep = safe_float(deployable_cash)
    entry = safe_float(entry_price)
    stop = safe_float(stop_price)

    # Risk budget cap (USD)
    vb_mult = safe_float(variance_budget_mult)
    if vb_mult is None:
        vb_mult = 1.0
    vb_mult = max(0.0, float(vb_mult))

    cap_usd = 0.0
    if eq is not None and eq > 0 and cap_pct_equity > 0 and vb_mult > 0:
        cap_usd = float(eq) * float(cap_pct_equity) * vb_mult

    # Base risk budget (equity-capped path)
    risk_budget = cap_usd if cap_usd > 0 else 0.0

    # Optional explicit USD override (still capped by equity cap when available)
    ru_override = safe_float(variance_budget_usd)
    if ru_override is not None:
        if cap_usd > 0:
            risk_budget = min(float(ru_override), cap_usd)
        else:
            risk_budget = max(0.0, float(ru_override))
    else:
        # Risk Unit path (scaled by variance budget multiplier)
        if risk_unit_usd is not None:
            try:
                ru = float(risk_unit_usd) * vb_mult
                if cap_usd > 0:
                    if ru > cap_usd:
                        notes.append("Risk Unit (scaled) > equity cap → capped.")
                    risk_budget = min(ru, cap_usd)
                else:
                    risk_budget = max(0.0, ru)
            except Exception:
                pass

    # Discovery requires a stop.
    if entry is None or stop is None:
        notes.append("Discovery requires Entry + Stop → 0 sh.")
        return DiscoverySize(
            risk_budget_usd=float(risk_budget),
            entry=entry,
            stop=stop,
            per_share_risk=None,
            max_shares=0.0,
            max_shares_whole=0,
            notes=notes,
        )

    per_share = abs(float(entry) - float(stop))
    if per_share <= 0:
        notes.append("Invalid stop distance (Entry==Stop) → 0 sh.")
        return DiscoverySize(
            risk_budget_usd=float(risk_budget),
            entry=float(entry),
            stop=float(stop),
            per_share_risk=float(per_share),
            max_shares=0.0,
            max_shares_whole=0,
            notes=notes,
        )

    shares = float(risk_budget) / float(per_share) if risk_budget > 0 else 0.0

    # Practical cap: cannot exceed deployable cash (whole-cash account).
    if dep is not None and dep > 0 and entry > 0:
        cash_cap = float(dep) / float(entry)
        if shares > cash_cap:
            notes.append("Discovery shares capped by Deployable Cash.")
            shares = cash_cap

    

    # Convex friction proxy (advisory): tight stops can produce very large notionals even when
    # the risk budget is small (impact/slippage costs are typically convex in size).
    try:
        if eq is not None and eq > 0 and entry is not None and shares > 0:
            notional = float(shares) * float(entry)
            pct_eq = notional / float(eq)
            if pct_eq >= 0.25:
                notes.append(f"Convex friction risk: notional ~{pct_eq*100:.0f}% of equity (tight stop ⇒ large size). Consider liquidity/impact.")
            elif pct_eq >= 0.15:
                notes.append(f"Friction caution: notional ~{pct_eq*100:.0f}% of equity (tight stop ⇒ large size).")
    except Exception:
        pass

    whole = int(floor(shares)) if shares > 0 else 0

    return DiscoverySize(
        risk_budget_usd=float(risk_budget),
        entry=float(entry),
        stop=float(stop),
        per_share_risk=float(per_share),
        max_shares=float(shares),
        max_shares_whole=whole,
        notes=notes,
    )


def _base_pcts(risk_posture_norm: str) -> Dict[str, float]:
    """Base sizing percentages by sleeve (before regime risk multiplier)."""
    # These are intentionally conservative midpoints aligned to Protocol 8.x:
    # - Core ~ 5–10%
    # - Conviction ~ 10–15% (capped by posture)
    if risk_posture_norm == "DEFENSIVE":
        return {"core": 0.04, "conviction": 0.05}
    if risk_posture_norm == "NORMAL":
        return {"core": 0.06, "conviction": 0.08}
    # AGGRESSIVE default
    return {"core": 0.08, "conviction": 0.12}


def _mk_sleeve(
    sleeve: str,
    deployable_cash: float,
    pct: float,
    current_price: Optional[float],
) -> SleeveSize:
    safe_usd = max(0.0, float(deployable_cash) * float(pct))
    px = safe_float(current_price)
    if px is None or px <= 0:
        return SleeveSize(sleeve=sleeve, pct_deployable=float(pct), safe_usd=safe_usd, max_shares=None, max_shares_whole=None)

    max_shares = safe_usd / float(px)
    try:
        max_shares_whole = int(floor(max_shares))
    except Exception:
        max_shares_whole = None
    return SleeveSize(
        sleeve=sleeve,
        pct_deployable=float(pct),
        safe_usd=safe_usd,
        max_shares=float(max_shares),
        max_shares_whole=max_shares_whole,
    )




def _neutral_recommendation(risk_multiplier: float, risk_posture_norm: str, notes: List[str]) -> RecommendedSize:
    """Return a safe, empty sizing recommendation.

    This is the hard "safe-fail" path: sizing hints are advisory, so we never
    want the cockpit UI to crash due to missing/invalid inputs.
    """
    core = SleeveSize(
        sleeve="Core",
        pct_deployable=0.0,
        safe_usd=0.0,
        max_shares=None,
        max_shares_whole=None,
    )
    conv = SleeveSize(
        sleeve="Conviction",
        pct_deployable=0.0,
        safe_usd=0.0,
        max_shares=None,
        max_shares_whole=None,
    )
    return RecommendedSize(
        risk_multiplier=float(risk_multiplier),
        risk_posture=str(risk_posture_norm).title(),
        deployable_cash=None,
        nav=None,
        core=core,
        conviction=conv,
        discovery=DiscoverySize(risk_budget_usd=0.0, entry=None, stop=None, per_share_risk=None, max_shares=0.0, max_shares_whole=0, notes=[]),
        notes=list(notes or []),
    )


# -------------------------
# Public API
# -------------------------

def compute_recommended_size(
    *,
    regime_pack: Optional["RegimePackResult"],
    metrics: Optional[Dict[str, object]] = None,
    current_price: Optional[float] = None,
    entry_price: Optional[float] = None,
    stop_price: Optional[float] = None,
    variance_budget: object = "AUTO",
    risk_posture: str = "AUTO",
) -> RecommendedSize:
    """Compute advisory sizing caps for Core + Conviction sleeves.

    Safe-fail guarantee
    -------------------
    This function must **never** raise (UI hardening). If inputs are missing
    or malformed, it returns a neutral/empty recommendation.

    Parameters
    ----------
    regime_pack:
        Optional RegimePackResult (from regime_pack.py). Used only to derive a risk multiplier.
    metrics:
        Workbook-derived metrics dict (e.g., Starting Cap, Cash Left). Should include Deployable Cash and NAV if available.
        If None/invalid, a neutral recommendation is returned.
    current_price:
        Optional current price used to convert notional → max shares.
    risk_posture:
        Aggressive | Normal | Defensive | AUTO. AUTO defaults to Aggressive per Protocol.
    """
    notes: List[str] = []
    rp = normalize_risk_posture(risk_posture)

    # Risk multiplier is advisory; if regime pack is missing/broken, default to 1.0.
    rm = 1.0
    try:
        if regime_pack is not None and hasattr(regime_pack, "regime_label"):
            rm = risk_multiplier_from_regime(getattr(regime_pack, "regime_label", None))
    except Exception:
        rm = 1.0

    # Clamp to sane range (advisory)
    rm = max(0.10, min(1.25, float(rm)))

    # Metrics must be dict-like; anything else returns neutral sizing (safe-fail).
    if metrics is None:
        notes.append("Metrics missing → neutral sizing (no workbook base).")
        return _neutral_recommendation(risk_multiplier=rm, risk_posture_norm=rp, notes=notes)
    if not isinstance(metrics, dict):
        notes.append("Metrics invalid type → neutral sizing (expected dict).")
        return _neutral_recommendation(risk_multiplier=rm, risk_posture_norm=rp, notes=notes)

    try:
        deployable = extract_deployable_cash(metrics or {})
        nav = extract_nav(metrics or {})

        if deployable is None:
            # Fall back to NAV if present; otherwise 0.
            if nav is not None:
                deployable = float(nav)
                notes.append("Deployable Cash missing → using NAV fallback for sizing base.")
            else:
                deployable = 0.0
                notes.append("Deployable Cash missing → sizing base = 0 (no recommendation).")

        base = _base_pcts(rp)
        core_pct = float(base["core"]) * rm
        conv_pct = float(base["conviction"]) * rm

        core = _mk_sleeve("Core", float(deployable), core_pct, current_price)
        conv = _mk_sleeve("Conviction", float(deployable), conv_pct, current_price)

        # Discovery sizing (loss containment; variance budget)
        equity = nav if nav is not None else deployable

        vb = parse_variance_budget(variance_budget)
        try:
            notes.extend(list(vb.get("notes") or []))
        except Exception:
            pass

        # Risk Unit from workbook (optional). Variance Budget may scale or override it.
        ru = extract_risk_unit_usd(metrics or {})
        disc = _mk_discovery_size(
            equity=equity,
            deployable_cash=deployable,
            entry_price=(entry_price if entry_price is not None else current_price),
            stop_price=stop_price,
            risk_unit_usd=ru,
            variance_budget_mult=float(vb.get("mult") or 1.0),
            variance_budget_usd=(safe_float(vb.get("usd")) if vb.get("usd") is not None else None),
        )

        return RecommendedSize(
            risk_multiplier=rm,
            risk_posture=rp.title(),
            deployable_cash=float(deployable) if deployable is not None else None,
            nav=float(nav) if nav is not None else None,
            core=core,
            conviction=conv,
            discovery=disc,
            notes=notes,
        )
    except Exception:
        notes.append("Sizing engine error → neutral sizing returned.")
        return _neutral_recommendation(risk_multiplier=rm, risk_posture_norm=rp, notes=notes)
