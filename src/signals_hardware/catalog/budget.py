"""Software budget on a Fibonacci schedule, and the bill that follows it.

The stops are 0, 1, 1, 2, 3, 5, 8 million USD. Zero is self-support. The
first one million buys support for the same hardware. Workstation inference is available at every stop and stays off the published
total. It is the recommended inference path until software reaches seven
figures and the inference card is unlocked.
The second one million is that support plus the Liqid inference card. Later stops keep
that card and raise the software budget. Tenstorrent and Cerebras are rarer allowances
than VAST. Tenstorrent lists at $160,000 and stays off this bill. TPU prices are not published.
The path segment is ``inf``. VAST may be
allowed. It is never required. ``rsl`` selects the yard and precedes ``liqid``. ``liqid`` opens ``gpus`` and ``cxl``.
CIQ orchestration and automation tokens follow an ``rlc`` edition and
precede racks. They do not change the published total.
A path we do not recognize is not rewritten.
"""

from __future__ import annotations

from dataclasses import dataclass

from signals_hardware.catalog.hbom import MFG_STRUCTURE, MFG_STRUCTURE_NOTATION


@dataclass(frozen=True)
class BudgetStep:
    index: int
    millions: int
    inference: bool
    title: str
    story: str


STEPS: tuple[BudgetStep, ...] = (
    BudgetStep(0, 0, False, "Self-support", "Open source still needs hardware. Weathership supports it."),
    BudgetStep(1, 1, False, "Supported", "One million USD in software. The same hardware."),
    BudgetStep(2, 1, True, "Inference", "One million USD in software, plus inference hardware."),
    # Labels after Inference may change. The dollar amount stays on the stop.
    BudgetStep(3, 2, True, "Performance", "Two million USD in software, along with inference hardware."),
    BudgetStep(4, 3, True, "Collaboration", "Three million USD in software, along with inference hardware."),
    BudgetStep(5, 5, True, "Scale", "Five million USD in software, along with inference hardware."),
    BudgetStep(6, 8, True, "Enterprise", "Eight million USD in software, along with inference hardware."),
)


def step_for(index: int) -> BudgetStep:
    if index < 0:
        index = 0
    if index >= len(STEPS):
        index = len(STEPS) - 1
    return STEPS[index]


# Mistral Large 4, unofficially ML4: about 1T parameters, about 52B active.
# https://mistral.ai/news/mistral-large-4/
# The official FP8 checkpoint is about 1,061 GB. One MI350P is 144 GB.
# 6 x 144 GB is 864 GB. 8 x 144 GB is 1,152 GB, the smallest even count on
# the Liqid price list that holds those weights.
ML4_FP8_GB = 1061
MI350P_GB = 144
ML4_UNITS = 8


def gpu_ceiling(step: BudgetStep) -> int:
    if not step.inference:
        return 0
    return {1: 4, 2: 10, 3: 30, 5: 30, 8: 30}[step.millions]


def gpu_count(step: BudgetStep, material: str, concurrency: int) -> int:
    """Optimal inference size for ML4, clipped by the stop's ceiling.

    Material and concurrency still size Ceph and the VAST step. They do not
    inflate the inference card past the ML4 fit.
    """
    del material, concurrency
    cap = gpu_ceiling(step)
    if cap == 0:
        return 0
    if cap < ML4_UNITS:
        return cap
    return ML4_UNITS


# The UltraStack card's published stops. In-between slider counts stay off the path.
GPU_STOPS = (4, 10, 20, 30)
# SmartStack sizes. Rack height is the published figure. Chassis power is a range,
# so this heuristic does not invent a watt. Revise the map as the sheet changes.
CXL_STOPS = (10, 20, 40)
_CXL = {
    10: {"rack_u": 5, "tb": 10, "hosts": 5},
    20: {"rack_u": 10, "tb": 20, "hosts": 8},
    40: {"rack_u": 19, "tb": 40, "hosts": 12},
}


def gpu_footprint(gpus: int) -> dict:
    """Rack and estimated power from the UltraStack sizing script.

    Chassis count is ceil(gpus / 10). Each chassis is 4U and the included
    server is 2U. Watts are 0.60 kW per GPU, 1.80 kW per chassis, and 0.75 kW
    for the server, held as hundredths so the four stops stay 4.95, 8.55,
    16.35, and 24.15.
    """
    chassis = (int(gpus) + 9) // 10
    hundredths = int(gpus) * 60 + chassis * 180 + 75
    return {"rack_u": chassis * 4 + 2, "kw": hundredths / 100, "hbm_gb": int(gpus) * MI350P_GB}


