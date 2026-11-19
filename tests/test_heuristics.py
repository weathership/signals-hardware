from signals_hardware.catalog.heuristics import Snapshot, evaluate, fib_bucket


def test_fib_bucket_matches_the_nautilus_ladder() -> None:
    assert fib_bucket(0) == 1
    assert fib_bucket(4) == 3
    assert fib_bucket(5) == 5
    assert fib_bucket(448_882) == 89


def test_a_capability_does_not_fire_a_five_million_allocation() -> None:
    firings = {row.heuristic: row for row in evaluate(Snapshot(data_science=True, graph_analysis=True))}
    assert firings["software_unpriced"].evidence["published_software_cents"] == 0
    assert "sum to $0" in firings["software_unpriced"].detail
    assert firings["inference_card"].evidence["units"] == 0


def test_the_page_renders_the_same_heuristic_names() -> None:
    from pathlib import Path

    text = Path("workers/zcfg/src/index.js").read_text()
    for name in ("software_unpriced", "inference_card", "post_training", "ceph_shelf", "vast_step", "workstation_step", "storage_class", "data_under_management"):
        assert name in text


def test_post_training_on_the_eight_unit_card_adds_no_capital() -> None:
    firings = {row.heuristic: row for row in evaluate(Snapshot(budget=3, post_training=True))}
    card = firings["inference_card"]
    post = firings["post_training"]
    assert card.evidence["units"] == 8
    assert card.evidence["cents"] == 44_888_200
    assert post.signature == "post:reuse"
    assert post.evidence["fits_full"] is False
    assert "Added capital is $0" in post.detail
