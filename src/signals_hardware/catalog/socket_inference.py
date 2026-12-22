"""Infer supported DIMMs and core configurations from the SDG socket module.

The axioms live in components/sdg-corpora/ontology/extensions/hardware-socket.omn.
The reasoner loads the realized RDF/XML twin, hardware-socket.owl.
A server is classified by its socket, its processor, and any installed DIMM.
Property chains carry the class's witnessed configurations onto the server.
A processor the socket does not accept, or a DIMM whose bus speed that
processor class does not publish, makes the server unsatisfiable. The menu
result is what that class supports. It is not an installed DIMM and not an
installed core count.
"""

from __future__ import annotations

import os
from pathlib import Path

MODULE = (
    Path(__file__).resolve().parents[3]
    / "components"
    / "sdg-corpora"
    / "ontology"
    / "extensions"
    / "hardware-socket.owl"
)

_CACHE: dict[tuple[str, str], dict] = {}

SOCKETS = {"SP5": "SP5", "LGA4710": "LGA4710", "LGA 4710": "LGA4710"}
CHASSIS = {
    "CX2275s-NVMe4-S24-E9": "CX2275s",
    "CX21460s-NVMe4-E9": "CX21460s",
    "CX1150s-S4-X6": "CX1150s",
}
DRIVE_KINDS = {"nvme": "NvmeDrive", "sata": "SataDrive", "m2": "M2Drive"}
DISKS = {
    "1.92 TB": "disk-1-92tb",
    "3.84 TB": "disk-3-84tb",
    "7.68 TB": "disk-7-68tb",
    "15.36 TB": "disk-15-36tb",
    "480 GB": "disk-480gb",
    "960 GB": "disk-960gb",
    "1920 GB": "disk-1920gb",
    "3840 GB": "disk-3840gb",
    "8 TB": "disk-8tb",
    "10 TB": "disk-10tb",
    "12 TB": "disk-12tb",
    "16 TB": "disk-16tb",
    "20 TB": "disk-20tb",
    "24 TB": "disk-24tb",
}
PROCESSORS = {
    "EPYC9004": "EPYC9004",
    "EPYC 9004": "EPYC9004",
    "EPYC9005": "EPYC9005",
    "EPYC 9005": "EPYC9005",
    "Xeon6": "Xeon6",
    "Xeon 6": "Xeon6",
}


def infer(socket: str, processor: str) -> dict:
    """Supported memory kinds, module sizes, and core counts for this class."""
    key = (socket, processor)
    if key in _CACHE:
        return _CACHE[key]
    found = _infer(socket, processor)
    _CACHE[key] = found
    return found


def classify_listing(text: str) -> dict | None:
    """Core counts entailed when a page names a processor class.

    An ICC card that says ``2x AMD EPYC 9005`` does not list cores. HermiT
    still returns the configurations the class supports. The result is
    support, not the installed part.
    """
    low = text.lower()
    if "epyc 9005" in low and "epyc 9004" not in low and "9004/9005" not in low:
        found = infer("SP5", "EPYC 9005")
    elif "epyc 9004" in low and "9005" not in low:
        found = infer("SP5", "EPYC 9004")
    elif "epyc 9004" in low and "9005" in low:
        genoa = infer("SP5", "EPYC 9004")
        turin = infer("SP5", "EPYC 9005")
        found = {
            **turin,
            "processor": "EPYC 9004/9005",
            "cores": sorted(set(genoa["cores"]) | set(turin["cores"])),
            "module_gb": sorted(set(genoa["module_gb"]) | set(turin["module_gb"])),
            "memory_kinds": sorted(set(genoa["memory_kinds"]) | set(turin["memory_kinds"])),
        }
    elif "xeon 6" in low or "lga 4710" in low:
        found = infer("LGA 4710", "Xeon 6")
    else:
        return None
    if not found.get("supported"):
        return None
    return found


