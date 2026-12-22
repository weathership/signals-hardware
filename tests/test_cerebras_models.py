from signals_hardware.catalog.cerebras_models import API, choose


def test_the_public_models_endpoint_keeps_current_models_and_drops_deprecated() -> None:
    assert API == "https://api.cerebras.ai/public/v1/models"
    models = choose(
        {
            "data": [
                {"id": "old-model", "name": "Old", "deprecated": True, "preview": False},
                {"id": "gpt-oss-120b", "name": "OpenAI GPT OSS", "deprecated": False, "preview": False},
                {"id": "inkling-2-small", "name": "Inkling 2 Small", "preview": True},
            ]
        }
    )
    assert [row["id"] for row in models] == ["gpt-oss-120b", "inkling-2-small"]
    assert models[1]["preview"] is True
