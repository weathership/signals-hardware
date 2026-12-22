"""Published software host requirements.

A requirement is kept only when its phrase is on the fetched page. A page
that does not state a core count or a memory size contributes no number.
"""

from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
_OUT = _ROOT / "workers" / "zcfg" / "src" / "software_requirements.json"

REQUIREMENTS: tuple[dict, ...] = (
    {
        "id": "impala-cores",
        "product": "base",
        "role": "worker",
        "kind": "cores",
        "minimum": 4,
        "recommended": 16,
        "phrase": "Recommended: 16 or more",
        "label": "Impala daemon CPU",
        "detail": "Minimum 4. Recommended 16 or more.",
        "url": "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-impala.html",
    },
    {
        "id": "impala-memory",
        "product": "base",
        "role": "worker",
        "kind": "memory_gb",
        "minimum": 32,
        "recommended": 128,
        "phrase": "Recommended: 128 GB",
        "label": "Impala daemon native memory",
        "detail": "Minimum 32 GB. Recommended 128 GB.",
        "url": "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-impala.html",
    },
    {
        "id": "ozone-master",
        "product": "base",
        "role": "master",
        "kind": "cores",
        "minimum": 20,
        "recommended": 20,
        "phrase": "2 x 20c 256 GB",
        "label": "Ozone master CPU",
        "detail": "The master row publishes 2 x 20 cores and 256 GB.",
        "url": "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-ozone.html",
    },
    {
        "id": "ozone-master-memory",
        "product": "base",
        "role": "master",
        "kind": "memory_gb",
        "minimum": 256,
        "recommended": 256,
        "phrase": "2 x 20c 256 GB",
        "label": "Ozone master memory",
        "detail": "The master row publishes 256 GB.",
        "url": "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-ozone.html",
    },
    {
        "id": "hbase-cores",
        "product": "base",
        "role": "worker",
        "kind": "cores",
        "minimum": 4,
        "recommended": 4,
        "phrase": "Minimum 4 dedicated cores",
        "label": "HBase region server CPU",
        "detail": "Minimum 4 dedicated cores.",
        "url": "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-hbase.html",
    },
)

CAPABILITIES: tuple[dict, ...] = (
    {
        "id": "trino",
        "product": "awc",
        "phrase": "Tour Apache Trino",
        "label": "Apache Trino",
        "detail": "Data Warehouse uses Apache Trino for federated SQL.",
        "url": "https://www.cloudera.com/products/open-data-lakehouse/data-warehouse.html",
    },
    {
        "id": "spark",
        "product": "awc",
        "phrase": "Apache Spark on Iceberg",
        "label": "Apache Spark",
        "detail": "Data Engineering builds pipelines with Apache Spark on Iceberg.",
        "url": "https://www.cloudera.com/products/open-data-lakehouse/data-warehouse.html",
    },
    {
        "id": "mistral",
        "product": "awc",
        "phrase": "Mistral Medium 3.5 or Mistral Large 4",
        "label": "Mistral",
        "detail": "Mistral AI Suite uses Mistral Medium 3.5 or Mistral Large 4. The suite cluster needs no GPUs, because the model runs outside the cluster.",
        "url": "https://docs.cloudera.com/mistral-ai-suite/2.0/mai-awc-overview/topics/mistral-ai-suite-requirements.html",
    },
)

PRODUCT_PAGES: tuple[tuple[str, str], ...] = (
    ("awc", "https://www.cloudera.com/products/pricing.html"),
    ("pro", "https://ciq.com/pricing"),
    ("apptainer", "https://ciq.com/products/apptainer-pro"),
)


def _text(body: str) -> str:
    plain = re.sub(r"<[^>]+>", " ", body or "")
    return re.sub(r"\s+", " ", plain)


def fetch_page(url: str) -> str:
    request = urllib.request.Request(url, headers={"user-agent": "signals-hardware-software-requirements"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", "replace")


def acquire(fetch=None) -> dict:
    """Read the vendor pages. Keep a requirement only when its phrase is present.

    A page that cannot be read, or a phrase the page does not state, is recovery
    drift. The miss is not filled with a number from an older page.
    """
    from signals_hardware.catalog.software_features import drift_signal

    read = fetch or fetch_page
    pages: dict[str, str | None] = {}
    notes = []
    drift = []
    seen = set()
    for url in sorted({row["url"] for row in REQUIREMENTS} | {row["url"] for row in CAPABILITIES} | {url for _product, url in PRODUCT_PAGES}):
        try:
            pages[url] = _text(read(url))
            notes.append({"url": url, "status": "read"})
        except Exception as exc:
            pages[url] = None
            notes.append({"url": url, "status": "absent"})
            key = ("unread", url, exc.__class__.__name__)
            if key not in seen:
                seen.add(key)
                drift.append(drift_signal("unread", url, f"The page was not read ({exc.__class__.__name__})."))
    products: dict[str, list[dict]] = {}
    for row in REQUIREMENTS:
        page = pages.get(row["url"])
        if page is None:
            continue
        if row["phrase"] not in page:
            key = ("unstated", row["url"], row["phrase"])
            if key not in seen:
                seen.add(key)
                drift.append(drift_signal("unstated", row["url"], row["phrase"]))
            continue
        products.setdefault(row["product"], []).append(
            {
                "id": row["id"],
                "role": row["role"],
                "kind": row["kind"],
                "minimum": row["minimum"],
                "recommended": row["recommended"],
                "label": row["label"],
                "detail": row["detail"],
                "url": row["url"],
                "status": "published",
            }
        )
    for product, _url in PRODUCT_PAGES:
        products.setdefault(product, [])
    capabilities: dict[str, list[dict]] = {}
    for row in CAPABILITIES:
        page = pages.get(row["url"])
        if page is None:
            continue
        if row["phrase"] not in page:
            key = ("unstated", row["url"], row["phrase"])
            if key not in seen:
                seen.add(key)
                drift.append(drift_signal("unstated", row["url"], row["phrase"]))
            continue
        capabilities.setdefault(row["product"], []).append(
            {
                "id": row["id"],
                "label": row["label"],
                "detail": row["detail"],
                "url": row["url"],
                "status": "published",
            }
        )
    return {"products": products, "capabilities": capabilities, "pages": notes, "drift": drift}


def bounds(role: str, products: set[str], record: dict) -> tuple[int, int]:
    """The highest published recommendation for this role among the selected products."""
    cores = 1
    memory = 1
    for product in products:
        for row in (record.get("products") or {}).get(product) or []:
            if row.get("role") != role or row.get("status") != "published":
                continue
            figure = int(row.get("recommended") or row.get("minimum") or 1)
            if row.get("kind") == "cores":
                cores = max(cores, figure)
            elif row.get("kind") == "memory_gb":
                memory = max(memory, figure)
    return cores, memory


def write_requirements(record: dict, path: Path | None = None) -> Path:
    target = path or _OUT
    target.write_text(json.dumps(record, indent=2) + "\n")
    return target