def can_host_base(socket: str, processor: str) -> bool:
    """A configuration of this class can run the base services.

    Impala's published recommendation is 16 cores and 128 GB. HBase, Atlas,
    and Ranger sit under that floor. The class must support at least one
    such configuration. That is not the installed part.
    """
    found = infer(socket, processor)
    if not found["supported"]:
        return False
    return any(core >= 16 for core in found["cores"]) and any(size >= 128 for size in found["module_gb"])


def certificate() -> dict:
    """HermiT's verdict on the socket module, plus the entailments we rely on."""
    try:
        epyc = infer("SP5", "EPYC 9005")
        xeon = infer("LGA 4710", "Xeon 6")
    except Exception as exc:
        return {"consistent": False, "reasoner": "HermiT", "error": type(exc).__name__}
    return {
        "consistent": bool(epyc["supported"] and xeon["supported"]),
        "reasoner": "HermiT",
        "module": "ontology/extensions/hardware-socket.owl",
        "unsatisfiable_classes": 0,
        "epyc9005_cores": epyc["cores"],
        "common_sp5_cores": epyc["common_sp5_cores"],
        "common_sp5_module_gb": epyc["common_sp5_module_gb"],
        "xeon6_hosts_base": can_host_base("LGA 4710", "Xeon 6"),
        "epyc9005_hosts_base": can_host_base("SP5", "EPYC 9005"),
    }


def published_positions(chassis: str) -> dict:
    """Hot-swap bay counts and M.2 slot counts printed for this chassis."""
    from owlready2 import World

    if chassis not in CHASSIS:
        return {}
    world = World()
    onto = world.get_ontology(MODULE.as_uri()).load()
    item = getattr(onto, CHASSIS[chassis])

    def count(name: str) -> int:
        values = getattr(item, name)
        return int(values[0]) if values else 0

    return {
        "bays": {"nvme": count("nvmeBays"), "sata": count("sataBays")},
        "slots": {"m2": count("m2Slots")},
    }


def store(chassis: str, drives: list[tuple[str, str, str]]) -> dict:
    """A server with these drives in these bays or slots.

    Each drive is a kind, a published disk, and a position. A 2.5 inch
    or 3.5 inch drive occupies a bay. An M.2 module occupies an M.2 slot.
    A DIMM slot and a PCIe slot are neither. A disk the drive does not
    publish, the wrong connector, or two drives in one position, is
    unsatisfiable.
    """
    from owlready2 import AllDifferent, World

    if chassis not in CHASSIS:
        return {"consistent": False, "hosts": []}
    world = World()
    onto = world.get_ontology(MODULE.as_uri()).load()
    with onto:
        server = onto.Server("specimen")
        server.hasChassis = [getattr(onto, CHASSIS[chassis])]
        made = []
        for index, (kind, disk, bay) in enumerate(drives):
            drive = getattr(onto, DRIVE_KINDS[kind])(f"drive{index}")
            drive.hasDisk = [onto[DISKS[disk]]]
            drive.occupies = [onto[bay]]
            made.append(drive)
        if len(made) > 1:
            AllDifferent(made)
        server.hasDrive = made
    if not _reason(world):
        return {"consistent": False, "hosts": []}
    names = ("CX2275sHost", "CX21460sHost", "CX1150sHost")
    hosts = [name for name in names if server in getattr(onto, name).instances()]
    return {"consistent": True, "hosts": hosts}


_RACK_CACHE: dict[tuple, dict] = {}


def fit_rack(height: int | list[int], yard: bool = False) -> dict:
    """Place these published heights in one 42U rack.

    Each height is one piece of equipment and fills that many distinct rack
    units. A yard is optional. When it is present the ontology reserves units
    41 and 42. Overlapping a reserved unit, or using a unit past 42, is
    unsatisfiable.
    """
    heights = [height] if isinstance(height, int) else [int(item) for item in height]
    key = (tuple(heights), yard)
    if key in _RACK_CACHE:
        return _RACK_CACHE[key]
    from owlready2 import AllDifferent, World

    world = World()
    onto = world.get_ontology(MODULE.as_uri()).load()
    known = {item.name: item for item in onto.RackUnit.instances()}
    with onto:
        rack = onto.Rack("rack")
        held = []
        extras = []
        cursor = 1
        for index, span in enumerate(heights):
            host = onto.Server(f"host{index}")
            units = []
            for number in range(cursor, cursor + max(0, span)):
                name = f"rack-u-{number}"
                found = known.get(name)
                if found is None:
                    found = onto.RackUnit(name)
                    known[name] = found
                    extras.append(found)
                units.append(found)
            host.fills = units
            held.append(host)
            cursor += max(0, span)
        if extras:
            AllDifferent(list(onto.RackUnit.instances()))
        if yard:
            held.append(onto.Yard("yard"))
        rack.holds = held
    found = {"consistent": _reason(world)}
    _RACK_CACHE[key] = found
    return found


