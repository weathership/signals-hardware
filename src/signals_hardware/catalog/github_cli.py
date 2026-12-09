"""The GitHub CLI on this peer.

The settings page reads which account `gh` is signed in as, and can switch
the active account. Tokens stay inside the CLI. This module never asks `gh`
to print one, and it never registers the public OAuth client. GitHub does
not let the CLI create a website callback.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess

_LOGIN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_SECRET = re.compile(r"gho_|github_pat_|ghp_|ghu_|ghs_|Bearer\s+\S")
_STATUS_JQ = '[.hosts["github.com"][] | {login: .login, active: .active}]'


class GithubCliError(ValueError):
    pass


def _public(text: str) -> str:
    if _SECRET.search(text or ""):
        return "The GitHub CLI could not be read."
    return " ".join((text or "").split())[:200]


def _run(args: list[str]) -> str:
    gh = shutil.which("gh")
    if not gh:
        raise GithubCliError("The GitHub CLI is not installed on this peer.")
    try:
        proc = subprocess.run(
            [gh, *args],
            check=False,
            capture_output=True,
            text=True,
            timeout=1.5,
        )
    except subprocess.TimeoutExpired:
        raise GithubCliError("The GitHub CLI did not answer.") from None
    if proc.returncode != 0:
        raise GithubCliError(_public(proc.stderr or proc.stdout or "The GitHub CLI could not be read."))
    if _SECRET.search(proc.stdout or ""):
        raise GithubCliError("The GitHub CLI could not be read.")
    return proc.stdout


def _accounts(raw: str) -> list[dict]:
    try:
        parsed = json.loads(raw or "[]")
    except json.JSONDecodeError as exc:
        raise GithubCliError("The GitHub CLI could not be read.") from exc
    if not isinstance(parsed, list):
        raise GithubCliError("The GitHub CLI could not be read.")
    accounts = []
    for row in parsed:
        if not isinstance(row, dict):
            continue
        login = str(row.get("login") or "")
        if not _LOGIN.fullmatch(login):
            continue
        accounts.append({"login": login, "active": bool(row.get("active"))})
    return accounts


def status(*, run=None) -> dict:
    """Accounts signed in on this peer. The dict never contains a token."""
    runner = run or _run
    try:
        raw = runner(
            [
                "auth",
                "status",
                "--hostname",
                "github.com",
                "--no-refresh",
                "--json",
                "hosts",
                "--jq",
                _STATUS_JQ,
            ]
        )
        if _SECRET.search(raw or ""):
            raise GithubCliError("The GitHub CLI could not be read.")
        accounts = _accounts(raw)
    except GithubCliError as exc:
        message = _public(str(exc))
        return {
            "installed": "not installed" not in message,
            "login": "",
            "accounts": [],
            "detail": message,
        }
    active = next((row["login"] for row in accounts if row["active"]), "")
    return {"installed": True, "login": active, "accounts": accounts, "detail": ""}


def sentence(row: dict) -> str:
    if not row.get("installed"):
        return row.get("detail") or "The GitHub CLI is not installed on this peer."
    if not row.get("login"):
        if row.get("detail"):
            return row["detail"]
        return "The GitHub CLI on this peer is not signed in. Run gh auth login on this peer, then reload this page."
    return f"Signed in as {row['login']}."


def use_account(login: str, *, run=None) -> str:
    """Make one already-signed-in account the active GitHub CLI account."""
    if not _LOGIN.fullmatch(login or ""):
        raise GithubCliError("Choose a GitHub CLI account on this peer.")
    runner = run or _run
    current = status(run=runner)
    known = {row["login"] for row in current["accounts"]}
    if login not in known:
        raise GithubCliError("That account is not signed in to the GitHub CLI on this peer.")
    if any(row["login"] == login and row["active"] for row in current["accounts"]):
        return f"GitHub CLI already uses {login}."
    runner(["auth", "switch", "--hostname", "github.com", "--user", login])
    return f"GitHub CLI now uses {login}."
