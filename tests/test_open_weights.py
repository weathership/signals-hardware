from pathlib import Path

from signals_hardware.catalog.open_weights import API, choose


def test_the_hub_api_is_the_models_endpoint() -> None:
    text = Path("src/signals_hardware/catalog/open_weights.py").read_text()
    flow = Path("src/signals_hardware/flows/open_weights_flow.py").read_text()
    dag = Path("flows/hardware_open_weights_dag.py").read_text()
    host = Path("scripts/open_weights_host.sh").read_text()
    spec = Path("secretspec.toml").read_text()
    assert API == "https://huggingface.co/api/models"
    assert "browser-run" not in text
    assert "HF_READ_TOKEN" in spec
    assert "HF_READ_TOKEN" in host
    assert "secretspec run" in host
    assert "@schedule(daily=True)" in flow
    assert 'schedule="@daily"' in dag
    assert "secret_key_ref" not in dag
    assert "Bearer " not in dag


def test_format_repos_collapse_and_other_pipelines_drop() -> None:
    rows = [
        {"id": "nvidia/Dory-GGUF", "pipeline_tag": "text-generation", "createdAt": "2026-12-22T00:00:00.000Z"},
        {"id": "nvidia/Dory-NVFP4", "pipeline_tag": "text-generation", "createdAt": "2026-12-20T00:57:00.000Z"},
        {"id": "nvidia/Dory-BF16", "pipeline_tag": "text-generation", "createdAt": "2026-12-20T00:56:00.000Z"},
        {"id": "nvidia/Cascade", "pipeline_tag": "text-generation", "createdAt": "2026-12-18T00:00:00.000Z"},
        {"id": "nvidia/arm", "pipeline_tag": "robotics", "createdAt": "2026-12-23T00:00:00.000Z"},
        {"id": "PrimeIntellect/INTELLECT-4-BF16", "pipeline_tag": "text-generation", "createdAt": "2026-12-19T00:00:00.000Z"},
        {"id": "PrimeIntellect/INTELLECT-4", "pipeline_tag": "text-generation", "createdAt": "2026-12-18T00:00:00.000Z"},
    ]
    chosen = {row["token"]: row["repo"] for row in choose(rows)}
    assert chosen["Dory"] == "nvidia/Dory-BF16"
    assert chosen["Cascade"] == "nvidia/Cascade"
    assert chosen["INTELLECT-4"] == "PrimeIntellect/INTELLECT-4"
    assert "arm" not in chosen
