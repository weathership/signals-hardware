"""Who may open zcfg. Stored on this peer. The public worker only receives a copy.

The provider is GitHub or FusionAuth. A blank secret keeps the saved one.
The page never renders a secret. The public site has no setup URL.
"""

from __future__ import annotations

import json
import os
import secrets
from urllib.parse import urlparse

KV_NAMESPACE = "89fae495b0a74a848b301dff8358d846"
KV_KEY = "github-app"
CALLBACK = "https://zcfg.zndx.org/auth/callback"
PROVIDERS = ("github", "fusionauth")


class AuthError(ValueError):
    pass


def empty() -> dict:
    return {
        "provider": "github",
        "github_client_id": "",
        "github_client_secret": "",
        "issuer": "",
        "fusionauth_client_id": "",
        "fusionauth_client_secret": "",
        "session_secret": "",
    }


def view(record: dict | None) -> dict:
    """What the settings page may show. Secrets stay off the page."""
    row = record or empty()
    return {
        "provider": row.get("provider") if row.get("provider") in PROVIDERS else "github",
        "github_client_id": str(row.get("github_client_id") or ""),
        "github_secret_set": bool(row.get("github_client_secret")),
        "issuer": str(row.get("issuer") or ""),
        "fusionauth_client_id": str(row.get("fusionauth_client_id") or ""),
        "fusionauth_secret_set": bool(row.get("fusionauth_client_secret")),
        "callback": CALLBACK,
    }


def apply(fields: dict, current: dict | None) -> dict:
    """Merge a settings post onto the saved record. A blank secret is unchanged."""
    saved = {**empty(), **(current or {})}
    provider = str(_first(fields, "provider") or saved["provider"])
    if provider not in PROVIDERS:
        raise AuthError("Choose GitHub or FusionAuth")
    github_id = _first(fields, "github_client_id") or saved["github_client_id"]
    github_secret = _first(fields, "github_client_secret") or saved["github_client_secret"]
    issuer = _issuer(_first(fields, "issuer") or saved["issuer"])
    fusion_id = _first(fields, "fusionauth_client_id") or saved["fusionauth_client_id"]
    fusion_secret = _first(fields, "fusionauth_client_secret") or saved["fusionauth_client_secret"]
    if provider == "github":
        if not github_id or not github_secret:
            raise AuthError("GitHub needs a client id and a client secret")
    else:
        if not issuer or not fusion_id or not fusion_secret:
            raise AuthError("FusionAuth needs an issuer, a client id, and a client secret")
    session = saved["session_secret"] or secrets.token_hex(32)
    return {
        "provider": provider,
        "github_client_id": github_id,
        "github_client_secret": github_secret,
        "issuer": issuer,
        "fusionauth_client_id": fusion_id,
        "fusionauth_client_secret": fusion_secret,
        "session_secret": session,
    }


def worker_record(record: dict) -> dict:
    """The copy the public worker reads. One provider, no unused secret."""
    if record.get("provider") == "fusionauth":
        return {
            "provider": "fusionauth",
            "client_id": record["fusionauth_client_id"],
            "client_secret": record["fusionauth_client_secret"],
            "session_secret": record["session_secret"],
            "issuer": record["issuer"].rstrip("/"),
        }
    return {
        "provider": "github",
        "client_id": record["github_client_id"],
        "client_secret": record["github_client_secret"],
        "session_secret": record["session_secret"],
        "issuer": "",
    }


def publish(record: dict, request=None) -> str:
    """Write the active provider to the zcfg KV key. Returns a short status."""
    token = (os.environ.get("CLOUDFLARE_API_TOKEN") or "").strip()
    if not token:
        return "Saved on this peer. The public site was not updated."
    account = (os.environ.get("CLOUDFLARE_ACCOUNT_ID") or os.environ.get("ZCFG_ACCOUNT_ID") or "").strip()
    if not account:
        return "Saved on this peer. The public site was not updated."
    body = json.dumps(worker_record(record)).encode()
    url = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{account}/storage/kv/namespaces/{KV_NAMESPACE}/values/{KV_KEY}"
    )
    call = request or _put
    call(url, token, body)
    return "Saved. zcfg will use this sign-in."


def _issuer(value: str) -> str:
    text = (value or "").strip().rstrip("/")
    if not text:
        return ""
    parsed = urlparse(text)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise AuthError("FusionAuth issuer must be an https address")
    return text


def _first(fields: dict, name: str) -> str:
    raw = fields.get(name) or [""]
    if isinstance(raw, str):
        return raw.strip()
    return str(raw[0] if raw else "").strip()


def _put(url: str, token: str, body: bytes) -> None:
    import urllib.request

    request = urllib.request.Request(
        url,
        data=body,
        method="PUT",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "text/plain"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        response.read()
