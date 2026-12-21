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
        assert "No account has opened the site." in saved
        assert "Signed in as" not in saved
    finally:
        httpd.shutdown()


def test_a_cloudflare_setting_can_come_from_dotenv(tmp_path) -> None:
    from signals_hardware.catalog.zcfg_auth import _dotenv_value

    env = tmp_path / ".env"
    env.write_text('CLOUDFLARE_ACCOUNT_ID="account-from-file"\nOTHER=hidden\n')
    assert _dotenv_value(env, "CLOUDFLARE_ACCOUNT_ID") == "account-from-file"
    assert _dotenv_value(env, "MISSING") == ""


def test_a_signed_in_account_is_listed_with_its_pages() -> None:
    from signals_hardware.catalog.cards import seed_types, settings_page
    from signals_hardware.catalog.zcfg_auth import list_visits, shape_visit

    kept = shape_visit(
        {
            "login": "octocat",
            "provider": "github",
            "client": "browser",
            "agent": "Mozilla/5.0",
            "signed_in": "2026-12-21T20:00:00.000Z",
            "last_seen": "2026-12-21T20:04:00.000Z",
            "sign_ins": 1,
            "views": 2,
            "access_token": "must-not-render",
            "pages": [
                {"path": "/self-support", "at": "2026-12-21T20:01:00.000Z", "client": "browser"},
                {"path": "/self-support?token=must-not-render", "at": "2026-12-21T20:02:00.000Z", "client": "browser"},
            ],
        }
    )
    assert kept is not None
    assert kept["pages"] == [
        {"path": "/self-support", "at": "2026-12-21 20:01:00 UTC", "client": "browser"}
    ]
    assert "must-not-render" not in str(kept)
    dropped = shape_visit({"login": "../admin", "pages": [{"path": "/"}]})
    assert dropped is None

    def reader(method, url, token):
        assert method == "GET"
        assert token == "test-token"
        if url.endswith("/keys?prefix=seen%2F"):
            return {"result": [{"name": "seen/octocat"}, {"name": "github-app"}, {"name": "seen/not a login"}]}
        if url.endswith("/values/seen%2Foctocat"):
            return {
                "login": "octocat",
                "provider": "github",
                "client": "script",
                "agent": "python-requests/2",
                "signed_in": "2026-12-21T20:00:00Z",
                "last_seen": "2026-12-21T20:05:00Z",
                "sign_ins": 2,
                "views": 4,
                "pages": [{"path": "/racks", "at": "2026-12-21T20:05:00Z", "client": "script"}],
            }
        if "not" in url:
            return {"login": "not a login"}
        raise AssertionError(url)

    found = list_visits(request=reader, token="test-token", account="account")
    assert found is not None
    assert [row["login"] for row in found] == ["octocat"]
    assert found[0]["client"] == "script"
    assert found[0]["pages"][0]["path"] == "/racks"
    page = settings_page(seed_types(), auth=view(None), visits=found, show_visits=True).decode()
    assert "Accounts that opened the site" in page
    assert "octocat" in page
    assert "/racks" in page
    assert "python-requests/2" in page
    assert "script" in page
    assert "must-not-render" not in page
    assert "Signed in as" not in page
