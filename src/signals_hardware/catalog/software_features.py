"""Crawl the software product surface and extract only quoted features.

Cloudflare Browser Run reads the pages. The agent proposes a feature only
with a quote. The quote must appear in the crawled text, or the feature is
dropped. The phone worker never starts this crawl.
"""

from __future__ import annotations

import json
import re

from signals_hardware.catalog.discover import (
    DiscoveryError,
    browser_token,
    crawl_request,
    unexpected,
)

SOFTWARE = "https://signals.zndx.org/sdg#"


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


# Docs paths move. Each run reads the sitemap index and keeps the highest
# version of each product. A family is a path stem that still matches after a
# file is renamed (component-versions-734 becomes component-versions-735).
# 7.1.9 is the earlier release Cloudera named as long-term support. The
# sitemap, not this file, says which Base tree is current.
DOCS_SITEMAP = "https://docs.cloudera.com/sitemap.xml"
WWW_SITEMAP = "https://www.cloudera.com/sitemap.xml"
SITEMAP_PRODUCTS = {
    "cdp-private-cloud-base": "base",
    "cloudera-anywhere-cloud": "awc",
    "cloudera-data-engineering": "awc",
    "cloudera-ai": "awc",
    "mistral-ai-suite": "awc",
}
# One page per family. Generic requirement pages, blogs, and PDFs are not families.
# The home is the sitemap that must contain the stem. A stem absent from a map
# we read is recovery drift. A map we could not read is its own drift signal.
FAMILIES = (
    "component-versions",
    "runtime-version",
    "impala",
    "ozone",
    "data-engineering",
    "cloudera-ai",
    "mistral",
    "anywhere",
    "warehouse",
    "rates",
    "awc-index",
)
FAMILY_HOME = {
    "component-versions": "cdp-private-cloud-base",
    "runtime-version": "cdp-private-cloud-base",
    "impala": "cdp-private-cloud-base",
    "ozone": "cdp-private-cloud-base",
    "data-engineering": "cloudera-data-engineering",
    "cloudera-ai": "cloudera-ai",
    "mistral": "mistral-ai-suite",
    "awc-index": "cloudera-anywhere-cloud",
    "anywhere": "www",
    "warehouse": "www",
    "rates": "www",
}
# Twelve pages is the crawl budget. Depth 0 and a pause still have to stay
# inside the shared Workers daily cap.
MAX_SEEDS = 12
# Declared crawl targets. They are not recovered from a Cloudera sitemap.
COGUARD_PAGES = (
    "https://www.coguard.io/developer",
    "https://www.coguard.io/",
)


def coguard_seeds() -> list[dict]:
    """The CoGuard pages the feature crawl reads for drift against SDG offerings."""
    return [_seed("coguard", url) for url in COGUARD_PAGES]


def ciq_seeds() -> list[dict]:
    """One declared page per CIQ product. CIQ does not publish a Cloudera sitemap."""
    from signals_hardware.catalog.ciq import PRODUCTS

    return [_seed(row["slug"], row["url"]) for row in PRODUCTS]


def declared_seeds() -> list[dict]:
    """Pages the crawl always reads, whether or not a Cloudera sitemap was recovered."""
    return coguard_seeds() + ciq_seeds()


def _ciq_slugs() -> frozenset[str]:
    from signals_hardware.catalog.ciq import ORDER

    return frozenset(ORDER)


def _seed(product: str, url: str) -> dict:
    return {"product": product, "url": url, "include": [url]}


def drift_signal(kind: str, target: str, detail: str) -> dict:
    """A miss against the target site. This does not assert a product difference."""
    return {
        "class": SOFTWARE + "RecoveryDrift",
        "status": "drift",
        "kind": kind,
        "target": target,
        "detail": detail,
    }


def _version_key(text: str) -> tuple:
    numbers = []
    for piece in text.split("."):
        numbers.append(int(piece) if piece.isdigit() else -1)
    return tuple(numbers)


def _locs(xml: str) -> list[str]:
    found = []
    for loc in re.findall(r"<loc>\s*([^<]+?)\s*</loc>", xml or ""):
        text = loc.replace("&amp;", "&").strip()
        if text.startswith("https://"):
            found.append(text)
    return found


