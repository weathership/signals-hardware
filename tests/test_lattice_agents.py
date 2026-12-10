"""Ask can call a capability or an agent the lattice actually advertised."""

from types import SimpleNamespace

from signals_hardware.facility_mcp import FacilityMcp
from signals_hardware.lattice_agents import LatticeError, ask_agent, ask_capability, discover, public_directory


def _face(*rows):
    return SimpleNamespace(
        endpoints=[SimpleNamespace(capability=name, model=model, healthy=healthy) for name, model, healthy in rows]
    )


def test_discover_keeps_healthy_capabilities_and_agents() -> None:
    def status_of(target, timeout=2):
        del timeout
        if target == "down":
            raise OSError("down")
        if target.endswith(":50051"):
            return _face(("thinking", "qwen", True), ("coordination", "", False))
        return _face(("instruct", "qwen", True))

    def agents_of(target):
        if target.endswith(":50651"):
            return [{"name": "hermes", "note": "skills and memory", "behaviours": ["memory"], "model_capabilities": ["thinking"]}]
        return []

    found = discover(
        [("gaius", "192.0.2.1:50051"), ("hermes", "192.0.2.1:50651"), ("signals-hardware", "192.0.2.1:50951"), ("synth", "down")],
        status_of=status_of,
        agents_of=agents_of,
    )
    public = public_directory(found)
    assert [row["project"] for row in public["peers"]] == ["gaius", "hermes"]
    assert public["peers"][0]["capabilities"] == [{"name": "thinking", "model": "qwen"}]
    assert public["peers"][1]["agents"][0]["name"] == "hermes"
    assert "192.0.2.1" not in str(public)


def test_ask_rejects_a_capability_the_peer_did_not_list() -> None:
    found = {"gaius": {"target": "secret:1", "capabilities": [{"name": "thinking", "model": "qwen"}], "agents": []}}
    try:
        ask_capability(found, "gaius", "dashboard", "hello")
        raise AssertionError("expected LatticeError")
    except LatticeError as exc:
        assert "dashboard" in str(exc)
        assert "secret" not in str(exc)


def test_ask_capability_uses_the_advertised_name() -> None:
    seen = {}

    def complete_of(target, request, timeout=30):
        seen["target"] = target
        seen["capability"] = request.capability
        seen["prompt"] = request.prompt
        return SimpleNamespace(text="Buena Vista has twelve traces.")

    found = {"gaius": {"target": "gaius.internal:1", "capabilities": [{"name": "thinking", "model": "qwen"}], "agents": []}}
    text = ask_capability(found, "Gaius", "Thinking", "What is happening at b.v.?", complete_of=complete_of)
    assert text == "Buena Vista has twelve traces."
    assert seen["capability"] == "thinking"
    assert seen["target"] == "gaius.internal:1"


def test_the_model_can_ask_hermes_only_after_the_directory_names_it() -> None:
    def discover_directory():
        return {
            "hermes": {
                "target": "hermes.internal:1",
                "capabilities": [{"name": "instruct", "model": "qwen"}],
                "agents": [{"name": "hermes", "note": "skills", "behaviours": ["memory"], "model_capabilities": ["thinking"]}],
            }
        }

    ran = {}

    def run_of(target, agent, instruction):
        ran["target"] = target
        ran["agent"] = agent
        ran["instruction"] = instruction
        return "Hermes looked it up."

    mcp = FacilityMcp(discover=discover_directory)
    import signals_hardware.lattice_agents as lattice

    original = lattice._run
    lattice._run = run_of
    try:
        missing = mcp.handle(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "ask_agent", "arguments": {"project": "hermes", "agent": "metabot", "instruction": "hi"}}},
            session="s",
        )
        assert missing["result"]["isError"] is True
        listed = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_lattice", "arguments": {}}}, session="s")
        body = __import__("json").loads(listed["result"]["content"][0]["text"])
        assert body["peers"][0]["agents"][0]["behaviours"] == ["memory"]
        asked = mcp.handle(
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "ask_agent", "arguments": {"project": "hermes", "agent": "hermes", "instruction": "Look up b.v."}}},
            session="s",
        )
    finally:
        lattice._run = original
    assert asked["result"]["isError"] is False
    assert "Hermes looked it up." in asked["result"]["content"][0]["text"]
    assert ran["target"] == "hermes.internal:1"
    assert "hermes.internal" not in asked["result"]["content"][0]["text"]
