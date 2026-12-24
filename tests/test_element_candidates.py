from pathlib import Path

import pytest

from signals_hardware.catalog.discover import DiscoveryError
from signals_hardware.catalog.element_candidates import (
    assign_candidates,
    check_assignments,
    check_workspace,
    element_ids,
    prepare_workspace,
)


def test_every_url_needs_a_known_candidate() -> None:
    ids = element_ids()
    assert "tenstorrent" in ids
    assert "accelerator-memory" in ids
    urls = {"https://example.test/a", "https://example.test/b"}
    assert check_assignments({"assignments": []}, urls, ids)
    partial = {
        "assignments": [
            {"url": "https://example.test/a", "elements": ["tenstorrent", "accelerator-memory"]}
        ]
    }
    assert any("example.test/b" in error for error in check_assignments(partial, urls, ids))
    bad = {"assignments": [{"url": "https://example.test/a", "elements": ["not-an-element"]}]}
    assert any("unknown element" in error for error in check_assignments(bad, {"https://example.test/a"}, ids))


def test_the_session_workspace_accepts_a_complete_assignment(tmp_path: Path) -> None:
    pages = [
        {"url": "https://example.test/galaxy", "vendor": "tenstorrent", "title": "Galaxy", "markdown": "6U"},
        {"url": "https://example.test/onsite", "vendor": "rsl", "title": "Onsite", "markdown": "Onsite"},
    ]

    def complete(_prompt: str, root: Path) -> None:
        payload = {
            "assignments": [
                {"url": "https://example.test/galaxy", "elements": ["tenstorrent"]},
                {"url": "https://example.test/onsite", "elements": ["deployment"]},
            ]
        }
        (root / "outcome" / "candidates.json").write_text(__import__("json").dumps(payload))

    report = assign_candidates(pages, complete=complete, root=tmp_path)
    assert report["ok"] is True
    assert (tmp_path / "tasks.json").read_text().count("together or one URL at a time") == 1
    assert "Prototype." in (tmp_path / "OBJECTIVE.md").read_text()
    checked = check_workspace(tmp_path)
    assert checked["ok"] is True
    tool = tmp_path / "tools" / "check_candidates.py"
    ran = __import__("subprocess").run(
        [__import__("sys").executable, str(tool)], capture_output=True, text=True
    )
    assert ran.returncode == 0
    assert ran.stdout.strip() == "ok"


def test_an_incomplete_assignment_keeps_the_step_open(tmp_path: Path) -> None:
    pages = [{"url": "https://example.test/galaxy", "vendor": "tenstorrent", "title": "Galaxy", "markdown": "6U"}]

    def complete(_prompt: str, _root: Path) -> None:
        return None

    with pytest.raises(DiscoveryError, match="Prototype"):
        assign_candidates(pages, complete=complete, root=tmp_path)
