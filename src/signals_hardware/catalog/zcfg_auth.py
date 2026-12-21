"""Who may open zcfg. Stored on this peer. The public worker only receives a copy.

The provider is a GitHub App or FusionAuth. A blank secret keeps the saved one.
The page never renders a secret. The public site has no setup URL.
"""

from __future__ import annotations

import json
import os
import re
import secrets
from pathlib import Path
from urllib.parse import quote, urlparse

KV_NAMESPACE = "89fae495b0a74a848b301dff8358d846"
KV_KEY = "github-app"
SEEN_PREFIX = "seen/"
CALLBACK = "https://zcfg.zndx.org/auth/callback"
PUBLIC_SITE = "https://zcfg.zndx.org/"
HOMEPAGE = "https://zcfg.zndx.org"
PENDING = "Sign-in update is pending."
REQUIRED = "Sign-in is required."
OPEN = "Sign-in is not required."
UNCONFIRMED = "The public site did not confirm the change."
GITHUB_APP_NAME = "zcfg"
GITHUB_APP_DESCRIPTION = "Sign-in for zcfg."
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
        "enabled": False,
    }


def view(record: dict | None) -> dict:
    """What the settings page may show. Secrets stay off the page."""
    row = record or empty()
    return {
        "provider": row.get("provider") if row.get("provider") in PROVIDERS else "github",
        "github_client_id": str(row.get("github_client_id") or ""),
        "github_secret_set": bool(row.get("github_client_secret"))
        and row.get("github_client_secret") != row.get("github_client_id"),
        "issuer": str(row.get("issuer") or ""),
        "fusionauth_client_id": str(row.get("fusionauth_client_id") or ""),
        "fusionauth_secret_set": bool(row.get("fusionauth_client_secret")),
        "callback": CALLBACK,
        "homepage": HOMEPAGE,
        "github_app_name": GITHUB_APP_NAME,
        "github_app_description": GITHUB_APP_DESCRIPTION,
        "enabled": _enabled(row),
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
    enabled = _flag(fields, "require_sign_in")
    draft = {
        "provider": provider,
        "github_client_id": github_id,
        "github_client_secret": github_secret,
        "issuer": issuer,
        "fusionauth_client_id": fusion_id,
        "fusionauth_client_secret": fusion_secret,
    }
    if github_id and github_secret and github_id == github_secret:
        raise AuthError("That value is the client ID. Generate a client secret on the GitHub App page and paste that.")
    if enabled and not _complete(draft):
        if provider == "github":
            raise AuthError("GitHub needs a client id and a client secret")
        raise AuthError("FusionAuth needs an issuer, a client id, and a client secret")
    session = saved["session_secret"] or secrets.token_hex(32)
    return {**draft, "session_secret": session, "enabled": enabled}


def worker_record(record: dict) -> dict:
    """The copy the public worker reads. One provider, no unused secret."""
    if record.get("provider") == "fusionauth":
        return {
            "provider": "fusionauth",
            "client_id": record["fusionauth_client_id"],
            "client_secret": record["fusionauth_client_secret"],
            "session_secret": record["session_secret"],
            "issuer": record["issuer"].rstrip("/"),
            "enabled": bool(record.get("enabled")),
        }
    return {
        "provider": "github",
        "client_id": record["github_client_id"],
        "client_secret": record["github_client_secret"],
        "session_secret": record["session_secret"],
        "issuer": "",
        "enabled": bool(record.get("enabled")),
    }


def publish(record: dict, request=None, read=None, secrets=None, pause: float = 0.5) -> str:
    """Write the active provider to the public site. Raise if that copy does not match."""
    token = (os.environ.get("CLOUDFLARE_API_TOKEN") or "").strip()
    account = (os.environ.get("CLOUDFLARE_ACCOUNT_ID") or os.environ.get("ZCFG_ACCOUNT_ID") or "").strip()
    if not token or not account:
        raise AuthError("Saved on this peer. The public site was not updated.")
    body = json.dumps(worker_record(record)).encode()
    url = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{account}/storage/kv/namespaces/{KV_NAMESPACE}/values/{KV_KEY}"
    )
    call = request or _put
    call(url, token, body)
    if not _copied(url, token, record, read=read, pause=pause):
        raise AuthError("Saved on this peer. The public site was not updated.")
    writer = secrets
    if writer is None and request is None:
        writer = _put_script_secrets
    if writer is not None:
        writer(account, token, record)
    return notice(record)