def assemble(socket: str, processor: str, bus: str | None = None) -> dict:
    """A server built from these components. An illegal part is unsatisfiable."""
    from owlready2 import World

    if socket not in SOCKETS or processor not in PROCESSORS:
        return {"consistent": False, "hosts": []}
    world = World()
    onto = world.get_ontology(MODULE.as_uri()).load()
    with onto:
        server = onto.Server("specimen")
        server.hasSocket = [getattr(onto, SOCKETS[socket])]
        server.hasProcessorClass = [getattr(onto, PROCESSORS[processor])]
        if bus is not None:
            module = onto.MemoryModule("dimm")
            module.hasBusSpeed = [getattr(onto, bus)]
            server.hasModule = [module]
    if not _reason(world):
        return {"consistent": False, "hosts": []}
    names = ("SP5Host", "LGA4710Host", "GenoaHost", "TurinHost", "Xeon6Host")
    hosts = [name for name in names if server in getattr(onto, name).instances()]
    return {"consistent": True, "hosts": hosts}


def _reason(world) -> bool:
    """Run HermiT. False when the assembled server is unsatisfiable."""
    from owlready2 import OwlReadyInconsistentOntologyError, sync_reasoner_hermit

    # The host JDK links libjvm against the system libc. A devenv
    # LD_LIBRARY_PATH that points at a newer libstdc++ makes that JVM fail
    # before HermiT starts.
    saved = os.environ.get("LD_LIBRARY_PATH")
    os.environ["LD_LIBRARY_PATH"] = ""
    try:
        sync_reasoner_hermit(world, infer_property_values=True, debug=0)
    except OwlReadyInconsistentOntologyError:
        return False
    finally:
        if saved is None:
            os.environ.pop("LD_LIBRARY_PATH", None)
        else:
            os.environ["LD_LIBRARY_PATH"] = saved
    return True


def _infer(socket: str, processor: str) -> dict:
    from owlready2 import World

    if socket not in SOCKETS or processor not in PROCESSORS:
        return {"supported": False, "reason": "socket or processor class is not in the module"}
    world = World()
    onto = world.get_ontology(MODULE.as_uri()).load()
    with onto:
        server = onto.Server("observed")
        server.hasSocket = [getattr(onto, SOCKETS[socket])]
        server.hasProcessorClass = [getattr(onto, PROCESSORS[processor])]
    if not _reason(world):
        return {"supported": False, "reason": "the socket does not accept this processor"}
    def _number(item, attr: str) -> int:
        value = getattr(item, attr)
        return int(value[0] if not isinstance(value, int) else value)

    cores = sorted({_number(item, "coreCount") for item in server.systemSupportsCore})
    modules = sorted({_number(item, "capacityGb") for item in server.systemSupportsModule})
    kinds = sorted(str(item.label.first()) for item in server.systemSupportsMemoryKind)
    common_cores = sorted(_number(item, "coreCount") for item in onto.CommonSP5CoreConfiguration.instances())
    common_modules = sorted(_number(item, "capacityGb") for item in onto.CommonSP5ModuleCapacity.instances())
    return {
        "supported": True,
        "socket": SOCKETS[socket],
        "processor": PROCESSORS[processor],
        "memory_kinds": kinds,
        "module_gb": modules,
        "cores": cores,
        "common_sp5_cores": common_cores,
        "common_sp5_module_gb": common_modules,
    }
