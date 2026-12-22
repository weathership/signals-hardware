"""Recon families for the catalog inspection and the acquisition flow.

These workflows run on the tinybox. They refresh the prototext the
Cloudflare container uses for UI calculations. A design session keeps
working from that snapshot when the tinybox is unavailable.

Colfax, ICC, Rolling Stock, MassedCompute, and CIQ are read the same way.
None of them is a product JSON API. A watch records that a published needle
is still on the page. It does not store a price. The acquisition step may
record a price only when that page publishes one, and it must keep a
subscription rate off the capital bill.
"""

from __future__ import annotations

from dataclasses import dataclass

from signals_hardware.catalog.ccu import CCU_SOURCES
from signals_hardware.catalog.extensions import CEREBRAS_URL, GALAXY_URL, ML4_CARD
from signals_hardware.catalog.navigation import NAV_SOURCES
from signals_hardware.catalog.small_inference import MAC_STUDIO, OWNED, RENTED, Source
from signals_hardware.catalog.storage import VAST_SOURCE

RSL_PRODUCT = "https://rsl-website-dev.b-cdn.net/products/rsru/"
RSL_PRICING = "https://rsl-website-dev.b-cdn.net/pricing/"
RSL_ENVIRONMENT = "https://docs.rollingstock.net/environmental/"
RSL_POWER = "https://docs.rollingstock.net/power/"
MASSED_DOCS = "https://vm-docs.massedcompute.com/docs/mcp/tools"


@dataclass(frozen=True)
class Family:
    name: str
    endpoints: tuple[tuple[str, str, str], ...]
    sources: tuple[Source, ...]


def _source(name: str, url: str, needle: str, informs: str, focus: str) -> Source:
    return Source(name, url, needle, informs, focus)


COLFAX = Family(
    "colfax",
    (
        ("colfax-server-list", "https://www.colfax-intl.com/ServerList", "html"),
        ("colfax-api-servers", "https://www.colfax-intl.com/api/servers", "html"),
        ("colfax-servers-json", "https://www.colfax-intl.com/servers.json", "html"),
    ),
    (
        _source(
            "cx22865g-3000w",
            "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx",
            "3000",
            "2U four-node worker chassis, 3000 W redundant supply.",
            "Acquire the published supply watts and rack units of the four-node chassis. Record the base platform price only when the page publishes it. Processors and memory are not included.",
        ),
        _source(
            "cx1150s-860w",
            "https://www.colfax-intl.com/Servers/CX1150s-S4-X6",
            "860",
            "1U single-socket supply. Not an HA master.",
            "Acquire the published supply of the 1U single-socket page. It is not an HA master. Do not record a price unless the page publishes one.",
        ),
        _source(
            "colfax-jbods",
            "https://www.colfax-intl.com/storage/jbods.aspx",
            "CX31612s-JBOD",
            "JBOD shelves. No server CPU.",
            "Validate the JBOD models still listed. A JBOD has no CPU. Do not record a drive price from this index.",
        ),
        _source(
            "colfax-storage-servers",
            "https://www.colfax-intl.com/storage/storage-servers.aspx",
            "CX2220LPs-S12-X9",
            "Storage servers. Dual Xeon and drive bays.",
            "Validate the storage-server models still listed. Do not record a price unless that model's page publishes one.",
        ),
        _source(
            "colfax-wd-platforms",
            "https://www.colfax-intl.com/storage/wd-data-center-platforms",
            "Ultrastar",
            "WD Ultrastar and OpenFlex platforms.",
            "Validate the Ultrastar and OpenFlex names still listed. Do not record a price.",
        ),
        _source(
            "cx31612s-configure",
            "https://www.colfax-intl.com/servers/cx31612s-jbod.aspx",
            "Seagate Exos",
            "16-bay configure tab. Drive names are listed. No drive price is published.",
            "Acquire the enclosure price only when the page publishes it. Bay options are not prices. Do not treat an option value of zero as free.",
        ),
    ),
)

ICC = Family(
    "icc",
    (
        ("icc-rackmount", "https://www.icc-usa.com/rackmount", "html"),
        ("icc-ocp", "https://www.icc-usa.com/collections/ocp-servers", "html"),
        ("icc-products-json", "https://www.icc-usa.com/products.json", "missing"),
        ("icc-api-products", "https://www.icc-usa.com/api/products", "missing"),
    ),
    (
        _source(
            "icc-high-density",
            "https://www.icc-usa.com/collections/high-density-servers",
            "LGA4710",
            "High-density collection. Several chassis are listed. No price is on the collection.",
            "Record the chassis the collection still lists, including socket and node count. Do not collapse them into one SKU. Do not record a price.",
        ),
    ),
)

