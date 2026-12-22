"""Local authentication settings. Secrets stay off the page and off the public setup URL."""

from urllib.parse import urlencode
from urllib.request import Request, urlopen

from signals_hardware.app import serve
from signals_hardware.catalog.zcfg_auth import OPEN, REQUIRED, apply, confirm_public, notice, view, worker_record
from signals_hardware.store import MemoryStore


def test_a_blank_secret_keeps_the_saved_one_and_the_page_hides_it() -> None:
    saved = apply(
        {"provider": ["github"], "github_client_id": ["zcfg-client"], "github_client_secret": ["super-secret"]},
        None,
    )
    again = apply({"provider": ["github"], "github_client_id": ["zcfg-client"], "github_client_secret": [""]}, saved)
    assert again["github_client_secret"] == "super-secret"
    shown = view(again)
    assert shown["github_secret_set"] is True
    assert "super-secret" not in str(shown)
    public = worker_record(again)
    assert public["provider"] == "github"
    assert public["client_id"] == "zcfg-client"
    assert "fusionauth_client_secret" not in public


def test_require_sign_in_stays_off_until_the_provider_is_complete() -> None:
    saved = apply({"provider": ["github"], "github_client_id": ["zcfg-client"]}, None)
    assert saved["enabled"] is False
    assert worker_record(saved)["enabled"] is False
    try:
        apply({"provider": ["github"], "require_sign_in": ["1"], "github_client_id": ["zcfg-client"]}, saved)
    except ValueError as exc:
        assert "secret" in str(exc)
    else:
        raise AssertionError("sign-in was enabled without a secret")
    closed = apply(
        {
            "provider": ["github"],
            "require_sign_in": ["1"],
            "github_client_id": ["zcfg-client"],
            "github_client_secret": ["super-secret"],
        },
        saved,
    )
    assert closed["enabled"] is True
    assert worker_record(closed)["enabled"] is True
    assert notice(closed) == "Saved."
    opened = apply(
        {"provider": ["github"], "github_client_id": ["zcfg-client"], "github_client_secret": [""]},
        closed,
    )
    assert opened["enabled"] is False
    assert opened["github_client_secret"] == "super-secret"
    assert notice(opened) == "Saved."
    legacy = view({"provider": "github", "github_client_id": "zcfg-client", "github_client_secret": "kept"})
    assert legacy["enabled"] is True
    assert "kept" not in str(legacy)


def test_the_public_site_is_read_until_sign_in_is_required() -> None:
    calls = {"n": 0}

    def fetch(url):
        calls["n"] += 1
        assert url == "https://zcfg.zndx.org/"
        if calls["n"] < 3:
            return 200, '<main id="app"></main>'
        return 401, "<p>A sign-in is required.</p>"

    result = confirm_public(True, fetch=fetch, pause=0)
    assert result["active"] is True
    assert result["text"] == REQUIRED
    assert calls["n"] == 3
    opened = confirm_public(False, fetch=lambda url: (200, '<main id="app"></main>'), pause=0)
    assert opened["text"] == OPEN


def test_the_toggle_checks_the_public_site_without_replacing_the_page(monkeypatch) -> None:
    import json

    from signals_hardware.store import MemoryStore
    import signals_hardware.app as appmod

    store = MemoryStore()
    store.save_zcfg_auth(
        apply(
            {
                "provider": ["github"],
                "github_client_id": ["zcfg-client"],
                "github_client_secret": ["super-secret"],
            },
            None,
        )
    )
    published = []

    def fake_publish(record):
        published.append(bool(record.get("enabled")))
        return "Saved."

    monkeypatch.setattr(appmod, "_auth_store", lambda: store)
    monkeypatch.setattr("signals_hardware.catalog.zcfg_auth.publish", fake_publish)
    monkeypatch.setattr(
        "signals_hardware.catalog.zcfg_auth.read_public",
        lambda fetch=None: {"active": False, "text": OPEN},
    )

    class Client:
        def list_card_types(self):
            return []

    monkeypatch.setattr(appmod, "_client", lambda: Client())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/settings", timeout=2) as response:
            page = response.read().decode()
        assert 'id="sign-in-status"' in page
        assert page.count('id="sign-in-status"') == 1 or 'getElementById("sign-in-status")' in page
        assert ">Saved.<" not in page
        assert "Sign-in update is pending." in page
        assert "/settings/authentication/sign-in" in page
        with urlopen(f"http://127.0.0.1:{port}/settings/authentication/sign-in", timeout=2) as response:
            current = json.loads(response.read().decode())
        assert current == {"active": False, "text": OPEN}
        request = Request(
            f"http://127.0.0.1:{port}/settings/authentication/sign-in",
            data=b"require_sign_in=1",
            method="POST",
        )
        with urlopen(request, timeout=2) as response:
            assert response.headers["Content-Type"].startswith("application/json")
            changed = json.loads(response.read().decode())
        assert changed["pending"] is True
        assert changed["text"] == "Sign-in update is pending."
        assert changed["active"] is None
        assert store.zcfg_auth()["enabled"] is True
        assert published == [True]
        assert "super-secret" not in json.dumps(changed)
    finally:
        httpd.shutdown()


