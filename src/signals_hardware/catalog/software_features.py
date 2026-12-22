"""Crawl the software product surface and extract only quoted features.

Cloudflare Browser Run reads the pages. The agent proposes a feature only
with a quote. The quote must appear in the crawled text, or the feature is
dropped. The phone worker never starts this crawl.
"""

from __future__ import annotations

import json

from signals_hardware.catalog.discover import (
    DiscoveryError,
    browser_token,
    crawl_request,
    unexpected,
)

SOFTWARE = "https://signals.zndx.org/sdg/software#"


def clairic_fields() -> dict:
    """Clairic fields. Each field is an SDG class. The spans are the individuals the page names."""
    return {
        "supported_offerings": {
            "type": "list",
            "items": "text",
            "instructions": "Each supported product or engine the page names.",
            "class": SOFTWARE + "SupportedOffering",
        },
        "upstream_projects": {
            "type": "list",
            "items": "text",
            "instructions": "Each upstream open-source project the page names. Do not invent a difference from the supported offering.",
            "class": SOFTWARE + "UpstreamProject",
        },
        "capabilities": {
            "type": "list",
            "items": "text",
            "instructions": "Each capability the page states for the supported offering.",
            "class": SOFTWARE + "Capability",
        },
        "feature_drift": {
            "type": "list",
            "items": "text",
            "instructions": "Each difference the page states between the supported offering and the upstream project. Return nothing when the page does not state a difference.",
            "class": SOFTWARE + "FeatureDrift",
        },
    }


SEEDS: tuple[dict, ...] = (
    {
        "product": "awc",
        "url": "https://www.cloudera.com/products/open-data-lakehouse/data-warehouse.html",
        "include": ["https://www.cloudera.com/products/open-data-lakehouse/**"],
    },
    {
        "product": "awc",
        "url": "https://docs.cloudera.com/mistral-ai-suite/2.0/mai-awc-overview/topics/mistral-ai-suite-requirements.html",
        "include": ["https://docs.cloudera.com/mistral-ai-suite/**"],
    },
    {
        "product": "base",
        "url": "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-impala.html",
        "include": ["https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/**"],
    },
    {
        "product": "apptainer",
        "url": "https://ciq.com/products/apptainer-pro",
        "include": ["https://ciq.com/products/apptainer-pro"],
    },
)


def _sentences(pages: list[dict]) -> list[dict]:
    import re

    rows = []
    for page in pages:
        for sentence in re.split(r"(?<=[.!?])\s+", page["markdown"]):
            text = " ".join(sentence.split())
            if len(text) < 40:
                continue
            rows.append({"n": len(rows) + 1, "text": text[:300], "url": page["url"]})
            if len(rows) >= 40:
                return rows
    return rows


def instruction(product: str, sentences: list[dict]) -> str:
    return "\n".join(
        [
            "Choose the sentences that name a product capability.",
            "A capability is an engine, a model, a pipeline, or a workload the sentence states.",
            "Use only the sentence numbers below. Do not add a sentence.",
            "Do not choose a sentence that is only a core count or a memory size.",
            "Reply with one JSON object of the form",
            '{"features":[{"label":"","n":1}]}',
            f"Product: {product}",
            "Sentences:",
            json.dumps(sentences),
        ]
    )


def _pages(records: list[dict]) -> list[dict]:
    pages = []
    for record in records:
        if str(record.get("status") or "") == "skipped" or unexpected(record):
            continue
        markdown = " ".join(str(record.get("markdown") or "").split())
        if not markdown:
            continue
        pages.append({"url": str(record.get("url") or ""), "markdown": markdown[:8000]})
    return pages


