"""The admin reads the GitHub CLI without taking its token."""

from urllib.parse import urlencode
from urllib.request import Request, urlopen

from signals_hardware.catalog.github_cli import GithubCliError, status, use_account


def test_status_reads_the_signed_in_accounts() -> None:
    calls = []

    def run(args):
        calls.append(args)
        return '[{"login":"rch","active":true},{"login":"other","active":false}]'

    row = status(run=run)
    assert row["installed"] is True
    assert row["login"] == "rch"
    assert row["accounts"] == [
        {"login": "rch", "active": True},
        {"login": "other", "active": False},
    ]
    assert calls[0][:4] == ["auth", "status", "--hostname", "github.com"]
    assert "--no-refresh" in calls[0]
    assert "--show-token" not in calls[0]
    assert "token" not in calls[0]


def test_a_token_in_cli_output_is_not_kept() -> None:
    def run(args):
        return '[{"login":"rch","active":true,"token":"gho_secretvalue"}]'

    row = status(run=run)
    assert row["login"] == ""
    assert row["accounts"] == []
    assert "gho_" not in str(row)
    assert "secretvalue" not in str(row)


def test_switch_uses_only_a_known_account() -> None:
    calls = []

    def run(args):
        calls.append(list(args))
        if args[:2] == ["auth", "status"]:
            return '[{"login":"rch","active":true},{"login":"other","active":false}]'
        if args[:2] == ["auth", "switch"]:
            return ""
        raise AssertionError(args)

    assert use_account("other", run=run) == "GitHub CLI now uses other."
    assert ["auth", "switch", "--hostname", "github.com", "--user", "other"] in calls
    try:
        use_account("root", run=run)
    except GithubCliError as exc:
        assert "not signed in" in str(exc)
    else:
        raise AssertionError("an unknown account was accepted")
    assert all(call[-1] != "root" for call in calls)
    calls.clear()
    try:
        use_account("other;rm", run=run)
    except GithubCliError as exc:
        assert "Choose" in str(exc)
    else:
        raise AssertionError("a login with a command separator was accepted")
    assert calls == []


def test_the_settings_page_can_switch_the_cli_account(monkeypatch) -> None:
    from signals_hardware.app import serve
    from signals_hardware.store import MemoryStore

    seen = []
    monkeypatch.setattr(
        "signals_hardware.catalog.github_cli.status",
        lambda: {
            "installed": True,
            "login": "rch",
            "accounts": [
                {"login": "rch", "active": True},
                {"login": "other", "active": False},
            ],
            "detail": "",
        },
    )
    monkeypatch.setattr(
        "signals_hardware.catalog.github_cli.use_account",
        lambda login: seen.append(login) or "GitHub CLI now uses other.",
    )

    class Client:
        def list_card_types(self):
            return []

    import signals_hardware.app as appmod

    monkeypatch.setattr(appmod, "_client", lambda: Client())
    monkeypatch.setattr(appmod, "_auth_store", lambda: MemoryStore())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/settings", timeout=2) as response:
            page = response.read().decode()
        assert "Signed in as rch." in page
        assert "Make other the active GitHub CLI account" in page
        assert "gho_" not in page
        assert 'action="/settings/github-cli"' in page
        body = urlencode({"login": "other"}).encode()
        request = Request(f"http://127.0.0.1:{port}/settings/github-cli", data=body, method="POST")
        with urlopen(request, timeout=2) as response:
            saved = response.read().decode()
        assert seen == ["other"]
        assert "GitHub CLI now uses other." in saved
        assert "gho_" not in saved
    finally:
        httpd.shutdown()