def test_saving_publishes_the_secret_before_it_finishes(monkeypatch) -> None:
    import json

    from signals_hardware.catalog.zcfg_auth import publish

    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    record = apply(
        {
            "provider": ["github"],
            "require_sign_in": ["1"],
            "github_client_id": ["zcfg-client"],
            "github_client_secret": ["a-real-client-secret-value"],
        },
        None,
    )
    seen = {"reads": 0, "secrets": []}

    def put(url, token, body):
        seen["body"] = json.loads(body)
        assert token == "token"
        assert "/account/" in url

    def read(url, token):
        seen["reads"] += 1
        if seen["reads"] == 1:
            return {"client_id": "zcfg-client", "client_secret": "zcfg-client", "enabled": True}
        return seen["body"]

    def secrets(account, token, saved):
        seen["secrets"].append(saved["github_client_secret"])
        assert account == "account"

    assert publish(record, request=put, read=read, secrets=secrets, pause=0) == "Saved."
    assert seen["body"]["client_secret"] == "a-real-client-secret-value"
    assert seen["reads"] == 2
    assert seen["secrets"] == ["a-real-client-secret-value"]


def test_a_client_id_is_not_accepted_as_the_client_secret() -> None:
    try:
        apply(
            {
                "provider": ["github"],
                "github_client_id": ["Iv23exampleclientid1"],
                "github_client_secret": ["Iv23exampleclientid1"],
                "require_sign_in": ["1"],
            },
            None,
        )
    except ValueError as exc:
        assert "client ID" in str(exc)
    else:
        raise AssertionError("the client id was stored as the secret")


def test_fusionauth_requires_an_https_issuer() -> None:
    try:
        apply(
            {
                "provider": ["fusionauth"],
                "issuer": ["http://auth.example.com"],
                "fusionauth_client_id": ["app"],
                "fusionauth_client_secret": ["secret"],
            },
            None,
        )
    except ValueError as exc:
        assert "https" in str(exc)
    else:
        raise AssertionError("an http issuer was accepted")
    saved = apply(
        {
            "provider": ["fusionauth"],
            "issuer": ["https://auth.example.com/"],
            "fusionauth_client_id": ["app"],
            "fusionauth_client_secret": ["secret"],
        },
        None,
    )
    assert saved["issuer"] == "https://auth.example.com"
    assert worker_record(saved)["issuer"] == "https://auth.example.com"
    assert worker_record(saved)["client_secret"] == "secret"


def test_a_saved_secret_is_still_there_on_the_next_read(monkeypatch) -> None:
    monkeypatch.delenv("HARDWARE_DATABASE_URL", raising=False)
    import signals_hardware.app as appmod

    monkeypatch.setattr(appmod, "_auth_store_singleton", None)
    monkeypatch.setattr(
        "signals_hardware.catalog.zcfg_auth.publish",
        lambda record: "Saved on this peer. The public site was not updated.",
    )

    class Client:
        def list_card_types(self):
            return []

    monkeypatch.setattr(appmod, "_client", lambda: Client())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        body = urlencode(
            {
                "provider": "github",
                "require_sign_in": "1",
                "github_client_id": "zcfg-client",
                "github_client_secret": "super-secret",
            }
        ).encode()
        request = Request(f"http://127.0.0.1:{port}/settings/authentication", data=body, method="POST")
        with urlopen(request, timeout=2) as response:
            saved = response.read().decode()
        assert "A secret is saved." in saved
        assert "zcfg-client" in saved
        assert "super-secret" not in saved
        with urlopen(f"http://127.0.0.1:{port}/settings", timeout=2) as response:
            again = response.read().decode()
        assert "A secret is saved." in again
        assert "zcfg-client" in again
        assert "super-secret" not in again
    finally:
        httpd.shutdown()
        appmod._auth_store_singleton = None


