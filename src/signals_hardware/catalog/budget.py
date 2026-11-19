"""Software budget on a Fibonacci schedule, and the bill that follows it.

The stops are 0, 1, 1, 2, 3, 5, 8 million USD. Zero is self-support. The
first one million buys support for the same hardware. The second one million
is that support plus GPUs. Later stops keep the GPUs and raise the software
budget. VAST may be allowed. It is never required. Paths name those stops.
They do not carry a query string.
"""

from __future__ import annotations

from dataclasses import dataclass

from signals_hardware.catalog.hbom import MFG_STRUCTURE, MFG_STRUCTURE_NOTATION


@dataclass(frozen=True)
class BudgetStep:
    index: int
    millions: int
    gpus: bool
    title: str
    story: str


STEPS: tuple[BudgetStep, ...] = (
    BudgetStep(0, 0, False, "Self-support", "Open source still needs hardware. Weathership supports it. No GPUs."),
    BudgetStep(1, 1, False, "Supported", "One million USD in software. The same hardware."),
    BudgetStep(2, 1, True, "Software and GPUs", "One million USD in software, plus GPUs."),
    BudgetStep(3, 2, True, "Two million", "Two million USD in software, along with the GPUs."),
    BudgetStep(4, 3, True, "Three million", "Three million USD in software, along with the GPUs."),
    BudgetStep(5, 5, True, "Five million", "Five million USD in software, along with the GPUs."),
    BudgetStep(6, 8, True, "Eight million", "Eight million USD in software, along with the GPUs."),
)


def step_for(index: int) -> BudgetStep:
    if index < 0:
        index = 0
    if index >= len(STEPS):
        index = len(STEPS) - 1
    return STEPS[index]


def gpu_ceiling(step: BudgetStep) -> int:
    if not step.gpus:
        return 0
    return {1: 4, 2: 10, 3: 30, 5: 30, 8: 30}[step.millions]


def gpu_count(step: BudgetStep, material: str, concurrency: int) -> int:
    cap = gpu_ceiling(step)
    if cap == 0:
        return 0
    asked = cap if material == "10tb" or concurrency >= 16 else 4
    if asked >= 30:
        return 30
    if asked >= 10:
        return 10
    return 4


def racks_for(step: BudgetStep, asked: int) -> tuple[int, str]:
    asked = min(3, max(1, asked))
    if not step.gpus and asked > 2:
        return 2, "This budget has no accelerator, so the third rack is off the bill."
    return asked, ""


def design_path(state: dict) -> str:
    """Canonical path. Defaults are omitted, so a new visit is ``/``."""
    step = step_for(int(state.get("budget", 0)))
    if step.index <= 1:
        parts = [] if step.index == 0 else ["1m"]
    elif step.index == 2:
        parts = ["1m", "gpus"]
    else:
        parts = [f"{step.millions}m"]
    racks = int(state.get("racks") or 1)
    if racks != 1:
        parts += ["racks", str(min(3, max(2, racks)))]
    if state.get("vast_allowed"):
        parts.append("vast")
    if state.get("flow"):
        parts.append("flow")
    perspective = state.get("perspective") or "data-science"
    material = state.get("material") or "gb"
    concurrency = int(state.get("concurrency") or 4)
    pace = state.get("pace") or "keyboard"
    resource = state.get("resource") or "memory"
    if (perspective, material, concurrency, pace, resource) != (
        "data-science",
        "gb",
        4,
        "keyboard",
        "memory",
    ):
        parts += ["work", perspective, material, str(concurrency), pace, resource]
    if step.index == 0 and parts:
        parts = ["self-support", *parts]
    if not parts:
        return "/"
    return "/" + "/".join(parts)


def _defaults() -> dict:
    return {
        "budget": 0,
        "racks": 1,
        "vast_allowed": False,
        "flow": False,
        "perspective": "data-science",
        "material": "gb",
        "concurrency": 4,
        "pace": "keyboard",
        "resource": "memory",
    }


def parse_path(path: str) -> dict:
    parts = [item for item in path.split("/") if item]
    state = _defaults()
    if not parts:
        return state
    slug = parts.pop(0)
    if slug == "self-support":
        state["budget"] = 0
    elif slug == "1m":
        if parts[:1] == ["gpus"]:
            parts.pop(0)
            state["budget"] = 2
        else:
            state["budget"] = 1
    elif slug.endswith("m") and slug[:-1].isdigit():
        millions = int(slug[:-1])
        found = next((item.index for item in STEPS if item.millions == millions and item.gpus), None)
        if found is None:
            return _defaults()
        state["budget"] = found
    else:
        return _defaults()
    if len(parts) >= 2 and parts[0] == "racks" and parts[1] in {"1", "2", "3"}:
        state["racks"] = int(parts[1])
        parts = parts[2:]
    if parts[:1] == ["vast"]:
        state["vast_allowed"] = True
        parts = parts[1:]
    if parts[:1] == ["flow"]:
        state["flow"] = True
        parts = parts[1:]
    if len(parts) >= 6 and parts[0] == "work" and parts[3].isdigit():
        state["perspective"] = parts[1]
        state["material"] = parts[2]
        state["concurrency"] = int(parts[3])
        state["pace"] = parts[4]
        state["resource"] = parts[5]
    return state


def respond(
    index: int,
    racks: int = 1,
    vast_allowed: bool = False,
    flow: bool = False,
    material: str = "gb",
    concurrency: int = 4,
) -> dict:
    step = step_for(index)
    used_racks, rack_note = racks_for(step, racks)
    gpus = gpu_count(step, material, concurrency)
    flow_on = bool(flow) and step.millions > 0
    notes = [note for note in (rack_note,) if note]
    if flow and not flow_on:
        notes.append("Flow management is a Cloudera subscription. Self-support leaves it off.")
    if gpus == 0 and racks >= 3:
        pass
    required = [
        {
            "role": "assembly",
            "name": "CPU cluster",
            "quantity": 1,
            "required": True,
            "note": f"{used_racks} rack{'s' if used_racks != 1 else ''}. Ceph or Ozone on the worker disks.",
        }
    ]
    if gpus:
        required.append(
            {
                "role": "assembly",
                "name": f"{gpus}-GPU system",
                "quantity": 1,
                "required": True,
                "note": "Fancy hardware. It arrives with the software budget, and it leaves when the budget drops below it.",
            }
        )
    allowed = []
    if vast_allowed:
        allowed.append(
            {
                "role": "assembly",
                "name": "VAST enclosure",
                "quantity": 1,
                "required": False,
                "note": "Allowed, not required. It is not on the bill.",
            }
        )
    return {
        "index": step.index,
        "millions": step.millions,
        "title": step.title,
        "story": step.story,
        "software_usd": step.millions * 1_000_000,
        "support": "weathership" if step.millions == 0 else "cloudera",
        "gpus": gpus,
        "racks": used_racks,
        "flow": flow_on,
        "vast_allowed": vast_allowed,
        "vast_required": False,
        "vast_included": False,
        "notes": notes,
        "hbom": {
            "concept": MFG_STRUCTURE,
            "notation": MFG_STRUCTURE_NOTATION,
            "required": required,
            "allowed": allowed,
        },
    }
