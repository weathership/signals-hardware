"""Compose a cluster from the stocked snapshot.

The gather writes the shelf: systems, slots, options, alignments, and the
hardware profiles. This module places whole systems into the requested racks.
OR-Tools CP-SAT is the solver. A system is placeable only when its rack
height is one published figure and its supply is one published nameplate.
The cluster stays under one megawatt. A missing price stays unpublished.

A complete base cluster is two worker chassis, one storage server, and two
utility hosts. Those counts are the Cloudera shape in catalog/pareto.py.
Flow adds three utility hosts. Inference adds GPU systems beside the CPU
servers. No stocked asset is a dual-socket HA master, so that role is a gap.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from signals_hardware.catalog.lattice_bill import decode_entity, entity, entity_id, measure
from signals_hardware.catalog.pareto import CPU_UTILITY_COUNT, CPU_WORKER_CHASSIS_COUNT, FLOW_NODE_COUNT, RACK_U
from signals_hardware.catalog.prices import money
from signals_hardware.catalog.profiles import CAPTURED_AT, hardware_profiles
from signals_hardware.catalog.vendor_gather import _one_supply
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap

MEGAWATT_W = 1_000_000
SUB_MEGAWATT_W = MEGAWATT_W - 1
# Objective only. One unpriced system loses to any published system under $5M.
# The figure is never copied onto a bill.
UNPRICED_CENTS = 500_000_000
CENT_WEIGHT = 1_000_000
POWER_WEIGHT = 1_000
_U = re.compile(r"\b(\d+)\s*U\b", re.IGNORECASE)
MASTER_GAP = "No stocked asset publishes a dual-socket HA master."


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
    slots: tuple[Slot, ...] = field(default_factory=tuple)

    @property
    def rank(self) -> int:
        return sum(ord(char) for char in self.sku) % 97


def _specs(asset) -> list[dict]:
    return [{"label": spec.label, "value": spec.value} for spec in asset.captured.specs]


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


def _minimums(request: dict) -> dict[str, int]:
    flow = bool(request.get("flow"))
    required = {
        "worker": CPU_WORKER_CHASSIS_COUNT,
        "storage": 1,
        "utility": CPU_UTILITY_COUNT + (FLOW_NODE_COUNT if flow else 0),
    }
    if request.get("inference"):
        required["gpu"] = 1
    return required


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


def _infeasible(summary: str, racks: int, refused: list[dict]) -> dict:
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
        "lines": [],
        "alternates": [],
        "gaps": [MASTER_GAP],
        "unplaceable": refused,
    }


def _lower_bound(pool: list[Candidate], count: int, attr: str) -> int | None:
    """Copies of the smallest published figure. A larger mix cannot be a lower bound."""
    if count <= 0:
        return 0
    if not pool:
        return None
    return count * min(getattr(item, attr) for item in pool)


def compose(snapshot: snap.VendorSnapshot, request: dict) -> dict:
    """One complete cluster for this application request, or an infeasible shelf."""
    racks = _racks(request)
    inference = bool(request.get("inference"))
    needed = _minimums({**request, "inference": inference})
    gpu_units = _gpu_needed({**request, "inference": inference})
    placeable, refused = candidates_from(snapshot)
    by_role: dict[str, list[Candidate]] = {}
    for item in placeable:
        by_role.setdefault(item.role, []).append(item)
    missing = [role for role, count in needed.items() if count and not by_role.get(role)]
    if missing:
        names = ", ".join(missing)
        return _infeasible(
            f"The shelf has no placeable {names} system with one published rack height and one published nameplate.",
            racks,
            refused,
        )
    bound_u = 0
    bound_w = 0
    for role, count in needed.items():
        role_u = _lower_bound(by_role[role], count, "rack_u")
        role_w = _lower_bound(by_role[role], count, "power_w")
        if role_u is None or role_w is None:
            return _infeasible(f"The shelf cannot fill the {role} role.", racks, refused)
        bound_u += role_u
        bound_w += role_w
    if inference and gpu_units:
        known = [item for item in by_role.get("gpu", []) if item.devices]
        if known:
            per = max(item.devices or 0 for item in known)
            copies = math.ceil(gpu_units / per)
            bound_u += _lower_bound(known, copies, "rack_u") - _lower_bound(by_role["gpu"], 1, "rack_u")
            bound_w += _lower_bound(known, copies, "power_w") - _lower_bound(by_role["gpu"], 1, "power_w")
    if bound_u > racks * RACK_U or bound_w > SUB_MEGAWATT_W:
        return _infeasible(
            f"The smallest complete cluster is {bound_u}U and {bound_w} W. "
            f"{racks} racks hold {racks * RACK_U}U, and the cluster must stay under 1 MW.",
            racks,
            refused,
        )

    model = cp_model.CpModel()
    qty_var = []
    bin_var = []
    used_var = []
    option_var: list[list[list]] = []
    for index, item in enumerate(placeable):
        fit_u = (racks * RACK_U) // item.rack_u
        fit_w = SUB_MEGAWATT_W // item.power_w
        upper = min(fit_u, fit_w)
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
    model.add(sum(qty_var[index] * item.power_w for index, item in enumerate(placeable)) <= SUB_MEGAWATT_W)
    for role, count in needed.items():
        model.add(sum(qty_var[index] for index, item in enumerate(placeable) if item.role == role) >= count)
    if inference and gpu_units:
        known = [(index, item) for index, item in enumerate(placeable) if item.role == "gpu" and item.devices]
        if known:
            model.add(sum(qty_var[index] * item.devices for index, item in known) >= gpu_units)
    if not inference:
        model.add(sum(qty_var[index] for index, item in enumerate(placeable) if item.role == "gpu") == 0)
    model.minimize(
        sum(
            qty_var[index] * ((item.price_cents if item.price_cents is not None else UNPRICED_CENTS) * CENT_WEIGHT + item.power_w * POWER_WEIGHT + item.rank)
            for index, item in enumerate(placeable)
        )
    )
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 1
    status = solver.solve(model)
    if status not in {cp_model.OPTIMAL, cp_model.FEASIBLE}:
        return _infeasible("No complete cluster fits in the requested racks under 1 MW.", racks, refused)
    return _solution(solver, placeable, qty_var, bin_var, option_var, racks, refused, inference)


def _solution(solver, placeable, qty_var, bin_var, option_var, racks, refused, inference: bool) -> dict:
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
    gpu_note = " The GPU system is additional to the base CPU servers." if inference else " No inference GPU is on the bill."
    price_note = "" if price_complete else " Some selected systems have no published price."
    summary = (
        f"Complete cluster uses {racks_used} of {racks} racks. "
        f"Published lines sum to {money(published_cents)}. "
        f"Published power is {published_power_w} W, under 1 MW. "
        f"Base CPU servers stay on the bill.{gpu_note}{price_note}"
    )
    return {
        "available": True,
        "feasible": True,
        "summary": summary,
        "racks_available": racks,
        "racks_used": racks_used,
        "published_cents": published_cents,
        "published_rack_u": published_rack_u,
        "published_power_w": published_power_w,
        "power_graph": [{"label": label, "watts": graph[label], "published": seen[label]} for label in graph],
        "price_complete": price_complete,
        "power_complete": True,
        "sub_megawatt": published_power_w < MEGAWATT_W,
        "headroom_w": MEGAWATT_W - published_power_w,
        "lines": lines,
        "alternates": alternates,
        "gaps": [MASTER_GAP],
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


def optimize(request: dict, snapshot: snap.VendorSnapshot | None = None) -> dict:
    """Solve one application request against the stocked shelf."""
    if not isinstance(request, dict):
        return _infeasible("The estimate request is not an object.", 1, [])
    return compose(snapshot if snapshot is not None else load_shelf(), request)
