"""Ground a gathered shelf in the hardware socket module.

The ACP step may name a processor or a socket. The name has to be one of
the individuals in that module, and the published page text has to name
the same class. HermiT then entails the core counts, module sizes, and
memory kinds. A wrong class from the agent is dropped. An installed core
count is not written.
"""

from __future__ import annotations

import json

from signals_hardware.catalog.acp import AcpError, complete_with_harness
from signals_hardware.catalog.agent_segment import parse_object
from signals_hardware.catalog.lattice_bill import decode_entity
from signals_hardware.catalog.socket_inference import classify_listing

HARDWARE = "https://signals.zndx.org/sdg/hardware#"
PROCESSORS = {"EPYC9004": "EPYC 9004", "EPYC9005": "EPYC 9005", "Xeon6": "Xeon 6"}
SOCKETS = {"SP5": "SP5", "LGA4710": "LGA 4710"}


def individuals() -> tuple[dict, ...]:
    rows = []
    for name, label in PROCESSORS.items():
        rows.append({"iri": HARDWARE + name, "label": label, "kind": "processor"})
    for name, label in SOCKETS.items():
        rows.append({"iri": HARDWARE + name, "label": label, "kind": "socket"})
    return tuple(rows)


def instruction(subjects: list[dict]) -> str:
    return "\n".join(
        [
            "These gathered systems name a processor in their published specs.",
            "Choose a processor and a socket only from the individuals listed.",
            "If the page does not name one of those classes, use null.",
            "Do not invent a core count or a DIMM size.",
            "Reply with one JSON object of the form",
            '{"bindings":[{"sku":"","processor":"EPYC9005","socket":"SP5"}]}',
            "Individuals:",
            json.dumps(list(individuals())),
            "Systems:",
            json.dumps(subjects),
        ]
    )


def _token(value: object, table: dict[str, str]) -> str:
    name = str(value or "").strip()
    if name.lower() == "null":
        return ""
    return table.get(name, "")


def accept(payload: dict) -> list[dict]:
    bindings = []
    for row in payload.get("bindings") or []:
        if not isinstance(row, dict):
            continue
        sku = str(row.get("sku") or "").strip()
        processor = _token(row.get("processor"), PROCESSORS)
        socket = _token(row.get("socket"), SOCKETS)
        if not sku or not processor or not socket:
            continue
        if processor.startswith("EPYC") and socket != "SP5":
            continue
        if processor == "Xeon 6" and socket != "LGA 4710":
            continue
        bindings.append({"sku": sku, "processor": processor, "socket": socket})
    return bindings


def _questions(found: dict) -> dict[str, bool]:
    cores = found.get("cores") or []
    modules = found.get("module_gb") or []
    kinds = found.get("memory_kinds") or []
    return {
        "supports_core_16": any(core >= 16 for core in cores),
        "supports_core_64": any(core >= 64 for core in cores),
        "supports_module_128_gb": any(size >= 128 for size in modules),
        "supports_ddr5_rdimm": "DDR5 RDIMM" in kinds,
    }


def _subjects(snapshot) -> list[dict]:
    rows = []
    for asset in snapshot.assets:
        row = decode_entity(asset.entity)
        if any(link.relationship_type.WhichOneof("type") == "group_parent" for link in row.relationships.relationships):
            continue
        specs = [{"label": spec.label, "value": spec.value} for spec in asset.captured.specs]
        text = " ".join(spec.value for spec in asset.captured.specs)
        if not text.strip():
            continue
        rows.append(
            {
                "sku": row.ontology.specific_type,
                "vendor": row.provenance.data_type,
                "text": text,
                "specs": specs,
            }
        )
    return rows


def _agrees(binding: dict, found: dict) -> bool:
    processor = found.get("processor") or ""
    socket = str(found.get("socket") or "").replace(" ", "")
    proposed = binding["socket"].replace(" ", "")
    return binding["processor"] in processor and proposed == socket


def ground_snapshot(snapshot, complete=None) -> dict:
    """One agent step, then HermiT. Page text decides the class."""
    subjects = _subjects(snapshot)
    base = {
        "mode": "agent-mediated",
        "transport": "acp",
        "harness": "grok",
        "model_capability": "thinking",
        "billing": "local",
        "runner": "metaflow",
        "reasoner": "HermiT",
        "individuals": [row["iri"] for row in individuals()],
    }
    proposals: list[dict] = []
    agent_status = "ok"
    reason = ""
    call = complete or complete_with_harness
    try:
        proposals = accept(parse_object(call(instruction(subjects))))
    except (AcpError, OSError) as exc:
        agent_status, reason = "unavailable", type(exc).__name__
    except (ValueError, json.JSONDecodeError) as exc:
        agent_status, reason = "rejected", type(exc).__name__
    by_sku = {row["sku"]: row for row in proposals}
    grounded = []
    for subject in subjects:
        found = classify_listing(subject["text"])
        if not found:
            continue
        found = {
            **found,
            "processor": PROCESSORS.get(found["processor"], found["processor"]),
            "socket": SOCKETS.get(found["socket"], found["socket"]),
        }
        binding = by_sku.get(subject["sku"])
        agreed = bool(binding and _agrees(binding, found))
        grounded.append(
            {
                "sku": subject["sku"],
                "vendor": subject["vendor"],
                "processor": found["processor"],
                "socket": found["socket"],
                "agent_agreed": agreed,
                "cores": found["cores"],
                "module_gb": found["module_gb"],
                "memory_kinds": found["memory_kinds"],
                "questions": _questions(found),
            }
        )
    return {**base, "status": agent_status, "reason": reason, "grounded": grounded}
