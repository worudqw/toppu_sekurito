"""CI gate (single command) for St0ckOS bundles.

Release: v10.0.1 (2026-02-03)
Purpose
-------
Provide a CI-friendly wrapper that runs the canonical QA gate and exits non-zero on failure.

Notes
-----
- `qa_consistency` already includes: python syntax checks, offline release smoke, and drift guardrails.
- This wrapper prints a compact PASS/FAIL line at the end for easy CI parsing.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def main() -> None:
    root = Path(os.getcwd()).resolve()

    # Canonical gate (includes release_smoke + syntax compile checks).
    proc = subprocess.run(
        [sys.executable, "-m", "stockos_cockpit.qa_consistency"],
        cwd=str(root),
        capture_output=True,
        text=True,
    )

    if proc.stdout:
        print(proc.stdout.rstrip())
    if proc.stderr:
        print(proc.stderr.rstrip(), file=sys.stderr)

    ok = proc.returncode == 0
    print(f"CI_GATE: {'PASS' if ok else 'FAIL'} (code={proc.returncode})")

    raise SystemExit(int(proc.returncode))


if __name__ == "__main__":  # pragma: no cover
    main()
