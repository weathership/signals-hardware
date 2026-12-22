"""Open-weight models from the Hugging Face Hub API.

The Hub serves GET https://huggingface.co/api/models. A Metaflow step calls
that endpoint. It does not crawl a page. HF_READ_TOKEN is a secretspec read
token. Public models still list when the token is unset.

Each provider keeps its newest generative models. Weight-format repos of the
same model collapse to one option. The preferred repo is the unsuffixed id,
then the BF16 repo, then the newest remaining repo.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API = "https://huggingface.co/api/models"
PIPELINES = frozenset({"text-generation", "image-text-to-text"})
FORMATS = ("-FP4-Local", "-GGUF", "-NVFP4", "-MXFP8", "-BF16", "-FP16", "-FP8", "-FP4", "-ONNX")
LATEST = 4
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "workers" / "zcfg" / "src" / "models.json"

PROVIDERS = (
    {"slug": "nvidia", "author": "nvidia", "label": "Nvidia"},
    {"slug": "mistral", "author": "mistralai", "label": "Mistral"},
    {"slug": "thinking-machines", "author": "thinkingmachines", "label": "Thinking Machines"},
    {"slug": "prime-intellect", "author": "PrimeIntellect", "label": "Prime Intellect"},
)


def _token() -> str:
    return (os.environ.get("HF_READ_TOKEN") or "").strip()


def _ends(name: str, suffix: str) -> bool:
    return name.lower().endswith(suffix.lower())


def _stem(name: str) -> str:
    for suffix in FORMATS:
        if _ends(name, suffix):
            return name[: -len(suffix)]
    return name


def _safe(name: str) -> bool:
    if not name or name[0] in ".-":
        return False
    return all(char.isalnum() or char in "._-" for char in name)


def _prefer(group: list[dict]) -> dict:
    def name(row: dict) -> str:
        return str(row.get("id") or "").split("/", 1)[-1]

    plain = [row for row in group if _stem(name(row)) == name(row)]
    if plain:
        return max(plain, key=lambda row: row.get("createdAt") or "")
    full = [row for row in group if _ends(name(row), "-BF16")]
    if full:
        return max(full, key=lambda row: row.get("createdAt") or "")
    return max(group, key=lambda row: row.get("createdAt") or "")


def choose(rows: list[dict], limit: int = LATEST) -> list[dict]:
    """The newest generative models in an API page, one option per model."""
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        if row.get("pipeline_tag") not in PIPELINES or row.get("private"):
            continue
        repo = str(row.get("id") or "")
        name = repo.split("/", 1)[-1]
        if not _safe(name) or not _safe(_stem(name)):
            continue
        grouped.setdefault(_stem(name), []).append(row)
    ranked = sorted(grouped.values(), key=lambda group: max(row.get("createdAt") or "" for row in group), reverse=True)
    chosen = []
    for group in ranked[:limit]:
        picked = _prefer(group)
        name = str(picked.get("id") or "").split("/", 1)[-1]
        stem = _stem(name)
        chosen.append(
            {
                "token": stem,
                "repo": str(picked.get("id") or ""),
                "label": stem,
                "pipeline": picked.get("pipeline_tag") or "",
                "created_at": picked.get("createdAt") or "",
            }
        )
    return chosen


def fetch_author(author: str, token: str | None = None) -> list[dict]:
    """One page of models for an organization. The caller passes the read token."""
    query = urlencode({"author": author, "sort": "createdAt", "direction": "-1", "limit": "40"})
    request = Request(
        f"{API}?{query}",
        headers={
            "User-Agent": "signals-hardware",
            "Accept": "application/json",
            **({"Authorization": f"Bearer {token}"} if token else {}),
        },
    )
    with urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode())
    if not isinstance(payload, list):
        raise RuntimeError(f"The Hub models API did not return a list for {author}.")
    return payload


def survey(fetch=fetch_author, token: str | None = None) -> dict:
    """Providers and the models the Hub API returned for each author."""
    used = _token() if token is None else token
    providers = []
    for provider in PROVIDERS:
        rows = fetch(provider["author"], used)
        providers.append({**provider, "models": choose(rows)})
    return {"source": API, "providers": providers}


def write_models(record: dict, path: Path | None = None) -> Path:
    target = path or OUT
    target.write_text(json.dumps(record, indent=2) + "\n")
    return target


def load_models(path: Path | None = None) -> dict:
    target = path or OUT
    if not target.is_file():
        return {"source": API, "providers": []}
    return json.loads(target.read_text())