def test_the_settings_page_has_an_authentication_block_and_the_aegir_icon(monkeypatch) -> None:
    from pathlib import Path

    shell = Path("src/signals_hardware/shell.py").read_text()
    assert 'viewBox="64 64 896 896"' in shell
    assert "M924.8 625.7" in shell
    store = MemoryStore()
    store.save_zcfg_auth(
        apply(
            {"provider": ["github"], "github_client_id": ["zcfg-client"], "github_client_secret": ["super-secret"]},
            None,
        )
    )

    class Client:
        def list_card_types(self):
            return []

        def save_card_types(self, payload):
            return payload["types"]

        def list_inventory(self):
            return {"lines": []}

    import signals_hardware.app as appmod

    monkeypatch.setattr(appmod, "_client", lambda: Client())
    monkeypatch.setattr(appmod, "_auth_store", lambda: store)
    monkeypatch.setattr("signals_hardware.catalog.zcfg_auth.publish", lambda record: "Saved on this peer. The public site was not updated.")
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/settings", timeout=2) as response:
            page = response.read().decode()
        assert 'id="authentication"' in page
        assert "FusionAuth" in page
        assert "GitHub" in page
        assert "Who may open zcfg" not in page
        assert "Register the callback" not in page
        assert "Signed in as" not in page
        assert "active GitHub CLI account" not in page
        assert "Require sign-in" in page
        assert "Positron" in page
        assert "Fiord Color" in page
        assert "Dark Matter" in page
        assert 'name="style_light"' in page
        assert 'name="style_dark"' in page
        assert page.find('id="mode-toggle"') < page.find('href="/settings"')
        assert "M116,36V20" in page
        assert 'name="require_sign_in"' in page
        assert 'class="kumo-switch-hit"' in page
        github, fusion = page.split('class="auth-panel" data-provider="fusionauth"', 1)
        assert "Create GitHub App" in github
        assert "https://github.com/settings/apps/zndx-zcfg" in github
        assert "https://github.com/settings/apps/new" in github
        assert "redirect_uri is not associated" in github
        assert "GitHub App name" in github
        assert "Homepage URL" in github
        assert "Redirect URI" in github
        assert "https://zcfg.zndx.org/auth/callback" in github
        assert "turn Active off" in github
        assert "No access" in github
        assert "Any account" in github
        assert "Enable Device Flow unchecked" in github
        assert 'name="issuer"' not in github
        assert 'name="issuer"' in fusion
        assert "Create GitHub App" not in fusion
        assert "Webhook" not in fusion
        assert "super-secret" not in page
        assert "zcfg-client" in page
        assert "bg-kumo-control" in page
        assert 'data-theme="kumo"' in page
        body = urlencode(
            {
                "provider": "fusionauth",
                "issuer": "https://auth.example.com",
                "fusionauth_client_id": "fa-app",
                "fusionauth_client_secret": "fa-secret",
                "github_client_id": "zcfg-client",
            }
        ).encode()
        request = Request(f"http://127.0.0.1:{port}/settings/authentication", data=body, method="POST")
        with urlopen(request, timeout=2) as response:
            saved = response.read().decode()
        assert "fa-secret" not in saved
        assert "https://auth.example.com" in saved
        assert "No sealed session has been opened." in saved
        assert "Signed in as" not in saved
    finally:
        httpd.shutdown()


def test_a_cloudflare_setting_can_come_from_dotenv(tmp_path) -> None:
    from signals_hardware.catalog.zcfg_auth import _dotenv_value

    env = tmp_path / ".env"
    env.write_text('CLOUDFLARE_ACCOUNT_ID="account-from-file"\nOTHER=hidden\n')
    assert _dotenv_value(env, "CLOUDFLARE_ACCOUNT_ID") == "account-from-file"
    assert _dotenv_value(env, "MISSING") == ""


