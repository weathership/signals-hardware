"""Compose a cluster from the stocked snapshot.

The gather writes the shelf: systems, slots, options, alignments, and the
hardware profiles. This module places whole systems into the requested racks.
OR-Tools CP-SAT is the solver. A system is placeable only when its rack
height is one published figure and its supply is one published nameplate.
One megawatt is a soft target. A cluster that needs more power is still
returned, and the solver prefers a layout on the target when one fits.
A missing price stays unpublished.

Host counts come from Cloudera's production HA role table. The rack count
selects the published band, and the worker hosts occupy every one of those
racks. Flow adds three gateway hosts. Inference adds GPU systems on top of
that CPU cluster. No stocked asset publishes a dual-socket HA master, so
that role stays a gap.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace

from ortools.sat.python import cp_model

from signals_hardware.catalog.lattice_bill import decode_entity, entity, entity_id, measure
from signals_hardware.catalog.pareto import FLOW_NODE_COUNT, RACK_U
from signals_hardware.catalog.prices import money
from signals_hardware.catalog.profiles import CAPTURED_AT, hardware_profiles
from signals_hardware.catalog.vendor_gather import _one_supply
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap

MEGAWATT_W = 1_000_000
# Objective only. One unpriced system loses to any published system under $5M.
# The figure is never copied onto a bill.
UNPRICED_CENTS = 500_000_000
CENT_WEIGHT = 1_000_000
_U = re.compile(r"\b(\d+)\s*U\b", re.IGNORECASE)
_NODES = re.compile(r"(\d+)\s*-?\s*nodes?\b", re.IGNORECASE)
# CDP Private Cloud Base 7.1.9, Runtime Cluster Hosts and Role Assignments.
# Production enables HA. Each tuple is the floor of that published band:
# masters, utility hosts, gateway hosts, worker hosts.
# https://docs.cloudera.com/cdp-private-cloud-base/7.1.9/installation/topics/cdpdc-runtime-cluster-hosts-role-assignments.html
RA_BANDS = (
    (1, "3-20", 3, 2, 1, 3),
    (2, "20-80", 3, 2, 2, 20),
    (3, "80-200", 3, 7, 2, 80),
    (4, "200-500", 5, 7, 2, 200),
)


@dataclass(frozen=True)
class Choice:
    name: str


@dataclass(frozen=True)
class Slot:
    name: str
    choices: tuple[Choice, ...]


@dataclass(frozen=True)
class Candidate:
    entity_id: str
    vendor: str
    sku: str
    name: str
    role: str
    rack_u: int
    power_w: int
    price_cents: int | None
    devices: int | None
    hosts: int = 1
    slots: tuple[Slot, ...] = field(default_factory=tuple)

    @property
    def rank(self) -> int:
        return sum(ord(char) for char in self.sku) % 97


def _specs(asset) -> list[dict]:
    return [{"label": spec.label, "value": spec.value} for spec in asset.captured.specs]


def published_hosts(specs: list[dict]) -> int | None:
    found = [int(match) for row in specs for match in _NODES.findall(row["value"])]
    unique = set(found)
    if len(unique) == 1 and found[0] > 0:
        return found[0]
    return None


def published_rack_u(specs: list[dict]) -> int | None:
    found = [int(match) for row in specs for match in _U.findall(row["value"])]
    unique = set(found)
    if len(unique) == 1 and found[0] > 0:
        return found[0]
    return None


def _envelope(asset) -> tuple[int | None, int | None]:
    specs = _specs(asset)
    rack_u = asset.captured.rack_u.value if asset.captured.HasField("rack_u") else published_rack_u(specs)
    power_w = asset.captured.power_w.value if asset.captured.HasField("power_w") else _one_supply(specs)
    if rack_u is not None and rack_u <= 0:
        rack_u = None
    if power_w is not None and power_w <= 0:
        power_w = None
    return rack_u, power_w


def _price(asset) -> int | None:
    if asset.captured.HasField("price_cents") and asset.captured.price_cents.value > 0 and asset.captured.price_meter != "hour":
        return asset.captured.price_cents.value
    return None


def _parents(row) -> list[str]:
    return [
        link.related_entity_id
        for link in row.relationships.relationships
        if link.relationship_type.WhichOneof("type") == "group_parent"
    ]


def _child_ids(row) -> list[str]:
    return [
        link.related_entity_id
        for link in row.relationships.relationships
        if link.relationship_type.WhichOneof("type") == "group_child"
    ]


def _roles(snapshot: snap.VendorSnapshot) -> dict[tuple[str, str], str]:
    found: dict[tuple[str, str], str] = {}
    for profile in snapshot.profiles:
        for component in profile.components:
            for item in component.fulfillments:
                found[(item.vendor, item.sku)] = component.role
    for alignment in snapshot.alignments:
        for vendor in alignment.vendors:
            found.setdefault((vendor.vendor, vendor.sku), alignment.role)
    return found


def _devices(row, asset, indexed) -> int | None:
    for spec in asset.captured.specs:
        if spec.label.lower() == "gpus" and spec.value.isdigit() and int(spec.value) > 0:
            return int(spec.value)
    total = 0
    seen = False
    for child_id in _child_ids(row):
        child = indexed.get(child_id)
        if child is None:
            continue
        child_asset, child_row = child
        if not child_asset.accelerator.product:
            continue
        if not child_asset.captured.HasField("quantity") or child_asset.captured.quantity.value <= 0:
            continue
        total += child_asset.captured.quantity.value
        seen = True
    return total if seen else None


def _slots(row, indexed) -> tuple[Slot, ...]:
    slots = []
    for child_id in _child_ids(row):
        child = indexed.get(child_id)
        if child is None:
            continue
        _asset, child_row = child
        choices = []
        for option_id in _child_ids(child_row):
            option = indexed.get(option_id)
            if option is None:
                continue
            choices.append(Choice(option[1].aliases.name))
        if choices:
            slots.append(Slot(child_row.aliases.name, tuple(sorted(choices, key=lambda item: item.name))))
    return tuple(slots)


def _index(snapshot: snap.VendorSnapshot):
    indexed = {}
    for asset in snapshot.assets:
        row = decode_entity(asset.entity)
        indexed[row.entity_id] = (asset, row)
    return indexed


def candidates_from(snapshot: snap.VendorSnapshot) -> tuple[list[Candidate], list[dict]]:
    """Placeable systems, and the shelf rows that cannot be placed."""
    indexed = _index(snapshot)
    roles = _roles(snapshot)
    placeable: list[Candidate] = []
    refused: list[dict] = []
    for asset, row in indexed.values():
        if asset.captured.price_meter == "hour" or _parents(row):
            continue
        role = roles.get((row.provenance.data_type, row.ontology.specific_type))
        if role is None and row.ontology.platform_type == "inference":
            role = "gpu"
        if role is None or role in {"base-cpu", "host", "fabric"}:
            continue
        rack_u, power_w = _envelope(asset)
        if rack_u is None or power_w is None:
            refused.append(
                {
                    "vendor": row.provenance.data_type,
                    "sku": row.ontology.specific_type,
                    "role": role,
                    "reason": "rack height and power need one published figure each",
                }
            )
            continue
        placeable.append(
            Candidate(
                entity_id=row.entity_id,
                vendor=row.provenance.data_type,
                sku=row.ontology.specific_type,
                name=row.aliases.name,
                role=role,
                rack_u=rack_u,
                power_w=power_w,
                price_cents=_price(asset),
                devices=_devices(row, asset, indexed),
                hosts=published_hosts(_specs(asset)) or 1,
                slots=_slots(row, indexed),
            )
        )
    placeable.sort(key=lambda item: (item.role, item.sku))
    placed = {(item.vendor, item.sku) for item in placeable}
    seen = {(item["vendor"], item["sku"]) for item in refused}
    for profile in snapshot.profiles:
        for component in profile.components:
            if component.role in {"base-cpu", "host", "fabric"}:
                continue
            for item in component.fulfillments:
                key = (item.vendor, item.sku)
                if item.vendor == "profile" or key in placed or key in seen:
                    continue
                specs = [{"label": spec.label, "value": spec.value} for spec in item.specs]
                if published_rack_u(specs) is not None and _one_supply(specs) is not None:
                    continue
                refused.append(
                    {
                        "vendor": item.vendor,
                        "sku": item.sku,
                        "role": component.role,
                        "reason": "rack height and power need one published figure each",
                    }
                )
                seen.add(key)
    return placeable, refused


def band_for(racks: int) -> dict:
    """The published HA band for this many racks. Floors are host counts."""
    chosen = RA_BANDS[0]
    for row in RA_BANDS:
        if racks >= row[0]:
            chosen = row
    _minimum_racks, name, masters, utility, gateway, workers = chosen
    return {"name": name, "masters": masters, "utility": utility, "gateway": gateway, "workers": workers}


def _asked(request: dict, key: str, default: int) -> int:
    if key not in request:
        return default
    try:
        return max(0, int(request[key]))
    except (TypeError, ValueError):
        return default


def _layout(request: dict, racks: int) -> dict:
    band = band_for(racks)
    flow = bool(request.get("flow"))
    gateway = band["gateway"] + (FLOW_NODE_COUNT if flow else 0)
    return {
        "band": band["name"],
        "master": _asked(request, "master_hosts", band["masters"]),
        "worker": _asked(request, "worker_hosts", band["workers"]),
        "utility": _asked(request, "utility_hosts", band["utility"]),
        "gateway": _asked(request, "gateway_hosts", gateway),
        "storage": _asked(request, "storage_hosts", 1),
        "gpu": 1 if request.get("inference") else 0,
    }


def _with_gateway(placeable: list[Candidate]) -> list[Candidate]:
    """The same utility server can fill a gateway seat. The seats stay separate."""
    if any(item.role == "gateway" for item in placeable):
        return placeable
    extra = [replace(item, role="gateway") for item in placeable if item.role == "utility"]
    return [*placeable, *extra]


def _gaps(layout: dict, placed_master: bool) -> list[str]:
    if layout["master"] <= 0 or placed_master:
        return []
    return [
        f"The {layout['band']} layout publishes {layout['master']} HA master hosts. "
        "No stocked asset publishes a dual-socket master with cores and memory."
    ]


def _gpu_needed(request: dict) -> int:
    if not request.get("inference"):
        return 0
    try:
        return max(0, int(request.get("gpu_units") or 0))
    except (TypeError, ValueError):
        return 0


def _racks(request: dict) -> int:
    try:
        return max(1, int(request.get("racks") or 1))
    except (TypeError, ValueError):
        return 1


def _blank_graph() -> list[dict]:
    return [{"label": label, "watts": 0, "published": False} for label in ("CPU", "Memory", "GPU", "Supply")]


def _solver() -> cp_model.CpSolver:
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 1
    return solver


def _infeasible(summary: str, racks: int, refused: list[dict], gaps: list[str] | None = None) -> dict:
    return {
        "available": True,
        "feasible": False,
        "summary": summary,
        "racks_available": racks,
        "racks_used": 0,
        "published_cents": 0,
        "published_rack_u": 0,
        "published_power_w": 0,
        "power_graph": _blank_graph(),
        "price_complete": False,
        "power_complete": False,
        "sub_megawatt": False,
        "headroom_w": MEGAWATT_W,
        "over_w": 0,
        "lines": [],
        "alternates": [],
        "gaps": list(gaps or []),
        "unplaceable": refused,
    }


def _span(pool: list[Candidate], hosts: int, attr: str) -> int | None:
    """Smallest published total of one system repeated until the host floor is met."""
    if hosts <= 0:
        return 0
    if not pool:
        return None
    best = None
    for item in pool:
        copies = math.ceil(hosts / item.hosts)
        span = copies * getattr(item, attr)
        best = span if best is None else min(best, span)
    return best


def compose(snapshot: snap.VendorSnapshot, request: dict) -> dict:
    """One complete cluster for this application request, or an infeasible shelf."""
    racks = _racks(request)
    inference = bool(request.get("inference"))
    layout = _layout({**request, "inference": inference}, racks)
    gaps = _gaps(layout, placed_master=False)
    gpu_units = _gpu_needed({**request, "inference": inference})
    placeable, refused = candidates_from(snapshot)
    placeable = _with_gateway(placeable)
    by_role: dict[str, list[Candidate]] = {}
    for item in placeable:
        by_role.setdefault(item.role, []).append(item)
    hard_hosts = {role: layout[role] for role in ("worker", "storage", "utility", "gateway")}
    missing = [role for role, count in hard_hosts.items() if count and not by_role.get(role)]
    if layout["gpu"] and not by_role.get("gpu"):
        missing.append("gpu")
    if missing:
        names = ", ".join(missing)
        return _infeasible(
            f"The shelf has no placeable {names} system with one published rack height and one published nameplate.",
            racks,
            refused,
            gaps,
        )
    bound_u = 0
    for role, count in hard_hosts.items():
        role_u = _span(by_role.get(role, []), count, "rack_u")
        if role_u is None:
            return _infeasible(f"The shelf cannot fill the {role} role.", racks, refused, gaps)
        bound_u += role_u
    if layout["gpu"]:
        gpu_copies = 1
        known = [item for item in by_role.get("gpu", []) if item.devices]
        if inference and gpu_units and known:
            gpu_copies = math.ceil(gpu_units / max(item.devices or 0 for item in known))
        bound_u += gpu_copies * min(item.rack_u for item in by_role["gpu"])
    if bound_u > racks * RACK_U:
        return _infeasible(
            f"The smallest complete cluster is {bound_u}U. {racks} racks hold {racks * RACK_U}U.",
            racks,
            refused,
            gaps,
        )

    model = cp_model.CpModel()
    qty_var = []
    bin_var = []
    used_var = []
    option_var: list[list[list]] = []
    for index, item in enumerate(placeable):
        upper = (racks * RACK_U) // item.rack_u
        if not inference and item.role == "gpu":
            upper = 0
        qty = model.new_int_var(0, upper, f"q{index}")
        bins = [model.new_int_var(0, upper, f"b{index}_{rack}") for rack in range(racks)]
        model.add(sum(bins) == qty)
        used = model.new_bool_var(f"u{index}")
        model.add(qty >= 1).only_enforce_if(used)
        model.add(qty == 0).only_enforce_if(used.Not())
        choices = []
        for slot_index, slot in enumerate(item.slots):
            flags = [model.new_bool_var(f"o{index}_{slot_index}_{choice_index}") for choice_index, _choice in enumerate(slot.choices)]
            model.add(flags[0] == used)
            for flag in flags[1:]:
                model.add(flag == 0)
            choices.append(flags)
        qty_var.append(qty)
        bin_var.append(bins)
        used_var.append(used)
        option_var.append(choices)
    for rack in range(racks):
        model.add(sum(bin_var[index][rack] * item.rack_u for index, item in enumerate(placeable)) <= RACK_U)
    for role, count in hard_hosts.items():
        if count <= 0:
            continue
        model.add(sum(qty_var[index] * item.hosts for index, item in enumerate(placeable) if item.role == role) >= count)
    if layout["gpu"]:
        model.add(sum(qty_var[index] for index, item in enumerate(placeable) if item.role == "gpu") >= 1)
    if inference and gpu_units:
        known = [(index, item) for index, item in enumerate(placeable) if item.role == "gpu" and item.devices]
        if known:
            model.add(sum(qty_var[index] * item.devices for index, item in known) >= gpu_units)
    if not inference:
        model.add(sum(qty_var[index] for index, item in enumerate(placeable) if item.role == "gpu") == 0)
    # A rack without workers is not part of the cluster. GPU systems are extra
    # and do not satisfy this. Spread applies when the band has a host for every rack.
    if layout["worker"] >= racks:
        for rack in range(racks):
            model.add(
                sum(bin_var[index][rack] * item.hosts for index, item in enumerate(placeable) if item.role == "worker") >= 1
            )
    power_expr = sum(qty_var[index] * item.power_w for index, item in enumerate(placeable))
    power_ceiling = sum(((racks * RACK_U) // item.rack_u) * item.power_w for item in placeable) or MEGAWATT_W
    over = model.new_int_var(0, power_ceiling, "over")
    model.add(over >= power_expr - MEGAWATT_W)
    cost = sum(
        qty_var[index] * ((item.price_cents if item.price_cents is not None else UNPRICED_CENTS) * CENT_WEIGHT + item.rank)
        for index, item in enumerate(placeable)
    )
    solver = _solver()
    model.minimize(over)
    if solver.solve(model) not in {cp_model.OPTIMAL, cp_model.FEASIBLE}:
        return _infeasible("No complete cluster fits in the requested racks.", racks, refused, gaps)
    model.add(over == solver.value(over))
    model.minimize(cost)
    priced = _solver()
    if priced.solve(model) not in {cp_model.OPTIMAL, cp_model.FEASIBLE}:
        return _infeasible("No complete cluster fits in the requested racks.", racks, refused, gaps)
    model.add(cost == int(round(priced.objective_value)))
    host_cap = max((item.hosts for item in placeable if item.role == "worker"), default=1)
    peak = model.new_int_var(0, racks * RACK_U * host_cap, "peak")
    for rack in range(racks):
        model.add(
            peak >= sum(bin_var[index][rack] * item.hosts for index, item in enumerate(placeable) if item.role == "worker")
        )
    model.minimize(peak)
    spread = _solver()
    if spread.solve(model) not in {cp_model.OPTIMAL, cp_model.FEASIBLE}:
        return _infeasible("No complete cluster fits in the requested racks.", racks, refused, gaps)
    return _solution(spread, placeable, qty_var, bin_var, option_var, racks, refused, inference, layout, gaps)


def _solution(solver, placeable, qty_var, bin_var, option_var, racks, refused, inference: bool, layout: dict, gaps: list[str]) -> dict:
    lines = []
    racks_used = 0
    for rack in range(racks):
        occupied = False
        for index, item in enumerate(placeable):
            quantity = solver.value(bin_var[index][rack])
            if quantity <= 0:
                continue
            occupied = True
            published = item.price_cents is not None
            options = []
            if solver.value(qty_var[index]) > 0:
                for slot_index, slot in enumerate(item.slots):
                    chosen = next(
                        choice.name
                        for choice_index, choice in enumerate(slot.choices)
                        if solver.value(option_var[index][slot_index][choice_index])
                    )
                    options.append({"slot": slot.name, "choice": chosen, "alternatives": len(slot.choices) - 1})
            lines.append(
                {
                    "sku": item.sku,
                    "vendor": item.vendor,
                    "role": item.role,
                    "name": item.name,
                    "quantity": quantity,
                    "rack": rack + 1,
                    "price_cents": item.price_cents if published else 0,
                    "price_published": published,
                    "rack_u": item.rack_u,
                    "rack_published": True,
                    "power_w": item.power_w,
                    "power_published": True,
                    "devices": item.devices or 0,
                    "hosts": item.hosts,
                    "options": options,
                }
            )
        if occupied:
            racks_used += 1
    published_cents = sum(row["price_cents"] * row["quantity"] for row in lines if row["price_published"])
    published_rack_u = sum(row["rack_u"] * row["quantity"] for row in lines)
    published_power_w = sum(row["power_w"] * row["quantity"] for row in lines)
    chosen = {}
    for row in lines:
        chosen.setdefault(row["role"], set()).add((row["vendor"], row["sku"]))
    alternates = []
    for item in placeable:
        if item.role not in chosen or (item.vendor, item.sku) in chosen[item.role]:
            continue
        if any(row["role"] == item.role for row in lines):
            alternates.append(
                {
                    "role": item.role,
                    "vendor": item.vendor,
                    "sku": item.sku,
                    "price_published": item.price_cents is not None,
                    "power_w": item.power_w,
                    "rack_u": item.rack_u,
                }
            )
    graph = {"CPU": 0, "Memory": 0, "GPU": 0, "Supply": 0}
    seen = {label: False for label in graph}
    for row in lines:
        label = "GPU" if row["role"] == "gpu" else "Supply"
        graph[label] += row["power_w"] * row["quantity"]
        seen[label] = True
    price_complete = bool(lines) and all(row["price_published"] for row in lines)
    over_w = max(0, published_power_w - MEGAWATT_W)
    on_target = over_w == 0
    power_note = (
        f"Published power is {published_power_w} W, under the 1 MW target."
        if on_target
        else f"Published power is {published_power_w} W, {over_w} W over the 1 MW target."
    )
    rack_workers = []
    for rack in range(1, racks + 1):
        rack_workers.append(sum(row["quantity"] * row["hosts"] for row in lines if row["rack"] == rack and row["role"] == "worker"))
    spanned = racks_used == racks and all(hosts > 0 for hosts in rack_workers)
    gpu_note = (
        " Inference capacity is additional and does not replace those CPU servers."
        if inference
        else " No inference capacity is on the bill."
    )
    price_note = "" if price_complete else " Some selected systems have no published price."
    occupy = f"Worker hosts occupy all {racks} racks." if spanned else f"The cluster uses {racks_used} of {racks} racks."
    summary = (
        f"Cloudera HA band {layout['band']} asks for {layout['worker']} worker hosts, "
        f"{layout['utility']} utility hosts, and {layout['gateway']} gateway hosts. "
        f"{occupy} "
        f"Published lines sum to {money(published_cents)}. "
        f"{power_note} "
        f"Base CPU servers stay on the bill.{gpu_note}{price_note}"
    )
    return {
        "available": True,
        "feasible": True,
        "summary": summary,
        "racks_available": racks,
        "racks_used": racks_used,
        "rack_workers": rack_workers,
        "published_cents": published_cents,
        "published_rack_u": published_rack_u,
        "published_power_w": published_power_w,
        "power_graph": [{"label": label, "watts": graph[label], "published": seen[label]} for label in graph],
        "price_complete": price_complete,
        "power_complete": True,
        "sub_megawatt": on_target,
        "headroom_w": max(0, MEGAWATT_W - published_power_w),
        "over_w": over_w,
        "lines": lines,
        "alternates": alternates,
        "gaps": gaps,
        "unplaceable": refused,
    }


def stock(snapshot: snap.VendorSnapshot) -> snap.VendorSnapshot:
    """Add the hardware profiles and any placeable fulfillment the gather did not fetch."""
    present = {profile.profile_id for profile in snapshot.profiles}
    for profile in hardware_profiles():
        if profile.profile_id not in present:
            snapshot.profiles.add().CopyFrom(profile)
    existing = set(_index(snapshot))
    captured = snapshot.captured_at or CAPTURED_AT
    for profile in hardware_profiles():
        for asset in profile.assets:
            row = decode_entity(asset.entity)
            if row.entity_id in existing:
                continue
            snapshot.assets.add().CopyFrom(asset)
            existing.add(row.entity_id)
        for component in profile.components:
            for item in component.fulfillments:
                if item.vendor == "profile":
                    continue
                ident = entity_id(item.vendor, item.sku)
                if ident in existing:
                    continue
                specs = [{"label": spec.label, "value": spec.value} for spec in item.specs]
                rack_u = published_rack_u(specs)
                power_w = _one_supply(specs)
                if rack_u is None or power_w is None:
                    continue
                price = item.price_cents.value if item.HasField("price_cents") and item.price_cents.value > 0 else None
                node = entity(
                    vendor=item.vendor,
                    sku=item.sku,
                    name=item.sku,
                    platform_type=component.role,
                    specific_type=item.sku,
                    data_type=item.vendor,
                    source_id=item.source or ident,
                    source_update_time=captured,
                    description=component.requirement,
                )
                measure(
                    node,
                    quantity=1,
                    price_cents=price,
                    price_meter="capital" if price is not None else "",
                    power_w=power_w,
                    rack_u=rack_u,
                    specs=specs,
                )
                snapshot.assets.add().CopyFrom(node.pack())
                existing.add(ident)
    return snapshot


def load_shelf(path=None) -> snap.VendorSnapshot:
    from signals_hardware.catalog.vendor_gather import SNAPSHOT

    target = path or SNAPSHOT
    record = snap.VendorSnapshot()
    if target.exists():
        record.ParseFromString(target.read_bytes())
    return stock(record)


def designs(snapshot: snap.VendorSnapshot | None = None) -> list[dict]:
    """The multi-rack designs the shelf must be able to build.

    One, two, and three racks, each with and without inference. Inference
    adds GPU systems on top of the CPU cluster and still occupies every rack.
    """
    shelf = snapshot if snapshot is not None else load_shelf()
    rows = []
    for racks in (1, 2, 3):
        for inference in (False, True):
            bill = compose(
                shelf,
                {"racks": racks, "inference": inference, "gpu_units": 4 if inference else 0},
            )
            rows.append({"racks": racks, "inference": inference, **bill})
    return rows


def optimize(request: dict, snapshot: snap.VendorSnapshot | None = None) -> dict:
    """Solve one application request against the stocked shelf."""
    if not isinstance(request, dict):
        return _infeasible("The estimate request is not an object.", 1, [])
    return compose(snapshot if snapshot is not None else load_shelf(), request)
