"""The no-API segment speaks ACP and keeps only known ontology classes."""

from __future__ import annotations

import json
from pathlib import Path

from signals_hardware.catalog.acp import AcpError, harness_argv, write_thinking_home
from signals_hardware.catalog.agent_segment import accept, instruction, parse_object, plan, run_segment
from signals_hardware.catalog.ontology import classes_from_turtle

THERMAL = """
<https://signals.zndx.org/sdg#MFG> a skos:Concept ;
    skos:prefLabel "Manufacturing and Systems Engineering" ;
    skos:notation "10" .

<https://signals.zndx.org/sdg#MFG_THERMAL> a skos:Concept ;
    skos:prefLabel "Thermal and HVAC" ;
    skos:notation "10.5" ;
    skos:broader <https://signals.zndx.org/sdg#MFG> .
"""

def test_the_answer_object_is_kept_when_the_schema_is_echoed() -> None:
    text = "\n".join(
        [
            "Let me analyze this task.",
            '{"sku":"","processor":"EPYC9005","socket":"SP5","description":""}',
            "The reply continues.",
            json.dumps(
                {
                    "assessment": "Each discovered server is a Lattice asset under MFG_STRUCTURE.",
                    "entities": [
                        {
                            "sku": "S1206-01",
                            "processor": "EPYC9005",
                            "socket": "SP5",
                            "description": "",
                        }
                    ],
                }
            ),
            "trailing }",
        ]
    )
    payload = parse_object(text)
    assert payload["entities"][0]["sku"] == "S1206-01"
    assert parse_object('{"ok": true}') == {"ok": True}


def test_a_new_ontology_class_is_offered_to_the_agent() -> None:
    ontology = classes_from_turtle(THERMAL)
    iris = [row.iri for row in ontology]
    assert "https://signals.zndx.org/sdg#MFG_THERMAL" in iris
    text = instruction({"endpoints": [], "watched": []}, {}, ontology)
    assert "MFG_THERMAL" in text
    assert "Do not include prices" in text


def test_product_api_skips_the_agent() -> None:
    called = []
    segment = run_segment({"json_catalog": True}, {}, complete=lambda _prompt: called.append(1))
    assert plan({"json_catalog": True}) == "product-api"
    assert segment["mode"] == "deterministic"
    assert segment["status"] == "skipped"
    assert called == []


def test_bindings_stay_inside_the_loaded_classes() -> None:
    ontology = classes_from_turtle(THERMAL)
    payload = {
        "bindings": [
            {
                "subject": "CX22865g-X6",
                "concept": "https://signals.zndx.org/sdg#MFG_THERMAL",
                "property": "supply_w",
                "value": 3000,
                "published": True,
                "source_url": "https://example.test/cx",
            },
            {
                "subject": "invented",
                "concept": "https://signals.zndx.org/sdg#NOT_A_CLASS",
                "property": "supply_w",
                "value": 1,
                "published": True,
            },
            {
                "subject": "CX22865g-X6",
                "concept": "https://signals.zndx.org/sdg#MFG_THERMAL",
                "property": "list_price_usd",
                "value": 9,
                "published": True,
            },
            {
                "subject": "CX1150s-S4-X6",
                "concept": "https://signals.zndx.org/sdg#MFG",
                "property": "master_w",
                "value": 800,
                "published": False,
            },
        ],
        "proposals": [
            {"name": "new-page", "url": "http://insecure.example/x", "needle": "860"},
            {
                "name": "ceres",
                "url": "https://docs.vastdata.com/reference/docs/ceres.md",
                "needle": "850W",
                "informs": "maximum draw",
            },
        ],
    }
    accepted = accept(payload, ontology)
    assert [row["concept"] for row in accepted["bindings"]] == [
        "https://signals.zndx.org/sdg#MFG_THERMAL",
        "https://signals.zndx.org/sdg#MFG",
    ]
    assert accepted["bindings"][1]["value"] is None
    assert accepted["bindings"][1]["published"] is False
    assert [row["name"] for row in accepted["proposals"]] == ["ceres"]


def test_a_missing_harness_is_unavailable_and_does_not_invent() -> None:
    def fail(_prompt: str) -> str:
        raise AcpError("grok harness is not on PATH")

    segment = run_segment({"json_catalog": False, "endpoints": [], "watched": []}, {}, complete=fail)
    assert segment["mode"] == "agent-mediated"
    assert segment["transport"] == "acp"
    assert segment["model_capability"] == "thinking"
    assert segment["billing"] == "local"
    assert segment["status"] == "unavailable"
    assert segment["bindings"] == []


def test_thinking_harness_is_the_base_case(tmp_path: Path) -> None:
    argv = harness_argv("thinking", grok_bin="/usr/bin/grok")
    assert argv == ["agent", "--always-approve", "--model", "signals-hardware-thinking", "stdio"]
    home = write_thinking_home(tmp_path / "grok", "http://127.0.0.1:9890/v1")
    text = (home / "config.toml").read_text()
    assert 'model = "thinking"' in text
    assert "http://127.0.0.1:9890/v1" in text
    assert "XAI_API_KEY" not in text


def test_check_does_not_start_the_agent(monkeypatch, tmp_path: Path) -> None:
    from signals_hardware.catalog import inspect as inspect_mod

    recorded = {
        "inspected_at": "2026-11-19T00:00:00+00:00",
        "json_catalog": False,
        "endpoints": [],
        "watched": [],
        "selection": {},
    }
    latest = tmp_path / "latest.json"
    latest.write_text(json.dumps(recorded))
    monkeypatch.setattr(inspect_mod, "LATEST", latest)
    monkeypatch.setattr(inspect_mod, "collect", lambda: {**recorded, "_excerpts": {}})
    called = []
    monkeypatch.setattr(
        "signals_hardware.catalog.acquire.run_acquisition_flow",
        lambda *_args, **_kwargs: called.append(1),
    )
    assert inspect_mod.main(["--check"]) == 0
    assert called == []