RSL = Family(
    "rsl",
    (
        ("rsl-home", "https://www.rollingstock.net/", "html"),
        ("rsl-rack-unit", RSL_PRODUCT, "html"),
        ("rsl-pricing", RSL_PRICING, "html"),
    ),
    (
        _source(
            "rsl-deployments",
            "https://www.rollingstock.net/",
            "Onsite",
            "Hosted is Rack Unit hosting. Onsite is the other deployment.",
            "Bind Hosted and Onsite only to spans on the page. Hosted is hosting by the Rack Unit using power Rolling Stock sources. Onsite is outside that offering. Do not pattern-match a wattage.",
        ),
        _source(
            "rsl-rack-unit",
            RSL_PRODUCT,
            "Additional 0.5 kW",
            "Colocation by the rack unit. Additional power is a separate service from the included allowance.",
            "Record the included power, the additional power service, the published locations, and the data-plane thresholds. Do not treat the additional 0.5 kW as the power included with one Rack Unit.",
        ),
        _source(
            "rsl-pricing-rack-unit",
            RSL_PRICING,
            "Each Rack Unit includes 0.5 kW",
            "Monthly Rack Unit rate, one-time onboarding, and the additional 0.5 kW rate.",
            "Record the Rack Unit MRC, the NRC, and the additional 0.5 kW MRC. Record the port MRC rows. These are monthly rates, not capital prices. Do not record a commitment discount.",
        ),
        _source(
            "rsl-provided-hardware",
            RSL_PRICING,
            "Hailo-8L",
            "Provided hardware monthly rates, including MemryX, Hailo, BlueField, and Ampere.",
            "Record each Provided Hardware MRC and its CPU architecture. The meter is the calendar day. Do not record an Instinct MI2xxx price unless this table publishes one.",
        ),
        _source(
            "rsl-yard-router",
            RSL_PRICING,
            "RSYR",
            "Yard Router rates. The meter is the minute. High availability is a standby at 96 percent.",
            "Record the Yard Router MRC rows and the published high-availability example. Do not invent a minimum router size for a Rack Unit.",
        ),
        _source(
            "rsl-yard-tower",
            RSL_PRICING,
            "RSYT",
            "Yard Tower rates. The meter is the minute.",
            "Record the Yard Tower MRC rows and the published high-availability example. Do not invent a minimum tower size.",
        ),
        _source(
            "rsl-environment",
            RSL_ENVIRONMENT,
            "temperature, humidity, and water",
            "Hosted cooling is operated by Rolling Stock. Sensor readings are exposed.",
            "Record what hosted and onsite environmental monitoring include. Do not record a cooling wattage.",
        ),
        _source(
            "rsl-power",
            RSL_POWER,
            "power control",
            "Power control and monitoring guides are still in progress.",
            "Record whether the power guides are still incomplete. Do not invent a density threshold.",
        ),
    ),
)

MASSED = Family(
    "massed",
    (("massed-mcp-docs", MASSED_DOCS, "html"),),
    (RENTED,),
)

OTHER = Family(
    "other",
    (),
    OWNED
    + (MAC_STUDIO,)
    + NAV_SOURCES
    + CCU_SOURCES
    + (
        _source(
            "cloudera-hbase-hardware",
            "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-hbase.html",
            "4 or more spindles",
            "HBase region server: at least 4 cores and 4 or more spindles on the DataNode.",
            "Record the published core and spindle minimums. Do not add them into a fake core total.",
        ),
        _source(
            "cloudera-data-under-management",
            "https://www.cloudera.com/products/pricing/pricing-update.html",
            "Data Under Management",
            "Base on premises is priced on compute and data under management. No rate is published.",
            "Record that data under management is part of the on-premises price. Do not record a rate.",
        ),
        _source(
            "vast-ceres-max-850w",
            VAST_SOURCE,
            "850W",
            "One Ceres V2 enclosure, published maximum draw.",
            "Acquire the published maximum draw and rack units of one Ceres enclosure. Do not record an enclosure price unless the page publishes one.",
        ),
        _source(
            "recon-cerebras",
            CEREBRAS_URL,
            "CS-3",
            "Cerebras disaggregated inference. The published result is not the sizing model.",
            "Record the prefill and decode roles. Do not record a CS-3 count or a price.",
        ),
        _source(
            "cloudera-edge-management",
            "https://www.cloudera.com/products/data-in-motion/edge-management.html",
            "Cloudera Edge Management",
            "EFM is the Edge Management operator. It requires CDP Base.",
            "Record the product name. Do not record a price.",
        ),
        _source(
            "cloudera-streaming-analytics",
            "https://docs.cloudera.com/csa/latest/index.html",
            "Cloudera Streaming Analytics",
            "CSA is the streaming analytics operator. It requires CDP Base.",
            "Record the product name. Do not record a price.",
        ),
        _source(
            "ciq-rlc-pricing",
            "https://ciq.com/pricing",
            "RLC+",
            "RLC+ is free. RLC Pro, RLC Pro AI, and RLC Pro Hardened list per node per year.",
            "Record the free tier and the published per-node annual columns. Do not choose a support tier. Do not multiply by a node count.",
        ),
        _source(
            "recon-mistral-large-4",
            ML4_CARD,
            "52",
            "Mistral Large 4 active and total parameter counts.",
            "Record the published total and active parameter counts and the context length. Do not record a checkpoint size unless the page publishes one.",
        ),
    ),
)

TENSTORRENT = Family(
    "tenstorrent",
    (("tenstorrent-galaxy", GALAXY_URL, "html"),),
    (
        _source(
            "recon-tenstorrent",
            GALAXY_URL,
            "Galaxy",
            "Tenstorrent Galaxy is an accelerator system. The list price stays off the bill.",
            "Bind the Galaxy page to the accelerator system class. Keep a figure only when it is a span of the page. Do not pattern-match a wattage or a rack height. Do not record a token rate.",
        ),
    ),
)

FAMILIES: tuple[Family, ...] = (COLFAX, ICC, RSL, MASSED, TENSTORRENT, OTHER)


def endpoints() -> tuple[tuple[str, str, str], ...]:
    return tuple(row for family in FAMILIES for row in family.endpoints)


def sources() -> tuple[Source, ...]:
    return tuple(source for family in FAMILIES for source in family.sources)


def watched() -> tuple[tuple[str, str, str, str], ...]:
    return tuple((source.name, source.url, source.needle, source.informs) for source in sources())