def latest_sitemaps(index_xml: str) -> dict[str, str]:
    """The highest published sitemap for each product we follow."""
    chosen: dict[str, tuple[tuple, str]] = {}
    for loc in _locs(index_xml):
        parts = loc.split("/")
        # https://docs.cloudera.com/{product}/{version}/sitemap.xml
        if len(parts) < 6 or not loc.endswith("/sitemap.xml"):
            continue
        product, version = parts[3], parts[4]
        if product not in SITEMAP_PRODUCTS:
            continue
        key = _version_key(version)
        current = chosen.get(product)
        if current is None or key > current[0]:
            chosen[product] = (key, loc)
    return {product: loc for product, (_key, loc) in chosen.items()}


def _family(url: str) -> str:
    """The stem this URL belongs to. Empty when the URL is only a loose hint."""
    path = url.split("?", 1)[0].split("#", 1)[0]
    if "component-versions" in path:
        return "component-versions"
    if "runtime-version" in path and "migration" not in path and "impact" not in path:
        return "runtime-version"
    if "cdpdc-impala" in path:
        return "impala"
    if "cdpdc-ozone" in path:
        return "ozone"
    if "cde-on-awc" in path:
        return "data-engineering"
    if "cai-cloudera-ai" in path:
        return "cloudera-ai"
    if "mistral" in path and "requirements" in path:
        return "mistral"
    if "/products/" in path and path.endswith("/anywhere-cloud.html") and "/blog/" not in path:
        return "anywhere"
    if "/products/" in path and "data-warehouse" in path and path.endswith(".html") and "/blog/" not in path:
        return "warehouse"
    if "/products/" in path and "anywhere-cloud" in path and "service-rates" in path and path.endswith(".html"):
        return "rates"
    if path.endswith("/index.html") and "/cloudera-anywhere-cloud/" in path and "/topics/" not in path:
        return "awc-index"
    return ""


def _product_for(url: str) -> str:
    parts = url.split("?", 1)[0].split("/")
    if len(parts) > 4 and parts[2] == "docs.cloudera.com" and parts[3] in SITEMAP_PRODUCTS:
        return SITEMAP_PRODUCTS[parts[3]]
    if len(parts) > 2 and parts[2] == "www.cloudera.com":
        return "awc"
    return ""


def _prefer(url: str) -> tuple:
    """Prefer the canonical file when a family matches more than one URL."""
    path = url.split("?", 1)[0]
    name = path.rstrip("/").split("/")[-1]
    exact = path.endswith(("/cdpdc-impala.html", "/cdpdc-ozone.html", "/index.html")) or "runtime-version-information" in path
    version = ""
    parts = path.split("/")
    if len(parts) > 4 and parts[2] == "docs.cloudera.com":
        version = parts[4].replace(".", "")
    return (1 if exact else 0, 1 if version and version in name else 0, -len(path))


def seeds_from_maps(index_xml: str, page_xml: dict[str, str], www_xml: str = "") -> list[dict]:
    """One seed per family from the current sitemaps. A renamed file is picked up by its stem."""
    grouped: dict[str, list[str]] = {name: [] for name in FAMILIES}
    seen = set()

    def consider(url: str) -> None:
        if url in seen:
            return
        family = _family(url)
        if not family:
            return
        seen.add(url)
        grouped[family].append(url)

    for loc in latest_sitemaps(index_xml).values():
        for url in _locs(page_xml.get(loc) or ""):
            consider(url)
    for url in _locs(www_xml):
        consider(url)

    seeds = []
    for family in FAMILIES:
        urls = grouped[family]
        if not urls:
            continue
        url = max(urls, key=_prefer)
        product = _product_for(url)
        if not product:
            continue
        seeds.append(_seed(product, url))
    return seeds[:MAX_SEEDS]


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


CIQ_FIELDS = (
    ("offering", "supported_offerings"),
    ("capabilities", "capabilities"),
    ("upstream", "upstream_projects"),
    ("engines", "engines"),
)


