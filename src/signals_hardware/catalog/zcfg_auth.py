"""Who may open zcfg. Stored on this peer. The public worker only receives a copy.

The provider is a GitHub App or FusionAuth. A blank secret keeps the saved one.
The page never renders a secret. The public site has no setup URL.
"""

from __future__ import annotations

import base64
import json
import os
import re
import secrets
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote, urlparse

KV_NAMESPACE = "89fae495b0a74a848b301dff8358d846"
KV_KEY = "github-app"
HIT_PREFIX = "hit/"
SYNOPSIS_PREFIX = "synopsis/"
HIT_KEY = "hit-key"
VISIT_GAP_SECONDS = 30 * 60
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
    kept = {
        **draft,
        "session_secret": session,
        "enabled": enabled,
    }
    private = str(saved.get("hit_private_pem") or "")
    if private:
        kept["hit_private_pem"] = private
    return kept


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


def ensure_hit_key(record: dict | None) -> tuple[dict, bool]:
    """Return the peer record and whether a new private key was created.

    The private key stays on this peer. The public worker receives only the
    public half, and it cannot open a session it has sealed.
    """
    current = {**empty(), **(record or {})}
    private = str(current.get("hit_private_pem") or "")
    if private.startswith("-----BEGIN PRIVATE KEY-----"):
        return current, False
    current["hit_private_pem"] = _generate_hit_key()
    return current, True


def hit_public_material(record: dict) -> dict:
    """The public key the worker uses to seal a hit. No private key material."""
    private = str(record.get("hit_private_pem") or "")
    if not private.startswith("-----BEGIN PRIVATE KEY-----"):
        raise AuthError("This peer has no key for sealed sessions.")
    return {"v": 1, "spki": _spki_b64(private)}


def publish_hit_key(record: dict, request=None, token: str | None = None, account: str | None = None) -> bool:
    """Publish the public key. Return false when the public site was not updated."""
    used_token = (token if token is not None else _cloudflare_setting("CLOUDFLARE_API_TOKEN")).strip()
    used_account = (
        account
        if account is not None
        else _cloudflare_setting("CLOUDFLARE_ACCOUNT_ID") or _cloudflare_setting("ZCFG_ACCOUNT_ID")
    ).strip()
    if not used_token or not used_account:
        return False
    body = json.dumps(hit_public_material(record)).encode()
    url = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{used_account}/storage/kv/namespaces/{KV_NAMESPACE}/values/{HIT_KEY}"
    )
    call = request or _put
    call(url, used_token, body)
    return True


def list_visits(
    request=None,
    token: str | None = None,
    account: str | None = None,
    private_pem: str | None = None,
) -> list[dict] | None:
    """Sealed sessions, newest first. None means they could not be opened.

    A test run that does not pass a reader gets an empty list, so the suite
    does not call Cloudflare. Plaintext records are ignored.
    """
    if request is None and token is None and account is None and private_pem is None and os.environ.get("PYTEST_CURRENT_TEST"):
        return []
    if not str(private_pem or "").startswith("-----BEGIN PRIVATE KEY-----"):
        return None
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
        listed = call("GET", f"{base}/keys?prefix={quote(HIT_PREFIX, safe='')}", used_token)
    except Exception:
        return None
    hits = []
    saw_sealed = False
    for row in ((listed or {}).get("result") or [])[:200]:
        name = str((row or {}).get("name") or "")
        if not name.startswith(HIT_PREFIX) or name == HIT_KEY:
            continue
        try:
            payload = call("GET", f"{base}/values/{quote(name, safe='')}", used_token)
        except Exception:
            continue
        if isinstance(payload, dict) and payload.get("v") == 1 and payload.get("ct"):
            saw_sealed = True
        opened = open_hit(payload, private_pem or "")
        if opened:
            hits.append(opened)
    if saw_sealed and not hits:
        return None
    return sessions_from_hits(hits)


