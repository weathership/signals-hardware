"""Ground a gathered shelf with one Grok agent session, then HermiT.

The session is asked to judge the shelf against the deployment: which
systems belong in the Cloudera base, which processor class the published
text names, and which physical questions the ontology should answer.
HermiT entails the core counts and memory kinds. The agent cannot invent
a class or a number. If the harness does not answer, the step raises.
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
QUESTIONS = (
    "supports_core_16",
    "supports_core_64",
    "supports_module_128_gb",
    "supports_ddr5_rdimm",
)
ROLES = {"base", "inference", "hourly", "aside"}


class GroundingError(RuntimeError):
    """The agent session did not return a judgment HermiT can check."""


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
            "You are the hardware grounding session for a Weathership Cloudera deployment.",
            "The shelf was gathered from vendor pages. The SDG hardware ontology and HermiT",
            "entail which core counts and DIMM kinds a processor class supports.",
            "Your job is the judgment those tools cannot make: which of these systems belong",
            "in the on-prem base cluster, which are the inference addition, and which physical",
            "questions this shelf needs answered. Do not invent a core count, a DIMM size,",
            "or a class that is not in the individual list. Null means the page does not say.",
            "Reply with one JSON object of the form",
            '{"assessment":"","place":[{"sku":"","role":"base"}],"bindings":[{"sku":"","processor":"EPYC9005","socket":"SP5"}],"questions":["supports_core_16"]}',
            "Roles are base, inference, hourly, or aside.",
            "Questions are only: " + ", ".join(QUESTIONS) + ".",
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


def judgment(payload: dict) -> dict:
    assessment = str(payload.get("assessment") or "").strip()
    if len(assessment) < 20:
        raise GroundingError("agent assessment is missing")
    questions = [name for name in payload.get("questions") or [] if name in QUESTIONS]
    if not questions:
        raise GroundingError("agent asked no ontology question")
    placed = []
    for row in payload.get("place") or []:
        if not isinstance(row, dict):
            continue
        sku = str(row.get("sku") or "").strip()
        role = str(row.get("role") or "").strip()
        if sku and role in ROLES:
            placed.append({"sku": sku, "role": role})
    return {
        "assessment": assessment[:2000],
        "questions": questions,
        "bindings": accept(payload),
        "place": placed,
    }


def _answers(found: dict, questions: list[str]) -> dict[str, bool]:
    cores = found.get("cores") or []
    modules = found.get("module_gb") or []
    kinds = found.get("memory_kinds") or []
    catalog = {
        "supports_core_16": any(core >= 16 for core in cores),
        "supports_core_64": any(core >= 64 for core in cores),
        "supports_module_128_gb": any(size >= 128 for size in modules),
        "supports_ddr5_rdimm": "DDR5 RDIMM" in kinds,
    }
    return {name: catalog[name] for name in questions}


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
                "sku": row.ontology.specific_type,
                "vendor": row.provenance.data_type,
                "text": text,
            }
        )
    return rows


def _agrees(binding: dict, found: dict) -> bool:
    processor = found.get("processor") or ""
    socket = str(found.get("socket") or "").replace(" ", "")
    proposed = binding["socket"].replace(" ", "")
    return binding["processor"] in processor and proposed == socket


def ground_snapshot(snapshot, complete=None) -> dict:
    """One Grok agent session, then HermiT. A dead harness fails the step."""
    subjects = _subjects(snapshot)
    call = complete or complete_with_harness
    try:
        decided = judgment(parse_object(call(instruction(subjects))))
    except (AcpError, OSError) as exc:
        raise GroundingError("ACP harness is not running") from exc
    except (ValueError, json.JSONDecodeError) as exc:
        raise GroundingError("agent session returned no judgment") from exc
    by_sku = {row["sku"]: row for row in decided["bindings"]}
    roles = {row["sku"]: row["role"] for row in decided["place"]}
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
        grounded.append(
            {
                "sku": subject["sku"],
                "vendor": subject["vendor"],
                "role": roles.get(subject["sku"], ""),
                "processor": found["processor"],
                "socket": found["socket"],
                "agent_agreed": bool(binding and _agrees(binding, found)),
                "cores": found["cores"],
                "module_gb": found["module_gb"],
                "memory_kinds": found["memory_kinds"],
                "questions": _answers(found, decided["questions"]),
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
        "questions": decided["questions"],
        "individuals": [row["iri"] for row in individuals()],
        "grounded": grounded,
    }
