"""Prototype. An ACP session proposes Data Element candidates for every crawled URL.

The session has not been shown to choose elements reliably. A failed check
is not a finished assignment. The agent may work the tasks together or one
at a time. The checker, not the chat transcript, decides whether every URL
has a candidate.
"""

from __future__ import annotations

import json
from pathlib import Path

from signals_hardware.catalog.discover import DiscoveryError

RULES = (
    "Work only inside this directory. Read and write its files. "
    "Each crawled page is already under pages/. "
    "Run python tools/brave_search.py only when that page is not enough to choose a Data Element. "
    "Run python tools/check_candidates.py and rewrite outcome/candidates.json until it prints ok. "
    "Do not invent a Data Element id that is not in elements/catalog.json."
)


def catalog() -> list:
    from signals_hardware.catalog.hardware_class import (
        DEPLOYMENT_ELEMENT,
        SERVER_ELEMENT,
        TENSTORRENT,
    )

    return [TENSTORRENT, SERVER_ELEMENT, DEPLOYMENT_ELEMENT]


def _walk(element):
    yield element
    for field in element.fields:
        if field.element is not None:
            yield from _walk(field.element)


def element_ids() -> set[str]:
    found = set()
    for root in catalog():
        for element in _walk(root):
            found.add(element.id)
    return found


def _describe(element) -> dict:
    slots = []
    for field in element.fields:
        if field.element is not None:
            slots.append({"name": field.name, "element": field.element.id})
        else:
            slots.append({"name": field.name, "term": field.term})
    return {"id": element.id, "owl": element.owl, "slots": slots}


def check_assignments(assignments: object, urls: set[str], ids: set[str]) -> list[str]:
    """Format errors. An empty list means every URL has a known candidate."""
    errors = []
    if not isinstance(assignments, dict):
        return ["outcome must be an object"]
    rows = assignments.get("assignments")
    if not isinstance(rows, list):
        return ["assignments must be a list"]
    seen: set[str] = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"assignment {index} is not an object")
            continue
        url = str(row.get("url") or "").rstrip("/")
        elements = row.get("elements")
        if not url:
            errors.append(f"assignment {index} has no url")
            continue
        seen.add(url)
        if not isinstance(elements, list) or not elements:
            errors.append(f"{url} has no Data Element candidates")
            continue
        for element_id in elements:
            if str(element_id) not in ids:
                errors.append(f"{url} names unknown element {element_id}")
    missing = urls - seen
    for url in sorted(missing):
        errors.append(f"{url} has no Data Element candidates")
    return errors


def prepare_workspace(pages: list[dict], root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "pages").mkdir(exist_ok=True)
    (root / "elements").mkdir(exist_ok=True)
    (root / "outcome").mkdir(exist_ok=True)
    (root / "tools").mkdir(exist_ok=True)
    described = []
    for group in catalog():
        for element in _walk(group):
            described.append(_describe(element))
    (root / "elements" / "catalog.json").write_text(json.dumps(described, indent=2) + "\n")
    index = []
    for page in pages:
        url = str(page.get("url") or "").strip()
        if not url:
            continue
        name = _filename(url)
        (root / "pages" / f"{name}.md").write_text(str(page.get("markdown") or ""))
        index.append(
            {
                "url": url,
                "vendor": page.get("vendor") or "",
                "title": page.get("title") or "",
                "file": f"pages/{name}.md",
            }
        )
    (root / "pages" / "index.json").write_text(json.dumps(index, indent=2) + "\n")
    tasks = [
        {
            "id": "read",
            "objective": (
                "Read pages/index.json and the markdown file for each URL. "
                "You already have the crawled url, vendor, title, and page text. "
                "A slot in a Data Element may itself be a Data Element."
            ),
        },
        {
            "id": "gather",
            "objective": (
                "When a page does not say enough to choose a Data Element, run "
                "python tools/brave_search.py QUERY. Notes land in notes/. "
                "Skip Brave when the crawled page is enough."
            ),
        },
        {
            "id": "propose",
            "objective": (
                "Write outcome/candidates.json. Every URL in the index has one or more element ids "
                "from the catalog. You may assign many URLs together or one URL at a time."
            ),
        },
        {
            "id": "check",
            "objective": "Run python tools/check_candidates.py. When it prints ok, the task group is done. Otherwise rewrite the outcome and check again.",
        },
    ]
    (root / "tasks.json").write_text(json.dumps(tasks, indent=2) + "\n")
    (root / "OBJECTIVE.md").write_text(
        "\n".join(
            [
                "Prototype. This session owns Data Element candidates for every crawled URL.",
                "The assignment is not a finished extraction.",
                "Work the tasks in tasks.json together or in sequence.",
                "The checker is the syntax tool. A chat reply is not the outcome.",
                "Brave is optional. Use it for a URL whose crawled page does not identify the element.",
                "",
            ]
        )
    )
    (root / "outcome" / "candidates.json").write_text('{"assignments": []}\n')
    (root / "notes").mkdir(exist_ok=True)
    (root / "tools" / "check_candidates.py").write_text(_tool_source())
    (root / "tools" / "brave_search.py").write_text(_brave_tool_source())
    return root


