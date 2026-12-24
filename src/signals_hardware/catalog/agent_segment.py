"""Agent-mediated segment for a catalog that has no product API.

The steps do not change. Fetch and classify stay deterministic. When the
pages are not a JSON catalog, this segment asks the ACP harness to bind
what it read to the ontology classes loaded for this run. A binding whose
class is not in that set is dropped, so a new class arrives by changing
the vocabulary, not by the model inventing one. Prices are dropped.
Published numbers the model did not mark as published are cleared.

The segment does not rewrite the equipment bill. Bindings and proposals
are a record for the next selection review.
"""

from __future__ import annotations

import json

from signals_hardware.catalog.acp import AcpError, complete_with_harness
from signals_hardware.catalog.ontology import OntologyClass, classes


def plan(report: dict) -> str:
    if report.get("json_catalog"):
        return "product-api"
    return "agent-mediated"


def instruction(
    report: dict,
    excerpts: dict[str, str],
    ontology: tuple[OntologyClass, ...],
    focus: str = "",
) -> str:
    catalog = [
        {"iri": row.iri, "label": row.label, "notation": row.notation}
        for row in ontology
    ]
    pages = []
    for row in list(report.get("endpoints") or []) + list(report.get("watched") or []):
        pages.append(
            {
                "name": row.get("name"),
                "url": row.get("url"),
                "kind": row.get("kind"),
                "excerpt": excerpts.get(row.get("url") or "", ""),
            }
        )
    lines = [
        "These vendor pages are not a product JSON API.",
        focus,
        "Bind published hardware facts to the ontology classes listed below.",
        "Use only those class IRIs. A new server name is allowed as subject.",
        "If the page does not state a number, set published to false and value to null.",
        "Do not include prices.",
        "Reply with one JSON object of the form",
        '{"bindings":[{"subject":"","concept":"","notation":"","property":"","value":null,"published":false,"source_url":""}],"proposals":[{"name":"","url":"","needle":"","informs":""}]}',
        "Classes:",
        json.dumps(catalog),
        "Pages:",
        json.dumps(pages),
    ]
    return "\n".join(line for line in lines if line)


def parse_object(text: str) -> dict:
    """Take the object that carries the answer.

    The harness writes an analysis around the JSON, and it often echoes the
    empty schema before the real object. A span from the first brace to the
    last brace is not one value, so ``json.loads`` of that span fails.
    """
    found = _json_dicts(text or "")
    if not found:
        raise ValueError("agent returned no JSON object")
    return max(found, key=_object_rank)


def _json_dicts(text: str) -> list[dict]:
    decoder = json.JSONDecoder()
    found: list[dict] = []
    index = 0
    while True:
        start = text.find("{", index)
        if start < 0:
            break
        try:
            value, end = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            index = start + 1
            continue
        if isinstance(value, dict):
            found.append(value)
        index = end if end > start else start + 1
    return found


def _object_rank(obj: dict) -> tuple[int, int, int, int, int]:
    entities = obj.get("entities")
    bindings = obj.get("bindings")
    entity_count = len(entities) if isinstance(entities, list) else 0
    binding_count = len(bindings) if isinstance(bindings, list) else 0
    offer = 1 if "offer" in obj else 0
    assessment = len(str(obj.get("assessment") or ""))
    return (entity_count, binding_count, offer, assessment, len(obj))


def accept(payload: dict, ontology: tuple[OntologyClass, ...]) -> dict:
    allowed = {row.iri: row for row in ontology}
    bindings = []
    for row in payload.get("bindings") or []:
        if not isinstance(row, dict):
            continue
        concept = str(row.get("concept") or "")
        known = allowed.get(concept)
        subject = str(row.get("subject") or "").strip()
        prop = str(row.get("property") or "").strip()
        if known is None or not subject or not prop:
            continue
        if len(subject) > 120 or len(prop) > 60:
            continue
        lowered = prop.lower()
        if "price" in lowered or "usd" in lowered or "cost" in lowered:
            continue
        published = bool(row.get("published"))
        value = row.get("value") if published else None
        if published and value is None:
            continue
        bindings.append(
            {
                "subject": subject,
                "concept": known.iri,
                "notation": known.notation,
                "property": prop,
                "value": value,
                "published": published,
                "source_url": str(row.get("source_url") or ""),
            }
        )
    proposals = []
    for row in payload.get("proposals") or []:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name") or "").strip()
        url = str(row.get("url") or "").strip()
        needle = str(row.get("needle") or "").strip()
        if not name or not url.startswith("https://") or not needle or len(needle) > 40:
            continue
        proposals.append(
            {
                "name": name[:80],
                "url": url,
                "needle": needle,
                "informs": str(row.get("informs") or "")[:200],
            }
        )
    return {"bindings": bindings, "proposals": proposals}


def run_segment(
    report: dict,
    excerpts: dict[str, str] | None = None,
    complete=None,
    focus: str = "",
) -> dict:
    if plan(report) == "product-api":
        return {
            "mode": "deterministic",
            "status": "skipped",
            "reason": "product-api",
            "transport": "acp",
            "bindings": [],
            "proposals": [],
        }
    ontology = classes()
    prompt = instruction(report, excerpts or {}, ontology, focus=focus)
    base = {
        "mode": "agent-mediated",
        "transport": "acp",
        "harness": "grok",
        "model_capability": "thinking",
        "billing": "local",
        "classes": [row.iri for row in ontology],
    }
    call = complete or complete_with_harness
    try:
        text = call(prompt)
    except (AcpError, OSError) as exc:
        return {**base, "status": "unavailable", "reason": str(exc), "bindings": [], "proposals": []}
    try:
        accepted = accept(parse_object(text), ontology)
    except (ValueError, json.JSONDecodeError) as exc:
        return {**base, "status": "rejected", "reason": str(exc), "bindings": [], "proposals": []}
    return {**base, "status": "ok", **accepted}
