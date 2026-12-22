import json
from pathlib import Path

from signals_hardware.catalog.budget import STEPS, cxl_footprint, design_path, gpu_count, gpu_footprint, parse_path, respond


def test_the_lineup_is_a_path_on_the_configuration() -> None:
    assert design_path({"budget": 0, "lineup": True}) == "/self-support/lineup"
    opened = parse_path("/self-support/lineup")
    assert opened["lineup"] is True
    assert opened["lineup_trail"] == []
    assert design_path({"budget": 0, "lineup": True, "lineup_trail": ["hardware", "1", "worker~CX22865g-X6", "power"]}) == "/self-support/lineup/hardware/1/worker~CX22865g-X6/power"
    assert parse_path("/self-support/lineup/hardware/1/worker~CX22865g-X6/power")["lineup_trail"] == ["hardware", "1", "worker~CX22865g-X6", "power"]


def test_unbudgeted_options_share_the_extra_racks() -> None:
    from pathlib import Path

    text = Path("workers/zcfg/src/index.js").read_text()
    assert "function extraRackFill" in text
    assert "function footprintOptions" in text
    assert "(selected / available) * extraRacks" in text
    assert "here.gpus / gpuMax" in text
    assert "here.cxl / cxlMax" in text
    assert "A share can be part of a rack." in text


def test_the_phone_page_uses_the_same_stops() -> None:
    from pathlib import Path

    text = Path("workers/zcfg/src/index.js").read_text()
    assert "Open source still needs hardware" in text
    assert "Five million USD in software, along with inference hardware." in text
    assert "Eight million USD in software, along with inference hardware." in text
    assert 'title: "Performance"' in text
    assert 'title: "Collaboration"' in text
    assert 'title: "Scale"' in text
    assert 'title: "Enterprise"' in text
    assert "const DARK_STOPS = [2, 3, 5, 8]" in text
    assert "millions <= step.millions" in text
    assert 'fill="#090b0e"' in text
    assert "million not yet configured" in text
    assert "One dark rack for each stop from 2 million through this one." in text
    assert '["1m", "inf"]' in text
    assert '["1m", "gpus"]' not in text
    assert "const GPU_STOPS = [4, 10, 20, 30]" in text
    assert "const CXL_STOPS = [10, 20, 40]" in text
    assert 'parts[0] === "liqid"' in text
    assert "Turn on Liqid to size GPUs and CXL." in text
    assert "Response.redirect" not in text
    assert "Allow VAST" not in text
    assert ">VAST<" in text
    assert ">DDN<" in text
    assert "DDN fits at Exabytes." in text
    assert 'disabled={material === "tb"}' in text
    assert "VAST fits at Petabytes." in text
    assert "priced in" in text
    assert "not in the schedule" in text
    assert 'type="range"' not in text
    assert 'max="4"' not in text
    assert "millions: 5" in text
    assert "millions: 8" in text
    assert "function pathFor" in text


def test_the_schedule_is_fibonacci_millions() -> None:
    assert [step.millions for step in STEPS] == [0, 1, 1, 2, 3, 5, 8]
    assert [step.title for step in STEPS] == [
        "Self-support", "Supported", "Inference", "Performance", "Collaboration", "Scale", "Enterprise",
    ]
    assert [step.inference for step in STEPS] == [False, False, True, True, True, True, True]


