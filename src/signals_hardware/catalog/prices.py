"""Published list prices. Nothing here is a quote we composed.

Cloudera on-premises Base and Data Services are contact-sales on
https://www.cloudera.com/products/pricing.html. GPU acceleration is
published at $7,500 per CGU per year. The MI350P is not on the CGU table
(https://www.cloudera.com/legal/commercial-terms-and-conditions/cloudera-licensed-metrics/cgu.html),
so that rate is not applied.

Liqid's size card publishes the 4-GPU MSRP as $280,950 and the rollup
PRICE = {base: 76250, perGpu: 37000, perChassis: 56700, perMem: 19932}
with one chassis per 10 GPUs and one memory bundle per 4 GPUs above 4.
The page's offer range is $280,950 to $1,475,942, which is 4 GPUs and 30.
https://www.liqid.com/products/ultrastack-amd-mi350p

Colfax shows the CX22865g-X6 base platform at $9,256.50, before processors
and memory. https://www.colfax-intl.com/Servers/CX22865g-X6.aspx
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PriceLine:
    label: str
    cents: int | None
    note: str


COLFAX_CX22865G_BASE_CENTS = 925_650
# Base platforms, before drives. https://www.colfax-intl.com/servers/cx31612s-jbod.aspx
# and https://www.colfax-intl.com/servers/cx46012s-p12-jbod.aspx
COLFAX_CEPH_16_CENTS = 257_433
COLFAX_CEPH_60_CENTS = 938_929
LIQID_BASE_CENTS = 7_625_000
LIQID_PER_GPU_CENTS = 3_700_000
LIQID_PER_CHASSIS_CENTS = 5_670_000
LIQID_PER_MEM_CENTS = 1_993_200
GPU_ACCEL_CENTS_PER_CGU_YEAR = 750_000
SOFTWARE_BASE = PriceLine(
    "Base and Data Services",
    None,
    "On-premises annual subscription. Contact sales.",
)
SOFTWARE_FLOW = PriceLine(
    "Flow Management",
    None,
    "On-premises subscription. Contact sales. The public-cloud CCU rate is a different meter.",
)
SOFTWARE_GPU = PriceLine(
    "GPU acceleration",
    None,
    "Published at $7,500 per CGU per year. This GPU is not on the CGU table, so the rate is not applied.",
)


def money(cents: int) -> str:
    negative = cents < 0
    cents = abs(cents)
    dollars, rem = divmod(cents, 100)
    body = f"{dollars:,}"
    text = f"${body}.{rem:02d}" if rem else f"${body}"
    return f"-{text}" if negative else text


def liqid_msrp_cents(gpus: int) -> int | None:
    """Same rollup as the published size card. Even counts from 4 to 30."""
    if gpus < 4 or gpus > 30 or (gpus - 4) % 2:
        return None
    chassis = (gpus + 9) // 10
    bundles = max(0, (gpus - 4) // 4)
    return (
        LIQID_BASE_CENTS
        + gpus * LIQID_PER_GPU_CENTS
        + chassis * LIQID_PER_CHASSIS_CENTS
        + bundles * LIQID_PER_MEM_CENTS
    )


def accelerator_gpus(racks: int, asked: int) -> int:
    """The budget chooses the GPU count. A rack count does not add one."""
    if asked >= 30:
        return 30
    if asked >= 10:
        return 10
    if asked > 0:
        return 4
    return 0


def _ledger(lines: list[PriceLine]) -> dict:
    return {
        "lines": lines,
        "published_cents": sum(line.cents for line in lines if line.cents is not None),
    }


def ceph_line(material: str) -> PriceLine:
    """One discrete Colfax shelf. Terabytes use 16 bays. Petabytes use 60."""
    if material == "tb":
        return PriceLine(
            "Ceph shelf",
            COLFAX_CEPH_16_CENTS,
            "Colfax CX31612s-E1-JBOD, 16 bays, 3U. The configure tab lists a Seagate Exos hard drive for each bay, none selected, and publishes no drive price.",
        )
    return PriceLine(
        "Ceph shelf",
        COLFAX_CEPH_60_CENTS,
        "Colfax CX46012s-P12-JBOD, 60 bays, 4U. Base platform, drives not included. The shelf is empty until the bays have disks.",
    )


def estimate(racks: int, asked_gpus: int = 0, storage: str = "standard", flow: bool = False, material: str = "tb") -> dict:
    """Hardware and Cloudera software are separate ledgers. Software is not added in."""
    hardware: list[PriceLine] = []
    if racks >= 2:
        hardware.append(
            PriceLine(
                "Four-node chassis, base platform",
                COLFAX_CX22865G_BASE_CENTS,
                "Colfax CX22865g-X6. Processors and memory are not included.",
            )
        )
    hardware.append(ceph_line(material))
    gpus = accelerator_gpus(racks, asked_gpus)
    accel = liqid_msrp_cents(gpus) if gpus else None
    if gpus and accel is not None:
        hardware.append(
            PriceLine(
                f"{gpus}-GPU system",
                accel,
                "Published size-card list. 3-year slot license, warranty, and install included.",
            )
        )
    software = [SOFTWARE_BASE]
    if flow:
        software.append(SOFTWARE_FLOW)
    if gpus:
        software.append(SOFTWARE_GPU)
    return {"hardware": _ledger(hardware), "software": _ledger(software)}