def list_synopsis(
    request=None,
    token: str | None = None,
    account: str | None = None,
) -> list[dict] | None:
    """Synopsis form events, newest first. The address is not stored.

    A test run that does not pass a reader gets an empty list.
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
        listed = call("GET", f"{base}/keys?prefix={quote(SYNOPSIS_PREFIX, safe='')}", used_token)
    except Exception:
        return None
    events = []
    for row in ((listed or {}).get("result") or [])[:200]:
        name = str((row or {}).get("name") or "")
        if not name.startswith(SYNOPSIS_PREFIX):
            continue
        try:
            payload = call("GET", f"{base}/values/{quote(name, safe='')}", used_token)
        except Exception:
            continue
        event = _synopsis_event(payload)
        if event:
            events.append(event)
    events.sort(key=lambda item: item["at"], reverse=True)
    return events


def synopsis_tally(events: list[dict] | None) -> dict[str, int]:
    counts = {name: 0 for name in ("sent", "not_onboarded", "destination", "unconfigured", "failed", "invalid", "unknown")}
    for event in events or []:
        outcome = str(event.get("outcome") or "")
        if outcome in counts:
            counts[outcome] += 1
        else:
            counts["failed"] += 1
    counts["total"] = sum(counts.values())
    return counts


def _synopsis_event(payload) -> dict | None:
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except Exception:
            return None
    if not isinstance(payload, dict) or payload.get("v") != 1:
        return None
    if any(key in payload for key in ("email", "to", "address")):
        return None
    outcome = str(payload.get("outcome") or "")
    path = str(payload.get("path") or "")
    at = str(payload.get("at") or "")
    if not outcome or not at or "@" in outcome or "@" in path:
        return None
    return {"at": at, "outcome": outcome, "path": path.split("?", 1)[0][:240]}


def open_hit(payload, private_pem: str) -> dict | None:
    """One sealed hit. A plaintext record does not open."""
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except Exception:
            return None
    if not isinstance(payload, dict) or payload.get("v") != 1:
        return None
    try:
        raw = base64.b64decode(str(payload.get("ct") or ""), validate=True)
    except Exception:
        return None
    plain = _rsa_open(raw, private_pem)
    if not plain:
        return None
    try:
        data = json.loads(plain.decode())
    except Exception:
        return None
    return _shape_hit(data)


def seal_hit(record: dict, hit: dict) -> dict:
    """Seal one hit with this peer's public key. Tests and the worker share the layout."""
    plain = json.dumps(_compact_hit(hit), separators=(",", ":")).encode()
    if len(plain) > 400:
        raise AuthError("That hit does not fit in a sealed session.")
    ciphertext = _rsa_seal(plain, str(record.get("hit_private_pem") or ""))
    return {"v": 1, "ct": base64.b64encode(ciphertext).decode()}


def sessions_from_hits(hits: list[dict]) -> list[dict]:
    """Group hits into visits.

    Hits that carry the data-feed visit number stay on that visit. Older hits
    without one still break after 30 quiet minutes.
    """
    numbered: dict[tuple, list[dict]] = {}
    legacy: dict[str, list[dict]] = {}
    for hit in hits:
        if hit.get("visit_num"):
            key = (hit["login"], hit.get("visid_high"), hit.get("visid_low"), hit["visit_num"])
            numbered.setdefault(key, []).append(hit)
        else:
            legacy.setdefault(hit["login"], []).append(hit)
    sessions = [_session(login, rows) for (login, _high, _low, _num), rows in numbered.items()]
    for login, rows in legacy.items():
        rows.sort(key=lambda item: item.get("at") or "")
        current: list[dict] = []
        previous = None
        for hit in rows:
            moment = _unix(hit.get("at"))
            if current and previous is not None and moment is not None and moment - previous >= VISIT_GAP_SECONDS:
                sessions.append(_session(login, current))
                current = []
            current.append(hit)
            if moment is not None:
                previous = moment
        if current:
            sessions.append(_session(login, current))
    sessions.sort(key=lambda item: item.get("last_seen") or "", reverse=True)
    return sessions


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


def _generate_hit_key() -> str:
    proc = _openssl(
        ["genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:4096"],
        b"",
    )
    if not proc.stdout.startswith(b"-----BEGIN PRIVATE KEY-----"):
        raise AuthError("This peer could not prepare a key for sealed sessions.")
    return proc.stdout.decode()


def _spki_b64(private_pem: str) -> str:
    der = _openssl(["pkey", "-pubout", "-outform", "DER"], private_pem.encode())
    if not der.stdout:
        raise AuthError("This peer could not prepare a key for sealed sessions.")
    return base64.b64encode(der.stdout).decode()


def _rsa_seal(plain: bytes, private_pem: str) -> bytes:
    sealed = _openssl(
        ["pkeyutl", "-encrypt", "-pkeyopt", "rsa_padding_mode:oaep", "-pkeyopt", "rsa_oaep_md:sha256", "-pkeyopt", "rsa_mgf1_md:sha256"],
        plain,
        private_pem=private_pem,
        public=True,
    )
    if not sealed.stdout:
        raise AuthError("This peer could not seal a session.")
    return sealed.stdout


def _rsa_open(ciphertext: bytes, private_pem: str) -> bytes | None:
    opened = _openssl(
        ["pkeyutl", "-decrypt", "-pkeyopt", "rsa_padding_mode:oaep", "-pkeyopt", "rsa_oaep_md:sha256", "-pkeyopt", "rsa_mgf1_md:sha256"],
        ciphertext,
        private_pem=private_pem,
        check=False,
    )
    if opened.returncode != 0 or not opened.stdout:
        return None
    return opened.stdout


