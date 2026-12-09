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
    assert allowed("cfm", millions=3, inference=False, base=False)
    assert not allowed("cfm", millions=2, inference=True, base=False)
    assert not allowed("csa", millions=3, inference=True, base=False)
    assert allowed("csa", millions=5, inference=True, base=False)
    assert not allowed("csm", millions=5, inference=True, base=False)
    assert allowed("csm", millions=8, inference=False, base=False)


def test_cloudera_paths_keep_base_ahead_of_the_operators() -> None:
    assert design_path({"budget": 0, "weathership": True}) == "/self-support/weathership"
    assert design_path({"budget": 0, "awc": True, "base": True}) == "/self-support"
    assert parse_path("/self-support/awc") is None
    assert design_path({"budget": 1, "weathership": True, "awc": True, "base": True}) == "/1m/weathership/awc/base"
    assert parse_path("/1m/base/awc") is None
    assert design_path({"budget": 1, "awc": True}) == "/1m/awc"
    assert design_path({"budget": 2, "cai": True}) == "/1m/inf"
    assert design_path({"budget": 2, "base": True, "cai": True}) == "/1m/inf/base/cai"
    assert parse_path("/1m/cai") is None
    assert design_path({"budget": 3, "efm": True}) == "/2m"
    assert parse_path("/2m/efm") is None
    assert design_path({"budget": 4, "cfm": True}) == "/3m/cfm"
    assert parse_path("/3m/cfm")["base"] is False
    assert design_path({"budget": 4, "base": True, "efm": True, "cfm": True, "rlc": "pro"}) == "/3m/base/efm/cfm/rlc/pro"
    assert parse_path("/3m/csa") is None
    assert design_path({"budget": 5, "csa": True}) == "/5m/csa"
    assert design_path({"budget": 5, "base": True, "csa": True, "csm": True}) == "/5m/base/csa"
    assert parse_path("/5m/csm") is None
    assert design_path({"budget": 6, "csm": True}) == "/8m/csm"
    assert design_path({"budget": 6, "base": True, "csm": True, "rlc": "hardened"}) == "/8m/base/csm/rlc/hardened"
    selected = parse_path("/8m/weathership/awc/base/cai/efm/cfm/csa/csm")
    assert selected["csm"] is True
    assert selected["base"] is True
    assert design_path({"budget": 6, "base": True, "efm": True, "racks": 2}) == "/8m/base/efm/racks/2"


def test_inference_leaves_base_to_the_user_and_the_hardware_total_alone() -> None:
    plain = estimate({"racks": 2, "millions": 1, "inference": True, "gpu_units": 4})
    named = estimate({"racks": 2, "millions": 1, "inference": True, "gpu_units": 4, "awc": True, "base": True, "cai": True, "efm": True})
    assert all(row["sku"] != "CDP-BASE" for row in plain["lines"])
    assert any(row["sku"] == "AWC" and row["price_published"] is False for row in named["lines"])
    assert any(row["sku"] == "CDP-BASE" and row["price_published"] is False for row in named["lines"])
    assert any(row["sku"] == "CAI" and row["price_published"] is False for row in named["lines"])
    assert "EFM" in named["unknown_sku"]
    assert named["published_cents"] == plain["published_cents"]
    opened = estimate({"racks": 1, "millions": 8, "inference": True, "base": True, "csm": True, "csa": True})
    skus = {row["sku"] for row in opened["lines"]}
    assert {"CDP-BASE", "CSA", "CSM"} <= skus
    operators = estimate({"racks": 1, "millions": 3, "inference": True, "cfm": True, "efm": True})
    assert any(row["sku"] == "CFM" and row["price_published"] is False for row in operators["lines"])
    assert all(row["sku"] != "CDP-BASE" for row in operators["lines"])
    assert "EFM" in operators["unknown_sku"]
    plain_stop = estimate({"racks": 1, "millions": 3, "inference": True})
    assert operators["published_cents"] == plain_stop["published_cents"]
    assert all(row["price_published"] is False for row in opened["lines"] if row["sku"] in skus and row["sku"].startswith(("CDP", "CS", "EFM", "CFM", "AWC", "CAI")))