def test_a_sealed_session_opens_only_with_the_peer_key() -> None:
    from signals_hardware.catalog.cards import seed_types, settings_page
    from signals_hardware.catalog.zcfg_auth import (
        ensure_hit_key,
        hit_public_material,
        list_visits,
        open_hit,
        seal_hit,
        sessions_from_hits,
    )

    record, created = ensure_hit_key(apply(
        {"provider": ["github"], "github_client_id": ["zcfg-client"], "github_client_secret": ["super-secret"]},
        None,
    ))
    assert created is True
    pem = record["hit_private_pem"]
    assert pem.startswith("-----BEGIN PRIVATE KEY-----")
    again = apply({"provider": ["github"], "github_client_id": ["zcfg-client"], "github_client_secret": [""]}, record)
    assert again["hit_private_pem"] == pem
    assert "PRIVATE KEY" not in str(view(record))
    assert "PRIVATE KEY" not in str(worker_record(record))
    public = hit_public_material(record)
    assert public["v"] == 1
    assert "PRIVATE" not in public["spki"]

    first = seal_hit(record, {
        "login": "octocat",
        "provider": "github",
        "path": "/self-support",
        "client": "script",
        "agent": "python-requests/2",
        "at": "2026-12-21T20:00:00.000Z",
        "sign_in": True,
        "access_token": "must-not-render",
    })
    second = seal_hit(record, {
        "login": "octocat",
        "provider": "github",
        "path": "/racks",
        "client": "script",
        "agent": "python-requests/2",
        "at": "2026-12-21T20:40:00.000Z",
        "sign_in": False,
    })
    assert "octocat" not in first["ct"]
    assert open_hit({"login": "octocat", "access_token": "must-not-render"}, pem) is None
    opened = open_hit(first, pem)
    assert opened is not None
    assert opened["login"] == "octocat"
    assert "must-not-render" not in str(opened)
    assert len(sessions_from_hits([opened, open_hit(second, pem)])) == 2

    def reader(method, url, token):
        assert method == "GET"
        assert token == "test-token"
        if "prefix=hit%2F" in url:
            return {"result": [{"name": "hit/one"}, {"name": "hit/plain"}, {"name": "hit-key"}, {"name": "seen/octocat"}, {"name": "github-app"}]}
        if url.endswith("/values/hit%2Fone"):
            return first
        if url.endswith("/values/hit%2Fplain"):
            return {"login": "hidden-login", "access_token": "must-not-render"}
        raise AssertionError(url)

    found = list_visits(request=reader, token="test-token", account="account", private_pem=pem)
    assert found is not None
    assert [row["login"] for row in found] == ["octocat"]
    assert found[0]["pages"][0]["path"] == "/self-support"
    assert "hidden-login" not in str(found)
    page = settings_page(seed_types(), auth=view(record), visits=found, show_visits=True).decode()
    assert "Signed-in sessions" in page
    assert "octocat" in page
    assert "/self-support" in page
    assert "python-requests/2" in page
    assert "PRIVATE KEY" not in page
    assert "super-secret" not in page
    assert "must-not-render" not in page
    assert "hidden-login" not in page
    assert "Signed in as" not in page


def test_a_synopsis_hit_stays_on_the_same_visit_as_the_click_stream() -> None:
    from signals_hardware.catalog.cards import seed_types, settings_page
    from signals_hardware.catalog.zcfg_auth import sessions_from_hits, synopsis_tally

    page_hit = {
        "login": "octocat",
        "provider": "github",
        "path": "/1m/racks/2",
        "client": "browser",
        "agent": "Safari",
        "at": "2026-12-22T12:00:00Z",
        "sign_in": False,
        "visid_high": 11,
        "visid_low": 22,
        "visit_num": 4,
        "visit_page_num": 3,
        "visit_start": 1_766_400_000,
    }
    form_hit = {
        **page_hit,
        "at": "2026-12-22T12:00:05Z",
        "visit_page_num": 4,
        "event": "synopsis",
        "outcome": "not_onboarded",
    }
    other_visit = {**page_hit, "visit_num": 5, "visit_page_num": 1, "at": "2026-12-22T13:00:00Z", "path": "/2m"}
    visits = sessions_from_hits([page_hit, form_hit, other_visit])
    assert len(visits) == 2
    same = next(row for row in visits if row["visit_num"] == 4)
    assert same["visid_high"] == 11 and same["visid_low"] == 22
    assert [page["path"] for page in same["pages"]] == ["/1m/racks/2", "/1m/racks/2"]
    assert same["pages"][1]["event"] == "synopsis"
    assert same["pages"][1]["outcome"] == "not_onboarded"
    events = []
    for visit in visits:
        for page in visit["pages"]:
            if page.get("event") == "synopsis":
                events.append({"outcome": page["outcome"]})
    assert synopsis_tally(events)["not_onboarded"] == 1
    shown = settings_page(seed_types(), auth=view({}), visits=visits, show_visits=True).decode()
    assert "Synopsis requests" in shown
    assert "1 not onboarded" in shown
    assert "visit 4" in shown
    assert "visitor 11.22" in shown
