"""Plan Packet (plan.json) IO + helpers.

Release: v10.0.1 (2026-02-03)
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Dict, Optional

# Streamlit is optional for CLI/QA usage
try:
    import streamlit as st  # type: ignore
except Exception:  # pragma: no cover
    st = None

def _extract_json_candidate(raw: str) -> Optional[str]:
    """Best-effort extraction of a JSON object from messy text.

    Supports:
    - fenced ```json blocks
    - raw text with a leading/trailing wrapper (we take first '{' ... last '}')
    """
    try:
        s = str(raw or "").strip()
    except Exception:
        return None
    if not s:
        return None

    # Fenced blocks: ```json { ... } ```
    try:
        m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", s, flags=re.IGNORECASE | re.DOTALL)
        if m:
            return m.group(1).strip()
    except Exception:
        pass

    # First/last brace heuristic
    try:
        a = s.find("{")
        b = s.rfind("}")
        if a != -1 and b != -1 and b > a:
            return s[a : b + 1].strip()
    except Exception:
        pass

    return None




def load_plan_json_from_uploaded(uploaded) -> Dict:
    """Load plan.json from a Streamlit uploaded file (crash-safe).

    Malformed JSON should *not* crash the app — show a clean error banner and
    return an empty dict instead.
    """
    raw_bytes = None
    try:
        raw_bytes = uploaded.getvalue() if hasattr(uploaded, "getvalue") else uploaded.read()
    except Exception:
        raw_bytes = None

    if not raw_bytes:
        if st is not None:
            st.error("Invalid plan upload: empty file.", icon="⚠️")
        return {}

    try:
        raw = raw_bytes.decode("utf-8")
    except Exception:
        if st is not None:
            st.error("Invalid plan upload: could not decode as UTF-8.", icon="⚠️")
        return {}

    # 1) Strict parse
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            return obj
        if st is not None:
            st.error("Invalid plan.json: expected a JSON object at the top level.", icon="⚠️")
        return {}
    except Exception as e:
        # 2) Best-effort salvage (code fences / wrapper text)
        cand = _extract_json_candidate(raw)
        if cand and cand != raw:
            try:
                obj2 = json.loads(cand)
                if isinstance(obj2, dict):
                    return obj2
            except Exception:
                pass
        if st is not None:
            msg = getattr(e, "msg", None)
            st.error(f"Invalid plan.json: {type(e).__name__}{(': ' + str(msg)) if msg else ''}.", icon="⚠️")
        return {}


def load_plan_json_from_text(text: str) -> Dict:
    """Load plan.json from a text area (crash-safe + tolerant)."""
    raw = str(text or "").strip()
    if raw == "":
        return {}

    # 1) Strict parse
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            return obj
        if st is not None:
            st.error("Invalid plan.json: expected a JSON object at the top level.", icon="⚠️")
        return {}
    except Exception as e:
        # 2) Best-effort salvage (code fences / wrapper text)
        cand = _extract_json_candidate(raw)
        if cand and cand != raw:
            try:
                obj2 = json.loads(cand)
                if isinstance(obj2, dict):
                    return obj2
            except Exception:
                pass
        if st is not None:
            msg = getattr(e, "msg", None)
            st.error(f"Invalid plan.json: {type(e).__name__}{(': ' + str(msg)) if msg else ''}.", icon="⚠️")
        return {}


def load_plan_json_from_path(path: str) -> Dict:
    """Load plan.json from disk (crash-safe)."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except Exception as e:
        if st is not None:
            st.error(f"Could not read plan.json ({type(e).__name__}).", icon="⚠️")
        return {}

    # Reuse tolerant loader semantics
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        cand = _extract_json_candidate(raw)
        if cand and cand != raw:
            try:
                obj2 = json.loads(cand)
                return obj2 if isinstance(obj2, dict) else {}
            except Exception:
                return {}
        return {}


def extract_plan_by_ticker(plan: Dict) -> Dict[str, Dict]:
    out: Dict[str, Dict] = {}
    for item in plan.get("positions", []) or []:
        t = str(item.get("ticker", "")).upper().strip()
        if not t:
            continue
        out[t] = item
    return out


def canonical_plan_hash(plan: Dict) -> str:
    """Stable hash of the plan object (sorted JSON). Useful for freshness/drift UI."""
    try:
        blob = json.dumps(plan or {}, sort_keys=True, separators=(",", ":")).encode("utf-8")
    except Exception:
        blob = (str(plan) or "{}").encode("utf-8")
    return hashlib.md5(blob).hexdigest()
