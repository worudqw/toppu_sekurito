"""Analytics helpers (returns, corr/beta, regime heuristic).

Release: v10.0.1 (2026-02-03)
Note:
- regime_heuristic is context-only (not a replacement for St0ckOS regime read).
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd


def rolling_corr(a: pd.Series, b: pd.Series, window: int) -> float:
    x = pd.concat([a, b], axis=1).dropna()
    if len(x) < window + 1:
        return np.nan
    return x.iloc[-window:].corr().iloc[0, 1]


def rolling_beta(asset: pd.Series, spy: pd.Series, window: int) -> float:
    x = pd.concat([asset, spy], axis=1).dropna()
    if len(x) < window + 1:
        return np.nan
    sub = x.iloc[-window:]
    # Use consistent *sample* covariance/variance (ddof=1) so beta matches the OLS slope intuition.
    cov = sub.iloc[:, 0].cov(sub.iloc[:, 1])
    var = sub.iloc[:, 1].var()
    if var == 0:
        return np.nan
    return cov / var


def regime_heuristic(spy_close: pd.Series) -> str:
    """Simple MA crossover heuristic."""
    s = spy_close.dropna()
    if len(s) < 60:
        return "Unknown (insufficient data)"
    ma20 = s.rolling(20).mean().iloc[-1]
    ma50 = s.rolling(50).mean().iloc[-1]
    last = s.iloc[-1]
    if last > ma50 and ma20 > ma50:
        return "Risk-On Trend (heuristic)"
    if last < ma50 and ma20 < ma50:
        return "Risk-Off / Defensive (heuristic)"
    return "Chop / Range (heuristic)"
