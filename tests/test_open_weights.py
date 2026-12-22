from pathlib import Path

from signals_hardware.catalog.open_weights import API, COLLECTIONS, choose, surface


def test_the_hub_api_is_the_models_endpoint() -> None:
    text = Path("src/signals_hardware/catalog/open_weights.py").read_text()
    flow = Path("src/signals_hardware/flows/open_weights_flow.py").read_text()
    dag = Path("flows/hardware_open_weights_dag.py").read_text()
    host = Path("scripts/open_weights_host.sh").read_text()
    spec = Path("secretspec.toml").read_text()
    assert API == "https://huggingface.co/api/models"
    assert COLLECTIONS == "https://huggingface.co/api/collections"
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


def test_a_vendor_catalog_index_beats_a_louder_old_collection() -> None:
    index = {
        "slug": "mistralai/mistral-models-aaaaaaaaaaaaaaaaaaaaaaaa",
        "title": "Mistral Models",
        "upvotes": 13,
        "items": [
            {"type": "collection", "id": "1", "slug": "mistralai/mistral-5-bbbbbbbbbbbbbbbbbbbbbbbb", "title": "Mistral 5", "upvotes": 107},
            {"type": "collection", "id": "2", "slug": "mistralai/mistral-large-4-cccccccccccccccccccccccc", "title": "Mistral Large 4", "upvotes": 65},
            {"type": "collection", "id": "3", "slug": "mistralai/mistral-medium-35-dddddddddddddddddddddddd", "title": "Mistral Medium 3.5", "upvotes": 29},
        ],
    }
    old = {
        "slug": "mistralai/ministral-3-eeeeeeeeeeeeeeeeeeeeeeee",
        "title": "Ministral 3",
        "upvotes": 187,
        "lastUpdated": "2026-12-22T00:00:00.000Z",
        "items": [{"type": "model", "id": "mistralai/Ministral-3-3B"}],
    }
    shown = surface([index, old], [{"id": "mistralai/Ministral-3-3B", "pipeline_tag": "text-generation", "createdAt": "2025-11-24T00:00:00.000Z"}])
    assert [row["label"] for row in shown] == ["Mistral 5", "Mistral Large 4", "Mistral Medium 3.5"]


def test_an_update_does_not_bring_an_older_collection_back() -> None:
    current = {
        "slug": "org/current-aaaaaaaaaaaaaaaaaaaaaaaa",
        "title": "Current",
        "upvotes": 40,
        "lastUpdated": "2026-12-01T00:00:00.000Z",
        "items": [{"type": "model", "id": "org/Current"}],
    }
    peer = {
        "slug": "org/peer-bbbbbbbbbbbbbbbbbbbbbbbb",
        "title": "Peer",
        "upvotes": 10,
        "items": [{"type": "model", "id": "org/Peer"}],
    }
    stale = {
        "slug": "org/stale-cccccccccccccccccccccccc",
        "title": "Stale",
        "upvotes": 500,
        "lastUpdated": "2026-12-22T00:00:00.000Z",
        "items": [{"type": "model", "id": "org/Stale"}],
    }
    models = [
        {"id": "org/Current", "pipeline_tag": "text-generation", "createdAt": "2026-12-20T00:00:00.000Z"},
        {"id": "org/Peer", "pipeline_tag": "text-generation", "createdAt": "2026-12-01T00:00:00.000Z"},
        {"id": "org/Stale", "pipeline_tag": "text-generation", "createdAt": "2024-01-01T00:00:00.000Z"},
    ]
    shown = [row["label"] for row in surface([stale, peer, current], models)]
    assert shown == ["Current", "Peer"]
    aged = {
        "slug": "org/aged-dddddddddddddddddddddddd",
        "title": "Aged",
        "upvotes": 500,
        "lastUpdated": "2026-12-22T00:00:00.000Z",
        "items": [{"type": "model", "id": "org/Aged"}],
    }
    formats = {
        "slug": "org/formats-eeeeeeeeeeeeeeeeeeeeeeee",
        "title": "Formats",
        "upvotes": 80,
        "items": [{"type": "model", "id": "org/Current-NVFP4"}],
    }
    later = models + [
        {"id": "org/Aged", "pipeline_tag": "text-generation", "createdAt": "2026-06-01T00:00:00.000Z"},
        {"id": "org/Current-NVFP4", "pipeline_tag": "text-generation", "createdAt": "2026-12-21T00:00:00.000Z"},
    ]
    tightened = [row["label"] for row in surface([aged, formats, current], later)]
    assert tightened == ["Current"]
