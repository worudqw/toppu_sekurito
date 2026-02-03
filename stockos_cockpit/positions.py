"""Positions normalization utilities.

Release: v10.0.1 (2026-02-03)
Notes:
- Workbook (.xlsx) is the single source of truth.
- Legacy CSV ingestion was removed to reduce workflow ambiguity.
"""

from __future__ import annotations

import pandas as pd

from .utils import normalize_header


def normalize_positions_df(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Normalize positions DF to the cockpit's canonical schema."""
    if df_raw is None or df_raw.empty:
        return pd.DataFrame(columns=["Status", "Ticker", "EntryDate", "EntryPrice", "Shares", "Notes"])

    rename = {}
    for c in df_raw.columns:
        lc = normalize_header(c)
        if lc == "entry date":
            rename[c] = "EntryDate"
        elif lc == "entry price":
            rename[c] = "EntryPrice"

        elif lc == "exit date":
            rename[c] = "ExitDate"
        elif lc in {"exit price", "exit px", "exit price (avg)", "avg exit price"}:
            rename[c] = "ExitPrice"
        elif lc == "shares":
            rename[c] = "Shares"
        elif lc == "notes":
            rename[c] = "Notes"
        elif lc == "status":
            rename[c] = "Status"
        elif lc == "ticker":
            rename[c] = "Ticker"
        elif lc == "account":
            rename[c] = "Account"
        # Optional (workbook-as-state-machine): if present, these override Plan Packet levels in the cockpit.
        elif lc in {"stop", "stop px", "stop price", "invalidation", "invalidation px"}:
            rename[c] = "Stop"
        elif lc in {"tp1", "tp 1", "target 1", "tp1 px", "tp1 price"}:
            rename[c] = "TP1"
        elif lc in {"tp2", "tp 2", "target 2", "tp2 px", "tp2 price"}:
            rename[c] = "TP2"
        elif lc in {"timestopdays", "time stop days", "time stop (days)", "time stop days (t)", "time stop"}:
            rename[c] = "TimeStopDays"

    df = df_raw.rename(columns=rename).copy()

    # Required
    for req in ["Status", "Ticker"]:
        if req not in df.columns:
            raise ValueError(f"Positions table missing required column: {req}")

    # Optional columns
    for opt in ["EntryDate", "EntryPrice", "ExitDate", "ExitPrice", "Shares", "Notes", "Account"]:
        if opt not in df.columns:
            df[opt] = None

    df["Status"] = df["Status"].astype(str).str.strip()
    df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()
    return df



