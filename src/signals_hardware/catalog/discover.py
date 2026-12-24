"""Survey vendor sites with the Cloudflare Browser Run /crawl endpoint.

The crawl is the primary read. ACP runs when a record is unexpected, and
again when a product page does not publish the physical specs a
configuration option needs. Those fills are estimates, not published facts.
MassedCompute is an API inventory and is not one of these seeds. The formal
inventory records each chassis field as published, estimated, or missing.
Every product this survey records is hidden. A SKU a profile role already
assigns is left unchanged so an offered system is not concealed.

The API token is CLOUDFLARE_BROWSER_USE, injected by secretspec. This
module does not log the token or the account id.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from signals_hardware.catalog.acp import AcpError
from signals_hardware.catalog.cerebras import CHIP_URL, SYSTEM_URL
from signals_hardware.catalog.extensions import GALAXY_URL
from signals_hardware.catalog.lattice_bill import slug
from signals_hardware.catalog.profiles import LIQID_URL
from signals_hardware.catalog.vendor_gather import ICC_COLLECTION

RSL_HOME = "https://www.rollingstock.net/"
RSL_PAGES = (
    RSL_HOME,
    "https://www.rollingstock.net/products/rsru/",
    "https://www.rollingstock.net/products/onsite/",
)

API = "https://api.cloudflare.com/client/v4"
PAGE_LIMIT = 25
DEPTH = 2
POLL_SECONDS = 5
# A crawl that is still running has not failed. 60 attempts was five minutes.
POLL_ATTEMPTS = 360
# The finished record set is larger than a status poll.
RESULT_TIMEOUT = 600

# Web catalogs. MassedCompute is an API inventory, not a crawl target.
SEEDS = (
    {
        "vendor": "colfax",
        "url": "https://www.colfax-intl.com/ServerList",
        "include": [
            "https://www.colfax-intl.com/ServerList",
            "https://www.colfax-intl.com/Servers/**",
            "https://www.colfax-intl.com/servers/**",
        ],
    },
    {
        "vendor": "icc",
        "url": ICC_COLLECTION,
        "include": ["https://www.icc-usa.com/products/**", "https://www.icc-usa.com/collections/**"],
    },
    {
        "vendor": "liqid",
        "url": LIQID_URL,
        "include": ["https://www.liqid.com/products/**"],
    },
    {
        "vendor": "tenstorrent",
        "url": GALAXY_URL,
        "include": [GALAXY_URL],
    },
    {
        "vendor": "rsl",
        "url": RSL_HOME,
        "include": list(RSL_PAGES),
    },
    {
        "vendor": "cerebras",
        "url": CHIP_URL,
        "include": [CHIP_URL, SYSTEM_URL, "https://www.cerebras.ai/product-chip"],
    },
)


class DiscoveryError(RuntimeError):
    """The crawl or the unexpected-content session did not finish."""


def browser_token() -> str:
    token = (os.environ.get("CLOUDFLARE_BROWSER_USE") or "").strip()
    if not token:
        raise DiscoveryError("CLOUDFLARE_BROWSER_USE is unset")
    return token


def crawl_request(seed: dict, *, limit: int = PAGE_LIMIT) -> dict:
    """Body for POST /accounts/{account}/browser-run/crawl."""
    return {
        "url": seed["url"],
        "limit": limit,
        "depth": DEPTH,
        "formats": ["markdown"],
        "render": True,
        "crawlPurposes": ["search"],
        "contentUse": "reference",
        "rejectResourceTypes": ["image", "media", "font"],
        "options": {
            "includeExternalLinks": False,
            "includeSubdomains": False,
            "includePatterns": list(seed["include"]),
        },
    }


def unexpected(record: dict) -> bool:
    """A fetched record the crawl did not finish as a titled page.

    ``skipped`` is a link the crawler did not open. It has no content to read.
    """
    status = str(record.get("status") or "")
    outcome = record.get("outcome")
    if status == "skipped":
        return False
    if status in {"errored", "cancelled", "disallowed"}:
        return True
    if outcome not in (None, "success"):
        return True
    title = ((record.get("metadata") or {}).get("title") or "").strip()
    markdown = (record.get("markdown") or "").strip()
    return not title and not markdown


def products_from_records(
    vendor: str, records: list[dict], complete, extract=None, assignment=None
) -> tuple[list[dict], list[dict]]:
    """Hidden products. complete names an unexpected record, then estimates gaps.

    Tenstorrent is not read by a pattern. extract returns spans the model
    quoted, and only a span that is on the page is kept.
    """
    found = []
    notes = []
    for record in records:
        if vendor == "cerebras":
            product = _cerebras_product(record)
            if product:
                found.append(product)
            continue
        if vendor == "tenstorrent":
            product = _tenstorrent_product(record, extract, assignment)
            if product:
                found.append(product)
            continue
        if vendor == "rsl":
            found.extend(_rsl_products(record, extract, assignment))
            continue
        if str(record.get("status") or "") == "skipped":
            continue
        if unexpected(record):
            product, note = _from_agent(vendor, record, complete)
            notes.append(note)
        else:
            product = _from_record(vendor, record)
        if not product:
            continue
        product = _with_estimates(vendor, record, product, complete)
        found.append(product)
    return found, notes


def survey(
    post,
    get,
    complete,
    sleep=time.sleep,
    vendors: set[str] | None = None,
    extract=None,
    mediate=None,
) -> dict:
    """Crawl each seed and return a hidden manifest. post and get hide the token.

    When mediate is set, it runs after every crawl and before extraction.
    It must return an assignment whose candidates the checker already accepted.
    """
    lines = []
    notes = []
    jobs = []
    stopped = ""
    collected = []
    page_map: dict[str, dict] = {}
    for seed in SEEDS:
        if vendors is not None and seed["vendor"] not in vendors:
            continue
        body = crawl_request(seed)
        try:
            started = post("/browser-run/crawl", body)
        except DiscoveryError as exc:
            if "429" not in str(exc):
                raise DiscoveryError(f"{seed['vendor']}: {exc}") from exc
            stopped = f"{seed['vendor']}: {exc}"
            break
        job = str(started.get("result") or "")
        if not job:
            raise DiscoveryError(f"{seed['vendor']} crawl did not return a job id")
        try:
            result = _wait(get, job, sleep)
        except DiscoveryError as exc:
            if "429" not in str(exc):
                raise DiscoveryError(f"{seed['vendor']}: {exc}") from exc
            stopped = f"{seed['vendor']}: {exc}"
            break
        records = list(result.get("records") or [])
        _remember_pages(seed["vendor"], records, page_map)
        collected.append((seed["vendor"], records))
        jobs.append(
            {"vendor": seed["vendor"], "job": job, "status": result.get("status"), "records": len(records)}
        )
    pages = list(page_map.values())
    assignment = mediate(pages) if mediate is not None else None
    lineage = None
    if assignment is not None:
        from signals_hardware.catalog.element_candidates import mapping_lineage

        lineage = mapping_lineage(pages, assignment, jobs)
    for vendor, records in collected:
        products, extra = products_from_records(
            vendor, records, complete, extract, assignment=assignment
        )
        for row in products:
            row["hidden"] = True
            row["assigned"] = False
        lines.extend(products)
        notes.extend(extra)
    return {
        "lines": lines,
        "notes": notes,
        "jobs": jobs,
        "stopped": stopped,
        "pages": [_public_page(page) for page in pages],
        "assignment": assignment,
        "lineage": lineage,
    }


def _remember_pages(vendor: str, records: list[dict], pages: dict[str, dict]) -> None:
    for record in records:
        url = str((record.get("metadata") or {}).get("url") or record.get("url") or "").strip()
        if not url:
            continue
        key = url.rstrip("/")
        markdown = str(record.get("markdown") or "")
        current = pages.get(key)
        if current is not None and len(markdown) <= len(current["markdown"]):
            continue
        pages[key] = {
            "vendor": vendor,
            "url": url,
            "title": str((record.get("metadata") or {}).get("title") or ""),
            "markdown": markdown,
        }


def _public_page(page: dict) -> dict:
    return {"vendor": page.get("vendor") or "", "url": page.get("url") or "", "title": page.get("title") or ""}


def store_manifest(store, manifest: dict) -> int:
    """Persist discovered products as hidden. Offered role SKUs stay as they are."""
    from signals_hardware.catalog.inventory import role_assignments

    offered = role_assignments()
    stored = 0
    for line in manifest.get("lines") or []:
        if (line["vendor"], line["sku"]) in offered:
            continue
        store.remember_assignment(line["entity_id"], False, True)
        if line.get("envelope"):
            store.remember_envelope(line["entity_id"], line["envelope"])
        stored += 1
    return stored


def live_survey(complete=None, vendors: set[str] | None = None, mediate=None) -> dict:
    """Crawl with CLOUDFLARE_BROWSER_USE. ACP names unexpected records and estimates gaps."""
    from signals_hardware.catalog.acp import complete_with_harness

    token = browser_token()
    account = _account(token)
    call = complete or complete_with_harness

    def post(path: str, payload: dict) -> dict:
        body = _request("POST", f"{API}/accounts/{account}{path}", token, payload)
        if not body.get("success", True):
            raise DiscoveryError("Cloudflare crawl was rejected")
        return body

    def get(path: str) -> dict:
        # The status poll is small. The finished crawl is the full record set.
        timeout = 30 if "limit=1" in path else RESULT_TIMEOUT
        body = _request("GET", f"{API}/accounts/{account}{path}", token, None, timeout=timeout)
        return body.get("result") or body

    def extract(text: str, fields: dict | None = None) -> dict:
        from signals_hardware.catalog.software_features import clairic_extract

        # No Data Element for this text means there is nothing to ask.
        if not fields:
            return {"windows": 0, "confirmed": {}}
        return clairic_extract(text, fields=fields)

    return survey(post, get, call, vendors=vendors, extract=extract, mediate=mediate)


def _wait(get, job: str, sleep) -> dict:
    """Poll a crawl. One stalled status read is not a failed survey."""
    last_status = "unread"
    for _ in range(POLL_ATTEMPTS):
        try:
            result = get(f"/browser-run/crawl/{job}?limit=1")
        except DiscoveryError as exc:
            if not _stalled(exc):
                raise
            sleep(POLL_SECONDS)
            continue
        status = str(result.get("status") or "")
        last_status = status or last_status
        if status and status != "running":
            if status != "completed":
                raise DiscoveryError(f"crawl {job} finished as {status}")
            return _completed(get, job, sleep)
        sleep(POLL_SECONDS)
    raise DiscoveryError(f"crawl {job} did not finish (last status {last_status})")


def _completed(get, job: str, sleep) -> dict:
    last = None
    for _ in range(3):
        try:
            return get(f"/browser-run/crawl/{job}")
        except DiscoveryError as exc:
            if not _stalled(exc):
                raise
            last = exc
            sleep(POLL_SECONDS)
    raise DiscoveryError("Cloudflare crawl request timed out") from last


def _stalled(exc: DiscoveryError) -> bool:
    return "timed out" in str(exc)


def data_element_for(url: str):
    """The Data Element for this text target. Another page is not this request."""
    from signals_hardware.catalog.extensions import GALAXY_URL
    from signals_hardware.catalog.hardware_class import (
        DEPLOYMENT_ELEMENT,
        SERVER_ELEMENT,
        TENSTORRENT,
    )
    from signals_hardware.catalog.vendor_gather import COLFAX_PRODUCTS, ICC_CPU_URLS, ICC_COLLECTION

    key = str(url or "").rstrip("/")
    if key in {GALAXY_URL.rstrip("/"), "https://tenstorrent.com/hardware/tt-loudbox"}:
        return TENSTORRENT
    if key in {
        RSL_HOME.rstrip("/"),
        "https://www.rollingstock.net/products/rsru",
        "https://www.rollingstock.net/products/onsite",
    }:
        return DEPLOYMENT_ELEMENT
    server_urls = {item.rstrip("/") for item in (ICC_COLLECTION, *ICC_CPU_URLS)}
    server_urls.update(page.rstrip("/") for _sku, page in COLFAX_PRODUCTS)
    if key in server_urls:
        return SERVER_ELEMENT
    return None


def _ask(extract, text: str, fields: dict) -> dict:
    try:
        return extract(text, fields)
    except TypeError:
        return extract(text)


def _confirmed_for(url: str, text: str, extract, assignment) -> dict:
    """Ask each candidate element in order. With no assignment, use the URL table."""
    from signals_hardware.catalog.hardware_class import element_fields

    groups = []
    rows = []
    if isinstance(assignment, dict):
        rows = assignment.get("assignments") or []
    chosen = []
    for row in rows:
        if str(row.get("url") or "").rstrip("/") == url.rstrip("/"):
            chosen = [str(item) for item in row.get("elements") or []]
            break
    if chosen:
        from signals_hardware.catalog.element_candidates import _walk, catalog

        by_id = {}
        for group in catalog():
            for element in _walk(group):
                by_id[element.id] = element
        for element_id in chosen:
            element = by_id.get(element_id)
            if element is not None:
                groups.append(element_fields(element))
    else:
        element = data_element_for(url)
        if element is not None:
            groups.append(element_fields(element))
    merged: dict[str, list] = {}
    for fields in groups:
        result = _ask(extract, text, fields)
        confirmed = result.get("confirmed") if isinstance(result, dict) else {}
        for name, spans in (confirmed or {}).items():
            bucket = merged.setdefault(name, [])
            for span in spans or []:
                if span and span not in bucket:
                    bucket.append(span)
    return merged


def _rsl_products(record: dict, extract, assignment=None) -> list[dict]:
    """Hosted and Onsite. The request is the Data Element for this page."""
    url = str((record.get("metadata") or {}).get("url") or record.get("url") or "").rstrip("/") + "/"
    allowed = {item.rstrip("/") + "/" for item in RSL_PAGES}
    if url not in allowed:
        return []
    if str(record.get("status") or "") in {"skipped", "disallowed"}:
        return []
    text = " ".join(
        [
            str((record.get("metadata") or {}).get("title") or ""),
            str(record.get("markdown") or ""),
        ]
    ).strip()
    if not text or extract is None:
        return []
    quotes = _confirmed_for(url, text, extract, assignment)
    if not quotes:
        return []
    pages = {
        "hosted": ("hosted", "Hosted"),
        "onsite": ("onsite", "Onsite"),
    }
    found = []
    for key, (sku, name) in pages.items():
        spans = [item for item in (quotes.get(key) or []) if item]
        if not spans:
            continue
        line = _line("rsl", sku, name, url.rstrip("/"))
        line["known"] = f"Quoted from the Rolling Stock page. {key}: {', '.join(spans)}"
        line["quotes"] = {key: spans}
        found.append(line)
    return found


def _tenstorrent_product(record: dict, extract, assignment=None) -> dict | None:
    """One Galaxy page. A quote that is not on the page is not a fact."""
    url = str((record.get("metadata") or {}).get("url") or record.get("url") or "")
    if url.rstrip("/") != GALAXY_URL.rstrip("/"):
        return None
    if str(record.get("status") or "") in {"skipped", "disallowed"}:
        return None
    text = " ".join(
        [
            str((record.get("metadata") or {}).get("title") or ""),
            str(record.get("markdown") or ""),
        ]
    ).strip()
    if not text or extract is None:
        return None
    quotes = _confirmed_for(url, text, extract, assignment)
    if not quotes:
        return None
    kept = {name: [item for item in values if item] for name, values in quotes.items() if values}
    if not kept:
        return None
    line = _line("tenstorrent", "galaxy-blackhole", "Tenstorrent Galaxy", url or GALAXY_URL)
    line["known"] = "Quoted from the Galaxy page. " + " ".join(
        f"{name}: {', '.join(values)}" for name, values in kept.items()
    )
    line["quotes"] = kept
    return line


def _cerebras_product(record: dict) -> dict | None:
    """A CS-3 system record. Blog posts and chip-only pages are not products."""
    from signals_hardware.catalog.cerebras import parse_record

    parsed = parse_record(record)
    if not parsed:
        return None
    line = _line("cerebras", "CS-3", "CS-3", parsed["source"])
    line["envelope"] = parsed["envelope"]
    line["known"] = parsed["known"]
    return line


def _from_record(vendor: str, record: dict) -> dict | None:
    url = str((record.get("metadata") or {}).get("url") or record.get("url") or "")
    title = str((record.get("metadata") or {}).get("title") or "").strip()
    sku = _sku(url)
    if not sku or not title:
        return None
    line = _line(vendor, sku, title, url)
    from signals_hardware.catalog.power_envelope import parse_envelope

    text = " ".join([title, str(record.get("markdown") or "")])
    found = parse_envelope(text)
    from signals_hardware.catalog.formal_inventory import cpu_phrases

    named = cpu_phrases(text)
    if named:
        found = dict(found)
        found["cpus"] = named
    if found:
        line["envelope"] = found
    return line


def _with_estimates(vendor: str, record: dict, product: dict, complete) -> dict:
    """Ask ACP for the physical specs the page did not print."""
    from signals_hardware.catalog.power_envelope import accept_estimates, estimate_prompt, gaps

    facts = dict(product.get("envelope") or {})
    missing = gaps(facts)
    if not missing or complete is None:
        product["envelope"] = facts
        return product
    text = " ".join(
        [
            str((record.get("metadata") or {}).get("title") or ""),
            str(record.get("markdown") or ""),
        ]
    )
    try:
        raw = complete(estimate_prompt(vendor, product.get("sku") or "", text, missing))
    except (AcpError, OSError):
        product["envelope"] = facts
        return product
    try:
        parsed = _json_object(raw)
    except DiscoveryError:
        product["envelope"] = facts
        return product
    estimates = accept_estimates(parsed)
    if estimates:
        facts["estimates"] = estimates
    product["envelope"] = facts
    return product


def _from_agent(vendor: str, record: dict, complete) -> tuple[dict | None, dict]:
    url = str(record.get("url") or "")
    prompt = (
        "A vendor crawl record was unexpected. Decide whether it names a hardware product. "
        "Reply with one JSON object: {\"offer\": false} or "
        "{\"offer\": true, \"name\": \"...\", \"sku\": \"...\"}. "
        "The sku and name must already appear in the record. Do not invent a price, a wattage, or a core count.\n\n"
        + json.dumps(
            {
                "url": url,
                "status": record.get("status"),
                "outcome": record.get("outcome"),
                "title": (record.get("metadata") or {}).get("title"),
                "markdown": (record.get("markdown") or "")[:1500],
            }
        )
    )
    try:
        raw = complete(prompt)
    except (AcpError, OSError) as exc:
        raise DiscoveryError("ACP did not answer an unexpected crawl record") from exc
    parsed = _json_object(raw)
    note = {"url": url, "offer": bool(parsed.get("offer"))}
    if not parsed.get("offer"):
        return None, note
    name = str(parsed.get("name") or "").strip()
    sku = str(parsed.get("sku") or "").strip()
    text = json.dumps(record)
    if not name or not sku or name not in text or sku not in text:
        note["offer"] = False
        return None, note
    return _line(vendor, sku, name, url), note


def _line(vendor: str, sku: str, name: str, url: str) -> dict:
    return {
        "entity_id": f"signals-hardware:{vendor}:{slug(sku)}",
        "vendor": vendor,
        "sku": sku,
        "name": name,
        "hidden": True,
        "assigned": False,
        "source": url,
        "known": "Discovered by the vendor crawl. Hidden until we choose to offer it.",
    }


def _sku(url: str) -> str:
    path = urlparse(url).path.rstrip("/")
    if not path:
        return ""
    leaf = path.split("/")[-1]
    if leaf.lower().endswith(".aspx"):
        leaf = leaf[:-5]
    return leaf


def _json_object(raw: str) -> dict:
    from signals_hardware.catalog.agent_segment import parse_object

    try:
        return parse_object(raw)
    except ValueError as exc:
        raise DiscoveryError("ACP reply was not JSON") from exc


def _account(token: str) -> str:
    explicit = (os.environ.get("CLOUDFLARE_ACCOUNT_ID") or os.environ.get("ZCFG_ACCOUNT_ID") or "").strip()
    if explicit:
        return explicit
    body = _request("GET", f"{API}/accounts", token, None)
    accounts = body.get("result") or []
    if not accounts:
        raise DiscoveryError("Cloudflare token listed no accounts")
    return str(accounts[0].get("id") or "")


def _request(method: str, url: str, token: str, payload: dict | None, timeout: int = 60) -> dict:
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        # The status code is enough. The chained URL would include the account id.
        raise DiscoveryError(f"Cloudflare crawl {method} returned {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        raise DiscoveryError("Cloudflare crawl request timed out") from None


