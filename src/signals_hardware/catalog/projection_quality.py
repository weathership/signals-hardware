"""Quality of the SDG extensions and coverage of the live projection.

The ontology profile is implemented here. It does not import another project.
The rates are definitional completeness, BFO grounding, realizable-entity use,
definition annotations, and the OntoQA ratios. A later extension degrades
quality when one of those rates falls below the recorded baseline.

The projection counts each applicable hardware field, software requirement,
and software price once:

- vendor: the vendor's own page states the value
- cross_reference: the same part label on another vendor supplies the value
- relationship: a stated class or name relationship supplies the value
- inference: HermiT entails the value
- agent: the value is missing, estimated, or only a range

Workflows that close those gaps come after this baseline.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import rdflib
from rdflib import OWL, RDF, RDFS, URIRef
from rdflib.collection import Collection

_ROOT = Path(__file__).resolve().parents[3]
EXTENSIONS = _ROOT / "components" / "sdg-corpora" / "ontology" / "extensions"
BASELINE_PATH = Path(__file__).with_name("projection_baseline.json")
BFO = "http://purl.obolibrary.org/obo/BFO_"
IAO_DEF = URIRef("http://purl.obolibrary.org/obo/IAO_0000115")
SKOS_DEF = URIRef("http://www.w3.org/2004/02/skos/core#definition")
REALIZABLE_CLASSES = {URIRef(BFO + code) for code in ("0000023", "0000016", "0000034", "0000017")}
REALIZABLE_PROPS = {URIRef(BFO + code) for code in ("0000055", "0000052", "0000053", "0000054")}
# Galaxy height, supply, and DRAM are the class facts HermiT certifies.
INFERENCE_FIELDS = {("tenstorrent", "galaxy-blackhole"): frozenset({"rack_u", "supply_w", "dram_gb"})}
PROCESSOR = ("epyc", "xeon", "processor")
BUCKETS = ("vendor", "cross_reference", "relationship", "inference", "agent")
GUARDED = ("definitional_completeness", "bfo_grounded", "def_annotation_coverage", "realizable_machinery")


def extension_profile(path: Path, namespace: str) -> dict:
    """Aegir's ontology profile for one SDG extension."""
    graph = rdflib.Graph()
    graph.parse(path)
    named = [item for item in set(graph.subjects(RDF.type, OWL.Class)) if isinstance(item, URIRef)]
    domain = [item for item in named if str(item).startswith(namespace)]
    properties = [
        item
        for item in set(graph.subjects(RDF.type, OWL.ObjectProperty))
        if isinstance(item, URIRef) and str(item).startswith(namespace)
    ]
    data_properties = [
        item
        for item in set(graph.subjects(RDF.type, OWL.DatatypeProperty))
        if isinstance(item, URIRef) and str(item).startswith(namespace)
    ]
    defined = {item for item in domain if (item, OWL.equivalentClass, None) in graph}
    parents: dict[URIRef, list[URIRef]] = {}
    for subject, _, obj in graph.triples((None, RDFS.subClassOf, None)):
        if isinstance(subject, URIRef) and isinstance(obj, URIRef):
            parents.setdefault(subject, []).append(obj)
    for subject, _, equivalent in graph.triples((None, OWL.equivalentClass, None)):
        if not isinstance(subject, URIRef):
            continue
        members = graph.value(equivalent, OWL.intersectionOf)
        if members is None:
            continue
        for member in Collection(graph, members):
            if isinstance(member, URIRef):
                parents.setdefault(subject, []).append(member)

    def reaches_bfo(item: URIRef, seen: set[URIRef] | None = None) -> bool:
        seen = seen or set()
        for parent in parents.get(item, []):
            if str(parent).startswith(BFO):
                return True
            if parent not in seen:
                seen.add(parent)
                if reaches_bfo(parent, seen):
                    return True
        return False

    def cycles(item: URIRef, target: URIRef, seen: set[URIRef]) -> bool:
        for parent in parents.get(item, []):
            if parent == target:
                return True
            if parent not in seen:
                seen.add(parent)
                if cycles(parent, target, seen):
                    return True
        return False

    depth_cache: dict[URIRef, int] = {}

    def depth(item: URIRef) -> int:
        if item in depth_cache:
            return depth_cache[item]
        depth_cache[item] = 1
        chain = [parent for parent in parents.get(item, []) if isinstance(parent, URIRef)]
        depth_cache[item] = 1 + max((depth(parent) for parent in chain), default=0)
        return depth_cache[item]

    count = max(1, len(domain))
    subclass = sum(1 for subject, _, _obj in graph.triples((None, RDFS.subClassOf, None)) if isinstance(subject, URIRef))
    some = len(list(graph.subjects(OWL.someValuesFrom, None)))
    only = len(list(graph.subjects(OWL.allValuesFrom, None)))
    card = sum(
        len(list(graph.subjects(prop, None)))
        for prop in (
            OWL.cardinality,
            OWL.minCardinality,
            OWL.maxCardinality,
            OWL.qualifiedCardinality,
            OWL.minQualifiedCardinality,
            OWL.maxQualifiedCardinality,
        )
    )
    on_property = Counter(str(obj) for _, _, obj in graph.triples((None, OWL.onProperty, None)))
    some_value = Counter(str(obj) for _, _, obj in graph.triples((None, OWL.someValuesFrom, None)))
    realizable = sum(hits for iri, hits in on_property.items() if URIRef(iri) in REALIZABLE_PROPS)
    realizable += sum(hits for iri, hits in some_value.items() if URIRef(iri) in REALIZABLE_CLASSES)
    annotated = {
        item
        for item in domain
        if (item, RDFS.comment, None) in graph or (item, IAO_DEF, None) in graph or (item, SKOS_DEF, None) in graph
    }
    grounded = sum(1 for item in domain if reaches_bfo(item))
    orphans = sum(1 for item in domain if not parents.get(item))
    return {
        "path": path.name,
        "namespace": namespace,
        "n_domain_classes": len(domain),
        "n_object_properties": len(properties),
        "n_datatype_properties": len(data_properties),
        "definitional_completeness": round(len(defined) / count, 4),
        "bfo_grounded": round(grounded / count, 4),
        "realizable_machinery": realizable,
        "def_annotation_coverage": round(len(annotated) / count, 4),
        "rr": round(some / max(1, subclass + some), 4),
        "ir": round(subclass / count, 4),
        "ar": round(len(data_properties) / count, 4),
        "aronto": round((some + only + card) / count, 4),
        "dit": max((depth(item) for item in domain), default=0),
        "tm": round(sum(1 for item in domain if len(parents.get(item, [])) > 1) / count, 4),
        "subsumption_cycles": sum(1 for item in domain if cycles(item, item, set())),
        "orphan_rate": round(orphans / count, 4),
        "consistent": _consistent(path.parent / "HERMIT_CERTIFICATE.md") if "hardware" in path.name else None,
    }


