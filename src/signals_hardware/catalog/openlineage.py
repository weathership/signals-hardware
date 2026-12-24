"""One OpenLineage run for a discovery mapping.

Atlas stores lineage only when a producer posts a RunEvent to
``/api/v1/lineage``. Marquez-web reads that API. A Metaflow artifact on
the local datastore is not an Atlas entity. The zcfg projection is the
product a person uses at zcfg.zndx.org. This run does not publish that
projection. It names the projection as the dataset the mapping feeds.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

PRODUCER = "https://signals.zndx.org/zcfg"
SCHEMA = "https://openlineage.io/spec/2-0-2/OpenLineage.json#/definitions/RunEvent"
NAMESPACE = "zcfg"
PROJECTION = "zcfg.projection"
DEFAULT_URL = "http://127.0.0.1:21010/api/v1/lineage"


def run_event(lineage: dict, *, run_id: str, data_uri: str = "", event_time: str | None = None) -> dict:
    """The candidates step: crawled texts and the ontology in, the mapping out."""
    when = event_time or datetime.now(timezone.utc).isoformat()
    ontology = lineage.get("ontology") or {}
    inputs = [
        _dataset(
            "ontology/hardware-socket.owl",
            {"sha256": ontology.get("sha256") or "", "sdg_git": ontology.get("sdg_git") or ""},
        )
    ]
    for row in lineage.get("mappings") or []:
        if not isinstance(row, dict) or not row.get("url"):
            continue
        inputs.append(
            _dataset(
                str(row["url"]),
                {
                    "text_sha256": row.get("text_sha256") or "",
                    "vendor": row.get("vendor") or "",
                    "elements": list(row.get("elements") or []),
                },
            )
        )
    output = _dataset(
        "zcfg.extraction.de_mapping",
        {
            "data_uri": data_uri,
            "tx_id": run_id,
            "feeds": PROJECTION,
            "projection_surface": "https://zcfg.zndx.org",
        },
    )
    return {
        "eventType": "COMPLETE",
        "eventTime": when,
        "producer": PRODUCER,
        "schemaURL": SCHEMA,
        "run": {"runId": run_id},
        "job": {"namespace": NAMESPACE, "name": "HardwareDiscoveryFlow.candidates"},
        "inputs": inputs,
        "outputs": [output],
    }


def post_run_event(event: dict, *, url: str | None = None, post=None) -> dict:
    """POST the event to Atlas. A closed Atlas does not fail the flow."""
    target = url or os.environ.get("SIGNALS_OL_URL", DEFAULT_URL)
    if post is None:
        import urllib.request

        def post(endpoint: str, body: bytes) -> int:
            request = urllib.request.Request(
                endpoint,
                data=body,
                method="POST",
                headers={"Content-Type": "application/json", "User-Agent": "signals-hardware"},
            )
            with urllib.request.urlopen(request, timeout=10) as response:
                return int(response.status)

    try:
        status = post(target, json.dumps(event).encode())
    except Exception as exc:
        return {"status": "unavailable", "reason": exc.__class__.__name__, "url": target}
    return {"status": "ok", "http": status, "url": target, "runId": event["run"]["runId"]}


def _dataset(name: str, facts: dict) -> dict:
    return {
        "namespace": NAMESPACE,
        "name": name,
        "facets": {
            "zcfg_lineage": {
                "_producer": PRODUCER,
                "_schemaURL": SCHEMA,
                **facts,
            }
        },
    }