def test_paths_name_the_stops_and_round_trip() -> None:
    assert design_path({"budget": 0}) == "/self-support"
    assert design_path({}) == "/self-support"
    assert design_path({"budget": 0, "data_science": True}) == "/self-support/data-science"
    assert design_path({"budget": 6, "data_science": True}) == "/8m/data-science"
    assert design_path({"budget": 0, "graph_analysis": True}) == "/self-support/graph-analysis"
    assert design_path({"budget": 0, "post_training": True}) == "/self-support/post-training"
    assert design_path({"budget": 5, "data_science": True, "graph_analysis": True}) == "/5m/data-science/graph-analysis"
    assert parse_path("/5m/graph-analysis/data-science") is None
    assert parse_path("/self-support/data-science")["budget"] == 0
    assert parse_path("/5m/data-science")["budget"] == 5
    assert design_path({"budget": 1}) == "/1m"
    assert parse_path("/") is None
    assert design_path({"budget": 2}) == "/1m/inf"
    assert design_path({"budget": 5, "racks": 2, "vast_allowed": True, "material": "2pb"}) == (
        "/5m/racks/2/store/2pb/vast"
    )
    assert design_path({"budget": 5, "vast_allowed": True, "material": "pb"}) == "/5m/store/pb/vast"
    assert parse_path("/5m/store/pb/vast")["vast_allowed"] is True
    assert design_path({"budget": 0, "material": "2pb", "ddn": True}) == "/self-support/store/2pb/ddn"
    assert parse_path("/self-support/store/2pb/ddn")["ddn"] is True
    assert parse_path("/self-support/store/2pb/ddn")["vast_allowed"] is False
    assert parse_path("/self-support/store/pb/ddn") is None
    assert parse_path("/self-support/store/2pb/vast/ddn") is None
    assert parse_path("/self-support/store/2pb/ddn/vast") is None
    assert design_path({"budget": 5, "material": "2pb", "vast_allowed": True, "ddn": True}) == "/5m/store/2pb"
    assert design_path({"budget": 5, "material": "pb", "ddn": True, "vast_allowed": True}) == "/5m/store/pb/vast"
    assert parse_path("/self-support/vast") is None
    assert parse_path("/5m/vast") is None
    assert design_path({"budget": 2, "deployment": "neo-cloud", "cerebras": ["qwen-3.8-27b", "gpt-oss-120b"], "galaxy_allowed": True}) == "/1m/inf/neo-cloud/cerebras/gpt-oss-120b/qwen-3.8-27b/tenstorrent/servers"
    assert design_path({"budget": 2, "base": True, "cai": True, "weathership": True, "galaxy_allowed": True}) == "/1m/inf/weathership/base/cai/tenstorrent/servers"
    assert design_path({"budget": 2, "racks": 2, "base": True, "cai": True, "galaxy_allowed": True}) == "/1m/inf/base/cai/racks/2/tenstorrent/servers"
    assert parse_path("/1m/inf/base/cai/racks/2/tenstorrent/servers")["galaxy_allowed"] is True
    assert parse_path("/1m/inf/base/cai/tenstorrent/servers")["tenstorrent"] == ["servers"]
    assert parse_path("/1m/inf/neo-cloud/cerebras/gpt-oss-120b/tenstorrent/workstations")["tenstorrent"] == ["workstations"]
    assert parse_path("/1m/inf/cerebras/gpt-oss-120b") is None
    assert parse_path("/1m/inf/neo-cloud/cerebras/qwen-3.8-27b/gpt-oss-120b") is None
    assert parse_path("/self-support/neo-cloud/cerebras/gpt-oss-120b/clusters")["cerebras"] == ["gpt-oss-120b", "clusters"]
    assert parse_path("/self-support/air-gap/neo-cloud") is None
    assert design_path({"budget": 0, "deployment": "air-gap", "massed": "blackwell", "cerebras": ["clusters"]}) == "/self-support/air-gap"
    assert parse_path("/1m/inf/tenstorrent/cards")["tenstorrent"] == ["cards"]
    assert parse_path("/1m/inf/tenstorrent/servers/workstations/cards")["tenstorrent"] == ["servers", "workstations", "cards"]
    assert parse_path("/1m/inf/tenstorrent/servers/cards")["galaxy_allowed"] is True
    assert parse_path("/1m/inf/tenstorrent/cards/servers") is None
    assert design_path({"budget": 2, "tenstorrent": ["cards", "servers"]}) == "/1m/inf/tenstorrent/servers/cards"
    catalog = json.loads(Path("workers/zcfg/src/models.json").read_text())
    nvidia = catalog["providers"][0]["models"][0]["token"]
    mistral = catalog["providers"][1]["models"][0]["token"]
    combined = design_path({"budget": 0, "models": {"mistral": [mistral], "nvidia": [nvidia]}})
    assert combined == f"/self-support/models/nvidia/{nvidia}/mistral/{mistral}"
    assert parse_path(combined)["models"]["mistral"] == [mistral]
    assert parse_path(f"/self-support/models/mistral/{mistral}/nvidia/{nvidia}") is None
    assert parse_path("/self-support/models") is None
    assert parse_path("/1m/inf/tenstorrent") is None
    assert parse_path("/1m/inf/tenstorrent/cerebras") is None
    assert design_path({"budget": 0, "coguard_cli": True, "coguard_github": True}) == "/self-support/coguard/cli/github"
    assert parse_path("/self-support/coguard/cli")["coguard_cli"] is True
    assert parse_path("/self-support/coguard/github/cli") is None
    assert parse_path("/self-support/coguard/cloudera") is None
    assert design_path({"budget": 1, "base": True, "coguard_cloudera": True, "coguard_cli": True}) == "/1m/base/coguard/cli/cloudera"
    assert parse_path("/1m/base/coguard/cloudera")["coguard_cloudera"] is True
    assert design_path({"budget": 0, "weathership": True, "coguard_cloudera": True}) == "/self-support/weathership"
    assert design_path({"budget": 0, "rsl": "hosted"}) == "/self-support/rsl/hosted"
    assert parse_path("/self-support/rsl/hosted")["rsl"] == "hosted"
    assert design_path({"budget": 0, "rsl": "onsite"}) == "/self-support/rsl/onsite"
    assert parse_path("/self-support/rsl/onsite")["rsl"] == "onsite"
    assert parse_path("/self-support/rsl") is None
    assert design_path({"budget": 0, "rsl": "hosted", "liqid": True}) == "/self-support/rsl/hosted/liqid"
    assert parse_path("/self-support/liqid/rsl/hosted") is None
    assert design_path({"budget": 0, "galaxy_allowed": True}) == "/self-support/tenstorrent/servers"
    assert parse_path("/self-support/tenstorrent/servers")["galaxy_allowed"] is True
    assert parse_path("/1m/inf/galaxy") is None
    assert parse_path("/1m/cerebras") is None
    assert design_path({"budget": 0, "deployment": "neo-cloud", "cerebras": ["clusters"]}) == "/self-support/neo-cloud/cerebras/clusters"
    assert design_path({"budget": 0, "workstation_allowed": True}) == "/self-support/workstation"
    assert design_path({"budget": 0, "deployment": "neo-cloud", "massed": "blackwell"}) == "/self-support/neo-cloud/massed/blackwell"
    assert parse_path("/self-support/neo-cloud/massed/hopper")["massed"] == "hopper"
    assert parse_path("/self-support/massed/blackwell") is None
    assert parse_path("/self-support/neo-cloud/massed/not-an-architecture") is None
    assert design_path({"budget": 1, "workstation_allowed": True}) == "/1m/workstation"
    assert design_path({"budget": 2, "workstation_allowed": True}) == "/1m/inf/workstation"
    assert parse_path("/2m/workstation")["budget"] == 3
    assert parse_path("/self-support/summary")["summary"] is True
    assert parse_path("/5m/summary/data-science") is None
    assert design_path({"budget": 6, "flow": True}) == "/8m/flow"
    assert parse_path("/1m/inf")["budget"] == 2
    assert parse_path("/1m/gpus") is None
    assert design_path({"budget": 0, "liqid": True}) == "/self-support/liqid"
    assert design_path({"budget": 0, "liqid": True, "gpus": 4, "cxl": 10}) == "/self-support/liqid/gpus/4/cxl/10"
    assert design_path({"budget": 0, "gpus": 30, "cxl": 40}) == "/self-support"
    assert parse_path("/self-support/liqid/gpus/20/cxl/40")["gpus"] == 20
    assert parse_path("/self-support/liqid/cxl/10/gpus/4") is None
    assert parse_path("/self-support/liqid/gpus/6") is None
    assert parse_path("/1m/inf/liqid/gpus/10")["cxl"] == 0
    assert gpu_footprint(4) == {"rack_u": 6, "kw": 4.95, "hbm_gb": 576}
    assert gpu_footprint(30)["kw"] == 24.15
    assert gpu_footprint(30)["rack_u"] == 14
    assert cxl_footprint(10)["rack_u"] == 5
    assert cxl_footprint(20)["rack_u"] == 10
    assert cxl_footprint(40) == {"rack_u": 19, "tb": 40, "hosts": 12, "supply_w": None}
    assert parse_path("/8m/racks/3/flow")["budget"] == 6
    assert parse_path("/2m/racks/1") is None


