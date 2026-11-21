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
    assert [method for method, _key in seen] == ["initialize", "notifications/initialized", "tools/call"]
    assert seen[0][1] == "read-only-key"
    assert record["offer_count"] == 1
    assert record["offers"][0]["password"] == "[redacted]"
    assert "read-only-key" not in json.dumps(record)
    path = write_snapshot(record, tmp_path / "massed-latest.json")
    assert "read-only-key" not in path.read_text()


def test_the_airflow_dag_is_hourly_on_rke2_and_has_no_key() -> None:
    text = Path("flows/hardware_massed_inventory_dag.py").read_text()
    spec = Path("secretspec.toml").read_text()
    assert 'schedule="0 * * * *"' in text
    assert "KubernetesPodOperator" in text
    assert "/etc/rancher/rke2/rke2.yaml" in text
    assert "MassedInventoryFlow" in Path("src/signals_hardware/flows/massed_inventory_flow.py").read_text()
    assert "MASSEDCOMPUTE_READ_ONLY" in spec
    assert "read-only" in spec.lower()
    assert "MC_" not in text
    assert "Bearer " not in text
