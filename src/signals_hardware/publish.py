"""Publish a redacted snapshot to Workers KV. The token comes from secretspec.

Nothing in this module dials the lab. DNS for zcfg.zndx.org is attempted once.
Later deploys only write the KV value.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

API = "https://api.cloudflare.com/client/v4"


def publish_snapshot(snapshot: dict, code_sha256: str, request=None) -> dict:
    token = (os.environ.get("CLOUDFLARE_API_TOKEN") or "").strip()
    if not token:
        raise SystemExit("CLOUDFLARE_API_TOKEN is unset. Run under secretspec.")
    call = request or _request
    account = _account(call, token)
    namespace = _namespace(call, token, account)
    key = snapshot["id"]
    value = json.dumps({"snapshot": snapshot, "code_sha256": code_sha256})
    call(
        "PUT",
        f"{API}/accounts/{account}/storage/kv/namespaces/{namespace}/values/{key}",
        token,
        value.encode(),
        "text/plain",
    )
    dns = ensure_dns(call, token)
    return {"account": account, "namespace": namespace, "key": key, "dns": dns}


def ensure_dns(call, token: str) -> str:
    zones = call("GET", f"{API}/zones?name=zndx.org", token, None, None)
    result = (zones.get("result") or [])
    if not result:
        return "zone zndx.org not visible to this token. Add proxied CNAME zcfg.zndx.org yourself."
    zone = result[0]["id"]
    existing = call("GET", f"{API}/zones/{zone}/dns_records?name=zcfg.zndx.org", token, None, None)
    if existing.get("result"):
        return "zcfg.zndx.org already exists"
    created = call(
        "POST",
        f"{API}/zones/{zone}/dns_records",
        token,
        json.dumps({"type": "AAAA", "name": "zcfg", "content": "100::", "proxied": True, "ttl": 1}).encode(),
        "application/json",
    )
    if created.get("success"):
        return "created proxied zcfg.zndx.org"
    return "token cannot edit DNS. Create one proxied record: zcfg.zndx.org AAAA 100::."


def _account(call, token: str) -> str:
    explicit = (os.environ.get("ZCFG_ACCOUNT_ID") or "").strip()
    if explicit:
        return explicit
    body = call("GET", f"{API}/accounts", token, None, None)
    accounts = body.get("result") or []
    if not accounts:
        raise SystemExit("token listed no Cloudflare accounts")
    return accounts[0]["id"]


def _namespace(call, token: str, account: str) -> str:
    explicit = (os.environ.get("ZCFG_KV_NAMESPACE") or "").strip()
    if explicit:
        return explicit
    listed = call("GET", f"{API}/accounts/{account}/storage/kv/namespaces", token, None, None)
    for row in listed.get("result") or []:
        if row.get("title") == "ZCFG_PROFILES":
            return row["id"]
    created = call(
        "POST",
        f"{API}/accounts/{account}/storage/kv/namespaces",
        token,
        json.dumps({"title": "ZCFG_PROFILES"}).encode(),
        "application/json",
    )
    if not created.get("success"):
        raise SystemExit("could not create KV namespace ZCFG_PROFILES")
    return created["result"]["id"]


def _request(method: str, url: str, token: str, data: bytes | None, content_type: str | None) -> dict:
    headers = {"Authorization": f"Bearer {token}"}
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            raw = response.read().decode()
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
    if not raw:
        return {}
    return json.loads(raw)


def main() -> None:
    raise SystemExit("publish a snapshot from the engine share action, not from an empty main")


if __name__ == "__main__":
    main()
