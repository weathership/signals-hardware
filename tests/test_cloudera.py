from signals_hardware.catalog.budget import design_path, parse_path
from signals_hardware.catalog.cloudera import allowed
from signals_hardware.catalog_space import estimate


def test_cloudera_gates_follow_the_budget() -> None:
    assert allowed("weathership", millions=0, inference=False, base=False)
    assert not allowed("awc", millions=0, inference=False, base=False)
    assert allowed("awc", millions=1, inference=False, base=False)
    assert allowed("base", millions=1, inference=False, base=False)
    assert not allowed("cai", millions=1, inference=False, base=True)
    assert allowed("cai", millions=1, inference=True, base=True)
    assert not allowed("efm", millions=2, inference=True, base=True)
    assert allowed("efm", millions=3, inference=True, base=True)
    assert not allowed("efm", millions=3, inference=True, base=False)
    assert allowed("cfm", millions=3, inference=True, base=True)
    assert not allowed("csa", millions=3, inference=True, base=True)
    assert allowed("csa", millions=5, inference=True, base=True)
    assert not allowed("csm", millions=5, inference=True, base=True)
    assert allowed("csm", millions=8, inference=True, base=True)


def test_cloudera_paths_keep_base_ahead_of_the_operators() -> None:
    assert design_path({"budget": 0, "weathership": True}) == "/self-support/weathership"
    assert design_path({"budget": 0, "awc": True, "base": True}) == "/self-support"
    assert parse_path("/self-support/awc") is None
    assert design_path({"budget": 1, "weathership": True, "awc": True, "base": True}) == "/1m/weathership/awc/base"
    assert parse_path("/1m/base/awc") is None
    assert design_path({"budget": 2, "cai": True}) == "/1m/inf/cai"
    assert parse_path("/1m/cai") is None
    assert design_path({"budget": 3, "efm": True}) == "/2m"
    assert parse_path("/2m/efm") is None
    assert design_path({"budget": 4, "efm": True, "cfm": True, "rlc": "pro"}) == "/3m/efm/cfm/rlc/pro"
    assert parse_path("/3m/csa") is None
    assert design_path({"budget": 5, "csa": True, "csm": True}) == "/5m/csa"
    assert parse_path("/5m/csm") is None
    assert design_path({"budget": 6, "csm": True, "rlc": "hardened"}) == "/8m/csm/rlc/hardened"
    selected = parse_path("/8m/weathership/awc/base/cai/efm/cfm/csa/csm")
    assert selected["csm"] is True
    assert selected["base"] is True
    assert design_path({"budget": 6, "efm": True, "racks": 2}) == "/8m/efm/racks/2"


def test_inference_keeps_base_and_leaves_the_hardware_total_alone() -> None:
    plain = estimate({"racks": 2, "millions": 1, "inference": True, "gpu_units": 4})
    named = estimate({"racks": 2, "millions": 1, "inference": True, "gpu_units": 4, "cai": True, "efm": True})
    assert any(row["sku"] == "CDP-BASE" and row["price_published"] is False for row in plain["lines"])
    assert any(row["sku"] == "CAI" and row["price_published"] is False for row in named["lines"])
    assert "EFM" in named["unknown_sku"]
    assert named["published_cents"] == plain["published_cents"]
    opened = estimate({"racks": 1, "millions": 8, "inference": True, "csm": True, "csa": True})
    skus = {row["sku"] for row in opened["lines"]}
    assert {"CDP-BASE", "CSA", "CSM"} <= skus
    assert all(row["price_published"] is False for row in opened["lines"] if row["sku"] in skus and row["sku"].startswith(("CDP", "CS", "EFM", "CFM", "AWC", "CAI")))