def check_workspace(root: Path) -> dict:
    index = json.loads((root / "pages" / "index.json").read_text() or "{}")
    urls = {str(row.get("url") or "").rstrip("/") for row in index if row.get("url")}
    catalog_rows = json.loads((root / "elements" / "catalog.json").read_text() or "[]")
    ids = {str(row.get("id") or "") for row in catalog_rows if row.get("id")}
    try:
        payload = json.loads((root / "outcome" / "candidates.json").read_text() or "")
    except json.JSONDecodeError as exc:
        return {"ok": False, "errors": [f"candidates.json is not JSON ({exc.msg})"], "assignments": []}
    errors = check_assignments(payload, urls, ids)
    rows = payload.get("assignments") if isinstance(payload, dict) else []
    return {"ok": not errors, "errors": errors, "assignments": rows if isinstance(rows, list) else []}


# Peer-owned product. Signals keeps the warehouse; this peer keeps the bytes.
PRODUCT_ID = "zcfg.extraction.de_mapping"
PEER = "zcfg"
CE_TYPE = "dev.signals.dataproduct.updated"


def uuid7() -> str:
    """RFC 9562 UUID version 7. The warehouse refuses any other version."""
    import os
    import time

    unix_ms = int(time.time() * 1000) & 0xFFFFFFFFFFFF
    rand_a = int.from_bytes(os.urandom(2), "big") & 0x0FFF
    rand_b = int.from_bytes(os.urandom(8), "big") & 0x3FFFFFFFFFFFFFFF
    value = (unix_ms << 80) | (0x7 << 76) | (rand_a << 64) | (0b10 << 62) | rand_b
    hexed = f"{value:032x}"
    return f"{hexed[:8]}-{hexed[8:12]}-{hexed[12:16]}-{hexed[16:20]}-{hexed[20:]}"


def as_data_product(document: dict, tx_id: str | None = None, prev_key: str = "") -> dict:
    """One immutable version of the Data Element to URL mapping."""
    tx = tx_id or uuid7()
    data_uri = f"s3://signals-dataproducts/zcfg/de-mapping/{tx}.json"
    body = {key: value for key, value in document.items() if key != "texts"}
    body.update(
        {
            "product_id": PRODUCT_ID,
            "peer": PEER,
            "tx_id": tx,
            "ce_type": CE_TYPE,
            "data_uri": data_uri,
            "flow": "HardwareDiscoveryFlow",
            "step": "candidates",
            "kind": "lineage",
            "title": "Data Element to URL mapping",
            "history": "immutable object per tx_id; Metaflow artifact self.lineage",
            "prev_key": prev_key,
            "hint": {
                "product_id": PRODUCT_ID,
                "peer": PEER,
                "title": "Data Element to URL mapping",
                "kind": "lineage",
                "table_identifier": "",
                "data_uri": data_uri,
                "flow": "HardwareDiscoveryFlow",
                "step": "candidates",
                "agent_focus": (
                    "Which Data Elements were asked of which crawled text, "
                    "and which hardware-socket.owl hash that request used."
                ),
                "history": "immutable object per tx_id on RustFS",
            },
        }
    )
    body["texts"] = document.get("texts") or {}
    return body


def mapping_lineage(pages: list[dict], assignment: dict | None, jobs: list[dict] | None = None) -> dict:
    """Which text, which elements, which ontology. A later run can compare this."""
    import hashlib

    from signals_hardware.catalog.hardware_class import leaves

    rows = []
    if isinstance(assignment, dict):
        rows = assignment.get("assignments") or []
    by_url = {
        str(row.get("url") or "").rstrip("/"): row
        for row in rows
        if isinstance(row, dict)
    }
    by_id = {}
    for group in catalog():
        for element in _walk(group):
            by_id[element.id] = element
    mappings = []
    texts: dict[str, str] = {}
    for page in pages:
        url = str(page.get("url") or "").strip()
        if not url:
            continue
        text = str(page.get("markdown") or "")
        digest = hashlib.sha256(text.encode()).hexdigest()
        texts[digest] = text
        chosen = [str(item) for item in (by_url.get(url.rstrip("/")) or {}).get("elements") or []]
        slots = []
        for element_id in chosen:
            element = by_id.get(element_id)
            if element is None:
                continue
            for field in leaves(element):
                slots.append({"element": element_id, "name": field.name, "term": field.term})
        mappings.append(
            {
                "url": url,
                "vendor": page.get("vendor") or "",
                "title": page.get("title") or "",
                "text_sha256": digest,
                "elements": chosen,
                "slots": slots,
            }
        )
    return {
        "prototype": True,
        "ontology": _ontology_identity(),
        "elements": [_describe(element) for element in by_id.values()],
        "crawls": [
            {"vendor": job.get("vendor"), "job": job.get("job"), "status": job.get("status")}
            for job in jobs or []
            if isinstance(job, dict)
        ],
        "mappings": mappings,
        "texts": texts,
    }


