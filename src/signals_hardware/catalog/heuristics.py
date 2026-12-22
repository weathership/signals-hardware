"""Pricing heuristics. Same shape as Nautilus triggers.

A snapshot of explicit selections goes in. Pure functions return firings.
Each firing names the heuristic, the quantitative evidence, and one sentence
the page may show. The page does not redo the arithmetic.

Signatures use Fibonacci buckets, as Nautilus does, so a raw dollar amount
is not the identity of a tradeoff.
"""

from __future__ import annotations

from dataclasses import dataclass

from signals_hardware.catalog.budget import ML4_FP8_GB, ML4_UNITS, MI350P_GB, gpu_count, racks_for, step_for, vast_fits
from signals_hardware.catalog.software_requirements import STORE_CLAIMS
from signals_hardware.catalog.finance import (
    FIVE_MILLION_CENTS,
    full_post_train_fits,
    full_post_train_gb,
    hbm_gb,
    serving_fits,
)
from signals_hardware.catalog.prices import ceph_line, liqid_msrp_cents, money
from signals_hardware.catalog.data_under_management import detail as data_under_management
from signals_hardware.catalog.storage_rules import choose as choose_storage
from signals_hardware.catalog.extensions import (
    GALAXY_DRAM_GB,
    GALAXY_LIST_CENTS,
    GALAXY_MAX_KW,
    GALAXY_U,
    active_bf4_gb,
    cerebras_detail,
    dram_units,
    galaxy_detail,
    sram_units,
)
from signals_hardware.catalog.small_inference import (
    LIQID_ABSENT,
    MAC_STUDIO_MAX_CENTS,
    MAC_STUDIO_ULTRA_CENTS,
    enterprise_unlocked,
    workstation_detail,
)

_FIB = (1, 2, 3, 5, 8, 13, 21, 34, 55, 89)


def fib_bucket(n: int) -> int:
    bucket = 1
    for mark in _FIB:
        if n >= mark:
            bucket = mark
    return bucket


@dataclass(frozen=True)
class Snapshot:
    budget: int = 0
    material: str = "tb"
    data_science: bool = False
    graph_analysis: bool = False
    post_training: bool = False
    vast_allowed: bool = False
    workstation_allowed: bool = False
    cerebras_allowed: bool = False
    galaxy_allowed: bool = False
    racks: int = 1
    base: bool = False


@dataclass(frozen=True)
class Firing:
    heuristic: str
    scope: str
    detail: str
    evidence: dict
    signature: str


def _units(snapshot: Snapshot) -> int:
    return gpu_count(step_for(snapshot.budget), snapshot.material, 4)


def software_detail(snapshot: Snapshot) -> str:
    """Planning estimate. The stop is the figure. List rates are not published."""
    step = step_for(snapshot.budget)
    if step.millions == 0:
        return "The software estimate is $0. Self-support does not buy a Cloudera subscription."
    racks, _note = racks_for(step, snapshot.racks)
    cents = step.millions * 100_000_000
    vast = snapshot.vast_allowed and vast_fits(snapshot.material)
    base_ozone = next(row["quote"] for row in STORE_CLAIMS if row["id"] == "base-ozone")
    if vast:
        stack = "VAST. Ozone is not the selected store"
    elif snapshot.base and step.millions >= 1:
        stack = base_ozone
    elif step.millions >= 1:
        stack = f"no Base deployment. {base_ozone} CDP Base is not selected"
    else:
        stack = "Ceph"
    covered = stack if stack.endswith(".") else f"{stack}."
    return (
        f"The software estimate for this {racks}-rack build is {money(cents)}. "
        f"It covers {covered} On-premises list rates are not published, so this is the planning figure, not a sum of list prices."
    )