def accept(product: str, payload: dict, sentences: list[dict]) -> list[dict]:
    """Keep a feature only when its sentence number was on the crawled page."""
    by_number = {row["n"]: row for row in sentences}
    kept = []
    seen = set()
    for row in payload.get("features") or []:
        if not isinstance(row, dict):
            continue
        try:
            number = int(row.get("n"))
        except (TypeError, ValueError):
            continue
        sentence = by_number.get(number)
        label = " ".join(str(row.get("label") or "").split())
        if sentence is None or not label:
            continue
        key = label.lower()
        if key in seen:
            continue
        seen.add(key)
        kept.append(
            {
                "id": key.replace(" ", "-")[:48],
                "label": label[:80],
                "detail": sentence["text"],
                "url": sentence["url"],
                "status": "published",
            }
        )
    return kept


def _features_payload(text: str) -> dict:
    decoder = json.JSONDecoder()
    source = text or ""
    for index, char in enumerate(source):
        if char != "{":
            continue
        try:
            payload, _end = decoder.raw_decode(source[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict) and "features" in payload:
            return payload
    return {"features": []}


def _ranked(records: list[dict], seed_url: str) -> list[dict]:
    pages = _pages(records)
    words = ("trino", "spark", "mistral", "iceberg", "impala", "apptainer", "gpu")

    def score(page: dict) -> tuple:
        text = page["markdown"].lower()
        hits = sum(text.count(word) for word in words)
        if page["url"] == seed_url:
            hits += 100
        return -hits

    pages.sort(key=score)
    chosen = pages[:6]
    for page in chosen:
        page["markdown"] = page["markdown"][:4000]
    return chosen


def extract(product: str, records: list[dict], complete, seed_url: str = "") -> list[dict]:
    sentences = _sentences(_ranked(records, seed_url))
    if not sentences:
        return []
    payload = _features_payload(complete(instruction(product, sentences)))
    return accept(product, payload, sentences)


def crawl_seeds(post, get, complete, sleep, seeds: tuple[dict, ...] = SEEDS) -> dict:
    """Crawl each product seed and return quoted features."""
    from signals_hardware.catalog.discover import _wait

    features: dict[str, list[dict]] = {}
    jobs = []
    for seed in seeds:
        started = post("/browser-run/crawl", crawl_request(seed, limit=12))
        job = str(started.get("result") or "")
        if not job:
            raise DiscoveryError(f"{seed['product']} crawl did not return a job id")
        result = _wait(get, job, sleep)
        records = list(result.get("records") or [])
        found = extract(seed["product"], records, complete, seed["url"])
        bucket = features.setdefault(seed["product"], [])
        known = {row["label"].lower() for row in bucket}
        for row in found:
            if row["label"].lower() in known:
                continue
            known.add(row["label"].lower())
            bucket.append(row)
        jobs.append({"product": seed["product"], "job": job, "records": len(records), "features": len(found)})
    return {"capabilities": features, "jobs": jobs}


def live_crawl(complete=None, seeds: tuple[dict, ...] = SEEDS):
    """Crawl with CLOUDFLARE_BROWSER_USE, then extract quoted features."""
    import time

    from signals_hardware.catalog.acp import complete_with_harness
    from signals_hardware.catalog.discover import API, _request

    token = browser_token()
    # Reuse the account lookup inside a one-vendor survey's request path.
    account = _account(token)
    call = complete or complete_with_harness

    def post(path: str, payload: dict) -> dict:
        body = _request("POST", f"{API}/accounts/{account}{path}", token, payload)
        if not body.get("success", True):
            raise DiscoveryError("Cloudflare crawl was rejected")
        return body

    def get(path: str) -> dict:
        timeout = 30 if "limit=1" in path else 180
        body = _request("GET", f"{API}/accounts/{account}{path}", token, None, timeout=timeout)
        return body.get("result") or body

    return crawl_seeds(post, get, call, time.sleep, seeds)


def _account(token: str) -> str:
    from signals_hardware.catalog.discover import API, _request

    body = _request("GET", f"{API}/accounts", token, None)
    accounts = body.get("result") or []
    if not accounts:
        raise DiscoveryError("Cloudflare account was not found")
    return str(accounts[0].get("id") or "")
