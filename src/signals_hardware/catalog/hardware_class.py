"""Hardware categories. Each class has its own specs.

The Manchester twin is components/sdg-corpora/ontology/extensions/hardware-socket.omn.
A server chassis is not a Cerebras system, a Liqid accelerator, or a VAST store.

A Data Element is the full group of slots for one physical or logical
thing, the way a table holds every column. A crawled text may state
only one or two of those slots. The extraction request names every
slot, and the model returns a span only for a slot the text states.
HermiT then classifies that partial harvest and fills a slot the
class entails. It does not invent a number the class does not entail.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HardwareClass:
    id: str
    label: str
    owl: str
    fields: tuple[str, ...]


@dataclass(frozen=True)
class ElementField:
    """One ontology term the extraction model may quote from one text."""

    name: str
    term: str
    instructions: str


@dataclass(frozen=True)
class DataElement:
    """Every slot of one physical or logical group. A text may fill a subset."""

    id: str
    owl: str
    fields: tuple[ElementField, ...]


SERVER = HardwareClass(
    "server",
    "server",
    "hw:ServerChassis",
    ("supply_w", "cores", "bays", "drives_tb", "rack_u"),
)
COMPOSABLE = HardwareClass(
    "composable-accelerator",
    "composable accelerator",
    "hw:ComposableAccelerator",
    ("gpu_count", "supply_w", "rack_u"),
)
INFERENCE = HardwareClass(
    "disaggregated-inference",
    "disaggregated inference",
    "hw:DisaggregatedInferenceSystem",
    ("wafer_count", "sram_gb", "supply_w", "rack_u"),
)
STORE = HardwareClass(
    "disaggregated-store",
    "disaggregated store",
    "hw:DisaggregatedStore",
    ("supply_w", "rack_u", "capacity_pb"),
)
ACCELERATOR = HardwareClass(
    "accelerator",
    "accelerator",
    "hw:AcceleratorSystem",
    ("supply_w", "rack_u", "dram_gb"),
)
RENTAL = HardwareClass(
    "rental",
    "accelerator rental",
    "hw:AcceleratorRental",
    ("vram_gb",),
)
MEMORY = HardwareClass(
    "composable-memory",
    "composable memory",
    "hw:ComposableMemory",
    ("rack_u", "supply_w"),
)
HBA = HardwareClass(
    "cxl-hba",
    "CXL HBA",
    "hw:CxlHostBusAdapter",
    ("supply_w",),
)
DEPLOYMENT = HardwareClass(
    "deployment",
    "deployment",
    "hw:Deployment",
    (),
)
LIQID = HardwareClass(
    "composable",
    "composable infrastructure",
    "hw:ComposableInfrastructure",
    (),
)

HARDWARE = "https://signals.zndx.org/sdg/hardware#"


def _field(name: str, term: str, what: str) -> ElementField:
    return ElementField(
        name,
        HARDWARE + term,
        f"The {what} this page states, copied as a span. Return nothing when the page does not state it.",
    )


def element_fields(element: DataElement) -> dict:
    """The Clairic request for one Data Element. The class is the ontology term."""
    return {
        field.name: {
            "type": "list",
            "items": "text",
            "instructions": field.instructions,
            "class": field.term,
        }
        for field in element.fields
    }


# One accelerator group. Galaxy, LoudBox, and QuietBox are classes HermiT
# applies to a harvest, not separate elements with a private column list.
TENSTORRENT = DataElement(
    "tenstorrent",
    HARDWARE + "AcceleratorSystem",
    (
        _field("rack_units", "rackUnits", "rack height"),
        _field("supply", "supplyWatts", "supply"),
        _field("dram", "dramGibibytes", "GDDR memory"),
        _field("sram_gb", "sramTenths", "SRAM in gigabytes"),
        _field("sram_mb", "sramMegabytes", "SRAM in megabytes"),
        _field("ddr5", "ddr5Gibibytes", "DDR5 memory"),
        _field("tensix_cores", "tensixCores", "Tensix core count"),
        _field("architecture", "hasArchitecture", "accelerator architecture"),
    ),
)
SERVER_ELEMENT = DataElement(
    "server",
    HARDWARE + "ServerChassis",
    (
        _field("supply", "supplyWatts", "supply"),
        _field("rack_units", "rackUnits", "rack height"),
        _field("bays", "bayCount", "drive bay count"),
        _field("drives_tb", "driveTerabytes", "drive capacity"),
        _field("processor", "hasProcessorClass", "processor class"),
    ),
)
DEPLOYMENT_ELEMENT = DataElement(
    "deployment",
    HARDWARE + "Deployment",
    (
        ElementField(
            "hosted",
            HARDWARE + "HostedDeployment",
            "Each span that states hosting by the Rack Unit, or that this deployment uses power Rolling Stock sources. Return nothing when the page does not state it.",
        ),
        ElementField(
            "onsite",
            HARDWARE + "OnsiteDeployment",
            "Each span that states the Onsite deployment, or that the deployment is outside the Rack Unit offering. Return nothing when the page does not state it.",
        ),
    ),
)


def deployment_fields() -> dict:
    """Every deployment slot. A page may state only one of them."""
    return element_fields(DEPLOYMENT_ELEMENT)


def accelerator_fields() -> dict:
    """Every accelerator slot. A page may state only some of them."""
    return element_fields(TENSTORRENT)


_BY_VENDOR = {
    "colfax": SERVER,
    "icc": SERVER,
    "liqid": COMPOSABLE,
    "cerebras": INFERENCE,
    "vast": STORE,
    "tenstorrent": ACCELERATOR,
    "massed": RENTAL,
    "rsl": DEPLOYMENT,
}


def hardware_class(vendor: str, sku: str = "") -> HardwareClass:
    """The class for one listing. An unknown vendor stays a server chassis."""
    if vendor == "liqid":
        if not sku:
            return LIQID
        from signals_hardware.catalog.liqid import memory_for

        spec = memory_for(sku)
        if spec is not None:
            return HBA if spec.get("kind") == "hba" else MEMORY
        return COMPOSABLE
    return _BY_VENDOR.get(vendor, SERVER)


def cerebras_system(sku: str) -> bool:
    """The CS-3 is the hardware. A blog page is not."""
    return sku.casefold() in {"cs-3"}
