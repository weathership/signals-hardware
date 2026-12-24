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


def test_a_closed_atlas_does_not_fail_the_post() -> None:
    def post(_url, _body):
        raise ConnectionError("down")

    result = post_run_event({"run": {"runId": "x"}, "eventType": "COMPLETE"}, post=post)
    assert result["status"] == "unavailable"
