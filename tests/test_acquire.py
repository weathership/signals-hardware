"""Acquisition objectives are Metaflow steps. The tests do not start one."""

from __future__ import annotations

import json
from pathlib import Path

from signals_hardware.catalog.acquire import merge_segments, objectives_for, run_objective


def _report() -> dict:
    return {
        "json_catalog": False,
        "endpoints": [],
        "watched": [
            {
                "name": "cx22865g-3000w",
                "url": "https://example.test/cx",
                "kind": "html",
            },
            {
                "name": "vast-ceres-max-850w",
                "url": "https://example.test/ceres",
                "kind": "text",
            },
        ],
    }


def test_a_catalog_without_an_api_has_one_or_more_objectives() -> None:
    names = objectives_for(_report())
    assert names == ("cx22865g-3000w", "vast-ceres-max-850w")
    assert objectives_for({"json_catalog": True, "watched": []}) == ()


def test_an_objective_step_records_itself_on_the_segment() -> None:
    def answer(_prompt: str) -> str:
        return json.dumps(
            {
                "bindings": [
                    {
                        "subject": "CX22865g-X6",
                        "concept": "https://signals.zndx.org/sdg#MFG_STRUCTURE",
                        "property": "supply_w",
                        "value": 3000,
                        "published": True,
                        "source_url": "https://example.test/cx",
                    }
                ],
                "proposals": [],
            }
        )

    segment = run_objective("cx22865g-3000w", _report(), {"https://example.test/cx": "3000 W"}, complete=answer)
    assert segment["runner"] == "metaflow"
    assert segment["objective"] == "cx22865g-3000w"
    assert segment["status"] == "ok"
    assert segment["bindings"][0]["value"] == 3000


def test_the_prompt_for_a_step_names_that_objective() -> None:
    seen = []

    def answer(prompt: str) -> str:
        seen.append(prompt)
        return '{"bindings":[],"proposals":[]}'

    run_objective("vast-ceres-max-850w", _report(), {"https://example.test/ceres": "850W"}, complete=answer)
    assert "Ceres" in seen[0]
    assert "cx22865g" not in seen[0]


def test_merged_steps_keep_each_objective() -> None:
    merged = merge_segments(
        [
            {"objective": "cx22865g-3000w", "status": "ok", "bindings": [{"subject": "CX"}], "proposals": []},
            {"objective": "vast-ceres-max-850w", "status": "unavailable", "bindings": [], "proposals": []},
        ]
    )
    assert merged["runner"] == "metaflow"
    assert merged["status"] == "ok"
    assert merged["objectives"] == ["cx22865g-3000w", "vast-ceres-max-850w"]
    assert merged["steps"][1]["status"] == "unavailable"


def test_the_flow_uses_one_acp_step_per_objective() -> None:
    text = Path("src/signals_hardware/flows/catalog_acquisition_flow.py").read_text()
    assert "foreach=\"objectives\"" in text
    assert "def acquire" in text
    assert "run_objective" in text
    assert "merge_segments" in text


def test_write_path_uses_the_acquisition_flow(monkeypatch, tmp_path: Path) -> None:
    from signals_hardware.catalog import inspect as inspect_mod

    recorded = {
        "inspected_at": "2026-11-19T00:00:00+00:00",
        "json_catalog": False,
        "endpoints": [],
        "watched": [],
        "selection": {},
    }
    latest = tmp_path / "latest.json"
    monkeypatch.setattr(inspect_mod, "LATEST", latest)
    monkeypatch.setattr(inspect_mod, "collect", lambda: {**recorded, "_excerpts": {}})

    def runner(report, excerpts):
        assert report["json_catalog"] is False
        assert excerpts == {}
        return {
            "mode": "agent-mediated",
            "status": "unavailable",
            "runner": "metaflow",
            "transport": "acp",
            "objectives": ["cx22865g-3000w"],
            "bindings": [],
            "proposals": [],
        }

    monkeypatch.setattr("signals_hardware.catalog.acquire.run_acquisition_flow", runner)
    assert inspect_mod.main([]) == 0
    saved = json.loads(latest.read_text())
    assert saved["agent_segment"]["runner"] == "metaflow"
    assert "_excerpts" not in saved
