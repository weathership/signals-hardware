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

COLFAX_CX22865G_BASE_CENTS = 925_650
LIQID_BASE_CENTS = 7_625_000
LIQID_PER_GPU_CENTS = 3_700_000
LIQID_PER_CHASSIS_CENTS = 5_670_000
LIQID_PER_MEM_CENTS = 1_993_200
GPU_ACCEL_CENTS_PER_CGU_YEAR = 750_000
SOFTWARE_NOTE = "Cloudera Base and Data Services on premises: contact sales."


@dataclass(frozen=True)
class PriceLine:
    label: str
    cents: int | None
    note: str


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
    if asked >= 30:
        return 30
    if asked > 0 or racks >= 3:
        return 4
    return 0


def estimate(racks: int, asked_gpus: int = 0, storage: str = "standard") -> dict:
    lines: list[PriceLine] = []
    if racks >= 2:
        lines.append(
            PriceLine(
                "Four-node chassis, base platform",
                COLFAX_CX22865G_BASE_CENTS,
                "Colfax CX22865g-X6. Processors and memory are not included.",
            )
        )
    gpus = accelerator_gpus(racks, asked_gpus)
    accel = liqid_msrp_cents(gpus) if gpus else None
    if gpus and accel is not None:
        lines.append(
            PriceLine(
                f"{gpus}-GPU system",
                accel,
                "Published size-card list. 3-year slot license, warranty, and install included.",
            )
        )
    if storage == "vast":
        lines.append(PriceLine("VAST enclosure", None, "No published appliance price."))
    published = sum(line.cents for line in lines if line.cents is not None)
    return {
        "lines": lines,
        "published_cents": published,
        "software": SOFTWARE_NOTE,
        "gpu_software": (
            "GPU acceleration is $7,500 per CGU per year. This GPU is not on the CGU table, so that rate is not applied."
            if gpus
            else ""
        ),
    }
