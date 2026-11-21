import json
from pathlib import Path

import pytest

from signals_hardware.catalog.massed_inventory import FORBIDDEN_TOOLS, call_tool, read_inventory, write_snapshot


def test_launch_is_refused_before_the_network(monkeypatch) -> None:
    monkeypatch.setenv("MASSEDCOMPUTE_READ_ONLY", "read-only-key")
    called = []

    def transport(body, key):
        called.append(body["method"])
        return "{}"

    with pytest.raises(RuntimeError, match="not a read-only"):
        call_tool("instances_launch", {}, transport)
    assert called == []
    assert "instances_launch" in FORBIDDEN_TOOLS


def test_a_missing_key_does_not_call_the_server(monkeypatch) -> None:
    monkeypatch.delenv("MASSEDCOMPUTE_READ_ONLY", raising=False)
    called = []
    record = read_inventory(lambda *_args: called.append("sent") or "{}")
    assert record["status"] == "unavailable"
    assert called == []
    assert record["offers"] == []


def test_inventory_keeps_offers_and_drops_the_key(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("MASSEDCOMPUTE_READ_ONLY", "read-only-key")
    seen = []

    def transport(body, key):
        seen.append((body["method"], key))
        if body["method"] != "tools/call":
            return '{"jsonrpc":"2.0","id":1,"result":{}}'
        return json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {
                                    "offers": [
                                        {"gpu": "H100", "region": "us", "capacity": 2, "password": "nope", "note": "read-only-key"}
                                    ]
                                }
                            ),
                        }
                    ]
                },
            }
        )

    record = read_inventory(transport)
    assert [method for method, _key in seen] == ["tools/call"]
    assert seen[0][1] == "read-only-key"
    assert record["offer_count"] == 1
    assert record["offers"][0]["password"] == "[redacted]"
    assert "read-only-key" not in json.dumps(record)
    path = write_snapshot(record, tmp_path / "massed-latest.json")
    assert "read-only-key" not in path.read_text()


def test_the_control_surface_uses_the_targeted_hourly_gpus() -> None:
    from signals_hardware.catalog.massed_offers import OFFERS

    page = Path("workers/zcfg/src/index.js").read_text()
    assert "Massed Compute" in page
    assert "The monthly total does not include it yet." in page
    for row in OFFERS:
        assert row["slug"] in page
        assert row["label"] in page
        assert str(row["cents_per_hour"]) in page


def test_the_airflow_dag_follows_the_signals_rke2_pattern() -> None:
    text = Path("flows/hardware_massed_inventory_dag.py").read_text()
    flow = Path("src/signals_hardware/flows/massed_inventory_flow.py").read_text()
    host = Path("scripts/massed_inventory_host.sh").read_text()
    spec = Path("secretspec.toml").read_text()
    assert 'schedule="@hourly"' in text
    assert "KubernetesPodOperator" in text
    assert 'namespace="metaflow"' in text
    assert 'service_account_name="metaflow-task"' in text
    assert "in_cluster=True" in text
    assert "root.platform" in text
    assert "secretspec run" in host
    assert "@schedule(hourly=True)" in flow
    assert "MASSEDCOMPUTE_READ_ONLY" in spec
    assert "read-only" in spec.lower()
    assert "secret_key_ref" not in text
    assert "MC_" not in text
    assert "Bearer " not in text