def test_self_support_and_the_first_million_share_hardware() -> None:
    bare = respond(0, racks=1)
    supported = respond(1, racks=1)
    assert bare["support"] == "weathership"
    assert bare["software_usd"] == 0
    assert supported["software_usd"] == 1_000_000
    assert supported["support"] == "cloudera"
    assert bare["gpus"] == supported["gpus"] == 0
    assert bare["hbom"]["required"] == supported["hbom"]["required"]


def test_the_second_one_million_adds_gpus_without_raising_software() -> None:
    supported = respond(1)
    with_gpus = respond(2)
    assert supported["software_usd"] == with_gpus["software_usd"] == 1_000_000
    assert supported["gpus"] == 0
    assert with_gpus["gpus"] == 4


def test_raising_the_budget_can_grow_gpus_and_lowering_it_removes_them() -> None:
    assert gpu_count(STEPS[2], "pb", 4) == 4
    assert gpu_count(STEPS[3], "2pb", 4) == 8
    high = respond(4, material="pb", concurrency=4)
    dropped = respond(1, material="10tb", concurrency=16, racks=3)
    assert high["gpus"] == 8
    assert high["ml4_fits"] is True
    assert dropped["gpus"] == 0
    assert dropped["racks"] == 2
    assert dropped["notes"]


def test_vast_is_priced_in_only_at_2pb() -> None:
    below = respond(4, vast_allowed=True, material="tb")
    assert below["vast_allowed"] is False
    assert below["hbom"]["allowed"] == []
    assert any("Petabytes" in note for note in below["notes"])
    petabytes = respond(4, vast_allowed=True, material="pb")
    assert petabytes["vast_allowed"] is True
    design = respond(6, vast_allowed=True, material="2pb")
    assert design["vast_allowed"] is True
    assert design["vast_required"] is False
    assert design["vast_included"] is False
    note = design["hbom"]["allowed"][0]["note"]
    assert "priced in" in note
    assert "not part of this schedule" in note
    assert design["gpus"] == 8
    assert design["discontinuity"] == "vast"
    assert respond(2)["ml4_fits"] is False
