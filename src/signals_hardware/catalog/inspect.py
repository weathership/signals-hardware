"""Inspect the public pages that back the selection options.

Colfax and ICC do not publish a product JSON API. Colfax's `/api/servers`
and `/servers.json` are the HTML site. ICC's `/products.json` and
`/api/products` are missing. ICC Redfish is out-of-band management, not a
catalog. The Ceres datasheet is checked so the VAST externality stays tied
to the published maximum.

The recorded file is status, content class, and whether the watched
nameplate strings are still present. Prices and page bodies are not stored.
When the pages are not a JSON catalog, CatalogAcquisitionFlow runs one
Metaflow step per acquisition objective. That step calls ACP on the
local thinking model. ``--check`` does not start the flow.

    python -m signals_hardware.catalog.inspect
    python -m signals_hardware.catalog.inspect --check
"""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from signals_hardware.catalog.ccu import CCU_SOURCES
from signals_hardware.catalog.navigation import NAV_SOURCES
from signals_hardware.catalog.small_inference import SOURCES
from signals_hardware.catalog.storage import VAST_SOURCE

USER_AGENT = "signals-hardware-catalog/1.0"
TIMEOUT_S = 25
LATEST = Path(__file__).resolve().parent / "inspections" / "latest.json"

# kind is what a healthy fetch looks like. json would mean a catalog appeared.
ENDPOINTS: tuple[tuple[str, str, str], ...] = (
    ("colfax-server-list", "https://www.colfax-intl.com/ServerList", "html"),
    ("colfax-api-servers", "https://www.colfax-intl.com/api/servers", "html"),
    ("colfax-servers-json", "https://www.colfax-intl.com/servers.json", "html"),
    ("icc-rackmount", "https://www.icc-usa.com/rackmount", "html"),
    ("icc-ocp", "https://www.icc-usa.com/collections/ocp-servers", "html"),
    ("icc-products-json", "https://www.icc-usa.com/products.json", "missing"),
    ("icc-api-products", "https://www.icc-usa.com/api/products", "missing"),
)

# needle must remain on that URL. These strings inform the bills; they are not prices.
WATCHED: tuple[tuple[str, str, str, str], ...] = (
    (
        "cx22865g-3000w",
        "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx",
        "3000",
        "2U four-node worker chassis, 3000 W redundant supply.",
    ),
    (
        "cloudera-hbase-hardware",
        "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-hbase.html",
        "4 or more spindles",
        "HBase region server: at least 4 cores and 4 or more spindles on the DataNode.",
    ),
    (
        "cloudera-data-under-management",
        "https://www.cloudera.com/products/pricing/pricing-update.html",
        "Data Under Management",
        "Base on premises is priced on compute and data under management. No rate is published.",
    ),
    (
        "colfax-jbods",
        "https://www.colfax-intl.com/storage/jbods.aspx",
        "CX31612s-JBOD",
        "JBOD shelves. No server CPU.",
    ),
    (
        "colfax-storage-servers",
        "https://www.colfax-intl.com/storage/storage-servers.aspx",
        "CX2220LPs-S12-X9",
        "Storage servers. Dual Xeon and drive bays.",
    ),
    (
        "colfax-wd-platforms",
        "https://www.colfax-intl.com/storage/wd-data-center-platforms",
        "Ultrastar",
        "WD Ultrastar and OpenFlex platforms.",
    ),
    (
        "cx31612s-configure",
        "https://www.colfax-intl.com/servers/cx31612s-jbod.aspx",
        "Seagate Exos",
        "16-bay configure tab. Drive names are listed. No drive price is published.",
    ),
    (
        "cx1150s-860w",
        "https://www.colfax-intl.com/Servers/CX1150s-S4-X6",
        "860",
        "1U single-socket supply. Not an HA master.",
    ),
    (
        "vast-ceres-max-850w",
        VAST_SOURCE,
        "850W",
        "One Ceres V2 enclosure, published maximum draw.",
    ),
    *((source.name, source.url, source.needle, source.informs) for source in (*SOURCES, *NAV_SOURCES, *CCU_SOURCES)),
)


def classify(status: int, content_type: str, body: bytes) -> str:
    if status == 0:
        return "error"
    if status in (404, 410):
        return "missing"
    ctype = (content_type or "").lower()
    sample = body[:800].lstrip().lower()
    if "json" in ctype or sample.startswith(b"{") or sample.startswith(b"["):
        return "json"
    if "html" in ctype or sample.startswith(b"<!doctype") or sample.startswith(b"<html") or b"<html" in sample:
        return "html"
    return "text"


def status_class(status: int) -> str:
    if status == 0:
        return "error"
    if 200 <= status < 300:
        return "ok"
    if status in (404, 410):
        return "missing"
    return str(status)


def build_report(observations: list[dict], inspected_at: str) -> dict:
    endpoints = []
    watched = []
    for row in observations:
        if row["role"] == "endpoint":
            endpoints.append(
                {
                    "name": row["name"],
                    "url": row["url"],
                    "status": row["status"],
                    "status_class": status_class(row["status"]),
                    "content_type": row["content_type"],
                    "bytes": row["nbytes"],
                    "kind": row["kind"],
                    "expect": row["expect"],
                }
            )
        else:
            watched.append(
                {
                    "name": row["name"],
                    "url": row["url"],
                    "needle": row["needle"],
                    "present": row["present"],
                    "informs": row["informs"],
                    "status": row["status"],
                    "status_class": status_class(row["status"]),
                    "kind": row["kind"],
                }
            )
    return {
        "inspected_at": inspected_at,
        "json_catalog": any(row["kind"] == "json" for row in endpoints),
        "endpoints": endpoints,
        "watched": watched,
        "selection": {
            "providers": "colfax-xor-icc",
            "standard_storage": "ceph-or-ozone",
            "upgrade_storage": "vast",
            "note": (
                "No product JSON API. Standard storage is Ceph or Ozone on the worker disks. "
                "VAST is one Ceres V2 enclosure while that datasheet still shows the watched maximum."
            ),
        },
    }


