"""Shared Cerebras inference models from the public models API.

GET https://api.cerebras.ai/public/v1/models needs no key. Dedicated
Inference reserves capacity and asks the customer to make contact. That
option is clusters by request. Neither choice is a line on the hardware bill.
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.request import Request, urlopen

API = "https://api.cerebras.ai/public/v1/models"
DEDICATED = "https://inference-docs.cerebras.ai/dedicated/overview"
OUT = Path(__file__).resolve().parents[3] / "workers" / "zcfg" / "src" / "cerebras.json"


def _safe(name: str) -> bool:
    if not name or name[0] in ".-":
        return False
    return all(char.isalnum() or char in "._-" for char in name)


def choose(payload: dict) -> list[dict]:
    """Public models in the order the API returns them. Deprecated rows drop."""
    models = []
    for row in payload.get("data") or []:
        if not isinstance(row, dict) or row.get("deprecated"):
            continue
        model_id = str(row.get("id") or "")
        if not _safe(model_id):
            continue
        models.append(
            {
                "id": model_id,
                "name": str(row.get("name") or model_id),
                "preview": bool(row.get("preview")),
            }
        )
    return models


def fetch_models() -> dict:
    request = Request(API, headers={"User-Agent": "signals-hardware-catalog/1.0", "Accept": "application/json"})
    with urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode())
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise RuntimeError("The Cerebras public models API did not return a list.")
    return payload


def survey(payload: dict | None = None) -> dict:
    body = fetch_models() if payload is None else payload
    return {
        "source": API,
        "dedicated": DEDICATED,
        "models": choose(body),
        "clusters": {"id": "clusters", "label": "Clusters by request"},
    }


def write_models(record: dict, path: Path | None = None) -> Path:
    target = path or OUT
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return target


def load_models(path: Path | None = None) -> dict:
    target = path or OUT
    if not target.is_file():
        return {"source": API, "dedicated": DEDICATED, "models": [], "clusters": {"id": "clusters", "label": "Clusters by request"}}
    return json.loads(target.read_text(encoding="utf-8"))
