"""Open-weight collections from the Hugging Face Hub API.

The Hub serves GET https://huggingface.co/api/collections. A Metaflow step
calls that endpoint. It does not crawl a page. HF_READ_TOKEN is a secretspec
read token. Public collections still list when the token is unset.

The option is a vendor collection, not every repository. A catalog index is
a collection whose items are other collections. It is used when the sum of
its children's upvotes is at least the highest upvote count of any single
model collection. Otherwise a generative collection is on the surface when
its newest model was created within 120 days of the newest such collection,
and its upvotes are at least a tenth of that generation's leader. A later
edit does not move the birth date. A collection of weight-format repos is
not a separate option.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API = "https://huggingface.co/api/models"
COLLECTIONS = "https://huggingface.co/api/collections"
PIPELINES = frozenset({"text-generation", "image-text-to-text"})
VOTE_SHARE = 0.1
GENERATION_DAYS = 120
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


def collection_token(slug: str) -> str:
    """The path token for a collection slug, without the Hub's trailing id."""
    name = str(slug or "").split("/")[-1]
    if len(name) > 25 and name[-25] == "-" and all(char in "0123456789abcdef" for char in name[-24:]):
        name = name[:-25]
    return name


def _item_id(item: dict) -> str:
    return str(item.get("id") or "")


def _is_collection_item(item: dict) -> bool:
    if item.get("type") == "collection":
        return True
    item_id = _item_id(item)
    return bool(item_id) and "/" not in item_id and item.get("type") not in {"model", "dataset", "paper", "space"}


def _is_model_item(item: dict) -> bool:
    if item.get("type") in {"dataset", "paper", "space", "collection"}:
        return False
    if item.get("type") == "model":
        return True
    return "/" in _item_id(item)


def _born(collection: dict, created: dict[str, str], pipelines: dict[str, str]) -> str:
    stamps = []
    for item in collection.get("items") or []:
        if not isinstance(item, dict) or not _is_model_item(item):
            continue
        item_id = _item_id(item)
        if pipelines.get(item_id) not in PIPELINES:
            continue
        stamp = created.get(item_id) or ""
        if stamp:
            stamps.append(stamp)
    return max(stamps) if stamps else ""


def _catalog_index(collections: list[dict]) -> dict | None:
    """The collection-of-collections whose children carry the most upvotes."""
    best = None
    best_score = -1
    direct_max = 0
    for collection in collections:
        items = [item for item in collection.get("items") or [] if isinstance(item, dict)]
        if not items:
            continue
        if all(_is_model_item(item) for item in items):
            direct_max = max(direct_max, int(collection.get("upvotes") or 0))
        if all(_is_collection_item(item) for item in items):
            score = sum(int(item.get("upvotes") or 0) for item in items)
            if score > best_score:
                best = collection
                best_score = score
    if best is None or best_score <= 0 or best_score < direct_max:
        return None
    return best


def _format_only(collection: dict) -> bool:
    names = []
    for item in collection.get("items") or []:
        if isinstance(item, dict) and _is_model_item(item):
            names.append(_item_id(item).split("/")[-1])
    return bool(names) and all(_stem(name) != name for name in names)


def _frontier(collections: list[dict], created: dict[str, str], pipelines: dict[str, str]) -> list[dict]:
    """Generative collections born in the current 120-day generation."""
    ranked = []
    for collection in collections:
        items = [item for item in collection.get("items") or [] if isinstance(item, dict)]
        if any(_is_collection_item(item) for item in items) or _format_only(collection):
            continue
        born = _born(collection, created, pipelines)
        if born:
            ranked.append((born, int(collection.get("upvotes") or 0), collection))
    if not ranked:
        return []
    newest = max(_seconds(born) for born, _votes, _collection in ranked)
    window = [row for row in ranked if newest - _seconds(row[0]) <= GENERATION_DAYS * 86400]
    window.sort(key=lambda row: row[0], reverse=True)
    leader = max(votes for _born, votes, _collection in window)
    floor = leader * VOTE_SHARE
    return [collection for _born, votes, collection in window if votes >= floor]


def _seconds(stamp: str) -> int:
    text = stamp.replace("Z", "+00:00")
    from datetime import datetime

    try:
        return int(datetime.fromisoformat(text).timestamp())
    except ValueError:
        return 0


def _option(collection: dict, created: dict[str, str], pipelines: dict[str, str]) -> dict | None:
    token = collection_token(str(collection.get("slug") or ""))
    if not _safe(token):
        return None
    members = []
    for item in collection.get("items") or []:
        if isinstance(item, dict) and _is_model_item(item) and pipelines.get(_item_id(item)) in PIPELINES:
            members.append(_item_id(item))
    return {
        "token": token,
        "label": str(collection.get("title") or token),
        "repo": str(collection.get("slug") or ""),
        "upvotes": int(collection.get("upvotes") or 0),
        "born": _born(collection, created, pipelines),
        "members": members,
    }


