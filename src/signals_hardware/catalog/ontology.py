"""Manufacturing classes the catalog agent is allowed to bind to.

The list is read from the SDG vocabulary when that file is present, so a
new class under ``MFG`` is offered on the next inspection without a code
change. The fallback is the four classes published with notation 10.
Instances are not listed here. A page may name a new server; the class
it binds to must already be in this set.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

MFG = "https://signals.zndx.org/sdg#MFG"

FALLBACK: tuple[tuple[str, str, str], ...] = (
    (MFG, "Manufacturing and Systems Engineering", "10"),
    (
        "https://signals.zndx.org/sdg#MFG_STRUCTURE",
        "Parts, Assemblies and Bills of Material",
        "10.1",
    ),
    (
        "https://signals.zndx.org/sdg#MFG_INTERFACE",
        "Interfaces, Ports and Connections",
        "10.2",
    ),
    (
        "https://signals.zndx.org/sdg#MFG_REQUIREMENT",
        "Requirements, Constraints and Analysis",
        "10.3",
    ),
    (
        "https://signals.zndx.org/sdg#MFG_PROCESS",
        "Manufacturing Processes and Behaviour",
        "10.4",
    ),
)

_BLOCK = re.compile(r"<(https://signals\.zndx\.org/sdg#[A-Za-z0-9_]+)>")
_LABEL = re.compile(r'skos:prefLabel\s+"([^"]+)"')
_NOTATION = re.compile(r'skos:notation\s+"([^"]+)"')


@dataclass(frozen=True)
class OntologyClass:
    iri: str
    label: str
    notation: str


def classes_from_turtle(text: str) -> tuple[OntologyClass, ...]:
    """Classes that are MFG or narrower than MFG."""
    found: list[OntologyClass] = []
    seen: set[str] = set()
    for block in re.split(r"\n\s*\n", text):
        match = _BLOCK.search(block)
        if match is None:
            continue
        iri = match.group(1)
        is_mfg = iri == MFG
        narrower = f"skos:broader <{MFG}>" in block
        if not (is_mfg or narrower) or iri in seen:
            continue
        label = _LABEL.search(block)
        notation = _NOTATION.search(block)
        if label is None or notation is None:
            continue
        seen.add(iri)
        found.append(OntologyClass(iri, label.group(1), notation.group(1)))
    return tuple(found)


def _vocabulary_path() -> Path | None:
    override = os.environ.get("SDG_CONCEPTS", "").strip()
    candidates = []
    if override:
        candidates.append(Path(override))
    candidates.append(
        Path("/home/rch/local/src/zndx/gaius/external/sdg-corpora/vocabulary/domain-concepts.ttl")
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def classes(text: str | None = None) -> tuple[OntologyClass, ...]:
    if text is None:
        path = _vocabulary_path()
        text = path.read_text(encoding="utf-8") if path else ""
    parsed = classes_from_turtle(text) if text else ()
    if parsed:
        return parsed
    return tuple(OntologyClass(*row) for row in FALLBACK)
