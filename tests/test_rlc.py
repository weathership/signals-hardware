from signals_hardware.catalog.budget import design_path, parse_path
from signals_hardware.catalog.rlc import allowed
from signals_hardware.catalog_space import estimate


def test_rlc_gates_follow_the_budget() -> None:
    assert allowed("plus", millions=0, inference=False)
    assert not allowed("pro", millions=0, inference=False)
    assert allowed("pro", millions=1, inference=False)
    assert not allowed("ai", millions=1, inference=False)
    assert allowed("ai", millions=1, inference=True)
    assert not allowed("hardened", millions=3, inference=True)
    assert allowed("hardened", millions=5, inference=True)


def test_rlc_paths_drop_an_edition_the_stop_cannot_select() -> None:
    assert design_path({"budget": 0, "rlc": "plus"}) == "/self-support/rlc/plus"
    assert parse_path("/self-support/rlc/plus")["rlc"] == "plus"
    assert design_path({"budget": 0, "rlc": "pro"}) == "/self-support"
    assert parse_path("/self-support/rlc/pro") is None
    assert design_path({"budget": 1, "rlc": "pro"}) == "/1m/rlc/pro"
    assert parse_path("/1m/rlc/ai") is None
    assert design_path({"budget": 2, "rlc": "ai"}) == "/1m/inf/rlc/ai"
    assert parse_path("/3m/rlc/hardened") is None
    assert design_path({"budget": 5, "rlc": "hardened"}) == "/5m/rlc/hardened"


def test_rlc_plus_is_free_and_the_paid_editions_are_not_a_node_total() -> None:
    base = estimate({"racks": 1, "millions": 0})
    free = estimate({"racks": 1, "millions": 0, "rlc": "plus"})
    plus = next(row for row in free["lines"] if row["sku"] == "RLC-PLUS")
    assert plus["price_published"] is True
    assert plus["price_cents"] == 0
    assert free["published_cents"] == base["published_cents"]
    paid = estimate({"racks": 1, "millions": 1, "rlc": "pro"})
    pro = next(row for row in paid["lines"] if row["sku"] == "RLC-PRO")
    assert pro["price_published"] is False
    assert pro["price_cents"] == 0
    blocked = estimate({"racks": 1, "millions": 3, "inference": True, "rlc": "hardened"})
    assert all(row["sku"] != "RLC-HARDENED" for row in blocked["lines"])
    assert "RLC-HARDENED" in blocked["unknown_sku"]
    opened = estimate({"racks": 1, "millions": 5, "inference": True, "rlc": "hardened"})
    assert any(row["sku"] == "RLC-HARDENED" and row["price_published"] is False for row in opened["lines"])


def test_rlc_stays_between_the_budget_slug_and_the_racks() -> None:
    assert design_path({"budget": 5, "rlc": "hardened", "racks": 2}) == "/5m/rlc/hardened/racks/2"
    assert parse_path("/5m/rlc/hardened/racks/2")["racks"] == 2
    assert parse_path("/8m/rlc/ai")["rlc"] == "ai"
    assert design_path({"budget": 4, "rlc": "hardened"}) == "/3m"
