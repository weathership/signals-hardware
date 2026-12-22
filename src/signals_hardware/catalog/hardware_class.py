"""Hardware categories. Each class has its own specs.

The Manchester twin is components/sdg-corpora/ontology/extensions/hardware-socket.omn.
A server chassis is not a Cerebras system, a Liqid accelerator, or a VAST store.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HardwareClass:
    id: str
    label: str
    owl: str
    fields: tuple[str, ...]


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


def deployment_fields() -> dict:
    """Clairic fields for the Rolling Stock homepage. Each span must be on the page."""
    return {
        "hosted": {
            "type": "list",
            "items": "text",
            "instructions": "Each span that states hosting by the Rack Unit, or that this deployment uses power Rolling Stock sources. Return nothing when the page does not state it.",
            "class": HARDWARE + "HostedDeployment",
        },
        "onsite": {
            "type": "list",
            "items": "text",
            "instructions": "Each span that states the Onsite deployment, or that the deployment is outside the Rack Unit offering. Return nothing when the page does not state it.",
            "class": HARDWARE + "OnsiteDeployment",
        },
    }


def accelerator_fields() -> dict:
    """Clairic fields for one accelerator page. The class is closed. The span is the quote."""
    system = HARDWARE + "AcceleratorSystem"
    return {
        "supply": {
            "type": "list",
            "items": "text",
            "instructions": "The supply the page states for this accelerator system, copied as a span. Return nothing when the page does not state it.",
            "class": system,
        },
        "rack_units": {
            "type": "list",
            "items": "text",
            "instructions": "The rack height the page states for this accelerator system, copied as a span. Return nothing when the page does not state it.",
            "class": system,
        },
        "memory": {
            "type": "list",
            "items": "text",
            "instructions": "The memory the page states for this accelerator system, copied as a span. Return nothing when the page does not state it.",
            "class": system,
        },
    }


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