def ciq_instruction(product: str, sentences: list[dict]) -> str:
    """Ask for CIQ fields by SDG class. A difference the page does not state is not a field."""
    fields = clairic_fields()
    lines = [
        "Extract the fields the page states. Each value is a sentence number and a short label.",
        "Use only the sentence numbers below. Do not add a sentence.",
        "Leave a list empty when the page does not name that class.",
        "Do not record a difference between a supported offering and an upstream project unless the sentence states that difference.",
    ]
    for key, field in CIQ_FIELDS:
        spec = fields[field]
        lines.append(f"{key}: {spec['instructions']} Class: {spec['class']}")
    lines.extend([
        'Reply with one JSON object of the form {"offering":[{"label":"","n":1}],"capabilities":[{"label":"","n":1}],"upstream":[{"label":"","n":1}],"engines":[{"label":"","n":1}]}',
        f"Product: {product}",
        "Sentences:",
        json.dumps(sentences),
    ])
    return "\n".join(lines)


def _ontology_payload(text: str) -> dict:
    decoder = json.JSONDecoder()
    source = text or ""
    for index, char in enumerate(source):
        if char != "{":
            continue
        try:
            payload, _end = decoder.raw_decode(source[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict) and "capabilities" in payload:
            return payload
    return {}


def accept_ontology(payload: dict, sentences: list[dict]) -> list[dict]:
    """Keep an ontology field only when its sentence number was on the crawled page."""
    by_number = {row["n"]: row for row in sentences}
    fields = clairic_fields()
    kept = []
    seen = set()
    for key, field in CIQ_FIELDS:
        spec = fields[field]
        for row in payload.get(key) or []:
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
            identity = (spec["class"], label.lower())
            if identity in seen:
                continue
            seen.add(identity)
            kept.append(
                {
                    "id": label.lower().replace(" ", "-")[:48],
                    "label": label[:80],
                    "detail": sentence["text"],
                    "url": sentence["url"],
                    "status": "published",
                    "class": spec["class"],
                }
            )
    return kept


def prior_phrases(slug: str) -> list[str]:
    """The catalog sentences last accepted for this CIQ product."""
    from pathlib import Path

    path = Path(__file__).resolve().parents[3] / "workers" / "zcfg" / "src" / "software.json"
    try:
        record = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return []
    product = (record.get("products") or {}).get(slug) or {}
    phrases = []
    for phrase in product.get("features") or []:
        text = " ".join(str(phrase).split())
        if text and text not in phrases:
            phrases.append(text)
    return phrases


def offering_deltas(product: str, records: list[dict], seed_url: str, prior: list[str] | None = None) -> list[dict]:
    """A catalog sentence the crawled page no longer contains.

    The page was read. The missing sentence is an offering change, not a
    FeatureDrift individual and not an unread page.
    """
    pages = _ranked(records, seed_url)
    text = " ".join(page["markdown"] for page in pages)
    if not text:
        return []
    phrases = prior_phrases(product) if prior is None else list(prior)
    confirmed = set(confirm_spans(text, {"prior": {"value": phrases}}).get("prior") or [])
    rows = []
    for phrase in phrases:
        if phrase in confirmed:
            continue
        rows.append(drift_signal("unstated", seed_url, phrase))
    return rows


def instruction(product: str, sentences: list[dict]) -> str:
    shape = '{"features":[{"label":"","n":1}]}'
    drift = []
    if product == "coguard":
        shape = '{"features":[{"label":"","n":1}],"drift":[{"label":"","n":1}]}'
        drift = [
            "For drift, choose a sentence that states a difference between CoGuard and an SDG software offering the sentence names.",
            "An SDG offering is a supported product, an upstream project, or a capability already defined for that product.",
            "Leave drift empty when no sentence states a difference.",
        ]
    return "\n".join(
        [
            "Choose the sentences that name a product capability.",
            "A capability is an engine, a model, a pipeline, or a workload the sentence states.",
            "Use only the sentence numbers below. Do not add a sentence.",
            "Do not choose a sentence that is only a core count or a memory size.",
            *drift,
            "Reply with one JSON object of the form",
            shape,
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


def accept_drift(payload: dict, sentences: list[dict]) -> list[dict]:
    """A feature-drift row only when its sentence number was on the crawled page."""
    by_number = {row["n"]: row for row in sentences}
    kept = []
    seen = set()
    for row in payload.get("drift") or []:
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
                "class": SOFTWARE + "FeatureDrift",
            }
        )
    return kept


def extract(product: str, records: list[dict], complete, seed_url: str = "") -> list[dict]:
    sentences = _sentences(_ranked(records, seed_url))
    if not sentences:
        return []
    if product in _ciq_slugs():
        return accept_ontology(_ontology_payload(complete(ciq_instruction(product, sentences))), sentences)
    payload = _features_payload(complete(instruction(product, sentences)))
    found = accept(product, payload, sentences)
    if product == "coguard":
        found.extend(accept_drift(payload, sentences))
    return found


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


def crawl_seeds(post, get, complete, sleep, seeds: tuple[dict, ...] = ()) -> dict:
    """Crawl each product seed and return quoted features. Stop when the quota answers 429."""
    from signals_hardware.catalog.discover import _wait

    features: dict[str, list[dict]] = {}
    jobs = []
    changes = []
    for index, seed in enumerate(seeds):
        if index:
            sleep(CRAWL_PAUSE_SECONDS)
        try:
            started = post("/browser-run/crawl", limited_crawl_request(seed))
        except DiscoveryError as exc:
            if "429" in str(exc):
                jobs.append({"product": seed["product"], "url": seed["url"], "job": "", "records": 0, "features": 0, "stopped": "429"})
                break
            raise
        job = str(started.get("result") or "")
        if not job:
            raise DiscoveryError(f"{seed['product']} crawl did not return a job id")
        result = _wait(get, job, sleep)
        records = list(result.get("records") or [])
        found = extract(seed["product"], records, complete, seed["url"])
        if seed["product"] in _ciq_slugs():
            changes.extend(offering_deltas(seed["product"], records, seed["url"]))
        bucket = features.setdefault(seed["product"], [])
        known = {row["label"].lower() for row in bucket}
        for row in found:
            if row["label"].lower() in known:
                continue
            known.add(row["label"].lower())
            bucket.append(row)
        jobs.append({"product": seed["product"], "url": seed["url"], "job": job, "records": len(records), "features": len(found)})
    return {"capabilities": features, "jobs": jobs, "drift": recovery_from_jobs(seeds, jobs) + changes}


def _fetch_text(url: str) -> str:
    import urllib.request

    request = urllib.request.Request(url, headers={"user-agent": "signals-hardware-software-requirements"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", "replace")


def recovery_from_jobs(seeds, jobs) -> list[dict]:
    """Pages the crawl did not read. A 429 stops the run, so later seeds are misses too."""
    rows = []
    seen = set()
    for job in jobs:
        url = str(job.get("url") or "")
        seen.add(url)
        if job.get("stopped"):
            rows.append(drift_signal("unread", url, f"The crawl stopped at HTTP {job['stopped']}."))
        elif not job.get("records"):
            rows.append(drift_signal("unread", url, "The crawl returned no page."))
    for seed in seeds:
        url = seed["url"]
        if url in seen:
            continue
        seen.add(url)
        rows.append(drift_signal("unread", url, "The crawl did not read this page."))
    return rows


def _page_body(xml: str, fetch, depth: int = 0) -> tuple[str, list[str]]:
    """Follow a nested sitemap index. Return the XML and any child maps that were not read."""
    if depth >= 2:
        return xml, []
    children = [loc for loc in _locs(xml) if loc.endswith(".xml")]
    if not children:
        return xml, []
    parts = [xml]
    unread = list(children[8:])
    for loc in children[:8]:
        try:
            child, nested = _page_body(fetch(loc), fetch, depth + 1)
            parts.append(child)
            unread.extend(nested)
        except Exception:
            unread.append(loc)
    return "\n".join(parts), unread


def _note(drift: list[dict], seen: set[tuple[str, str, str]], kind: str, target: str, detail: str) -> None:
    key = (kind, target, detail)
    if key in seen:
        return
    seen.add(key)
    drift.append(drift_signal(kind, target, detail))


def survey(fetch=None) -> dict:
    """Seeds from the sitemaps this call read, plus a drift row for each miss."""
    read = fetch or _fetch_text
    drift: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    try:
        index = read(DOCS_SITEMAP)
    except Exception as exc:
        _note(drift, seen, "unread", DOCS_SITEMAP, f"The docs sitemap was not read ({exc.__class__.__name__}).")
        return {"seeds": declared_seeds(), "drift": drift}
    chosen = latest_sitemaps(index)
    pages: dict[str, str] = {}
    blocked = set()
    for product_path in SITEMAP_PRODUCTS:
        loc = chosen.get(product_path)
        if not loc:
            _note(drift, seen, "missing", product_path, "The sitemap index does not list this product.")
            blocked.add(product_path)
            continue
        try:
            body, unread = _page_body(read(loc), read)
        except Exception as exc:
            _note(drift, seen, "unread", loc, f"The product sitemap was not read ({exc.__class__.__name__}).")
            blocked.add(product_path)
            continue
        pages[loc] = body
        for child in unread:
            _note(drift, seen, "unread", child, "A nested sitemap was not read.")
            blocked.add(product_path)
    www = ""
    www_read = False
    try:
        www = read(WWW_SITEMAP)
        www_read = True
    except Exception as exc:
        _note(drift, seen, "unread", WWW_SITEMAP, f"The www sitemap was not read ({exc.__class__.__name__}).")
    recovered = set()
    for body in pages.values():
        for url in _locs(body):
            family = _family(url)
            if family:
                recovered.add(family)
    if www_read:
        for url in _locs(www):
            family = _family(url)
            if family:
                recovered.add(family)
    for family, home in FAMILY_HOME.items():
        if family in recovered or home in blocked:
            continue
        if home == "www" and not www_read:
            continue
        _note(drift, seen, "missing", family, "The current sitemap has no page for this stem.")
    seeds = seeds_from_maps(index, pages, www)
    seeds.extend(declared_seeds())
    return {"seeds": seeds, "drift": drift}


def current_seeds(fetch=None) -> list[dict]:
    """Seeds taken from the sitemaps this call read. An unread map adds no URL."""
    return survey(fetch)["seeds"]


def live_crawl(complete=None, seeds: tuple[dict, ...] | None = None):
    """Crawl the current sitemap seeds with CLOUDFLARE_BROWSER_USE, then extract quoted features."""
    import time

    from signals_hardware.catalog.acp import complete_with_harness
    from signals_hardware.catalog.discover import API, RESULT_TIMEOUT, _request

    chosen = tuple(seeds) if seeds is not None else tuple(current_seeds())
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
        timeout = 30 if "limit=1" in path else RESULT_TIMEOUT
        body = _request("GET", f"{API}/accounts/{account}{path}", token, None, timeout=timeout)
        return body.get("result") or body

    return crawl_seeds(post, get, call, time.sleep, chosen)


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


def _clairic_once(state: str, token: str, account: str, fields: dict | None = None) -> dict:
    import json as _json
    import urllib.request

    from signals_hardware.catalog.discover import API

    asked = fields or clairic_fields()
    payload_fields = {name: {key: value for key, value in spec.items() if key != "class"} for name, spec in asked.items()}
    url = f"{API}/accounts/{account}/ai/run/@cf/cloudflare/clairic"
    request = urllib.request.Request(
        url,
        data=_json.dumps({"model": "clairic", "state": state, "fields": payload_fields}).encode(),
        method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = _json.loads(response.read().decode() or "{}")
    result = payload.get("result") or payload
    answers = result.get("answers") or result.get("fields") or result
    return confirm_spans(state, answers if isinstance(answers, dict) else {})


def clairic_extract(state: str, token: str | None = None, fields: dict | None = None) -> dict:
    """Ask Clairic over sliding windows of the whole page. Drop any phrase not in its window."""
    from signals_hardware.catalog.discover import _account

    used = token or workers_ai_token()
    account = _account(used)
    pieces = text_windows(state)
    confirmed = merge_confirmed([_clairic_once(piece, used, account, fields) for piece in pieces])
    return {"windows": len(pieces), "confirmed": confirmed}


def _account(token: str) -> str:
    from signals_hardware.catalog.discover import API, _request

    body = _request("GET", f"{API}/accounts", token, None)
    accounts = body.get("result") or []
    if not accounts:
        raise DiscoveryError("Cloudflare account was not found")
    return str(accounts[0].get("id") or "")
