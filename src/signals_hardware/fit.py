"""Power fit. The draw is within the cap, or it is not."""

from __future__ import annotations


def check_fit(power_kw: float, cap_kw: float) -> dict:
    draw = round(float(power_kw), 2)
    cap = round(float(cap_kw), 2)
    feasible = draw <= cap
    return {
        "feasible": feasible,
        "power_kw": draw,
        "power_cap_kw": cap,
        "constraint": "" if feasible else "power_cap",
    }
