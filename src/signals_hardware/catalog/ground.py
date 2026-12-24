"""Identify gathered hardware as Lattice entities, then verify with HermiT.

Prototype. This session has not been shown to name individuals reliably.
Do not treat its outcome as a finished inventory fact.

One Grok session per system proposes an Anduril entity: the stable entity
id, the SDG manufacturing-structure concept, and the processor and socket
individuals named on the page. One prompt for the whole snapshot does not
return those entities. HermiT entails the
core counts and DIMM kinds for that class. The same bytes are parsed with
the official Lattice entity proto. A future configured system can ask the
same questions of the same entity. The agent cannot invent a class or a
number. If the harness does not answer, or the bytes are not an official
entity, the step raises.
"""

from __future__ import annotations

import json
import re

from signals_hardware.catalog.acp import AcpError, complete_with_harness
from signals_hardware.catalog.agent_segment import parse_object
from signals_hardware.catalog.lattice_bill import MFG_STRUCTURE, decode_entity
from signals_hardware.catalog.lattice_conform import LatticeConformError, check_snapshot
from signals_hardware.catalog.socket_inference import classify_listing

HARDWARE = "https://signals.zndx.org/sdg/hardware#"
PROCESSORS = {"EPYC9004": "EPYC 9004", "EPYC9005": "EPYC 9005", "Xeon6": "Xeon 6"}
SOCKETS = {"SP5": "SP5", "LGA4710": "LGA 4710"}
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


class GroundingError(RuntimeError):
    """The agent session did not return entity identifications HermiT can check."""


def individuals() -> tuple[dict, ...]:
    rows = [{"iri": MFG_STRUCTURE, "label": "Parts, assemblies and bills of material", "kind": "sdg"}]
    for name, label in PROCESSORS.items():
        rows.append({"iri": HARDWARE + name, "label": label, "kind": "processor"})
    for name, label in SOCKETS.items():
        rows.append({"iri": HARDWARE + name, "label": label, "kind": "socket"})
    return tuple(rows)


def system_prompt(subject: dict) -> str:
    """One system. A prompt that holds the whole snapshot is not answered."""
    sku = str(subject.get("sku") or "")
    return "\n".join(
        [
            "Reply with one JSON object and no other text.",
            "You are building one Anduril Lattice entity from this published system.",
            "The entity uses the SDG concept MFG_STRUCTURE.",
            "Identify its processor and socket only when the published text names an individual from the list.",
            "HermiT will entail the core counts and DIMM kinds for that class, so the same entity stays verifiable in situ.",
            "Do not invent a core count, a DIMM size, a wattage, or an individual that is not listed.",
            "Null means the page does not say.",
            "processor is EPYC9004, EPYC9005, Xeon6, or null.",
            "socket is SP5, LGA4710, or null.",
            "Use this sku.",
            json.dumps(
                {
                    "assessment": "The published text names a processor class.",
                    "entities": [
                        {
                            "sku": sku,
                            "sdg_iri": MFG_STRUCTURE,
                            "processor": "EPYC9005",
                            "socket": "SP5",
                            "description": "",
                        }
                    ],
                }
            ),
            "System:",
            json.dumps(subject),
        ]
    )


