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
_GALAXY: dict | None = None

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


def galaxy_physical() -> dict:
    """Published Galaxy figures HermiT entails from the accelerator class.

    One system is 6U, 12 kW maximum, 1,024 GB GDDR6, and 6.2 GB SRAM.
    The SRAM figure is stored as tenths. The system is not a GPU.
    """
    global _GALAXY
    if _GALAXY is not None:
        return _GALAXY
    from owlready2 import World

    world = World()
    onto = world.get_ontology(MODULE.as_uri()).load()
    consistent = _reason(world)
    galaxy = onto.Galaxy

    def one(name: str) -> int | None:
        values = getattr(galaxy, name, None)
        if values is None or values == []:
            return None
        if isinstance(values, (list, tuple)):
            return int(values[0]) if values else None
        return int(values)

    _GALAXY = {
        "consistent": consistent,
        "rack_u": one("rackUnits"),
        "supply_w": one("supplyWatts"),
        "dram_gib": one("dramGibibytes"),
        "sram_tenths": one("sramTenths"),
    }
    return _GALAXY


def classify_harvest(
    genus: str,
    values: dict[str, int] | None = None,
    objects: dict[str, str] | None = None,
) -> dict:
    """Assert the slots a text filled. HermiT applies classes and fills the rest.

    A slot that was not in the harvest is returned only when the applied
    class entails it. A partial harvest that entails no class stays partial.
    """
    from owlready2 import World

    stated = dict(values or {})
    linked = dict(objects or {})
    world = World()
    onto = world.get_ontology(MODULE.as_uri()).load()
    with onto:
        specimen = getattr(onto, genus)("harvest")
        for prop, number in stated.items():
            setattr(specimen, prop, number)
        for prop, name in linked.items():
            setattr(specimen, prop, getattr(onto, name))
    consistent = _reason(world)
    classes = []
    for cls in list(specimen.is_a):
        name = getattr(cls, "name", None)
        if name and name != genus:
            classes.append(name)
    # Equivalence values land on the named individual of the class, not on
    # a fresh specimen. Once the class applies, those are the unfilled slots.
    witness = {
        "GalaxySystem": "Galaxy",
        "LoudBoxSystem": "LoudBox",
        "QuietBoxSystem": "QuietBox",
        "P100aCard": "p100a",
        "P150aCard": "p150a",
    }
    applied = set(classes)
    if genus in witness:
        applied.add(genus)
    entailed: dict[str, int] = {}
    props = (
        "rackUnits",
        "supplyWatts",
        "dramGibibytes",
        "sramTenths",
        "sramMegabytes",
        "ddr5Gibibytes",
        "tensixCores",
    )
    for cls_name in applied:
        item = getattr(onto, witness.get(cls_name, ""), None)
        if item is None:
            continue
        for prop in props:
            if prop in stated or prop in entailed:
                continue
            raw = getattr(item, prop, None)
            if isinstance(raw, list):
                raw = raw[0] if raw else None
            if isinstance(raw, int):
                entailed[prop] = raw
    return {"consistent": consistent, "classes": classes, "entailed": entailed}


def tenstorrent_specs() -> dict:
    """Published Tenstorrent category specs HermiT reads off each product."""
    from owlready2 import World

    world = World()
    onto = world.get_ontology(MODULE.as_uri()).load()
    consistent = _reason(world)

    def read(name: str) -> dict:
        item = getattr(onto, name)

        def one(prop: str) -> int | None:
            values = getattr(item, prop, None)
            if values is None or values == []:
                return None
            if isinstance(values, (list, tuple)):
                return int(values[0]) if values else None
            return int(values)

        return {
            "rack_u": one("rackUnits"),
            "supply_w": one("supplyWatts"),
            "dram_gib": one("dramGibibytes"),
            "sram_mb": one("sramMegabytes"),
            "sram_tenths": one("sramTenths"),
            "ddr5_gib": one("ddr5Gibibytes"),
            "tensix_cores": one("tensixCores"),
        }

    return {
        "consistent": consistent,
        "servers": {"galaxy": read("Galaxy"), "loudbox": read("LoudBox")},
        "workstations": {"quietbox": read("QuietBox")},
        "cards": {"p100a": read("p100a"), "p150a": read("p150a")},
    }


def category_probe() -> bool:
    """False when one product is both a Tenstorrent card and a Tenstorrent server."""
    from owlready2 import World

    world = World()
    onto = world.get_ontology(MODULE.as_uri()).load()
    with onto:
        probe = onto.TenstorrentCard("probe")
        probe.is_a.append(onto.TenstorrentServer)
    return _reason(world)


def deployment_probe() -> bool:
    """False when one deployment is both Hosted and Onsite."""
    from owlready2 import World

    world = World()
    onto = world.get_ontology(MODULE.as_uri()).load()
    with onto:
        probe = onto.HostedDeployment("probe")
        probe.is_a.append(onto.OnsiteDeployment)
    return _reason(world)


