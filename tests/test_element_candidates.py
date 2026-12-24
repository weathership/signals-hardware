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


def test_the_workspace_shows_the_crawled_page_and_offers_brave(tmp_path: Path) -> None:
    prepare_workspace(
        [{"url": "https://example.test/onsite", "vendor": "rsl", "title": "Onsite", "markdown": "Onsite power"}],
        tmp_path,
    )
    index = __import__("json").loads((tmp_path / "pages" / "index.json").read_text())
    assert index[0]["url"] == "https://example.test/onsite"
    assert index[0]["vendor"] == "rsl"
    assert index[0]["title"] == "Onsite"
    assert (tmp_path / index[0]["file"]).read_text() == "Onsite power"
    assert (tmp_path / "tools" / "brave_search.py").is_file()
    assert "BRAVE_SEARCH_API_KEY" in Path("secretspec.toml").read_text()


def test_brave_search_returns_titles_without_the_token(monkeypatch) -> None:
    from signals_hardware.catalog.element_candidates import brave_search

    monkeypatch.delenv("BRAVE_SEARCH_API_KEY", raising=False)
    missing = brave_search("onsite deployment")
    assert missing["ok"] is False
    monkeypatch.setenv("BRAVE_SEARCH_API_KEY", "secret-token")

    def fetch(url, headers):
        assert "onsite" in url
        assert headers["X-Subscription-Token"] == "secret-token"
        return {"web": {"results": [{"title": "Onsite", "url": "https://example.test/onsite", "description": "power"}]}}

    found = brave_search("onsite deployment", fetch=fetch)
    assert found["ok"] is True
    assert found["results"] == [
        {"title": "Onsite", "url": "https://example.test/onsite", "description": "power"}
    ]
    assert "secret-token" not in str(found)


def test_a_mapping_records_the_text_the_elements_and_the_ontology() -> None:
    import hashlib

    from signals_hardware.catalog.element_candidates import mapping_lineage, publish_lineage
    from signals_hardware.catalog.socket_inference import MODULE
    from signals_hardware.catalog.zettle import MemoryStore

    pages = [
        {"url": "https://example.test/onsite", "vendor": "rsl", "title": "Onsite", "markdown": "Onsite power"},
        {"url": "https://example.test/galaxy", "vendor": "tenstorrent", "title": "Galaxy", "markdown": "6U"},
    ]
    assignment = {
        "assignments": [
            {"url": "https://example.test/onsite", "elements": ["deployment"]},
            {"url": "https://example.test/galaxy", "elements": ["tenstorrent", "accelerator-memory"]},
        ]
    }
    record = mapping_lineage(pages, assignment, [{"vendor": "rsl", "job": "job-1", "status": "completed"}])
    assert record["prototype"] is True
    assert record["ontology"]["sha256"] == hashlib.sha256(MODULE.read_bytes()).hexdigest()
    assert record["crawls"] == [{"vendor": "rsl", "job": "job-1", "status": "completed"}]
    onsite = next(row for row in record["mappings"] if row["url"].endswith("/onsite"))
    galaxy = next(row for row in record["mappings"] if row["url"].endswith("/galaxy"))
    assert onsite["text_sha256"] == hashlib.sha256(b"Onsite power").hexdigest()
    assert onsite["elements"] == ["deployment"]
    assert galaxy["elements"] == ["tenstorrent", "accelerator-memory"]
    assert any(slot["term"].endswith("dramGibibytes") for slot in galaxy["slots"])
    assert onsite["text_sha256"] != galaxy["text_sha256"]
    store = MemoryStore()
    published = publish_lineage(record, store)
    assert published["product_id"] == "zcfg.extraction.de_mapping"
    assert published["tx_id"][14] == "7"
    assert published["data_uri"] == f"s3://signals-dataproducts/zcfg/de-mapping/{published['tx_id']}.json"
    saved = store.get(published["key"]).decode()
    assert "zcfg.extraction.de_mapping" in saved
    assert "dev.signals.dataproduct.updated" in saved
    assert onsite["text_sha256"] in saved
    assert store.get(f"de-text/{onsite['text_sha256']}.md") == b"Onsite power"
    again = publish_lineage(record, store)
    second = store.get(again["key"]).decode()
    assert published["key"] in second


def test_an_incomplete_assignment_keeps_the_step_open(tmp_path: Path) -> None:
    pages = [{"url": "https://example.test/galaxy", "vendor": "tenstorrent", "title": "Galaxy", "markdown": "6U"}]

    def complete(_prompt: str, _root: Path) -> None:
        return None

    with pytest.raises(DiscoveryError, match="Prototype"):
        assign_candidates(pages, complete=complete, root=tmp_path)