def cxl_footprint(size: int) -> dict:
    """Published SmartStack rack and capacity. No supply watt is assumed."""
    found = dict(_CXL[int(size)])
    found["supply_w"] = None
    return found


def racks_for(step: BudgetStep, asked: int) -> tuple[int, str]:
    asked = min(3, max(1, asked))
    if not step.inference and asked > 2:
        return 2, "This budget has no accelerator, so the third rack is off the bill."
    return asked, ""


def _rlc_allowed(slug: str, step) -> bool:
    from signals_hardware.catalog.rlc import allowed

    return allowed(slug, millions=step.millions, inference=bool(step.inference))


def _cloudera_covered(state: dict, step) -> bool:
    del step
    return bool(state.get("base"))


def _ciq_keep(state: dict) -> list[str]:
    from signals_hardware.catalog.ciq import ORDER

    return [slug for slug in ORDER if state.get(slug)]


def _coguard_keep(state: dict, step) -> list[str]:
    """CLI and GitHub are independent. Cloudera requires one selected Cloudera product."""
    picked = []
    if state.get("coguard_cli"):
        picked.append("cli")
    if state.get("coguard_github"):
        picked.append("github")
    if state.get("coguard_cloudera") and any(slug != "weathership" for slug in _cloudera_keep(state, step)):
        picked.append("cloudera")
    return ["coguard", *picked] if picked else []


def _cloudera_keep(state: dict, step) -> list[str]:
    from signals_hardware.catalog.cloudera import ORDER, allowed

    covered = _cloudera_covered(state, step)
    return [
        slug
        for slug in ORDER
        if state.get(slug) and allowed(slug, millions=step.millions, inference=bool(step.inference), base=covered)
    ]


def vast_fits(material: str) -> bool:
    """VAST is selectable from Petabytes up. Terabytes leaves the control disabled."""
    return material in {"pb", "2pb"}


def ddn_fits(material: str) -> bool:
    """DDN is selectable at Exabytes. Petabytes and Terabytes leave it disabled."""
    return material == "2pb"


def _massed_architectures() -> tuple[str, ...]:
    from signals_hardware.catalog.massed_offers import SLUGS

    return SLUGS


def _cerebras_order() -> list[str]:
    from signals_hardware.catalog.cerebras_models import load_models

    catalog = load_models()
    return [str(row.get("id") or "") for row in catalog.get("models") or [] if row.get("id")] + ["clusters"]


def _cerebras_selected(state: dict) -> list[str]:
    """Shared API models combine. Clusters by request is the last token."""
    order = _cerebras_order()
    raw = state.get("cerebras")
    if isinstance(raw, str):
        wanted = [raw] if raw else []
    elif isinstance(raw, (list, tuple)):
        wanted = list(raw)
    else:
        wanted = []
    return [item for item in order if item in set(wanted)]


def _tenstorrent_selected(state: dict) -> list[str]:
    """Servers, workstations, and cards combine. The path keeps that order."""
    order = ("servers", "workstations", "cards")
    raw = state.get("tenstorrent")
    if isinstance(raw, str):
        picked = [raw] if raw in order else []
    elif isinstance(raw, (list, tuple)):
        picked = [item for item in order if item in set(raw)]
    else:
        picked = []
    if not picked and state.get("galaxy_allowed"):
        return ["servers"]
    return picked


def _models_keep(state: dict) -> list[str]:
    from signals_hardware.catalog.open_weights import load_models

    selected = state.get("models") or {}
    if not isinstance(selected, dict):
        return []
    parts: list[str] = []
    for provider in load_models().get("providers") or []:
        allowed = [model["token"] for model in provider.get("models") or []]
        picked = [token for token in allowed if token in set(selected.get(provider["slug"]) or [])]
        if picked:
            parts += [provider["slug"], *picked]
    return ["models", *parts] if parts else []