def _consistent(certificate: Path) -> bool | None:
    if not certificate.is_file():
        return None
    for line in certificate.read_text(encoding="utf-8").splitlines():
        if "isConsistent" in line:
            return "true" in line.lower()
    return None


def field_provenance(line: dict, key: str, row: dict) -> str:
    """Which of the five coverage buckets a scored field belongs to."""
    status = row.get("status")
    if status == "not_applicable":
        return ""
    if status in {"missing", "estimated"}:
        return "agent"
    if status == "inferred":
        value = row.get("value")
        basis = " ".join(line.get("basis") or []).casefold()
        if key == "cores" and any(token in basis for token in PROCESSOR):
            return "inference"
        if isinstance(value, list):
            return "agent"
        return "relationship"
    certified = INFERENCE_FIELDS.get((line.get("vendor"), str(line.get("sku") or "").lower()), frozenset())
    if key in certified:
        return "inference"
    if row.get("provenance") == "cross_reference":
        return "cross_reference"
    return "vendor"


def projection_coverage(document: dict | None = None) -> dict:
    """Count the live hardware fields and the software requirements."""
    from signals_hardware.catalog.ciq import PRODUCTS
    from signals_hardware.catalog.formal_inventory import build_product
    from signals_hardware.catalog.software_requirements import REQUIREMENTS

    lines = (document or build_product())["lines"]
    counts = Counter({name: 0 for name in BUCKETS})
    for line in lines:
        for key, row in (line.get("fields") or {}).items():
            bucket = field_provenance(line, key, row)
            if bucket:
                counts[bucket] += 1
    for _requirement in REQUIREMENTS:
        counts["vendor"] += 1
    for product in PRODUCTS:
        counts["vendor" if product["slug"] == "stratum" else "agent"] += 1
    total = sum(counts.values())
    return {
        "fields": total,
        "vendor": counts["vendor"],
        "cross_reference": counts["cross_reference"],
        "relationship": counts["relationship"],
        "inference": counts["inference"],
        "agent": counts["agent"],
        "lines": len(lines),
    }


def extensions() -> dict:
    return {
        "hardware": extension_profile(EXTENSIONS / "hardware-socket.owl", "https://signals.zndx.org/sdg/hardware#"),
        "software": extension_profile(EXTENSIONS / "software-platform.owl", "https://signals.zndx.org/sdg#"),
    }


def baseline(document: dict | None = None) -> dict:
    return {"extensions": extensions(), "projection": projection_coverage(document)}


def degraded(current: dict, recorded: dict) -> list[str]:
    """Rates that fell below the recorded extension baseline."""
    losses = []
    for name in ("hardware", "software"):
        now = current.get(name) or {}
        was = recorded.get(name) or {}
        for metric in GUARDED:
            if metric not in was or metric not in now:
                continue
            if float(now[metric]) + 1e-9 < float(was[metric]):
                losses.append(f"{name}.{metric}")
        if was.get("consistent") is True and now.get("consistent") is not True:
            losses.append(f"{name}.consistent")
    return losses


def load_baseline(path: Path | None = None) -> dict:
    return json.loads((path or BASELINE_PATH).read_text(encoding="utf-8"))


def write_baseline(record: dict, path: Path | None = None) -> Path:
    target = path or BASELINE_PATH
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return target
