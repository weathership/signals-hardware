"""Catalog inspection classifies pages. It does not fetch them."""

from __future__ import annotations

import json

from signals_hardware.catalog.inspect import (
    build_report,
    classify,
    differences,
    recorded_note,
)


def _obs(role: str, name: str, kind: str, status: int = 200, present: bool = True) -> dict:
    return {
        "role": role,
        "name": name,
        "url": f"https://example.test/{name}",
        "expect": kind,
        "status": status,
        "content_type": "text/html" if kind == "html" else "application/json",
        "nbytes": 10,
        "kind": kind,
        "needle": "3000",
        "informs": "worker chassis",
        "present": present,
    }


def test_an_html_shell_is_not_json() -> None:
    body = b"<!DOCTYPE html><html><title>servers.json</title></html>"
    assert classify(200, "text/html; charset=utf-8", body) == "html"
    assert classify(404, "text/html", b"missing") == "missing"
    assert classify(200, "application/json", b'{"servers":[]}') == "json"


def test_report_records_that_there_is_no_json_catalog() -> None:
    report = build_report(
        [
            _obs("endpoint", "colfax-api-servers", "html"),
            _obs("endpoint", "icc-products-json", "missing", status=404),
            _obs("watched", "cx22865g-3000w", "html", present=True),
        ],
        "2026-11-19T00:00:00+00:00",
    )
    assert report["json_catalog"] is False
    assert report["selection"]["standard_storage"] == "ceph-or-ozone"
    assert report["selection"]["upgrade_storage"] == "vast"
    assert differences(report, report) == []


def test_a_lost_nameplate_is_drift() -> None:
    previous = build_report(
        [_obs("watched", "cx22865g-3000w", "html", present=True)],
        "2026-11-19T00:00:00+00:00",
    )
    current = build_report(
        [_obs("watched", "cx22865g-3000w", "html", present=False)],
        "2026-11-26T00:00:00+00:00",
    )
    drifts = differences(previous, current)
    assert drifts == ["watched cx22865g-3000w present True -> False"]


def test_a_json_catalog_appearing_is_drift() -> None:
    previous = build_report([_obs("endpoint", "colfax-api-servers", "html")], "t0")
    current = build_report([_obs("endpoint", "colfax-api-servers", "json")], "t1")
    assert any("json" in line for line in differences(previous, current))
    assert current["json_catalog"] is True


def test_committed_inspection_has_no_json_catalog() -> None:
    from pathlib import Path

    data = json.loads(Path("src/signals_hardware/catalog/inspections/latest.json").read_text())
    assert data["json_catalog"] is False
    assert data["selection"]["standard_storage"] == "ceph-or-ozone"
    assert data["selection"]["upgrade_storage"] == "vast"
    kinds = {row["name"]: row["kind"] for row in data["endpoints"]}
    assert kinds["colfax-api-servers"] == "html"
    assert kinds["icc-products-json"] == "missing"
    assert all(row["present"] for row in data["watched"])


def test_recorded_note_names_a_missing_watch(tmp_path) -> None:
    path = tmp_path / "latest.json"
    path.write_text(
        json.dumps(
            {
                "inspected_at": "2026-11-19T00:00:00+00:00",
                "json_catalog": False,
                "watched": [{"name": "cx22865g-3000w", "present": False}],
            }
        )
    )
    note = recorded_note(path)
    assert "no JSON catalog" in note
    assert "cx22865g-3000w MISSING" in note