def list_visits(request=None, token: str | None = None, account: str | None = None) -> list[dict] | None:
    """Accounts that opened the public site, newest first.

    None means the record could not be read. A test run that does not pass a
    reader gets an empty list, so the suite does not call Cloudflare.
    """
    if request is None and token is None and account is None and os.environ.get("PYTEST_CURRENT_TEST"):
        return []
    used_token = (token if token is not None else _cloudflare_setting("CLOUDFLARE_API_TOKEN")).strip()
    used_account = (
        account
        if account is not None
        else _cloudflare_setting("CLOUDFLARE_ACCOUNT_ID") or _cloudflare_setting("ZCFG_ACCOUNT_ID")
    ).strip()
    if not used_token or not used_account:
        return None
    call = request or _kv
    base = f"https://api.cloudflare.com/client/v4/accounts/{used_account}/storage/kv/namespaces/{KV_NAMESPACE}"
    try:
        listed = call("GET", f"{base}/keys?prefix={quote(SEEN_PREFIX, safe='')}", used_token)
    except Exception:
        return None
    names = []
    for row in (listed or {}).get("result") or []:
        name = str((row or {}).get("name") or "")
        if name.startswith(SEEN_PREFIX) and name != KV_KEY:
            names.append(name)
    found = []
    for name in names[:100]:
        try:
            payload = call("GET", f"{base}/values/{quote(name, safe='')}", used_token)
        except Exception:
            continue
        shaped = shape_visit(payload)
        if shaped:
            found.append(shaped)
    found.sort(key=lambda row: row.get("last_seen") or "", reverse=True)
    return found


