"""Live MassedCompute inventory. Read-only.

The hourly flow calls ``gpu_inventory_list`` on
https://vm.massedcompute.com/api/mcp with the bearer token in
``MASSEDCOMPUTE_READ_ONLY``. That key is a secretspec secret. A full-access
key is the wrong credential: launch, restart, and terminate are refused
here before any request is sent.

The snapshot is rental availability for that hour. It is not a line on the
hardware capital bill.
"""

from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

MCP_ENDPOINT = "https://vm.massedcompute.com/api/mcp"
READ_TOOL = "gpu_inventory_list"
ALLOWED_TOOLS = frozenset({READ_TOOL})
FORBIDDEN_TOOLS = frozenset(
    {
        "instances_launch",
        "instances_restart",
        "instances_terminate",
        "ssh_keys_create",
        "ssh_keys_delete",
    }
)
SNAPSHOT = Path(__file__).resolve().parent / "inspections" / "massed-latest.json"
CATALOG = Path(__file__).resolve().parents[3] / "workers" / "zcfg" / "src" / "massed.json"
INVENTORY_URL = "https://vm.massedcompute.com/api/v1/gpu-inventory"
_SECRET_KEYS = {"password", "passwd", "token", "secret", "api_key", "authorization", "bearer"}


def _secret() -> str:
    return os.environ.get("MASSEDCOMPUTE_READ_ONLY", "").strip()


def call_tool(name: str, arguments: dict | None = None, transport=None) -> dict:
    """Call one allowlisted tool. Any other name raises before the network."""
    if name in FORBIDDEN_TOOLS or name not in ALLOWED_TOOLS:
        raise RuntimeError(f"{name} is not a read-only inventory tool")
    key = _secret()
    if not key:
        raise RuntimeError("MASSEDCOMPUTE_READ_ONLY is unset")
    send = transport or _post
    # tools/call is accepted on its own. An initialize at protocol 2025-03-26 is refused.
    return _rpc(send, key, "tools/call", {"name": name, "arguments": arguments or {}})


def read_inventory(transport=None) -> dict:
    """One inventory read. The bearer token is not part of the result."""
    captured_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    key = _secret()
    if not key:
        return {"status": "unavailable", "reason": "MASSEDCOMPUTE_READ_ONLY is unset", "captured_at": captured_at, "tool": READ_TOOL, "offers": []}
    message = call_tool(READ_TOOL, {}, transport)
    if message.get("error"):
        raise RuntimeError("gpu_inventory_list failed")
    result = message.get("result") or {}
    if result.get("isError"):
        raise RuntimeError("gpu_inventory_list failed")
    payload = redact(_payload(result), key)
    offers = listed_offers(payload)
    return {
        "status": "ok",
        "captured_at": captured_at,
        "tool": READ_TOOL,
        "endpoint": MCP_ENDPOINT,
        "offer_count": len(offers),
        "offers": offers,
    }


ARCHITECTURES = ("Blackwell", "Hopper", "Ada", "Ampere")
_CHIP_ORDER = (
    "b300",
    "b200",
    "pro 6000",
    "pro 4500",
    "h200",
    "h100 sxm5",
    "h100 nvl",
    "h100",
    "l40s",
    "l40",
    "6000 ada",
    "a100 sxm",
    "dgx a100",
    "a100",
    "a30",
    "a6000",
    "a5000",
)


def architecture_for(label: str, model: str = "") -> str:
    """The generation named by the inventory text. Latest architectures sort first."""
    text = f"{model} {label}".lower()
    if any(token in text for token in ("blackwell", "b200", "b300")):
        return "Blackwell"
    if any(token in text for token in ("h200", "h100")):
        return "Hopper"
    if any(token in text for token in ("l40", "6000 ada")):
        return "Ada"
    if any(token in text for token in ("a100", "a30", "a6000", "a5000")):
        return "Ampere"
    return ""


def _chip_rank(label: str) -> int:
    text = label.lower()
    for index, token in enumerate(_CHIP_ORDER):
        if token in text:
            return index
    return len(_CHIP_ORDER)