def _models_parse(parts: list[str]) -> tuple[dict, list[str]] | None:
    from signals_hardware.catalog.open_weights import load_models

    chosen: dict[str, list[str]] = {}
    providers = list(load_models().get("providers") or [])
    index = 0
    while parts and index < len(providers):
        provider = providers[index]
        index += 1
        if parts[0] != provider["slug"]:
            continue
        parts = parts[1:]
        allowed = [model["token"] for model in provider.get("models") or []]
        picked = []
        while parts and parts[0] in allowed:
            picked.append(parts[0])
            parts = parts[1:]
        if not picked or picked != [token for token in allowed if token in picked] or len(picked) != len(set(picked)):
            return None
        chosen[provider["slug"]] = picked
    if not chosen:
        return None
    return chosen, parts


def design_path(state: dict) -> str:
    """Canonical path. A capability does not change the budget slug."""
    step = step_for(int(state.get("budget", 0)))
    if step.index <= 1:
        parts = [] if step.index == 0 else ["1m"]
    elif step.index == 2:
        parts = ["1m", "inf"]
    else:
        parts = [f"{step.millions}m"]
    parts += _cloudera_keep(state, step)
    parts += _coguard_keep(state, step)
    rlc = str(state.get("rlc") or "")
    if rlc and _rlc_allowed(rlc, step):
        parts += ["rlc", rlc]
    parts += _ciq_keep(state)
    racks = int(state.get("racks") or 1)
    if racks != 1:
        parts += ["racks", str(min(3, max(2, racks)))]
    material = state.get("material") or "tb"
    if material in {"pb", "2pb"}:
        parts += ["store", material]
    vast_on = bool(state.get("vast_allowed")) and vast_fits(material)
    ddn_on = bool(state.get("ddn")) and ddn_fits(material)
    if vast_on and not ddn_on:
        parts.append("vast")
    elif ddn_on and not vast_on:
        parts.append("ddn")
    if state.get("rsl") in {"hosted", "onsite"}:
        parts += ["rsl", state["rsl"]]
    if state.get("liqid"):
        parts.append("liqid")
        gpus = int(state.get("gpus") or 0)
        if gpus in GPU_STOPS:
            parts += ["gpus", str(gpus)]
        cxl = int(state.get("cxl") or 0)
        if cxl in CXL_STOPS:
            parts += ["cxl", str(cxl)]
    deployment = state.get("deployment") or ""
    if deployment == "air-gap":
        parts.append("air-gap")
    elif deployment == "neo-cloud":
        parts.append("neo-cloud")
        cerebras = _cerebras_selected(state)
        if cerebras:
            parts += ["cerebras", *cerebras]
    tenstorrent = _tenstorrent_selected(state)
    if tenstorrent:
        parts += ["tenstorrent", *tenstorrent]
    if state.get("workstation_allowed"):
        parts.append("workstation")
    massed = str(state.get("massed") or "")
    if deployment == "neo-cloud" and massed in _massed_architectures():
        parts += ["massed", massed]
    if state.get("flow"):
        parts.append("flow")
    if state.get("data_science"):
        parts.append("data-science")
    if state.get("graph_analysis"):
        parts.append("graph-analysis")
    if state.get("post_training"):
        parts.append("post-training")
    parts += _models_keep(state)
    if state.get("lineup"):
        parts.append("lineup")
        parts += [str(token) for token in (state.get("lineup_trail") or [])]
    elif state.get("summary"):
        parts.append("summary")
    elif state.get("ccu"):
        parts.append("ccu")
    if step.index == 0:
        parts = ["self-support", *parts]
    return "/" + "/".join(parts)


def _defaults() -> dict:
    return {
        "budget": 0,
        "data_science": False,
        "graph_analysis": False,
        "post_training": False,
        "racks": 1,
        "vast_allowed": False,
        "ddn": False,
        "workstation_allowed": False,
        "deployment": "",
        "cerebras_allowed": False,
        "cerebras": [],
        "galaxy_allowed": False,
        "tenstorrent": [],
        "models": {},
        "massed": "",
        "rlc": "",
        "weathership": False,
        "awc": False,
        "base": False,
        "cai": False,
        "efm": False,
        "cfm": False,
        "csa": False,
        "csm": False,
        "fuzzball": False,
        "stratum": False,
        "apptainer": False,
        "warewulf": False,
        "ascender": False,
        "coguard_cli": False,
        "coguard_github": False,
        "coguard_cloudera": False,
        "summary": False,
        "ccu": False,
        "lineup": False,
        "lineup_trail": [],
        "flow": False,
        "material": "tb",
        "liqid": False,
        "rsl": "",
        "gpus": 0,
        "cxl": 0,
    }