def shape_visit(raw) -> dict | None:
    """One stored account. Pages keep their path only. A secret is not a field."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            return None
    if not isinstance(raw, dict):
        return None
    login = str(raw.get("login") or "")
    if not re.fullmatch(r"[A-Za-z0-9@._+-]{1,64}", login):
        return None
    pages = []
    for item in raw.get("pages") or []:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "")
        if not re.fullmatch(r"/[A-Za-z0-9._~/-]{0,119}", path):
            continue
        pages.append({"path": path, "at": _stamp(item.get("at")), "client": _client(item.get("client"))})
    return {
        "login": login,
        "provider": "fusionauth" if raw.get("provider") == "fusionauth" else "github",
        "client": _client(raw.get("client")),
        "agent": _agent(raw.get("agent")),
        "signed_in": _stamp(raw.get("signed_in")),
        "last_seen": _stamp(raw.get("last_seen")),
        "sign_ins": _count(raw.get("sign_ins")),
        "views": _count(raw.get("views")),
        "pages": pages[-40:],
    }


def notice(record: dict) -> str:
    """The credential form saved. The public status line is a separate check."""
    return "Saved."


def interpret_public(status: int, body: str) -> bool | None:
    """Whether the public page is actually requiring a sign-in."""
    if status == 401 and "A sign-in is required" in body:
        return True
    if status == 200 and "A sign-in is required" not in body and 'id="app"' in body:
        return False
    return None


def read_public(fetch=None) -> dict:
    """The sign-in state of the public site. ``active`` is None when it cannot be read."""
    getter = fetch or _fetch_public
    try:
        status, body = getter(PUBLIC_SITE)
    except Exception:
        return {"active": None, "text": UNCONFIRMED}
    active = interpret_public(status, body if isinstance(body, str) else "")
    if active is True:
        return {"active": True, "text": REQUIRED}
    if active is False:
        return {"active": False, "text": OPEN}
    return {"active": None, "text": UNCONFIRMED}


def confirm_public(want: bool, fetch=None, attempts: int = 5, pause: float = 0.4) -> dict:
    """Read the public site until it matches ``want``, or the attempts run out."""
    import time

    last = {"active": None, "text": UNCONFIRMED}
    for attempt in range(attempts):
        last = read_public(fetch)
        if last["active"] is want:
            return last
        if attempt + 1 < attempts and pause:
            time.sleep(pause)
    return last


def _fetch_public(url: str) -> tuple[int, str]:
    import urllib.error
    import urllib.request

    request = urllib.request.Request(url, headers={"accept": "text/html", "user-agent": "zcfg-admin"})
    try:
        response = urllib.request.urlopen(request, timeout=5)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        body = response.read(20000).decode("utf-8", "replace")
        return response.status, body


def _complete(row: dict) -> bool:
    if row.get("provider") == "fusionauth":
        return bool(row.get("issuer") and row.get("fusionauth_client_id") and row.get("fusionauth_client_secret"))
    return bool(row.get("github_client_id") and row.get("github_client_secret"))


def _enabled(row: dict) -> bool:
    """A saved record from before the switch stays on when its provider is complete."""
    if "enabled" in row:
        return bool(row.get("enabled"))
    return _complete(row)


def _flag(fields: dict, name: str) -> bool:
    raw = fields.get(name)
    if raw is None:
        return False
    values = [raw] if isinstance(raw, str) else list(raw)
    return any(str(item).strip().lower() in {"1", "true", "on", "yes"} for item in values)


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


def _copied(url: str, token: str, record: dict, read=None, attempts: int = 6, pause: float = 0.5) -> bool:
    """True once a read of the public copy has the same client secret."""
    import hashlib
    import time

    expect = worker_record(record)
    digest = hashlib.sha256(str(expect.get("client_secret") or "").encode()).hexdigest()
    getter = read or _get
    for attempt in range(attempts):
        try:
            got = getter(url, token)
        except Exception:
            got = None
        if (
            isinstance(got, dict)
            and hashlib.sha256(str(got.get("client_secret") or "").encode()).hexdigest() == digest
            and got.get("client_id") == expect.get("client_id")
            and bool(got.get("enabled")) == bool(expect.get("enabled"))
        ):
            return True
        if attempt + 1 < attempts and pause:
            time.sleep(pause)
    return False


def _get(url: str, token: str) -> dict:
    import urllib.request

    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}", "Cache-Control": "no-cache"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode() or "{}")


def _put_script_secrets(account: str, token: str, record: dict) -> None:
    """Put the GitHub client on the worker so a stale KV read cannot keep the old secret."""
    if record.get("provider") != "github":
        return
    published = worker_record(record)
    for name, text in (
        ("GITHUB_CLIENT_ID", published["client_id"]),
        ("GITHUB_CLIENT_SECRET", published["client_secret"]),
        ("SESSION_SECRET", published["session_secret"]),
    ):
        _put_script_secret(account, token, name, text)


def _put_script_secret(account: str, token: str, name: str, text: str) -> None:
    import urllib.request

    url = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{account}/workers/scripts/zcfg/secrets"
    )
    body = json.dumps({"name": name, "text": text, "type": "secret_text"}).encode()
    request = urllib.request.Request(
        url,
        data=body,
        method="PUT",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        raw = response.read()
    if not raw:
        return
    payload = json.loads(raw.decode() or "{}")
    if payload.get("success") is False:
        raise AuthError("Saved on this peer. The public site was not updated.")


def _cloudflare_setting(name: str) -> str:
    """A Cloudflare setting from the process, then the same dotenv files the engine uses."""
    value = (os.environ.get(name) or "").strip()
    if value:
        return value
    root = Path(__file__).resolve().parents[3]
    for path in (root / ".env", Path("/home/rch/local/.env")):
        if path.is_file():
            found = _dotenv_value(path, name).strip()
            if found:
                return found
    return ""


def _dotenv_value(path: Path, name: str) -> str:
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return ""
    for line in lines:
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        key, _, raw = text.partition("=")
        if key.strip() != name:
            continue
        value = raw.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        return value
    return ""


def _stamp(value) -> str:
    text = str(value or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z", text):
        return ""
    return text[:19].replace("T", " ") + " UTC"


def _count(value) -> int:
    try:
        count = int(value)
    except (TypeError, ValueError):
        return 0
    if count < 0:
        return 0
    return min(count, 1_000_000)


def _client(value) -> str:
    text = str(value or "")
    if text in {"browser", "script", "unknown"}:
        return text
    return "unknown"


def _agent(value) -> str:
    text = "".join(ch for ch in str(value or "") if ch.isprintable() and ch != "\x7f")
    return " ".join(text.split())[:180]


def _kv(method: str, url: str, token: str):
    import urllib.request

    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}", "Cache-Control": "no-cache"},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        raw = response.read().decode() or "{}"
    return json.loads(raw)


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
