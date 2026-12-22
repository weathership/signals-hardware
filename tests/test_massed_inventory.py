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


def test_the_control_surface_uses_the_inventory_catalog() -> None:
    from signals_hardware.catalog.massed_inventory import control_offers
    from signals_hardware.catalog.massed_offers import OFFERS

    page = Path("workers/zcfg/src/index.js").read_text()
    catalog = json.loads(Path("workers/zcfg/src/massed.json").read_text())
    assert "massed.json" in page
    assert "Massed Compute" in page
    assert 'aria-label="Cerebras"' in page
    assert ">Summary<" not in page
    assert "The monthly total does not include it yet." in page
    assert catalog["offers"]
    assert all(row["slug"].startswith("gpu_") for row in catalog["offers"])
    assert [row["slug"] for row in OFFERS] == [row["slug"] for row in catalog["offers"]]
    kept = control_offers(
        {
            "offers": [
                {"sku": "cpu_mini_amd_epyc", "instance_type": {"name": "cpu_mini_amd_epyc", "description": "Mini AMD EPYC", "price_cents_per_hour": 12, "specs": {}}},
                {"sku": "gpu_1x_h100", "instance_type": {"name": "gpu_1x_h100", "description": "1x H100 (80GB)", "price_cents_per_hour": 310, "specs": {"gpu_count": 1, "gpu_vram_gb": 80}}},
            ]
        }
    )
    assert [row["slug"] for row in kept] == ["gpu_1x_h100"]
    assert kept[0]["cents_per_hour"] == 310
    assert kept[0]["vram_gb"] == 80
    assert kept[0]["architecture"] == "Hopper"
    ordered = control_offers(
        {
            "offers": [
                {"sku": "gpu_1x_a6000", "instance_type": {"description": "1x RTX A6000 (48GB)", "price_cents_per_hour": 57, "specs": {"gpu_count": 1, "gpu_model": "RTX A6000"}}},
                {"sku": "gpu_8x_b300_SXM6", "instance_type": {"description": "8x B300 SXM6", "price_cents_per_hour": 5280, "specs": {"gpu_count": 8, "gpu_model": "B300"}}},
                {"sku": "gpu_1x_h100", "instance_type": {"description": "1x H100 (80GB)", "price_cents_per_hour": 310, "specs": {"gpu_count": 1, "gpu_model": "H100"}}},
            ]
        }
    )
    assert [row["architecture"] for row in ordered] == ["Blackwell", "Hopper", "Ampere"]
    from signals_hardware.catalog.massed_offers import optimize_offer

    chosen = optimize_offer("Blackwell", tuple(ordered))
    assert chosen["sku"] == "gpu_8x_b300_SXM6"
    assert "Air-Gap" not in page and "Neo-Cloud" not in page
    assert "gpu_8x_b300_SXM6" not in page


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