def parse_path(path: str) -> dict | None:
    parts = [item for item in path.split("/") if item]
    state = _defaults()
    if not parts:
        return None
    slug = parts.pop(0)
    if slug == "self-support":
        state["budget"] = 0
    elif slug == "1m":
        if parts[:1] == ["inf"]:
            parts.pop(0)
            state["budget"] = 2
        else:
            state["budget"] = 1
    elif slug.endswith("m") and slug[:-1].isdigit():
        millions = int(slug[:-1])
        found = next((item.index for item in STEPS if item.millions == millions and item.inference), None)
        if found is None:
            return None
        state["budget"] = found
    else:
        return None
    from signals_hardware.catalog.cloudera import ORDER, allowed

    step = step_for(state["budget"])
    seen: list[str] = []
    while parts and parts[0] in ORDER:
        slug = parts[0]
        covered = _cloudera_covered(state, step)
        if slug in seen or not allowed(slug, millions=step.millions, inference=bool(step.inference), base=covered):
            return None
        seen.append(slug)
        state[slug] = True
        parts = parts[1:]
    if seen != [slug for slug in ORDER if slug in seen]:
        return None
    if parts[:1] == ["coguard"]:
        parts = parts[1:]
        order = ("cli", "github", "cloudera")
        selected = []
        while parts and parts[0] in order:
            selected.append(parts[0])
            parts = parts[1:]
        if not selected or selected != sorted(set(selected), key=order.index) or len(selected) != len(set(selected)):
            return None
        if "cloudera" in selected and not any(slug != "weathership" and state.get(slug) for slug in ("awc", "base", "cai", "efm", "cfm", "csa", "csm")):
            return None
        state["coguard_cli"] = "cli" in selected
        state["coguard_github"] = "github" in selected
        state["coguard_cloudera"] = "cloudera" in selected
    if len(parts) >= 2 and parts[0] == "rlc":
        from signals_hardware.catalog.rlc import SLUGS

        if parts[1] not in SLUGS or not _rlc_allowed(parts[1], step_for(state["budget"])):
            return None
        state["rlc"] = parts[1]
        parts = parts[2:]
    from signals_hardware.catalog.ciq import ORDER as CIQ_ORDER

    seen_ciq: list[str] = []
    while parts and parts[0] in CIQ_ORDER:
        slug = parts[0]
        if slug in seen_ciq:
            return None
        seen_ciq.append(slug)
        state[slug] = True
        parts = parts[1:]
    if seen_ciq != [slug for slug in CIQ_ORDER if slug in seen_ciq]:
        return None
    if len(parts) >= 2 and parts[0] == "racks" and parts[1] in {"1", "2", "3"}:
        state["racks"] = int(parts[1])
        parts = parts[2:]
    if len(parts) >= 2 and parts[0] == "store" and parts[1] in {"tb", "pb", "2pb"}:
        state["material"] = parts[1]
        parts = parts[2:]
    if parts[:1] == ["vast"]:
        state["vast_allowed"] = True
        parts = parts[1:]
    elif parts[:1] == ["ddn"]:
        state["ddn"] = True
        parts = parts[1:]
    if len(parts) >= 2 and parts[0] == "rsl" and parts[1] in {"hosted", "onsite"}:
        state["rsl"] = parts[1]
        parts = parts[2:]
    elif parts[:1] == ["rsl"]:
        return None
    if parts[:1] == ["liqid"]:
        state["liqid"] = True
        parts = parts[1:]
        if len(parts) >= 2 and parts[0] == "gpus" and parts[1].isdigit() and int(parts[1]) in GPU_STOPS:
            state["gpus"] = int(parts[1])
            parts = parts[2:]
        if len(parts) >= 2 and parts[0] == "cxl" and parts[1].isdigit() and int(parts[1]) in CXL_STOPS:
            state["cxl"] = int(parts[1])
            parts = parts[2:]
    if parts[:1] == ["air-gap"]:
        state["deployment"] = "air-gap"
        parts = parts[1:]
    elif parts[:1] == ["neo-cloud"]:
        state["deployment"] = "neo-cloud"
        parts = parts[1:]
    if parts[:1] == ["cerebras"]:
        if state["deployment"] != "neo-cloud":
            return None
        parts = parts[1:]
        selected = []
        order = _cerebras_order()
        while parts and parts[0] in order:
            selected.append(parts[0])
            parts = parts[1:]
        if not selected or selected != [item for item in order if item in selected] or len(selected) != len(set(selected)):
            return None
        state["cerebras"] = selected
        state["cerebras_allowed"] = True
    if parts[:1] == ["tenstorrent"]:
        parts = parts[1:]
        order = ("servers", "workstations", "cards")
        selected = []
        while parts and parts[0] in order:
            selected.append(parts[0])
            parts = parts[1:]
        if not selected or selected != [item for item in order if item in selected] or len(selected) != len(set(selected)):
            return None
        state["tenstorrent"] = selected
        state["galaxy_allowed"] = "servers" in selected
    if parts[:1] == ["workstation"]:
        state["workstation_allowed"] = True
        parts = parts[1:]
    if len(parts) >= 2 and parts[0] == "massed":
        if state["deployment"] != "neo-cloud" or parts[1] not in _massed_architectures():
            return None
        state["massed"] = parts[1]
        parts = parts[2:]
    if parts[:1] == ["flow"]:
        state["flow"] = True
        parts = parts[1:]
    if parts[:1] == ["data-science"]:
        state["data_science"] = True
        parts = parts[1:]
    if parts[:1] == ["graph-analysis"]:
        state["graph_analysis"] = True
        parts = parts[1:]
    if parts[:1] == ["post-training"]:
        state["post_training"] = True
        parts = parts[1:]
    if parts[:1] == ["models"]:
        kept = _models_parse(parts[1:])
        if kept is None:
            return None
        state["models"], parts = kept
    if parts[:1] == ["lineup"]:
        state["lineup"] = True
        parts = parts[1:]
        trail = []
        while parts and len(trail) < 4 and parts[0] not in {"summary", "ccu"}:
            trail.append(parts[0])
            parts = parts[1:]
        state["lineup_trail"] = trail
    elif parts[:1] == ["summary"]:
        state["summary"] = True
        parts = parts[1:]
    elif parts[:1] == ["ccu"]:
        state["ccu"] = True
        parts = parts[1:]
    material = state.get("material") or "tb"
    if state.get("vast_allowed") and not vast_fits(material):
        return None
    if state.get("ddn") and not ddn_fits(material):
        return None
    if state.get("vast_allowed") and state.get("ddn"):
        return None
    if parts:
        return None
    if design_path(state) != path:
        return None
    return state


