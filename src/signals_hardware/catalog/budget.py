"""Software budget on a Fibonacci schedule, and the bill that follows it.

The stops are 0, 1, 1, 2, 3 million USD. Zero is self-support. The first
one million buys support for the same hardware. The second one million is
that support plus GPUs. Two and three million keep the GPUs and raise the
software budget. VAST may be allowed. It is never required.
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
    return {1: 4, 2: 10, 3: 30}[step.millions]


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
