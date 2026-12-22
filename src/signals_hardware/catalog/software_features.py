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
        "engines": {
            "type": "list",
            "items": "text",
            "instructions": "Every data engine the page names: a query engine, a SQL engine, or a pipeline engine that reads or transforms data. One span per engine. Include a name that appears only as link text or a heading. Do not stop after the first engine. Do not return a site-search widget, an analytics tag, or a script identifier.",
            "class": SOFTWARE + "DataEngine",
        },
        "upstream_projects": {
            "type": "list",
            "items": "text",
            "instructions": "Every upstream open-source project the page names, one span each, including Apache projects named only in a link or a later section. Do not stop after the first project.",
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


# Current Cloudera Runtime. 7.3.4 was released 1 December 2026. 7.1.9 is the
# earlier release Cloudera named as long-term support.
BASE_RUNTIME = "7.3.4"


def _seed(product: str, url: str) -> dict:
    return {"product": product, "url": url, "include": [url]}


SEEDS: tuple[dict, ...] = (
    _seed("awc", "https://docs.cloudera.com/cloudera-anywhere-cloud/2.0/index.html"),
    _seed("awc", "https://www.cloudera.com/products/anywhere-cloud.html"),
    _seed("awc", "https://www.cloudera.com/products/pricing/anywhere-cloud-service-rates.html"),
    _seed("awc", "https://www.cloudera.com/products/open-data-lakehouse/data-warehouse.html"),
    _seed("awc", "https://docs.cloudera.com/cloudera-data-engineering/2.0/overview/topics/cde-on-awc.html"),
    _seed("awc", "https://docs.cloudera.com/cloudera-ai/2.0/product-overview/topics/cai-cloudera-ai-on-anywhere-cloud.html"),
    _seed("awc", "https://docs.cloudera.com/mistral-ai-suite/2.0/mai-awc-overview/topics/mistral-ai-suite-requirements.html"),
    _seed("base", "https://docs.cloudera.com/cdp-private-cloud-base/7.3.4/cdp-private-cloud-base-installation/topics/cdpdc-runtime-version-information.html"),
    _seed("base", "https://docs.cloudera.com/cdp-private-cloud-base/7.3.4/private-release-notes/topics/rt-runtime-component-versions-734.html"),
    _seed("base", "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-impala.html"),
    _seed("base", "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-ozone.html"),
    _seed("apptainer", "https://ciq.com/products/apptainer-pro"),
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


# One page, no link expansion. A wider pattern returned 50 records and then 429.
CRAWL_LIMIT = 1
CRAWL_DEPTH = 0
CRAWL_PAUSE_SECONDS = 30


def limited_crawl_request(seed: dict) -> dict:
    """A crawl of the seed URL only. Depth 0 does not follow links."""
    body = crawl_request({"url": seed["url"], "include": [seed["url"]]}, limit=CRAWL_LIMIT)
    body["depth"] = CRAWL_DEPTH
    body["options"]["includePatterns"] = [seed["url"]]
    body["options"]["includeExternalLinks"] = False
    return body


def crawl_seeds(post, get, complete, sleep, seeds: tuple[dict, ...] = SEEDS) -> dict:
    """Crawl each product seed and return quoted features. Stop when the quota answers 429."""
    from signals_hardware.catalog.discover import _wait

    features: dict[str, list[dict]] = {}
    jobs = []
    for index, seed in enumerate(seeds):
        if index:
            sleep(CRAWL_PAUSE_SECONDS)
        try:
            started = post("/browser-run/crawl", limited_crawl_request(seed))
        except DiscoveryError as exc:
            if "429" in str(exc):
                jobs.append({"product": seed["product"], "job": "", "records": 0, "features": 0, "stopped": "429"})
                break
            raise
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


def workers_ai_token() -> str:
    """The Workers AI token. The browser crawl token is a different key."""
    from signals_hardware.catalog.zcfg_auth import _cloudflare_setting

    token = _cloudflare_setting("CLOUDFLARE_WORKERS_AI")
    if not token:
        raise DiscoveryError("CLOUDFLARE_WORKERS_AI is unset")
    return token


# A long window returns the first engines and stops. A short window lets a
# later engine, such as the Spark sentence, be the text in front of the model.
WINDOW = 1_500
OVERLAP = 300


def text_windows(text: str, size: int = WINDOW, overlap: int = OVERLAP) -> list[str]:
    """Overlapping slices of the whole page. The tail is always in the last slice."""
    if len(text) <= size:
        return [text]
    step = max(1, size - overlap)
    windows = []
    start = 0
    while start < len(text):
        windows.append(text[start : start + size])
        if start + size >= len(text):
            break
        start += step
    return windows


def merge_confirmed(parts: list[dict]) -> dict:
    merged: dict[str, list[str]] = {}
    for part in parts:
        for name, values in part.items():
            bucket = merged.setdefault(name, [])
            for value in values:
                if value not in bucket:
                    bucket.append(value)
    return merged


def confirm_spans(state: str, answers: dict) -> dict:
    """Keep a list item only when it is a span of the crawled text."""
    kept = {}
    for name, answer in (answers or {}).items():
        if not isinstance(answer, dict):
            continue
        values = answer.get("value")
        if values is None:
            kept[name] = []
            continue
        if isinstance(values, str):
            values = [values]
        confirmed = []
        for item in values:
            text = " ".join(str(item).split())
            if text and text in state:
                confirmed.append(text)
        kept[name] = confirmed
    return kept


def _clairic_once(state: str, token: str, account: str) -> dict:
    import json as _json
    import urllib.request

    from signals_hardware.catalog.discover import API

    fields = {name: {key: value for key, value in spec.items() if key != "class"} for name, spec in clairic_fields().items()}
    url = f"{API}/accounts/{account}/ai/run/@cf/cloudflare/clairic"
    request = urllib.request.Request(
        url,
        data=_json.dumps({"model": "clairic", "state": state, "fields": fields}).encode(),
        method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = _json.loads(response.read().decode() or "{}")
    result = payload.get("result") or payload
    answers = result.get("answers") or result.get("fields") or result
    return confirm_spans(state, answers if isinstance(answers, dict) else {})


def clairic_extract(state: str, token: str | None = None) -> dict:
    """Ask Clairic over sliding windows of the whole page. Drop any phrase not in its window."""
    from signals_hardware.catalog.discover import _account

    used = token or workers_ai_token()
    account = _account(used)
    pieces = text_windows(state)
    confirmed = merge_confirmed([_clairic_once(piece, used, account) for piece in pieces])
    return {"windows": len(pieces), "confirmed": confirmed}


def _account(token: str) -> str:
    from signals_hardware.catalog.discover import API, _request

    body = _request("GET", f"{API}/accounts", token, None)
    accounts = body.get("result") or []
    if not accounts:
        raise DiscoveryError("Cloudflare account was not found")
    return str(accounts[0].get("id") or "")
