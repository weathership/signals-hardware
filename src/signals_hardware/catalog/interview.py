"""Four questions, asked in the words of a perspective.

The quantities are the same for every perspective: material, concurrency,
pace, and the scarce resource. The cluster those quantities imply is a
translation. Perspective only changes the wording.
"""

from __future__ import annotations

from dataclasses import dataclass

PERSPECTIVES = {
    "data-science": {
        "label": "Data science",
        "material": "How large are the tables and feature sets?",
        "concurrency": "How many people or training jobs at once?",
        "pace": "Do they wait at the keyboard, or come back tomorrow?",
        "resource": "Is the tight limit memory for interactive work, or GPUs for training?",
        "material_noun": "tables",
        "run_noun": "people",
    },
    "mbse": {
        "label": "Model-based systems engineering",
        "material": "How large are the models, requirements, and simulation artifacts?",
        "concurrency": "How many engineers are in the model at once?",
        "pace": "Trace a requirement now, or batch a verification overnight?",
        "resource": "Is the tight limit memory for the model?",
        "material_noun": "models",
        "run_noun": "engineers",
    },
    "quantitative": {
        "label": "Quantitative science",
        "material": "How large are the experiment and simulation outputs?",
        "concurrency": "How many parameter sweeps are in flight?",
        "pace": "An interactive plot, or a sweep that finishes by morning?",
        "resource": "Is the tight limit throughput for the sweep?",
        "material_noun": "outputs",
        "run_noun": "sweeps",
    },
    "chemistry": {
        "label": "Computational chemistry",
        "material": "How large are the trajectories and checkpoints?",
        "concurrency": "How many simulations are in flight?",
        "pace": "One long run, or a campaign that finishes overnight?",
        "resource": "Is the tight limit GPUs and checkpoint disk?",
        "material_noun": "trajectories",
        "run_noun": "simulations",
    },
}

MATERIALS = ("gb", "tb", "10tb")
PACES = ("keyboard", "overnight")
RESOURCES = ("memory", "throughput", "gpu")

# Published Cloudera floors used as planning numbers, not a quote.
CONTROL_VCORES = 16
CONTROL_RAM_GB = 32
WORKER_RAM_GB = 128
HOST_KW = 2.5


@dataclass(frozen=True)
class Design:
    perspective: str
    material: str
    concurrency: int
    pace: str
    resource: str
    shape: str
    masters: int
    tablet_servers: int
    executors: int
    control_nodes: int
    notebook_workers: int
    accelerator_gpus: int
    accelerator_chassis: int
    accelerator_kw: float
    planning_power_kw: float
    storage_tb: float
    summary: str

    def role_key(self) -> tuple:
        return (
            self.shape,
            self.masters,
            self.tablet_servers,
            self.executors,
            self.control_nodes,
            self.notebook_workers,
            self.accelerator_gpus,
        )


def _norm_material(value: str) -> str:
    return value if value in MATERIALS else "gb"


def _norm_pace(value: str) -> str:
    return value if value in PACES else "keyboard"


def _norm_resource(value: str) -> str:
    return value if value in RESOURCES else "memory"


def _norm_perspective(value: str) -> str:
    return value if value in PERSPECTIVES else "data-science"


def design(
    perspective: str,
    material: str,
    concurrency: int,
    pace: str,
    resource: str,
) -> Design:
    perspective = _norm_perspective(perspective)
    material = _norm_material(material)
    pace = _norm_pace(pace)
    resource = _norm_resource(resource)
    concurrency = max(1, int(concurrency))
    modest = material == "gb"
    notebooks = pace == "keyboard" and modest
    storage_tb = {"gb": 0.1, "tb": 1.0, "10tb": 10.0}[material]
    if notebooks:
        masters = tablet = executors = 0
        control = 1
        workers = max(1, (concurrency + 3) // 4)
        hosts = control + workers
    else:
        control = workers = 0
        masters = 3
        tablet = {"gb": 3, "tb": 6, "10tb": 12}[material]
        executors = max(2, concurrency // 2)
        hosts = masters + tablet + executors
    gpus = chassis = 0
    accel_kw = 0.0
    if resource == "gpu":
        if material == "10tb" or concurrency >= 16:
            gpus, chassis, accel_kw = 30, 3, 24.15
        else:
            gpus, chassis, accel_kw = 4, 1, 4.95
    power = round(hosts * HOST_KW + accel_kw, 2)
    return Design(
        perspective=perspective,
        material=material,
        concurrency=concurrency,
        pace=pace,
        resource=resource,
        shape="notebooks" if notebooks else "cluster",
        masters=masters,
        tablet_servers=tablet,
        executors=executors,
        control_nodes=control if notebooks else 1,
        notebook_workers=workers,
        accelerator_gpus=gpus,
        accelerator_chassis=chassis,
        accelerator_kw=accel_kw,
        planning_power_kw=power,
        storage_tb=storage_tb,
        summary=_summary(perspective, notebooks, concurrency, pace, material, power, gpus),
    )


def _summary(
    perspective: str,
    notebooks: bool,
    concurrency: int,
    pace: str,
    material: str,
    power: float,
    gpus: int,
) -> str:
    lens = PERSPECTIVES[perspective]
    pace_text = "while they wait" if pace == "keyboard" else "by morning"
    size = {"gb": "a modest set of", "tb": "a terabyte of", "10tb": "tens of terabytes of"}[material]
    if notebooks:
        body = (
            f"{concurrency} {lens['run_noun']} can work {pace_text} "
            f"on {size} {lens['material_noun']}."
        )
    else:
        body = (
            f"A shared store holds {size} {lens['material_noun']}, "
            f"and {concurrency} {lens['run_noun']} finish {pace_text}."
        )
    accel = f" An accelerator of {gpus} GPUs is included." if gpus else ""
    return f"{body}{accel} Planning power {power} kW. Results land in on-prem object storage."


def bind(result: Design) -> tuple[str, str]:
    """Default provider ids for a design. The Warp page does not show these."""
    hosts = result.masters + result.tablet_servers + result.executors + result.notebook_workers + result.control_nodes
    cluster = "colfax-8" if hosts > 8 else "colfax-5"
    if result.accelerator_gpus >= 30:
        return cluster, "liqid-30"
    if result.accelerator_gpus:
        return cluster, "liqid-4"
    return cluster, ""
