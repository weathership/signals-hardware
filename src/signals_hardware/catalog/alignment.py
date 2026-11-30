"""Pair vendor systems for a Cloudera rack.

The base cluster is CPU capacity. A GPU baseboard does not fill that role.
An inference rack keeps those CPU servers and adds a GPU-heavy system beside
them. Socket count, DIMM count, drive count, and power may differ.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap

_GPU = ("b200", "hgx", "h200", "baseboard", "blackwell")


@dataclass(frozen=True)
class Candidate:
    vendor: str
    sku: str
    source: str
    role: str
    family: str
    form: str
    nodes: int
    sockets: int | None
    dimms: int | None
    summary: str


def _blob(node) -> str:
    parts = [node.entity.aliases.name]
    parts.extend(f"{spec.label} {spec.value}" for spec in node.captured.specs)
    return " ".join(parts).lower()


def _family(blob: str) -> str:
    if "epyc 9005" in blob or "epyc 9004/9005" in blob or "epyc™ 9005" in blob:
        return "epyc9005"
    if "xeon 6" in blob or "xeon® 6" in blob:
        return "xeon6"
    return ""


def _nodes(blob: str) -> int:
    match = re.search(r"(\d+)\s*-?\s*nodes", blob)
    if match:
        return int(match.group(1))
    if "4 hot-swap nodes" in blob:
        return 4
    return 1


def _first_int(blob: str, pattern: str) -> int | None:
    match = re.search(pattern, blob)
    return int(match.group(1)) if match else None


def gpu_candidate(node) -> Candidate | None:
    """A GPU-heavy system for an inference rack. It does not replace the base CPU servers."""
    if node.entity.provenance.data_type not in {"colfax", "icc", "liqid"}:
        return None
    if node.entity.entity_id.count(":") != 2:
        return None
    blob = _blob(node)
    slots = _first_int(blob, r"full height x16 slots (\d+)")
    if any(word in blob for word in ("b200", "hgx", "blackwell")):
        family = "hgx-b200"
    elif "mi350" in blob:
        family = "mi350"
    elif slots is not None and slots >= 6:
        family = "expansion"
    else:
        return None
    return Candidate(
        vendor=node.entity.provenance.data_type,
        sku=node.entity.ontology.specific_type,
        source=node.entity.provenance.source_id,
        role="gpu",
        family=family,
        form="gpu",
        nodes=1,
        sockets=None,
        dimms=None,
        summary=node.entity.aliases.name,
    )


def candidate_from(node) -> Candidate | None:
    """A base-cluster candidate, or nothing when the page is a GPU system or the CPU family is outside the base set."""
    if node.entity.provenance.data_type not in {"colfax", "icc"}:
        return None
    if node.entity.entity_id.count(":") != 2:
        return None
    blob = _blob(node)
    if any(word in blob for word in _GPU):
        return None
    family = _family(blob)
    if not family:
        return None
    form = "2U" if re.search(r"\b2u\b", blob) else ""
    if form != "2U":
        return None
    nodes = _nodes(blob)
    role = "worker" if nodes >= 2 else "storage"
    if role == "storage" and "bay" not in blob and "nvme" not in blob:
        return None
    sockets = _first_int(blob, r"(\d+)x\s+(?:amd|intel)")
    dimms = _first_int(blob, r"(\d+)x?\s+d(?:dr|imm)")
    return Candidate(
        vendor=node.entity.provenance.data_type,
        sku=node.entity.ontology.specific_type,
        source=node.entity.provenance.source_id,
        role=role,
        family=family,
        form=form,
        nodes=nodes,
        sockets=sockets,
        dimms=dimms,
        summary=node.entity.aliases.name,
    )


def _align(nodes, accept, *, min_vendors: int, gpu_note: str = "") -> list[snap.Alignment]:
    grouped: dict[tuple, list[Candidate]] = {}
    for node in nodes:
        item = accept(node)
        if item is None:
            continue
        grouped.setdefault((item.role, item.family, item.form, item.nodes), []).append(item)
    alignments = []
    for (role, family, form, nodes_n), items in grouped.items():
        vendors = {item.vendor for item in items}
        if len(vendors) < min_vendors:
            continue
        notes = []
        if gpu_note:
            notes.append(gpu_note)
        sockets = {item.sockets for item in items if item.sockets}
        dimms = {item.dimms for item in items if item.dimms}
        if len(sockets) > 1:
            notes.append("socket count differs: " + ", ".join(f"{item.vendor} {item.sockets}" for item in items if item.sockets))
        if len(dimms) > 1:
            notes.append("DIMM count differs: " + ", ".join(f"{item.vendor} {item.dimms}" for item in items if item.dimms))
        row = snap.Alignment(role=role, family=family, form=form, nodes=nodes_n, differences="; ".join(notes))
        for item in items:
            row.vendors.add(vendor=item.vendor, sku=item.sku, source=item.source, summary=item.summary)
        alignments.append(row)
    return alignments


def align_base_cluster(nodes) -> list[snap.Alignment]:
    """Base CPU pairs, plus the GPU systems an inference rack adds beside them."""
    return [
        *_align(nodes, candidate_from, min_vendors=2),
        *_align(
            nodes,
            gpu_candidate,
            min_vendors=1,
            gpu_note="Inference racks keep the Cloudera base CPU servers. This GPU system is additional.",
        ),
    ]