def _sort_offers(rows: list[dict]) -> list[dict]:
    def key(row: dict) -> tuple:
        architecture = row.get("architecture") or ""
        try:
            generation = ARCHITECTURES.index(architecture)
        except ValueError:
            generation = len(ARCHITECTURES)
        return (generation, _chip_rank(str(row.get("label") or "")), int(row.get("gpu_count") or 0), str(row.get("label") or ""))

    return sorted(rows, key=key)


def control_offers(record: dict) -> list[dict]:
    """GPU configurations from one inventory read. CPU machines are not GPU options."""
    rows = []
    for item in record.get("offers") or []:
        if not isinstance(item, dict):
            continue
        instance = item.get("instance_type") if isinstance(item.get("instance_type"), dict) else {}
        specs = instance.get("specs") if isinstance(instance.get("specs"), dict) else {}
        sku = str(item.get("sku") or instance.get("name") or "")
        if not sku.startswith("gpu_") or not sku.replace("_", "").isalnum():
            continue
        try:
            hourly = int(instance.get("price_cents_per_hour", item.get("price_cents_per_hour")))
        except (TypeError, ValueError):
            continue
        label = str(instance.get("description") or instance.get("name") or sku)
        model = str(specs.get("gpu_model") or specs.get("gpu_display_name") or "")
        try:
            vram_gb = int(specs["gpu_vram_gb"]) if specs.get("gpu_vram_gb") is not None else None
        except (TypeError, ValueError):
            vram_gb = None
        try:
            gpu_count = int(specs["gpu_count"]) if specs.get("gpu_count") is not None else None
        except (TypeError, ValueError):
            gpu_count = None
        rows.append(
            {
                "slug": sku,
                "sku": sku,
                "label": label,
                "architecture": architecture_for(label, model),
                "cents_per_hour": hourly,
                "vram_gb": vram_gb,
                "gpu_count": gpu_count,
            }
        )
    return _sort_offers(rows)


def write_catalog(record: dict, path: Path | None = None) -> Path:
    """The configuration page reads this file. The flow rewrites it after each inventory read."""
    target = Path(path) if path is not None else CATALOG
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(
            {
                "source": INVENTORY_URL,
                "captured_at": record.get("captured_at"),
                "offers": control_offers(record),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return target


def write_snapshot(record: dict, path: Path | None = None) -> Path:
    target = Path(path) if path is not None else SNAPSHOT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return target


def redact(value, secret: str = ""):
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if str(key).lower() in _SECRET_KEYS:
                cleaned[key] = "[redacted]"
            else:
                cleaned[key] = redact(item, secret)
        return cleaned
    if isinstance(value, list):
        return [redact(item, secret) for item in value]
    if isinstance(value, str) and secret and secret in value:
        return value.replace(secret, "[redacted]")
    return value


def listed_offers(payload) -> list:
    """A list of offers, or the sku map MassedCompute returns as gpu_inventory."""
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    for key in ("offers", "inventory", "gpus", "gpu_inventory"):
        if key not in payload:
            continue
        value = payload[key]
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            rows = []
            for sku, item in value.items():
                if isinstance(item, dict):
                    rows.append({"sku": str(sku), **item})
                else:
                    rows.append({"sku": str(sku)})
            return rows
    return []


def _payload(result: dict):
    content = result.get("content")
    if isinstance(content, list):
        texts = [item.get("text", "") for item in content if isinstance(item, dict) and item.get("type") == "text"]
        joined = "\n".join(text for text in texts if text)
        if joined:
            try:
                return json.loads(joined)
            except json.JSONDecodeError:
                return {"text": joined}
    if "structuredContent" in result:
        return result["structuredContent"]
    return result


def _rpc(send, key: str, method: str, params: dict) -> dict:
    body = {"jsonrpc": "2.0", "method": method, "params": params}
    if not method.startswith("notifications/"):
        body["id"] = 1
    raw = send(body, key)
    if method.startswith("notifications/"):
        return {}
    parsed = _parse(raw)
    return parsed


def _parse(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("{"):
        return json.loads(text)
    for line in text.splitlines():
        if line.startswith("data:"):
            payload = line[5:].strip()
            if payload and payload != "[DONE]":
                return json.loads(payload)
    raise RuntimeError("MassedCompute returned an unreadable MCP response")


def _post(body: dict, key: str) -> str:
    data = json.dumps(body).encode()
    request = urllib.request.Request(
        MCP_ENDPOINT,
        data=data,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "signals-hardware-catalog/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode()