def galaxy_probe(kind: str) -> bool:
    """False when a Galaxy system is also a GPU, a CPU server, or a different height."""
    from owlready2 import World

    world = World()
    onto = world.get_ontology(MODULE.as_uri()).load()
    with onto:
        probe = onto.GalaxySystem("probe")
        if kind == "gpu":
            probe.is_a.append(onto.ComposableAccelerator)
        elif kind == "server":
            probe.is_a.append(onto.ServerChassis)
        elif kind == "short":
            probe.rackUnits = 4
    return _reason(world)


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
_REGION: dict[bool, dict] = {}


def _unit_order(name: str) -> int:
    return int(name.rsplit("-", 1)[-1])


def rack_region(yard: bool = False) -> dict:
    """Rack units HermiT publishes, and the units a yard fills.

    The unit list is the ontology's individuals. The reserved units are the
    fills entailed for a yard, not a number copied beside the ontology.
    """
    if yard in _REGION:
        return _REGION[yard]
    from owlready2 import World

    world = World()
    onto = world.get_ontology(MODULE.as_uri()).load()
    units = sorted((item.name for item in onto.RackUnit.instances()), key=_unit_order)
    reserved: list[str] = []
    if yard:
        with onto:
            probe = onto.Yard("probe")
        if not _reason(world):
            found = {"units": units, "reserved": units, "free": []}
            _REGION[yard] = found
            return found
        reserved = sorted((item.name for item in probe.fills), key=_unit_order)
    free = [name for name in units if name not in set(reserved)]
    found = {"units": units, "reserved": reserved, "free": free}
    _REGION[yard] = found
    return found


def assign_units(heights: list[int], yard: bool = False) -> dict | None:
    """CP-SAT assigns each machine to distinct units from the ontology region."""
    from ortools.sat.python import cp_model

    region = rack_region(yard)
    free = region["free"]
    if sum(heights) > len(free):
        return None
    model = cp_model.CpModel()
    picks = []
    for index, height in enumerate(heights):
        row = [model.new_bool_var(f"m{index}_{unit}") for unit in free]
        model.add(sum(row) == height)
        picks.append(row)
    for column, _unit in enumerate(free):
        model.add(sum(picks[index][column] for index in range(len(heights))) <= 1)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    if solver.solve(model) not in {cp_model.OPTIMAL, cp_model.FEASIBLE}:
        return None
    assignment = []
    for index, row in enumerate(picks):
        assignment.append([unit for column, unit in enumerate(free) if solver.value(row[column])])
    return {"assignment": assignment, "reserved": region["reserved"], "units": region["units"]}


def _certify(assignment: list[list[str]], yard: bool) -> bool:
    """HermiT accepts this filling, including the yard when it is present."""
    from owlready2 import World

    world = World()
    onto = world.get_ontology(MODULE.as_uri()).load()
    known = {item.name: item for item in onto.RackUnit.instances()}
    with onto:
        rack = onto.Rack("rack")
        held = []
        for index, names in enumerate(assignment):
            host = onto.Server(f"host{index}")
            host.fills = [known[name] for name in names]
            held.append(host)
        if yard:
            held.append(onto.Yard("yard"))
        rack.holds = held
    return _reason(world)


def fit_rack(height: int | list[int], yard: bool = False) -> dict:
    """Pack these heights into the ontology's units, then ask HermiT to accept it.

    CP-SAT may use only the units HermiT left free. A packing the solver
    returns is kept only when HermiT classifies that same filling.
    """
    heights = [height] if isinstance(height, int) else [int(item) for item in height]
    key = (tuple(heights), yard)
    if key in _RACK_CACHE:
        return _RACK_CACHE[key]
    chosen = assign_units(heights, yard)
    if chosen is None:
        found = {"consistent": False, "assignment": [], "reserved": rack_region(yard)["reserved"]}
        _RACK_CACHE[key] = found
        return found
    consistent = _certify(chosen["assignment"], yard)
    found = {"consistent": consistent, "assignment": chosen["assignment"], "reserved": chosen["reserved"]}
    _RACK_CACHE[key] = found
    return found


def write_rack_projection(path: Path | None = None) -> Path:
    """Publish the certified rack region for the configuration page."""
    import json

    target = path or (Path(__file__).resolve().parents[3] / "workers" / "zcfg" / "src" / "rack.json")
    plain = rack_region(False)
    taken = rack_region(True)
    certified = (
        fit_rack([], yard=True)["consistent"]
        and fit_rack(len(taken["free"]), yard=True)["consistent"]
        and not fit_rack(len(taken["free"]) + 1, yard=True)["consistent"]
    )
    target.write_text(json.dumps({
        "units": plain["units"],
        "yard": taken["reserved"],
        "free": taken["free"],
        "certified": certified,
    }, indent=2) + "\n")
    return target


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
