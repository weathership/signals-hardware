"""Two storage paths, and the heat that is not in the compute bill.

Standard storage is Ceph or Ozone on the worker disks. Iceberg uses that
store. Kudu tablets stay on those disks either way. Disk heat is already
in the server nameplate, so the storage externality is zero. The Rack
Unit load is still an externality on this path.

VAST is the upgrade. One Ceres V2 DBox (DF-3015V2 or DF-3060V2) is 1U.
VAST publishes a maximum draw of 850 W for that enclosure, an active band
of 400–728 W, and idle at 368 W. HVAC uses the maximum. That draw is one
enclosure, not a sized fleet, and it is not added to the Colfax or ICC
bill. The enclosure prefers a 1200 mm rack (1080 mm minimum) and an inlet
of 10–35 °C.

Source: https://docs.vastdata.com/reference/docs/dbox-df-3015v2df-3060v2-ceres-datasheet.md
"""

from __future__ import annotations

from dataclasses import dataclass

STANDARD = "standard"
VAST = "vast"
VAST_CERES_MAX_KW = 0.85
VAST_CERES_U = 1
VAST_SOURCE = (
    "https://docs.vastdata.com/reference/docs/dbox-df-3015v2df-3060v2-ceres-datasheet.md"
)


@dataclass(frozen=True)
class Externality:
    id: str
    kw: float
    note: str


def externalities(racks: int, storage: str) -> tuple[Externality, ...]:
    from signals_hardware.catalog.pareto import RSL_COMPONENT_KW

    rows = [
        Externality(
            "rack-unit",
            round(RSL_COMPONENT_KW * racks, 2),
            "Rolling Stock Rack Unit, 0.5 kW on each rack",
        )
    ]
    if storage == VAST:
        rows.append(
            Externality(
                "vast-ceres",
                VAST_CERES_MAX_KW,
                "One Ceres V2 enclosure, published maximum 850 W",
            )
        )
    else:
        rows.append(
            Externality(
                "ceph-or-ozone",
                0.0,
                "Ceph or Ozone on the worker disks. Heat is already in the equipment bill.",
            )
        )
    return tuple(rows)


def externality_kw(racks: int, storage: str) -> float:
    return round(sum(item.kw for item in externalities(racks, storage)), 2)


def hvac_for(hbom_kw: float, racks: int, storage: str) -> float:
    """Heat the site must reject: equipment bill plus the path's externalities."""
    return round(hbom_kw + externality_kw(racks, storage), 2)


def occupied_u(gpus: int, flow: bool = False, storage: str = STANDARD) -> int:
    from signals_hardware.catalog.pareto import shared_rack_u

    extra = VAST_CERES_U if storage == VAST else 0
    return shared_rack_u(gpus, flow=flow) + extra


def describe(storage: str) -> str:
    if storage == VAST:
        return (
            "VAST is the upgrade. Iceberg sits on one Ceres enclosure, "
            "published maximum 850 W and 1U. That heat is an externality. "
            "Kudu tablets stay on the worker disks."
        )
    return (
        "Standard storage is Ceph or Ozone. Iceberg uses that store. "
        "The disks are on the workers, so their heat is already in the equipment bill "
        "and the storage externality is 0 kW. Kudu tablets stay on those disks."
    )
