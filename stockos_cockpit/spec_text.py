"""Canonical spec text (anti-drift).

Release: v10.0.1 (2026-02-03)
Purpose
-------
Keep the most drift-prone *system-definition* language in one place so:
- docs can reuse it verbatim
- QA can enforce that it remains present across the canonical artifacts

Hard rule
---------
The workbook (.xlsx) is the single source of truth (state machine).
"""

from __future__ import annotations

# NOTE: QA enforces this sentence appears verbatim in the canonical docs.
CANONICAL_SPEC_SENTENCE: str = 'St0ckOS is a deterministic execution state machine that converts workbook-defined portfolio state + event-driven pings into versioned, copy/paste-executable actions, designed to maximize the probability of achieving convexity-first trading objectives by minimizing operator variance and enforcing explicit risk envelopes—while recognizing that market outcomes remain probabilistic and cannot be guaranteed.'

# Outcome confidence (plain English; minimal bias).
OUTCOME_CONFIDENCE_LINES: tuple[str, ...] = (
    'Deterministic layer: same state + same inputs ⇒ same alerts/pings/actions (process determinism).',
    'Probabilistic layer: P&L outcomes depend on market paths and real-world execution realities.',
    'Therefore St0ckOS increases probability by hardening process + risk + data integrity and can report confidence signals; it does not promise guaranteed profits.',
)