def surface(collections: list[dict], models: list[dict]) -> list[dict]:
    """The collections this vendor shows. An edit to an old model does not count."""
    created = {str(row.get("id") or ""): str(row.get("createdAt") or "") for row in models}
    pipelines = {str(row.get("id") or ""): str(row.get("pipeline_tag") or "") for row in models}
    index = _catalog_index(collections)
    chosen = list(index.get("items") or []) if index is not None else _frontier(collections, created, pipelines)
    options = []
    for collection in chosen:
        if not isinstance(collection, dict):
            continue
        option = _option(collection, created, pipelines)
        if option is not None:
            options.append(option)
    return options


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


def _headers(token: str) -> dict[str, str]:
    headers = {"User-Agent": "signals-hardware", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _get_json(url: str, token: str) -> tuple[object, str]:
    request = Request(url, headers=_headers(token))
    with urlopen(request, timeout=30) as response:
        link = response.headers.get("Link") or ""
        return json.loads(response.read().decode()), link


def _next_link(header: str) -> str:
    for part in header.split(","):
        if 'rel="next"' not in part:
            continue
        start = part.find("<")
        end = part.find(">")
        if start >= 0 and end > start:
            return part[start + 1 : end]
    return ""


def fetch_collections(owner: str, token: str | None = None) -> list[dict]:
    """The owner's collections. A following page is read when the Hub sends one."""
    used = token or ""
    url = f"{COLLECTIONS}?{urlencode({'owner': owner, 'limit': '100'})}"
    rows: list[dict] = []
    for _page in range(3):
        payload, link = _get_json(url, used)
        if not isinstance(payload, list):
            raise RuntimeError(f"The Hub collections API did not return a list for {owner}.")
        rows.extend(item for item in payload if isinstance(item, dict))
        url = _next_link(link)
        if not url:
            break
    return rows


def fetch_collection(slug: str, token: str | None = None) -> dict:
    """One collection, including the items a list response truncates."""
    payload, _link = _get_json(f"{COLLECTIONS}/{slug}", token or "")
    if not isinstance(payload, dict):
        raise RuntimeError(f"The Hub collections API did not return {slug}.")
    return payload


def fetch_model(repo_id: str, token: str | None = None) -> dict:
    """Created date and pipeline for one repository the collections list did not date."""
    payload, _link = _get_json(f"{API}/{repo_id}", token or "")
    return payload if isinstance(payload, dict) else {}


def fetch_author(author: str, token: str | None = None) -> list[dict]:
    """One page of models for an organization. The caller passes the read token."""
    query = urlencode({"author": author, "sort": "createdAt", "direction": "-1", "limit": "100"})
    payload, _link = _get_json(f"{API}?{query}", token or "")
    if not isinstance(payload, list):
        raise RuntimeError(f"The Hub models API did not return a list for {author}.")
    return payload


def _indexes(collections: list[dict]) -> list[dict]:
    found = []
    for collection in collections:
        items = [item for item in collection.get("items") or [] if isinstance(item, dict)]
        if items and any(_is_collection_item(item) for item in items):
            found.append(collection)
    return found


def _dated(models: list[dict], collections: list[dict], lookup, token: str) -> list[dict]:
    """The author page, plus one model from each voted collection the page did not include."""
    known = {str(row.get("id") or "") for row in models}
    extra = list(models)
    looked = 0
    ranked = sorted(collections, key=lambda row: int(row.get("upvotes") or 0), reverse=True)
    for collection in ranked:
        if looked >= 20:
            break
        if any(str(row.get("id") or "") in known for row in collection.get("items") or [] if isinstance(row, dict)):
            continue
        for item in collection.get("items") or []:
            if not isinstance(item, dict) or not _is_model_item(item):
                continue
            info = lookup(_item_id(item), token)
            looked += 1
            if info:
                extra.append(info)
                known.add(str(info.get("id") or _item_id(item)))
            break
    return extra


def survey(collections_for=fetch_collections, one_collection=fetch_collection, models_for=fetch_author, model_lookup=fetch_model, token: str | None = None) -> dict:
    """Providers and the collections the heuristic keeps for each author."""
    used = _token() if token is None else token
    providers = []
    for provider in PROVIDERS:
        listed = collections_for(provider["author"], used)
        full = []
        for collection in listed:
            slug = str(collection.get("slug") or "")
            if slug and collection in _indexes(listed):
                full.append(one_collection(slug, used))
            else:
                full.append(collection)
        models = _dated(models_for(provider["author"], used), full, model_lookup, used)
        providers.append({**provider, "models": surface(full, models)})
    return {"source": COLLECTIONS, "providers": providers}


def write_models(record: dict, path: Path | None = None) -> Path:
    target = path or OUT
    target.write_text(json.dumps(record, indent=2) + "\n")
    return target


def load_models(path: Path | None = None) -> dict:
    target = path or OUT
    if not target.is_file():
        return {"source": API, "providers": []}
    return json.loads(target.read_text())
