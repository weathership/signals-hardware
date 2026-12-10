"""Ask turns stay on Engine/Complete. The browser never sees the model host."""

import json
from urllib.request import urlopen

from signals_engine.types import Completion, CompletionRequest

from signals_hardware.agent_session import clear_sessions, complete_turn
from signals_hardware.app import serve


class _Body:
    def __init__(self, payload: dict):
        self.payload = payload

    def read(self) -> bytes:
        return json.dumps(self.payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args) -> bool:
        return False


def test_a_turn_keeps_the_transcript_and_calls_cerebras(monkeypatch) -> None:
    seen = {}

    def fake(request, timeout=60):
        del timeout
        seen["url"] = request.full_url
        seen["auth"] = request.get_header("Authorization")
        seen["body"] = json.loads(request.data.decode())
        return _Body(
            {
                "model": "llama-3.3-70b",
                "choices": [{"message": {"content": "Two racks."}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2},
            }
        )

    monkeypatch.setenv("CEREBRAS_API_KEY", "test-key")
    monkeypatch.setattr("signals_hardware.agent_session.urlopen", fake)
    clear_sessions()
    first = complete_turn(
        CompletionRequest(
            capability="instruct",
            prompt="How many racks?",
            messages_json=json.dumps({"session": "s1", "page": "/"}),
        )
    )
    second = complete_turn(
        CompletionRequest(
            capability="instruct",
            prompt="And the supply?",
            messages_json=json.dumps({"session": "s1", "page": "/"}),
        )
    )
    assert first.text == "Two racks."
    assert seen["url"] == "https://api.cerebras.ai/v1/chat/completions"
    assert seen["auth"] == "Bearer test-key"
    assert seen["body"]["model"] == "qwen-3.8-27b"
    assert seen["body"]["reasoning_effort"] == "low"
    messages = seen["body"]["messages"]
    assert [row["role"] for row in messages if row["role"] == "system"] == ["system"]
    assert "looking at /" in messages[0]["content"]
    assert any(row.get("content") == "How many racks?" for row in messages)
    assert second.text == "Two racks."
    assert any(row["content"] == "Two racks." for row in seen["body"]["messages"])


def test_the_engine_reads_the_key_from_secretspec() -> None:
    spec = open("secretspec.toml").read()
    host = open("scripts/engine_host.sh").read()
    assert "CEREBRAS_API_KEY" in spec
    assert "secretspec" in host and "run --provider" in host
    assert "Bearer" not in host
    assert "sk-" not in host


def test_the_ask_panel_does_not_name_the_model_host(monkeypatch) -> None:
    from signals_hardware.catalog.cards import landing_page

    page = landing_page([], "").decode()
    assert 'id="ask-toggle"' in page
    assert 'id="waffle-toggle"' in page
    assert 'aria-label="Ask"' in page
    assert 'aria-label="Federated apps"' in page
    assert "api.cerebras.ai" not in page
    assert "127.0.0.1" not in page


def test_the_admin_asks_the_engine(monkeypatch) -> None:
    def fake(target, request, timeout=30):
        del target, timeout
        assert request.capability == "instruct"
        assert request.prompt == "hello"
        meta = json.loads(request.messages_json)
        assert meta["page"] == "/facilities"
        return Completion(text="Hello.", model="llama-3.3-70b")

    monkeypatch.setattr("signals_engine.client.complete", fake)
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(
            f"http://127.0.0.1:{port}/agent/turn",
            data=b"session=abc&page=/facilities&text=hello",
            timeout=2,
        ) as response:
            body = json.loads(response.read().decode())
    finally:
        httpd.shutdown()
    assert body["text"] == "Hello."
    assert body["session"] == "abc"
