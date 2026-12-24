import json
from pathlib import Path

from signals_hardware.catalog.openlineage import post_run_event, run_event


def test_the_candidates_run_names_pages_the_mapping_and_not_the_projection() -> None:
    lineage = {
        "ontology": {"sha256": "abc", "sdg_git": "def"},
        "mappings": [
            {
                "url": "https://example.test/onsite",
                "vendor": "rsl",
                "text_sha256": "111",
                "elements": ["deployment"],
            }
        ],
    }
    event = run_event(lineage, run_id="018f0000-0000-7000-8000-000000000001", data_uri="s3://signals-dataproducts/zcfg/de-mapping/tx.json")
    assert event["eventType"] == "COMPLETE"
    assert event["job"] == {"namespace": "zcfg", "name": "HardwareDiscoveryFlow.candidates"}
    names = [row["name"] for row in event["inputs"]]
    assert "ontology/hardware-socket.owl" in names
    assert "https://example.test/onsite" in names
    assert event["outputs"] == [
        {
            "namespace": "zcfg",
            "name": "zcfg.extraction.de_mapping",
            "facets": {
                "zcfg_lineage": {
                    "_producer": "https://signals.zndx.org/zcfg",
                    "_schemaURL": event["schemaURL"],
                    "data_uri": "s3://signals-dataproducts/zcfg/de-mapping/tx.json",
                    "tx_id": "018f0000-0000-7000-8000-000000000001",
                    "feeds": "zcfg.projection",
                    "projection_surface": "https://zcfg.zndx.org",
                }
            },
        }
    ]
    assert "zcfg.projection" not in names


def test_lineage_goes_to_the_signals_peer_over_grpc() -> None:
    seen = {}

    class Response:
        accepted = True
        error = ""

    def call(request):
        seen["event_type"] = request.event_type
        seen["event"] = json.loads(request.event_json)
        return Response()

    event = {"eventType": "COMPLETE", "run": {"runId": "018f0000-0000-7000-8000-000000000001"}}
    result = post_run_event(event, call=call)
    assert result["status"] == "ok"
    assert seen["event_type"] == "COMPLETE"
    assert seen["event"]["eventType"] == "COMPLETE"
    assert post_run_event(event, peers=[("gaius", "192.0.2.1:50051")])["reason"] == (
        "Signals is not a lattice peer."
    )
    assert "21010" not in Path("src/signals_hardware/catalog/openlineage.py").read_text()


def test_a_refused_event_stays_on_the_run() -> None:
    class Response:
        accepted = False
        error = "no"

    result = post_run_event(
        {"eventType": "COMPLETE", "run": {"runId": "x"}},
        call=lambda _request: Response(),
    )
    assert result["status"] == "refused"