def respond(
    index: int,
    racks: int = 1,
    vast_allowed: bool = False,
    flow: bool = False,
    workstation_allowed: bool = False,
    material: str = "tb",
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
            "note": f"{used_racks} rack{'s' if used_racks != 1 else ''}. Ceph is a separate Colfax shelf.",
        }
    ]
    if gpus:
        required.append(
            {
                "role": "assembly",
                "name": "Inference system",
                "quantity": 1,
                "required": True,
                "note": (
                    f"Priced from the Liqid size card at {gpus} units. "
                    "Tenstorrent lists at $160,000 and stays off this bill. TPU prices are not published."
                ),
            }
        )
    allowed = []
    fits_vast = vast_fits(material)
    if vast_allowed and not fits_vast:
        notes.append("VAST fits at Petabytes.")
    if vast_allowed and fits_vast:
        allowed.append(
            {
                "role": "assembly",
                "name": "VAST enclosure",
                "quantity": 1,
                "required": False,
                "note": "VAST will need to be priced in. It is not part of this schedule.",
            }
        )
    if workstation_allowed:
        allowed.append(
            {
                "role": "assembly",
                "name": "Workstation inference",
                "quantity": 1,
                "required": False,
                "note": "A Tinybox or a Mac Studio. Not part of the published total.",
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
        "vast_allowed": bool(vast_allowed and fits_vast),
        "vast_required": False,
        "vast_included": False,
        "workstation_allowed": bool(workstation_allowed),
        "workstation_required": False,
        "workstation_included": False,
        "discontinuity": "vast" if vast_allowed and fits_vast else None,
        "ml4_fits": gpus >= ML4_UNITS,
        "notes": notes,
        "hbom": {
            "concept": MFG_STRUCTURE,
            "notation": MFG_STRUCTURE_NOTATION,
            "required": required,
            "allowed": allowed,
        },
    }
