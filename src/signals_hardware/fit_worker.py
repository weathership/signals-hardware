"""OR-Tools process. It does not share this repo's protobuf 7 environment.

ortools 9.15 requires protobuf 6.33. signals-engine requires protobuf 7.
The parent process sends JSON on stdin and reads JSON on stdout.
"""

from __future__ import annotations

import json
import sys

from ortools.sat.python import cp_model


def solve(power_kw: float, cap_kw: float) -> dict:
    draw = int(round(float(power_kw) * 100))
    cap = int(round(float(cap_kw) * 100))
    model = cp_model.CpModel()
    used = model.NewIntVar(0, max(draw, 0), "draw_w")
    model.Add(used == max(draw, 0))
    model.Add(used <= max(cap, 0))
    solver = cp_model.CpSolver()
    status = solver.Solve(model)
    feasible = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    return {
        "feasible": feasible,
        "power_kw": round(float(power_kw), 2),
        "power_cap_kw": round(float(cap_kw), 2),
        "constraint": "" if feasible else "power_cap",
    }


def main() -> None:
    payload = json.loads(sys.stdin.read() or "{}")
    json.dump(solve(payload["power_kw"], payload["cap_kw"]), sys.stdout)


if __name__ == "__main__":
    main()
