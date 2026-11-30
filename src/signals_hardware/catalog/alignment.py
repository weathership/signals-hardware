"""Pair vendor systems that can fill one Cloudera base role.

The base cluster is CPU capacity. A system is out when the page is a GPU
baseboard. A pair needs the same role, CPU family, form, and node count.
Socket count, DIMM count, drive count, and power may differ.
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


def align_base_cluster(nodes) -> list[snap.Alignment]:
    """Group candidates that satisfy the same base requirement from more than one vendor."""
    grouped: dict[tuple, list[Candidate]] = {}
    for node in nodes:
        item = candidate_from(node)
        if item is None:
            continue
        grouped.setdefault((item.role, item.family, item.form, item.nodes), []).append(item)
    alignments = []
    for (role, family, form, nodes_n), items in grouped.items():
        vendors = {item.vendor for item in items}
        if len(vendors) < 2:
            continue
        notes = []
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
