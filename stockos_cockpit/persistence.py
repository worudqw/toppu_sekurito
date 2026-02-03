"""Persistence layer (best-effort).

Release: v10.0.1 (2026-02-03)
Purpose:
- Remember last workbook/plan/settings on the local machine for convenience.
- Not intended as a source of truth (workbook remains the state machine).

Safety:
- Best-effort only; failures should not crash the cockpit.
"""

from __future__ import annotations

import json
import os
from typing import Dict, Any, List, Optional


PERSIST_DIR = os.path.join(os.path.expanduser("~"), ".stockos_cockpit")
PERSIST_WB_PATH = os.path.join(PERSIST_DIR, "last_workbook.xlsx")
PERSIST_PLAN_PATH = os.path.join(PERSIST_DIR, "last_plan.json")
PERSIST_SETTINGS_PATH = os.path.join(PERSIST_DIR, "last_settings.json")
PERSIST_BLACKBOX_PATH = os.path.join(PERSIST_DIR, "stockos_log.json")


def persist_ensure_dir() -> None:
    os.makedirs(PERSIST_DIR, exist_ok=True)


def persist_write_bytes(path: str, raw: bytes) -> None:
    persist_ensure_dir()
    with open(path, "wb") as f:
        f.write(raw)


def persist_read_bytes(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def persist_write_json(path: str, obj: Dict) -> None:
    persist_ensure_dir()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)


def persist_read_json(path: str) -> Dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def persist_exists(path: str) -> bool:
    try:
        return os.path.exists(path) and os.path.getsize(path) > 0
    except Exception:
        return False


def persist_clear_all() -> None:
    for p in [PERSIST_WB_PATH, PERSIST_PLAN_PATH, PERSIST_SETTINGS_PATH]:
        try:
            if os.path.exists(p):
                os.remove(p)
        except Exception:
            pass


def load_saved_settings() -> Dict:
    if persist_exists(PERSIST_SETTINGS_PATH):
        try:
            return persist_read_json(PERSIST_SETTINGS_PATH) or {}
        except Exception:
            return {}
    return {}


def save_settings_patch(patch: Dict) -> None:
    """Merge patch keys into persisted settings."""
    cur = load_saved_settings()
    cur.update(patch or {})
    try:
        persist_write_json(PERSIST_SETTINGS_PATH, cur)
    except Exception:
        pass


# =========================================================
# Black Box (append-only log; best-effort)
# =========================================================

def blackbox_read(path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Read the local Black Box log.

    Default path: ~/.stockos_cockpit/stockos_log.json

    The log is **advisory-only** metadata (vibe score + basic day stats).
    It must never be treated as a source of truth for execution.
    """
    p = path or PERSIST_BLACKBOX_PATH
    if not persist_exists(p):
        return []
    try:
        with open(p, "r", encoding="utf-8") as f:
            obj = json.load(f)
        if isinstance(obj, list):
            return [x for x in obj if isinstance(x, dict)]
        return []
    except Exception:
        return []


def blackbox_append(event: Dict[str, Any], *, path: Optional[str] = None, max_events: int = 2000) -> None:
    """Append an event to the local Black Box log (best-effort).

    - Stored as a JSON list for readability.
    - Trimmed to the last `max_events` entries to avoid unbounded growth.
    """
    p = path or PERSIST_BLACKBOX_PATH
    try:
        persist_ensure_dir()
        cur = blackbox_read(p)
        if not isinstance(event, dict):
            return
        cur.append(event)
        if max_events and len(cur) > int(max_events):
            cur = cur[-int(max_events):]
        with open(p, "w", encoding="utf-8") as f:
            json.dump(cur, f, indent=2, sort_keys=False)
    except Exception:
        # Never crash the cockpit for logging.
        return


def blackbox_clear(path: Optional[str] = None) -> None:
    """Clear the local Black Box log (best-effort)."""
    p = path or PERSIST_BLACKBOX_PATH
    try:
        if os.path.exists(p):
            os.remove(p)
    except Exception:
        return
