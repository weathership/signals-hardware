from signals_hardware.catalog.heuristics import Snapshot, evaluate, fib_bucket


def test_fib_bucket_matches_the_nautilus_ladder() -> None:
    assert fib_bucket(0) == 1
    assert fib_bucket(4) == 3
    assert fib_bucket(5) == 5
    assert fib_bucket(448_882) == 89


def test_a_capability_does_not_fire_a_five_million_allocation() -> None:
    firings = {row.heuristic: row for row in evaluate(Snapshot(data_science=True, graph_analysis=True))}
    assert firings["software_estimate"].evidence["published_software_cents"] == 0
    assert firings["software_estimate"].evidence["estimate_cents"] == 0
    assert "sum to $0" not in firings["software_estimate"].detail
    assert firings["inference_card"].evidence["units"] == 0


def test_a_three_million_three_rack_build_estimates_the_stop() -> None:
    firing = {row.heuristic: row for row in evaluate(Snapshot(budget=4, racks=3))}["software_estimate"]
    assert firing.evidence["estimate_cents"] == 300_000_000
    assert "3-rack" in firing.detail
    assert "$3,000,000" in firing.detail
    assert "Ozone for ECS" not in firing.detail
    assert "CDP Base is not selected" in firing.detail
    based = {row.heuristic: row for row in evaluate(Snapshot(budget=4, racks=3, base=True))}["software_estimate"]
    assert "Ozone is typically available in a Cloudera Private Cloud Base deployment." in based.detail
    assert "sum to $0" not in firing.detail


def test_the_page_renders_the_same_heuristic_names() -> None:
    from pathlib import Path

    text = Path("workers/zcfg/src/index.js").read_text()
    for name in ("software_estimate", "inference_card", "post_training", "ceph_shelf", "vast_step", "storage_class", "data_under_management", "galaxy_step", "cerebras_step"):
        assert name in text
    assert "workstation_step" not in text


def test_post_training_on_the_eight_unit_card_adds_no_capital() -> None:
    firings = {row.heuristic: row for row in evaluate(Snapshot(budget=3, post_training=True))}
    card = firings["inference_card"]
    post = firings["post_training"]
    assert card.evidence["units"] == 8
    assert card.evidence["cents"] == 44_888_200
    assert post.signature == "post:reuse"
    assert post.evidence["fits_full"] is False
    assert "Added capital is $0" in post.detail