def instruction(subjects: list[dict]) -> str:
    return "\n".join(
        [
            "You are building Anduril Lattice entities from discovered physical inventory.",
            "Each system becomes one entity a later user-configured rack can carry and check.",
            "Identify every physical asset with the SDG concept MFG_STRUCTURE.",
            "Identify its processor and socket only when the published text names an individual",
            "from the list. HermiT will entail the core counts and DIMM kinds for that class,",
            "so the same entity stays verifiable in situ. Do not invent a core count, a DIMM",
            "size, a wattage, or an individual that is not listed. Null means the page does not say.",
            "Reply with one JSON object of the form",
            '{"assessment":"","entities":[{"sku":"","sdg_iri":"https://signals.zndx.org/sdg#MFG_STRUCTURE","processor":"EPYC9005","socket":"SP5","description":""}]}',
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


def _description(text: str, source: str) -> str:
    cleaned = " ".join(text.split())
    if not cleaned:
        return ""
    if any(number not in source for number in _NUMBER.findall(cleaned)):
        return ""
    return cleaned[:400]


def accept(payload: dict) -> list[dict]:
    entities = payload.get("entities")
    if entities is None:
        entities = payload.get("bindings") or []
    rows = []
    for row in entities:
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
        sdg = str(row.get("sdg_iri") or "").strip()
        rows.append(
            {
                "sku": sku,
                "processor": processor,
                "socket": socket,
                "sdg_iri": sdg if sdg == MFG_STRUCTURE else "",
                "description": str(row.get("description") or ""),
            }
        )
    return rows


def judgment(payload: dict) -> dict:
    assessment = str(payload.get("assessment") or "").strip()
    if len(assessment) < 20:
        raise GroundingError("agent assessment is missing")
    entities = accept(payload)
    if not entities and not payload.get("entities"):
        raise GroundingError("agent named no entities")
    return {"assessment": assessment[:2000], "entities": entities}


def _subjects(snapshot) -> list[dict]:
    rows = []
    for asset in snapshot.assets:
        row = decode_entity(asset.entity)
        if any(link.relationship_type.WhichOneof("type") == "group_parent" for link in row.relationships.relationships):
            continue
        text = " ".join(spec.value for spec in asset.captured.specs)
        if not text.strip():
            continue
        rows.append(
            {
                "entity_id": row.entity_id,
                "sku": row.ontology.specific_type,
                "vendor": row.provenance.data_type,
                "sdg_iri": asset.sdg_iri or MFG_STRUCTURE,
                "text": text,
            }
        )
    return rows


def _agrees(proposed: dict, found: dict) -> bool:
    processor = found.get("processor") or ""
    socket = str(found.get("socket") or "").replace(" ", "")
    return proposed["processor"] in processor and proposed["socket"].replace(" ", "") == socket


def ground_snapshot(snapshot, complete=None) -> dict:
    """Official Lattice parse, one Grok session per system, then HermiT."""
    subjects = _subjects(snapshot)
    try:
        lattice = check_snapshot(snapshot)
    except LatticeConformError as exc:
        raise GroundingError(str(exc)) from exc
    call = complete or complete_with_harness
    proposals = []
    assessments = []
    unanswered = []
    for subject in subjects:
        try:
            decided = judgment(parse_object(call(system_prompt(subject))))
        except (AcpError, OSError) as exc:
            raise GroundingError(str(exc) or "ACP harness is not running") from exc
        except (ValueError, json.JSONDecodeError, GroundingError):
            unanswered.append(str(subject.get("sku") or ""))
            continue
        assessments.append(decided["assessment"])
        proposals.extend(decided["entities"])
    if unanswered:
        raise GroundingError("agent named no entities for " + ", ".join(unanswered))
    by_sku = {row["sku"]: row for row in proposals}
    decided = {"assessment": assessments[0] if assessments else ""}
    entities = []
    for subject in subjects:
        found = classify_listing(subject["text"])
        if not found:
            continue
        found = {
            **found,
            "processor": PROCESSORS.get(found["processor"], found["processor"]),
            "socket": SOCKETS.get(found["socket"], found["socket"]),
        }
        proposed = by_sku.get(subject["sku"])
        agreed = bool(proposed and _agrees(proposed, found))
        description = _description(proposed["description"], subject["text"]) if proposed else ""
        entities.append(
            {
                "entity_id": subject["entity_id"],
                "sku": subject["sku"],
                "vendor": subject["vendor"],
                "template": "ASSET",
                "sdg_iri": MFG_STRUCTURE,
                "processor": found["processor"],
                "socket": found["socket"],
                "processor_iri": HARDWARE + {label: name for name, label in PROCESSORS.items()}[found["processor"]],
                "socket_iri": HARDWARE + {label: name for name, label in SOCKETS.items()}[found["socket"]],
                "agent_agreed": agreed and bool(proposed and proposed["sdg_iri"] == MFG_STRUCTURE),
                "description": description,
                "cores": found["cores"],
                "module_gb": found["module_gb"],
                "memory_kinds": found["memory_kinds"],
            }
        )
    return {
        "mode": "agent-mediated",
        "status": "ok",
        "transport": "acp",
        "harness": "grok",
        "model_capability": "thinking",
        "billing": "local",
        "runner": "metaflow",
        "reasoner": "HermiT",
        "assessment": decided["assessment"],
        "entities": entities,
        "lattice": lattice,
    }
