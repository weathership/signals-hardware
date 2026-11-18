"""Power fit. OR-Tools decides, in its own protobuf 6 process.

signals-engine pins protobuf 7. ortools 9.15 pins protobuf 6.33. The check
runs ``fit_worker`` under ``uv run --no-project`` so the two never share
an interpreter. Catalog numbers are the only inputs.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

_WORKER = Path(__file__).with_name("fit_worker.py")
_ORTOOLS = "ortools==9.15.6755"


def check_fit(power_kw: float, cap_kw: float) -> dict:
    """True when the planning draw is within the cap. Watts are the solver unit."""
    completed = subprocess.run(
        [
            "uv",
            "run",
            "--no-project",
            "--with",
            _ORTOOLS,
            "python",
            str(_WORKER),
        ],
        input=json.dumps({"power_kw": power_kw, "cap_kw": cap_kw}),
        text=True,
        capture_output=True,
        timeout=180,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "ortools fit worker failed")
    return json.loads(completed.stdout)

