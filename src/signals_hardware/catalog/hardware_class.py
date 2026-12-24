"""Hardware categories. Each class has its own specs.

The Manchester twin is components/sdg-corpora/ontology/extensions/hardware-socket.omn.
A server chassis is not a Cerebras system, a Liqid accelerator, or a VAST store.

A Data Element is one collection of ontology-grounded physical fields.
Cloudflare's extraction model is asked for that collection only, and only
for the text target the collection belongs to. A field from another
element is not part of the request.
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
    """The physical fields one text target can state. The request is this set."""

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


# The Galaxy page states 6U, 12 kW, 1,024 GB GDDR6, and 6.2 GB SRAM.
GALAXY = DataElement(
    "galaxy",
    HARDWARE + "GalaxySystem",
    (
        _field("rack_units", "rackUnits", "rack height"),
        _field("supply", "supplyWatts", "supply"),
        _field("memory", "dramGibibytes", "GDDR memory"),
        _field("sram", "sramTenths", "SRAM"),
    ),
)
# The LoudBox page states 4U, 4 kW, and 768 GB DDR5. It does not state Galaxy's SRAM.
LOUDBOX = DataElement(
    "loudbox",
    HARDWARE + "LoudBoxSystem",
    (
        _field("rack_units", "rackUnits", "rack height"),
        _field("supply", "supplyWatts", "supply"),
        _field("memory", "ddr5Gibibytes", "DDR5 memory"),
    ),
)
# QuietBox states SRAM, GDDR, and Tensix cores. It states no rack height and no system watt.
QUIETBOX = DataElement(
    "quietbox",
    HARDWARE + "QuietBoxSystem",
    (
        _field("sram", "sramMegabytes", "SRAM"),
        _field("memory", "dramGibibytes", "GDDR memory"),
        _field("tensix_cores", "tensixCores", "Tensix core count"),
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
HOSTED = DataElement(
    "hosted",
    HARDWARE + "HostedDeployment",
    (
        ElementField(
            "hosted",
            HARDWARE + "HostedDeployment",
            "Each span that states hosting by the Rack Unit, or that this deployment uses power Rolling Stock sources. Return nothing when the page does not state it.",
        ),
    ),
)
ONSITE = DataElement(
    "onsite",
    HARDWARE + "OnsiteDeployment",
    (
        ElementField(
            "onsite",
            HARDWARE + "OnsiteDeployment",
            "Each span that states the Onsite deployment, or that the deployment is outside the Rack Unit offering. Return nothing when the page does not state it.",
        ),
    ),
)
# The homepage states both arrangements. Each product page states one.
RSL_HOME_ELEMENT = DataElement(
    "rsl-home",
    HARDWARE + "Deployment",
    HOSTED.fields + ONSITE.fields,
)


def deployment_fields() -> dict:
    """Clairic fields for the Rolling Stock homepage."""
    return element_fields(RSL_HOME_ELEMENT)


def accelerator_fields() -> dict:
    """Clairic fields for the Galaxy page. A LoudBox page is a different element."""
    return element_fields(GALAXY)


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