def publish_lineage(document: dict, store, when=None, tx_id: str | None = None) -> dict:
    """Write one version of zcfg.extraction.de_mapping and the crawled texts."""
    del when
    prior = [key for key in store.list("de-mapping/") if key.endswith(".json")]
    product = as_data_product(document, tx_id=tx_id, prev_key=prior[-1] if prior else "")
    body = {key: value for key, value in product.items() if key != "texts"}
    rel = f"de-mapping/{product['tx_id']}.json"
    store.put(rel, (json.dumps(body, indent=2) + "\n").encode(), "application/json")
    for digest, text in (product.get("texts") or {}).items():
        store.put(f"de-text/{digest}.md", str(text).encode(), "text/markdown; charset=utf-8")
    return {
        "status": "ok",
        "product_id": PRODUCT_ID,
        "tx_id": product["tx_id"],
        "key": rel,
        "data_uri": product["data_uri"],
        "texts": len(product.get("texts") or {}),
    }


def _ontology_identity() -> dict:
    import hashlib
    import subprocess

    from signals_hardware.catalog.socket_inference import MODULE

    raw = MODULE.read_bytes()
    git = ""
    try:
        git = subprocess.check_output(
            ["git", "-C", str(MODULE.parents[2]), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        git = ""
    return {
        "module": "components/sdg-corpora/ontology/extensions/hardware-socket.owl",
        "sha256": hashlib.sha256(raw).hexdigest(),
        "sdg_git": git,
    }


DECISION_PROCESS = "https://signals.zndx.org/sdg#DecisionMakingProcess"
DECISION_ACTION = "https://signals.zndx.org/sdg#DecisionAction"


def session_decisions(root: Path) -> list[dict]:
    """Brave searches and Data Element assignments the session wrote down."""
    try:
        payload = json.loads((root / "outcome" / "candidates.json").read_text() or "{}")
    except json.JSONDecodeError:
        payload = {}
    catalog_rows = []
    catalog_path = root / "elements" / "catalog.json"
    if catalog_path.is_file():
        try:
            catalog_rows = json.loads(catalog_path.read_text() or "[]")
        except json.JSONDecodeError:
            catalog_rows = []
    by_id = {str(row.get("id") or ""): row for row in catalog_rows if isinstance(row, dict)}
    decisions = [
        {
            "local_id": "session",
            "category": DECISION_PROCESS,
            "scenario": "Assign a Data Element candidate to every crawled URL.",
            "reasoning": "The checker is the authority for a complete assignment.",
            "outcome": "opened",
            "confidence": 1.0,
            "caused_by": "",
            "relationship": "",
            "entities": [],
        }
    ]
    by_url: dict[str, str] = {}
    for index, row in enumerate(payload.get("assignments") or []):
        if not isinstance(row, dict):
            continue
        url = str(row.get("url") or "").rstrip("/")
        elements = [str(item) for item in row.get("elements") or []]
        iris = [str((by_id.get(element_id) or {}).get("owl") or "") for element_id in elements]
        iris = [item for item in iris if item]
        local = f"map-{index}"
        if url:
            by_url.setdefault(url, local)
        decisions.append(
            {
                "local_id": local,
                "category": DECISION_ACTION,
                "scenario": url,
                "reasoning": "The session assigned these Data Elements to the crawled text.",
                "outcome": ",".join(elements),
                "confidence": 1.0,
                "caused_by": "session",
                "relationship": "CAUSED",
                "entities": iris,
            }
        )
    notes = root / "notes"
    if notes.is_dir():
        for path in sorted(notes.glob("brave-*.json")):
            try:
                note = json.loads(path.read_text() or "{}")
            except json.JSONDecodeError:
                continue
            url = str(note.get("url") or "").rstrip("/")
            titles = [
                str(item.get("title") or "")
                for item in note.get("results") or []
                if isinstance(item, dict)
            ]
            decisions.append(
                {
                    "local_id": f"brave-{path.stem}",
                    "category": DECISION_ACTION,
                    "scenario": str(note.get("query") or ""),
                    "reasoning": (
                        "The session searched Brave because the crawled page was not enough "
                        "to choose a Data Element."
                    ),
                    "outcome": "; ".join(title for title in titles if title),
                    "confidence": 1.0,
                    "caused_by": by_url.get(url, "session"),
                    "relationship": "CAUSED",
                    "entities": [],
                }
            )
    return decisions


def assign_candidates(pages: list[dict], *, complete=None, root: Path | None = None) -> dict:
    """One session. The checker must accept a candidate for every URL."""
    import tempfile

    owned = root is None
    workspace = root or Path(tempfile.mkdtemp(prefix="signals-hardware-elements-"))
    prepare_workspace(pages, workspace)
    urls = [
        str(page.get("url") or "").rstrip("/")
        for page in pages
        if str(page.get("url") or "").strip()
    ]
    if not urls:
        return {"ok": True, "assignments": [], "workspace": str(workspace)}
    prompt = (workspace / "OBJECTIVE.md").read_text() + "\n" + (workspace / "tasks.json").read_text()
    if complete is None:
        from signals_hardware.catalog.acp import complete_with_harness

        complete_with_harness(
            prompt,
            cwd=str(workspace),
            filesystem=True,
            rules=RULES,
        )
    else:
        complete(prompt, workspace)
    report = check_workspace(workspace)
    report["workspace"] = str(workspace)
    report["decisions"] = session_decisions(workspace)
    if not report["ok"]:
        raise DiscoveryError(
            "Prototype. Data Element candidates are incomplete: " + "; ".join(report["errors"])
        )
    if owned:
        pass
    return report


def _filename(url: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "-" for ch in url).strip("-")
    return cleaned[:180] or "page"


def brave_search(query: str, *, limit: int = 5, fetch=None) -> dict:
    """Web results for one query. The token stays in the environment."""
    import os
    import urllib.parse
    import urllib.request

    text = " ".join(str(query or "").split())
    if not text:
        return {"ok": False, "error": "query is empty", "results": []}
    key = os.environ.get("BRAVE_SEARCH_API_KEY", "").strip()
    if not key:
        return {"ok": False, "error": "BRAVE_SEARCH_API_KEY is unset", "results": []}
    count = max(1, min(int(limit), 10))
    target = "https://api.search.brave.com/res/v1/web/search?" + urllib.parse.urlencode(
        {"q": text, "count": count}
    )
    if fetch is None:
        request = urllib.request.Request(
            target,
            headers={
                "Accept": "application/json",
                "X-Subscription-Token": key,
                "User-Agent": "signals-hardware",
            },
        )

        def fetch(url, headers):  # noqa: ARG001
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.loads(response.read().decode() or "{}")

    try:
        payload = fetch(target, {"X-Subscription-Token": key})
    except Exception as exc:
        return {"ok": False, "error": exc.__class__.__name__, "results": []}
    rows = ((payload or {}).get("web") or {}).get("results") or []
    results = []
    for row in rows[:count]:
        if not isinstance(row, dict):
            continue
        results.append(
            {
                "title": str(row.get("title") or ""),
                "url": str(row.get("url") or ""),
                "description": str(row.get("description") or ""),
            }
        )
    return {"ok": True, "query": text, "results": results}


def _brave_tool_source() -> str:
    src = Path(__file__).resolve().parents[2]
    return f"""import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, {str(src)!r})
from signals_hardware.catalog.element_candidates import brave_search

args = sys.argv[1:]
page = ""
if args[:1] == ["--url"] and len(args) >= 2:
    page = args[1]
    args = args[2:]
query = " ".join(args).strip()
report = brave_search(query)
if page:
    report["url"] = page
notes = root / "notes"
notes.mkdir(exist_ok=True)
name = "".join(ch.lower() if ch.isalnum() else "-" for ch in query).strip("-")[:80] or "query"
(notes / f"brave-{{name}}.json").write_text(json.dumps(report, indent=2) + "\\n")
if not report.get("ok"):
    print(report.get("error") or "brave search failed")
    raise SystemExit(1)
for row in report["results"]:
    print(row["title"])
    print(row["url"])
"""


def _tool_source() -> str:
    src = Path(__file__).resolve().parents[2]
    return f"""import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, {str(src)!r})
from signals_hardware.catalog.element_candidates import check_workspace

report = check_workspace(root)
if report["ok"]:
    print("ok")
else:
    for error in report["errors"]:
        print(error)
    raise SystemExit(1)
"""