def evaluate(snapshot: Snapshot) -> tuple[Firing, ...]:
    units = _units(snapshot)
    step = step_for(snapshot.budget)
    estimate_cents = step.millions * 100_000_000
    out = [
        Firing(
            "software_estimate",
            "software",
            software_detail(snapshot),
            {
                "estimate_cents": estimate_cents,
                "published_software_cents": 0,
                "five_million_cents": FIVE_MILLION_CENTS,
                "racks": racks_for(step, snapshot.racks)[0],
                "data_science": snapshot.data_science,
                "graph_analysis": snapshot.graph_analysis,
                "post_training": snapshot.post_training,
            },
            f"software:{fib_bucket(estimate_cents // 100)}",
        )
    ]
    if units <= 0:
        out.append(
            Firing(
                "inference_card",
                "inference",
                LIQID_ABSENT if not enterprise_unlocked(snapshot.budget) else "No inference hardware on this stop.",
                {"units": 0, "hbm_gb": 0, "checkpoint_gb": ML4_FP8_GB},
                "inference:0",
            )
        )
    else:
        price = liqid_msrp_cents(units)
        holds = serving_fits(units)
        detail = (
            f"{units} inference units hold {hbm_gb(units):,} GB. "
            f"The checkpoint is about {ML4_FP8_GB:,} GB, so this card holds Mistral Large 4. "
            f"The Liqid list price is {money(price)}."
            if holds
            else (
                f"{units} inference units hold {hbm_gb(units):,} GB. "
                f"The checkpoint is about {ML4_FP8_GB:,} GB, so this card does not hold Mistral Large 4. "
                f"The list price of this card is {money(price)}."
            )
        )
        out.append(
            Firing(
                "inference_card",
                "inference",
                detail,
                {"units": units, "hbm_gb": hbm_gb(units), "checkpoint_gb": ML4_FP8_GB, "cents": price},
                f"inference:{units}",
            )
        )
    if snapshot.post_training:
        if serving_fits(units):
            detail = (
                "Adapter post-training reuses this inference system. Added capital is $0. "
                f"Full post-training is {full_post_train_gb():,} GB. "
                f"Thirty units hold {hbm_gb(30):,} GB, so that job does not fit a priced card."
            )
        else:
            detail = (
                f"Post-training needs {ML4_UNITS} units, {hbm_gb(ML4_UNITS):,} GB, "
                f"to hold the {ML4_FP8_GB:,} GB checkpoint. This stop prices {units} units. "
                "That gap is hardware, not a Cloudera allocation."
            )
        out.append(
            Firing(
                "post_training",
                "inference",
                detail,
                {
                    "units": units,
                    "full_gb": full_post_train_gb(),
                    "card_gb": hbm_gb(30),
                    "fits_full": full_post_train_fits(30),
                    "reuses_stack": serving_fits(units),
                },
                "post:reuse" if serving_fits(units) else "post:short",
            )
        )
    shelf = ceph_line(snapshot.material)
    ozone = step.millions >= 1 and snapshot.base and not (snapshot.vast_allowed and vast_fits(snapshot.material))
    if ozone:
        ceph_detail = "Ceph is the store on the self-support levels. This stop uses Ozone, so the Ceph shelf is not on the bill."
        ceph_evidence = {"cents": 0, "material": snapshot.material}
        ceph_sig = "ceph:ozone"
    else:
        ceph_detail = f"Ceph uses one Colfax shelf: {shelf.note} The base price is {money(shelf.cents)}."
        ceph_evidence = {"cents": shelf.cents, "material": snapshot.material}
        ceph_sig = f"ceph:{fib_bucket((shelf.cents or 0) // 100)}"
    out.append(Firing("ceph_shelf", "storage", ceph_detail, ceph_evidence, ceph_sig))
    if not vast_fits(snapshot.material):
        vast_detail = "VAST fits at Petabytes."
        vast_sig = "vast:below"
    elif snapshot.vast_allowed:
        vast_detail = "VAST is a step, not a slope. Its price is not in the schedule."
        vast_sig = "vast:step"
    else:
        vast_detail = "Allow VAST when the store is Petabytes. It will need to be priced in."
        vast_sig = "vast:closed"
    out.append(Firing("vast_step", "storage", vast_detail, {"allowed": snapshot.vast_allowed}, vast_sig))
    store = choose_storage(
        {
            "budget": snapshot.budget,
            "racks": snapshot.racks,
            "material": snapshot.material,
            "data_science": snapshot.data_science,
            "graph_analysis": snapshot.graph_analysis,
            "post_training": snapshot.post_training,
            "vast_allowed": snapshot.vast_allowed,
            "base": snapshot.base,
        }
    )
    out.append(
        Firing(
            "storage_class",
            "storage",
            store.detail,
            {"prefer": store.prefer, "sku": store.sku, "priced": store.priced, "adds_server": store.adds_server},
            f"store:{store.prefer}",
        )
    )
    dum_state = {
        "budget": snapshot.budget,
        "racks": snapshot.racks,
        "material": snapshot.material,
        "data_science": snapshot.data_science,
        "graph_analysis": snapshot.graph_analysis,
        "post_training": snapshot.post_training,
        "vast_allowed": snapshot.vast_allowed,
        "base": snapshot.base,
    }
    out.append(
        Firing(
            "data_under_management",
            "storage",
            data_under_management(dum_state),
            {"adjustment_cents": 0, "prefer": store.prefer, "vast": bool(snapshot.vast_allowed and vast_fits(snapshot.material))},
            "dum:0" if step_for(snapshot.budget).millions == 0 else "dum:unpublished",
        )
    )
    unlocked = enterprise_unlocked(snapshot.budget)
    allowed = bool(snapshot.workstation_allowed)
    if unlocked and allowed:
        station_sig = "workstation:extra"
    elif unlocked:
        station_sig = "workstation:enterprise"
    elif allowed:
        station_sig = "workstation:step"
    else:
        station_sig = "workstation:recommended"
    out.append(
        Firing(
            "workstation_step",
            "inference",
            workstation_detail(allowed, snapshot.budget),
            {
                "allowed": allowed,
                "recommended": not unlocked,
                "published_cents": 0,
                "mac_studio_max_cents": MAC_STUDIO_MAX_CENTS,
                "mac_studio_ultra_cents": MAC_STUDIO_ULTRA_CENTS,
            },
            station_sig,
        )
    )
    galaxy_on = bool(snapshot.galaxy_allowed) and unlocked
    cerebras_on = bool(snapshot.cerebras_allowed)
    # The heuristic records the memory fit. The solver places the systems.
    counted = 0
    galaxy_sig = "galaxy:below" if not unlocked else ("galaxy:open" if galaxy_on else "galaxy:closed")
    cerebras_sig = "cerebras:open" if cerebras_on else "cerebras:closed"
    out.append(
        Firing(
            "galaxy_step",
            "inference",
            galaxy_detail(galaxy_on, snapshot.budget),
            {
                "allowed": galaxy_on,
                "units": counted,
                "dram_units": dram_units(),
                "sram_units": sram_units(),
                "active_bf4_gb": active_bf4_gb(),
                "dram_gb": GALAXY_DRAM_GB,
                "checkpoint_gb": ML4_FP8_GB,
                "u": counted * GALAXY_U,
                "list_cents": GALAXY_LIST_CENTS,
                "published_cents": 0,
                "max_kw": GALAXY_MAX_KW,
            },
            galaxy_sig,
        )
    )
    out.append(
        Firing(
            "cerebras_step",
            "inference",
            cerebras_detail(cerebras_on, snapshot.budget),
            {"allowed": cerebras_on, "published_cents": 0, "units": 0},
            cerebras_sig,
        )
    )
    return tuple(out)
