"""Pricing heuristics. Same shape as Nautilus triggers.

A snapshot of explicit selections goes in. Pure functions return firings.
Each firing names the heuristic, the quantitative evidence, and one sentence
the page may show. The page does not redo the arithmetic.

Signatures use Fibonacci buckets, as Nautilus does, so a raw dollar amount
is not the identity of a tradeoff.
"""

from __future__ import annotations

from dataclasses import dataclass

from signals_hardware.catalog.budget import ML4_FP8_GB, ML4_UNITS, MI350P_GB, gpu_count, step_for
from signals_hardware.catalog.finance import (
    FIVE_MILLION_CENTS,
    full_post_train_fits,
    full_post_train_gb,
    hbm_gb,
    serving_fits,
)
from signals_hardware.catalog.prices import ceph_line, liqid_msrp_cents, money
from signals_hardware.catalog.small_inference import (
    LIQID_ABSENT,
    MAC_STUDIO_MAX_CENTS,
    MAC_STUDIO_ULTRA_CENTS,
    applies as workstation_applies,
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


@dataclass(frozen=True)
class Firing:
    heuristic: str
    scope: str
    detail: str
    evidence: dict
    signature: str


def _units(snapshot: Snapshot) -> int:
    return gpu_count(step_for(snapshot.budget), snapshot.material, 4)


def evaluate(snapshot: Snapshot) -> tuple[Firing, ...]:
    units = _units(snapshot)
    published_software = 0
    out = [
        Firing(
            "software_unpriced",
            "software",
            "Published Cloudera rates for the selected capabilities sum to $0. "
            "Five million is only the stop labeled 5.",
            {
                "published_software_cents": published_software,
                "five_million_cents": FIVE_MILLION_CENTS,
                "data_science": snapshot.data_science,
                "graph_analysis": snapshot.graph_analysis,
                "post_training": snapshot.post_training,
            },
            f"software:{fib_bucket(published_software)}",
        )
    ]
    if units <= 0:
        out.append(
            Firing(
                "inference_card",
                "inference",
                LIQID_ABSENT if workstation_applies(snapshot.budget) else "No inference hardware on this stop.",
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
    out.append(
        Firing(
            "ceph_shelf",
            "storage",
            f"Ceph uses one Colfax shelf: {shelf.note} The base price is {money(shelf.cents)}.",
            {"cents": shelf.cents, "material": snapshot.material},
            f"ceph:{fib_bucket((shelf.cents or 0) // 100)}",
        )
    )
    if snapshot.material != "2pb":
        vast_detail = "VAST fits at 2 PB and up."
        vast_sig = "vast:below"
    elif snapshot.vast_allowed:
        vast_detail = "VAST is a step, not a slope. Its price is not in the schedule."
        vast_sig = "vast:step"
    else:
        vast_detail = "Allow VAST when the store is 2 PB and up. It will need to be priced in."
        vast_sig = "vast:closed"
    out.append(Firing("vast_step", "storage", vast_detail, {"allowed": snapshot.vast_allowed}, vast_sig))
    if not workstation_applies(snapshot.budget):
        station_detail = workstation_detail(False, snapshot.budget)
        station_sig = "workstation:later"
    elif snapshot.workstation_allowed:
        station_detail = workstation_detail(True, snapshot.budget)
        station_sig = "workstation:step"
    else:
        station_detail = workstation_detail(False, snapshot.budget)
        station_sig = "workstation:closed"
    out.append(
        Firing(
            "workstation_step",
            "inference",
            station_detail,
            {
                "allowed": bool(snapshot.workstation_allowed and workstation_applies(snapshot.budget)),
                "published_cents": 0,
                "mac_studio_max_cents": MAC_STUDIO_MAX_CENTS,
                "mac_studio_ultra_cents": MAC_STUDIO_ULTRA_CENTS,
            },
            station_sig,
        )
    )
    return tuple(out)