def differences(previous: dict, current: dict) -> list[str]:
    """Semantic drift. Timestamps and body sizes are not drift."""
    lines: list[str] = []
    if previous.get("json_catalog") != current.get("json_catalog"):
        lines.append(f"json_catalog {previous.get('json_catalog')} -> {current.get('json_catalog')}")
    prev_e = {row["name"]: row for row in previous.get("endpoints") or []}
    seen_e = set()
    for row in current.get("endpoints") or []:
        seen_e.add(row["name"])
        old = prev_e.get(row["name"])
        if old is None:
            lines.append(f"endpoint {row['name']} is new")
            continue
        if old.get("kind") != row.get("kind") or old.get("status_class") != row.get("status_class"):
            lines.append(
                f"endpoint {row['name']} {old.get('status_class')}/{old.get('kind')}"
                f" -> {row.get('status_class')}/{row.get('kind')}"
            )
    for name in prev_e.keys() - seen_e:
        lines.append(f"endpoint {name} dropped")
    prev_w = {row["name"]: row for row in previous.get("watched") or []}
    seen_w = set()
    for row in current.get("watched") or []:
        seen_w.add(row["name"])
        old = prev_w.get(row["name"])
        if old is None:
            lines.append(f"watched {row['name']} is new")
        elif old.get("present") != row.get("present"):
            lines.append(f"watched {row['name']} present {old.get('present')} -> {row.get('present')}")
    for name in prev_w.keys() - seen_w:
        lines.append(f"watched {name} dropped")
    return lines


def recorded_note(path: Path | None = None) -> str:
    path = path or LATEST
    if not path.exists():
        return "No catalog inspection has been recorded."
    data = json.loads(path.read_text())
    parts = [
        f"{row['name']} {'present' if row['present'] else 'MISSING'}"
        for row in data.get("watched") or []
    ]
    catalog = "no JSON catalog" if not data.get("json_catalog") else "a JSON catalog appeared"
    segment = data.get("agent_segment") or {}
    tail = ""
    if segment.get("mode"):
        tail = f" Agent segment {segment['mode']} ({segment.get('status')})."
    return f"Catalog inspection {data.get('inspected_at')}. {catalog}. {', '.join(parts)}.{tail}"


def page_excerpt(body: bytes, needle: str = "", limit: int = 1500) -> str:
    text = body.decode("utf-8", "replace")
    text = re.sub(r"(?is)<script[\s\S]*?</script>", " ", text)
    text = re.sub(r"(?is)<style[\s\S]*?</style>", " ", text)
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if needle and needle in text:
        at = text.find(needle)
        start = max(0, at - limit // 2)
        return text[start : start + limit]
    return text[:limit]


def _fetch(url: str) -> tuple[int, str, bytes]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return response.status, response.headers.get("Content-Type") or "", response.read(5_000_000)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("Content-Type") or "", exc.read(5_000_000)
    except urllib.error.URLError:
        return 0, "", b""


def collect(fetch=None) -> dict:
    get = fetch or _fetch
    observations: list[dict] = []
    excerpts: dict[str, str] = {}
    for name, url, expect in ENDPOINTS:
        status, content_type, body = get(url)
        excerpts[url] = page_excerpt(body)
        observations.append(
            {
                "role": "endpoint",
                "name": name,
                "url": url,
                "expect": expect,
                "status": status,
                "content_type": content_type,
                "nbytes": len(body),
                "kind": classify(status, content_type, body),
            }
        )
    for name, url, needle, informs in WATCHED:
        status, content_type, body = get(url)
        text = body.decode("utf-8", "replace")
        excerpts[url] = page_excerpt(body, needle)
        observations.append(
            {
                "role": "watched",
                "name": name,
                "url": url,
                "needle": needle,
                "informs": informs,
                "present": status_class(status) == "ok" and needle in text,
                "status": status,
                "content_type": content_type,
                "nbytes": len(body),
                "kind": classify(status, content_type, body),
            }
        )
    report = build_report(observations, datetime.now(timezone.utc).replace(microsecond=0).isoformat())
    report["_excerpts"] = excerpts
    return report


def main(argv: list[str] | None = None) -> int:
    from signals_hardware.catalog.acquire import run_acquisition_flow

    args = list(sys.argv[1:] if argv is None else argv)
    report = collect()
    excerpts = report.pop("_excerpts", {})
    failed = [row for row in report["endpoints"] + report["watched"] if row["status"] == 0]
    if "--check" in args:
        if not LATEST.exists():
            print("no recorded inspection")
            return 1
        drifts = differences(json.loads(LATEST.read_text()), report)
        if drifts:
            print("catalog inspection drifted:")
            for line in drifts:
                print(f"- {line}")
            return 1
        print(f"catalog inspection matches the record from {json.loads(LATEST.read_text())['inspected_at']}")
        return 0
    if failed:
        for row in failed:
            print(f"fetch failed {row['name']} {row['url']}")
        return 1
    report["agent_segment"] = run_acquisition_flow(report, excerpts)
    segment = report["agent_segment"]
    print(f"agent_segment {segment['mode']} {segment['status']}")
    LATEST.parent.mkdir(parents=True, exist_ok=True)
    LATEST.write_text(json.dumps(report, indent=2) + "\n")
    print(f"wrote {LATEST}")
    print(f"json_catalog {report['json_catalog']}")
    for row in report["watched"]:
        print(f"{row['name']} present={row['present']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
