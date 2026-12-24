import json
from pathlib import Path

from signals_hardware.catalog.element_candidates import prepare_workspace, session_decisions
from signals_hardware.catalog.semantica_decisions import record_decisions


def test_brave_and_the_mapping_become_caused_decisions(tmp_path: Path) -> None:
    prepare_workspace(
        [{"url": "https://example.test/onsite", "vendor": "rsl", "title": "Onsite", "markdown": "Onsite"}],
        tmp_path,
    )
    (tmp_path / "outcome" / "candidates.json").write_text(
        json.dumps(
            {"assignments": [{"url": "https://example.test/onsite", "elements": ["deployment"]}]}
        )
    )
    (tmp_path / "notes" / "brave-onsite.json").write_text(
        json.dumps(
            {
                "ok": True,
                "query": "rolling stock onsite",
                "url": "https://example.test/onsite",
                "results": [{"title": "Onsite", "url": "https://example.test/onsite", "description": "power"}],
            }
        )
    )
    decisions = session_decisions(tmp_path)
    assert [row["local_id"] for row in decisions] == ["session", "map-0", "brave-brave-onsite"]
    assert decisions[1]["caused_by"] == "session"
    assert decisions[1]["outcome"] == "deployment"
    assert decisions[1]["entities"]
    assert decisions[2]["caused_by"] == "map-0"
    assert decisions[2]["scenario"] == "rolling stock onsite"


def test_record_sends_metadata_and_the_caused_by_id() -> None:
    seen = []

    class Response:
        def __init__(self, decision_id: str) -> None:
            self.decision_id = decision_id

    def call(request, metadata):
        seen.append((request, metadata))
        return Response(f"id-{len(seen)}")

    result = record_decisions(
        [
            {
                "local_id": "session",
                "category": "https://signals.zndx.org/sdg#DecisionMakingProcess",
                "scenario": "assign",
                "reasoning": "checker",
                "outcome": "opened",
                "confidence": 1.0,
                "caused_by": "",
                "relationship": "",
                "entities": [],
            },
            {
                "local_id": "map-0",
                "category": "https://signals.zndx.org/sdg#DecisionAction",
                "scenario": "https://example.test/onsite",
                "reasoning": "assigned",
                "outcome": "deployment",
                "confidence": 1.0,
                "caused_by": "session",
                "relationship": "CAUSED",
                "entities": ["https://signals.zndx.org/sdg/hardware#Deployment"],
            },
        ],
        call=call,
        run_id="run-9",
        tx_id="018f0000-0000-7000-8000-000000000001",
    )
    assert result["status"] == "ok"
    assert result["decision_ids"] == ["id-1", "id-2"]
    assert seen[1][0].caused_by == "id-1"
    assert ("x-signals-project", "zcfg") in seen[0][1]
    assert ("x-signals-run-id", "run-9") in seen[0][1]
    assert ("x-signals-tx-id", "018f0000-0000-7000-8000-000000000001") in seen[0][1]
    assert record_decisions([], peers=[("gaius", "192.0.2.1:50051")])["reason"] == (
        "Semantica is not a lattice peer."
    )
