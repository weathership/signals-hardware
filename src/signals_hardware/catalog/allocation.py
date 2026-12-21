"""Applied cores and memory for a lineup bill.

HermiT supplies the legal menu. OR-Tools searches that menu. SHACL checks
the assignment before it is published. A workload puts its roles in the
performance term. Other roles stay at the service floor. The Worker never
runs this module.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ortools.sat.python import cp_model
from pyshacl import validate
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, SH, XSD

HW = Namespace("https://signals.zndx.org/hardware#")
IMPALA_CORES = 16
SERVICE_GB = 128
SOCKETS = re.compile(r"(\d+)\s*x\b", re.IGNORECASE)
DIMMS = re.compile(r"(\d+)\s+DDR5", re.IGNORECASE)
NODES = re.compile(r"(\d+)\s+nodes?\b", re.IGNORECASE)
OBJECTIVE = "Maximize CCU on workload roles. Other roles stay at the service floor."

_ROOT = Path(__file__).resolve().parents[3]
_CHASSIS = _ROOT / "workers" / "zcfg" / "src" / "chassis.json"
_CHARTS = _ROOT / "workers" / "zcfg" / "src" / "charts.json"
_SOCKETS = _ROOT / "workers" / "zcfg" / "src" / "socket.json"
_OUT = _ROOT / "workers" / "zcfg" / "src" / "allocation.json"


def _menu_for(cpu: str, menus: dict) -> dict | None:
    low = (cpu or "").lower()
    if "epyc 9005" in low and "epyc 9004" not in low and "9004/9005" not in low:
        return menus["epyc9005"]
    if ("xeon 6" in low or "lga 4710" in low) and "epyc" not in low:
        return menus["xeon6"]
    return None


def _part(parts: list[dict], ident: str) -> str:
    for row in parts:
        if row.get("id") == ident:
            return str(row.get("spec") or "")
    return ""


def host_shape(sku: str, chassis: dict, menus: dict) -> dict:
    """Published sockets and DIMM sockets, plus the HermiT menu when the CPU names a class."""
    card = chassis.get(sku) or {}
    parts = card.get("parts") or []
    form = _part(parts, "form")
    nodes = int(NODES.search(form).group(1)) if NODES.search(form) else 1
    cpu = _part(parts, "cpu")
    sockets = int(SOCKETS.search(cpu).group(1)) if SOCKETS.search(cpu) else 0
    memory = _part(parts, "memory")
    dimms = int(DIMMS.search(memory).group(1)) if DIMMS.search(memory) else 0
    menu = _menu_for(cpu, menus)
    return {"nodes": nodes, "sockets": sockets, "dimm_slots": dimms, "menu": menu}


def _minimum_memory(modules: list[int], slots: int, need: int) -> tuple[int, int, int]:
    best = None
    for module in modules:
        for fill in range(1, slots + 1):
            total = module * fill
            if total < need:
                continue
            candidate = (total, fill, module)
            best = candidate if best is None or candidate < best else best
    if best is None:
        module = max(modules)
        return module * slots, slots, module
    return best


def _rdf_list(graph: Graph, values: list[int]) -> URIRef:
    head = URIRef("https://signals.zndx.org/hardware#list")
    # Unique blank-like URIs per call via id of the list object.
    nodes = [URIRef(f"https://signals.zndx.org/hardware#list-{id(values)}-{index}") for index in range(len(values))]
    for index, value in enumerate(values):
        graph.add((nodes[index], RDF.first, Literal(value, datatype=XSD.integer)))
        rest = nodes[index + 1] if index + 1 < len(values) else RDF.nil
        graph.add((nodes[index], RDF.rest, rest))
    return nodes[0] if nodes else RDF.nil


def _shape_graph_lists(menu: dict, slots: int, min_gb: int) -> Graph:
    shape = Graph()
    node = HW.AppliedPopulationShape
    shape.add((node, RDF.type, SH.NodeShape))
    shape.add((node, SH.targetClass, HW.AppliedPopulation))
    bounds = (
        (HW.coresPerSocket, menu["cores"], 1, None),
        (HW.moduleGb, menu["module_gb"], 1, None),
        (HW.fill, None, 1, slots),
        (HW.memoryGb, None, min_gb, None),
    )
    for path, values, minimum, maximum in bounds:
        prop = URIRef(f"https://signals.zndx.org/hardware#prop-{path.split('#')[-1]}-{slots}-{min_gb}")
        shape.add((node, SH.property, prop))
        shape.add((prop, SH.path, path))
        shape.add((prop, SH.minInclusive, Literal(minimum, datatype=XSD.integer)))
        if maximum is not None:
            shape.add((prop, SH.maxInclusive, Literal(maximum, datatype=XSD.integer)))
        if values is not None:
            shape.add((prop, SH["in"], _rdf_list(shape, list(values))))
    return shape


def shacl_errors(assignment: dict, menu: dict, slots: int, min_gb: int) -> list[str]:
    """Closed check. The menu itself comes from HermiT, not from this shape."""
    data = Graph()
    subject = HW.assignment
    data.add((subject, RDF.type, HW.AppliedPopulation))
    for path, key in (
        (HW.coresPerSocket, "cores_per_socket"),
        (HW.moduleGb, "module_gb"),
        (HW.fill, "fill"),
        (HW.memoryGb, "memory_gb"),
    ):
        if assignment.get(key) is None:
            continue
        data.add((subject, path, Literal(int(assignment[key]), datatype=XSD.integer)))
    conforms, _, text = validate(data, shacl_graph=_shape_graph_lists(menu, slots, min_gb), inference="none")
    if conforms:
        return []
    return [line.strip() for line in str(text).splitlines() if line.strip()][:8]


def allocate_role(shape: dict, role: str, perform: bool, min_cores: int = 1, min_gb: int = 1) -> dict:
    """One role. A singleton legal menu is inferred. A search result is an optimum."""
    menu = shape.get("menu")
    slots = int(shape.get("dimm_slots") or 0)
    sockets = int(shape.get("sockets") or 0)
    if not menu or slots <= 0 or sockets <= 0:
        return {"status": "missing", "gap": "The chassis has no processor-class menu for this role."}
    cores = [int(value) for value in menu["cores"]]
    modules = [int(value) for value in menu["module_gb"]]
    legal_cores = [value for value in cores if value >= min_cores] or cores
    floor_core = min(legal_cores)
    _floor_total, _floor_fill, _floor_module = _minimum_memory(modules, slots, min_gb)
    if role == "master" and sockets < 2:
        return {"status": "missing", "gap": "A master needs two published sockets."}
    solved = _search(shape, legal_cores, modules, perform, floor_core, _floor_total, min_cores, min_gb)
    if solved is None:
        return {"status": "missing", "gap": "No population fits the service floor."}
    if shacl_errors(solved, menu, slots, min_gb):
        return {"status": "missing", "gap": "The assignment does not match the socket menu."}
    solved["nodes"] = shape["nodes"]
    solved["sockets"] = sockets
    solved["dimm_slots"] = slots
    return solved


def _search(shape: dict, cores: list[int], modules: list[int], perform: bool, floor_core: int, floor_total: int, min_cores: int, min_gb: int) -> dict | None:
    """CP-SAT confirms the population. Performance climbs the menu. A floor stays on the floor."""
    model = cp_model.CpModel()
    core = model.new_int_var(min(cores), max(cores), "cores")
    model.add_allowed_assignments([core], [(value,) for value in cores])
    module = model.new_int_var(min(modules), max(modules), "module")
    model.add_allowed_assignments([module], [(value,) for value in modules])
    fill = model.new_int_var(1, int(shape["dimm_slots"]), "fill")
    total = model.new_int_var(0, max(modules) * int(shape["dimm_slots"]), "memory")
    model.add_multiplication_equality(total, [module, fill])
    if any(value >= min_cores for value in cores):
        model.add(core >= min_cores)
    model.add(total >= min_gb)
    sockets = int(shape["sockets"])
    nodes = int(shape["nodes"])
    # CCU * 12 = 2 * cores per socket * sockets + memory gigabytes, per node.
    score = model.new_int_var(0, 10_000_000, "ccu")
    model.add(score == (2 * core * sockets + total) * nodes)
    if perform:
        model.maximize(score)
    else:
        model.add(core == floor_core)
        model.add(total == floor_total)
        model.minimize(score)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 1
    if solver.solve(model) not in {cp_model.OPTIMAL, cp_model.FEASIBLE}:
        return None
    chosen_core = solver.value(core)
    chosen_module = solver.value(module)
    chosen_fill = solver.value(fill)
    many = len(cores) > 1 or len(modules) > 1
    return {
        "cores_per_socket": chosen_core,
        "module_gb": chosen_module,
        "fill": chosen_fill,
        "memory_gb": chosen_module * chosen_fill,
        "status": "optimum" if many else "inferred",
        "ccu_times_12": solver.value(score),
    }


def project_bill(lines: list[dict], workloads: dict, chassis: dict, menus: dict, requirements: dict | None = None, products: set[str] | None = None) -> dict:
    """One chart bill under one workload flag set."""
    perform_worker = bool(workloads.get("graph_analysis"))
    flash = bool(workloads.get("post_training") or workloads.get("data_science"))
    roles = []
    supply = 0
    for line in lines:
        role = str(line.get("role") or "")
        sku = str(line.get("sku") or "")
        quantity = int(line.get("quantity") or 0)
        supply += quantity * int(line.get("power_w") or 0)
        shape = host_shape(sku, chassis, menus)
        perform = perform_worker and role == "worker"
        min_cores, min_gb = (1, 1)
        if requirements is not None:
            from signals_hardware.catalog.software_requirements import bounds

            min_cores, min_gb = bounds(role, products or set(), requirements)
        if role in {"gpu", "appliance", "amd-server"} or not shape.get("menu"):
            roles.append({
                "role": role,
                "sku": sku,
                "quantity": quantity,
                "status": "missing",
                "gap": "Flash is requested for this store." if flash and role == "storage" else "No processor-class menu is published for this system.",
                "published_supply_w": int(line.get("power_w") or 0),
            })
            continue
        solved = allocate_role(shape, role, perform, min_cores, min_gb)
        solved.update({"role": role, "sku": sku, "quantity": quantity, "published_supply_w": int(line.get("power_w") or 0)})
        roles.append(solved)
    return {
        "objective": OBJECTIVE,
        "objective_roles": ["worker"] if perform_worker else [],
        "flash": flash,
        "published_supply_w": supply,
        "roles": roles,
    }


def project_charts() -> dict:
    """Every public chart key crossed with the workload flags."""
    charts = json.loads(_CHARTS.read_text())
    chassis = json.loads(_CHASSIS.read_text())
    menus = json.loads(_SOCKETS.read_text())
    rows = {}
    for key, entry in charts.items():
        lines = entry.get("lines") or []
        requirements = {}
        requirements_path = _ROOT / "workers" / "zcfg" / "src" / "software_requirements.json"
        if requirements_path.is_file():
            requirements = json.loads(requirements_path.read_text())
        for graph in (0, 1):
            for post in (0, 1):
                for science in (0, 1):
                    for base in (0, 1):
                        flag = f"{graph}{post}{science}{base}"
                        selected = {"base"} if base else set()
                        rows[f"{key}|{flag}"] = project_bill(
                            lines,
                            {"graph_analysis": bool(graph), "post_training": bool(post), "data_science": bool(science)},
                            chassis,
                            menus,
                            requirements,
                            selected,
                        )
    return {"objective": OBJECTIVE, "rows": rows}


def write_projection(path: Path | None = None) -> Path:
    target = path or _OUT
    target.write_text(json.dumps(project_charts(), separators=(",", ":")) + "\n")
    return target
