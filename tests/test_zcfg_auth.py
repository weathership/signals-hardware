"""Local authentication settings. Secrets stay off the page and off the public setup URL."""

from urllib.parse import urlencode
from urllib.request import Request, urlopen

from signals_hardware.app import serve
from signals_hardware.catalog.zcfg_auth import apply, notice, view, worker_record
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
    assert notice(closed) == "Saved. zcfg will use this sign-in."
    opened = apply(
        {"provider": ["github"], "github_client_id": ["zcfg-client"], "github_client_secret": [""]},
        closed,
    )
    assert opened["enabled"] is False
    assert opened["github_client_secret"] == "super-secret"
    assert notice(opened) == "Saved. zcfg will not require a sign-in."
    legacy = view({"provider": "github", "github_client_id": "zcfg-client", "github_client_secret": "kept"})
    assert legacy["enabled"] is True
    assert "kept" not in str(legacy)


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
        assert 'name="require_sign_in"' in page
        assert 'class="kumo-switch-hit"' in page
        github, fusion = page.split('class="auth-panel" data-provider="fusionauth"', 1)
        assert "Create GitHub App" in github
        assert "https://github.com/settings/apps/new" in github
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
    finally:
        httpd.shutdown()