def _openssl(args: list[str], payload: bytes, private_pem: str = "", public: bool = False, check: bool = True) -> subprocess.CompletedProcess[bytes]:
    with tempfile.TemporaryDirectory(prefix="zcfg-hit-") as directory:
        key_arg: list[str] = []
        if private_pem:
            path = Path(directory) / ("pub.pem" if public else "key.pem")
            if public:
                path.write_bytes(_openssl(["pkey", "-pubout"], private_pem.encode()).stdout)
            else:
                path.write_text(private_pem)
            path.chmod(0o600)
            key_arg = ["-pubin", "-inkey", str(path)] if public else ["-inkey", str(path)]
        proc = subprocess.run(
            ["openssl", args[0], *key_arg, *args[1:]],
            input=payload,
            capture_output=True,
            check=False,
        )
    if check and proc.returncode != 0:
        raise AuthError("This peer could not open a sealed session.")
    return proc


def _compact_hit(hit: dict) -> dict:
    compact = {
        "login": str(hit.get("login") or "")[:64],
        "provider": "fusionauth" if hit.get("provider") == "fusionauth" else "github",
        "path": str(hit.get("path") or "")[:120],
        "client": _client(hit.get("client")),
        "agent": _agent(hit.get("agent"))[:80],
        "at": str(hit.get("at") or ""),
        "sign_in": bool(hit.get("sign_in") or hit.get("signIn")),
    }
    for source, target in (("visid_high", "vh"), ("visid_low", "vl"), ("visit_num", "vn"), ("visit_page_num", "pn"), ("visit_start", "vs")):
        number = _u32(hit.get(source) if source in hit else hit.get(target))
        if number is not None:
            compact[target] = number
    if hit.get("event") == "synopsis" or hit.get("ev") == "synopsis":
        compact["ev"] = "synopsis"
        outcome = str(hit.get("outcome") or hit.get("oc") or "")
        if re.fullmatch(r"[a-z_]{1,32}", outcome):
            compact["oc"] = outcome
    return compact


def _shape_hit(raw: dict) -> dict | None:
    login = str(raw.get("login") or "")
    if not re.fullmatch(r"[A-Za-z0-9@._+-]{1,64}", login):
        return None
    path = str(raw.get("path") or "")
    if path and not re.fullmatch(r"/[A-Za-z0-9._~/-]{0,119}", path):
        return None
    at = str(raw.get("at") or "")
    if not _stamp(at):
        return None
    shaped = {
        "login": login,
        "provider": "fusionauth" if raw.get("provider") == "fusionauth" else "github",
        "path": path or "/",
        "client": _client(raw.get("client")),
        "agent": _agent(raw.get("agent")),
        "at": at,
        "sign_in": bool(raw.get("sign_in")),
    }
    # Public Adobe Analytics data-feed columns. visid_* is the visitor.
    # visit_num is the visit. event_list marks a synopsis submit on that hit.
    for source, target in (("vh", "visid_high"), ("vl", "visid_low"), ("vn", "visit_num"), ("pn", "visit_page_num"), ("vs", "visit_start")):
        number = _u32(raw.get(source))
        if number is not None:
            shaped[target] = number
    if raw.get("ev") == "synopsis":
        shaped["event"] = "synopsis"
        outcome = str(raw.get("oc") or "")
        if re.fullmatch(r"[a-z_]{1,32}", outcome):
            shaped["outcome"] = outcome
    return shaped


def _u32(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    if 0 <= number <= 0xFFFFFFFF:
        return number
    return None


def _session(login: str, hits: list[dict]) -> dict:
    hits = sorted(hits, key=lambda item: (item.get("visit_page_num") or 0, item.get("at") or ""))
    pages = []
    for hit in hits:
        page = {"path": hit["path"], "at": _stamp(hit.get("at")), "client": hit["client"]}
        if hit.get("event") == "synopsis":
            page["event"] = "synopsis"
            page["outcome"] = hit.get("outcome") or ""
        pages.append(page)
    first = hits[0]
    return {
        "login": login,
        "provider": hits[-1]["provider"],
        "client": hits[-1]["client"],
        "agent": hits[-1]["agent"],
        "visid_high": first.get("visid_high"),
        "visid_low": first.get("visid_low"),
        "visit_num": first.get("visit_num"),
        "started": _stamp(hits[0].get("at")),
        "last_seen": _stamp(hits[-1].get("at")),
        "sign_ins": sum(1 for hit in hits if hit.get("sign_in")),
        "pages": pages[-40:],
    }


def _unix(value) -> int | None:
    text = str(value or "")
    if not _stamp(text):
        return None
    from datetime import datetime, timezone

    moment = datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    return int(moment.timestamp())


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
