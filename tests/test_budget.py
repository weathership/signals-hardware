from signals_hardware.catalog.budget import STEPS, gpu_count, respond


def test_the_phone_page_uses_the_same_stops() -> None:
    from pathlib import Path

    text = Path("workers/zcfg/src/index.js").read_text()
    assert "Open source still needs hardware" in text
    assert "One million USD in software, plus GPUs." in text
    assert "Two million USD in software, along with the GPUs." in text
    assert "Allow VAST" in text
    assert "not required" in text
    assert 'type="range"' in text


def test_the_schedule_is_fibonacci_millions() -> None:
    assert [step.millions for step in STEPS] == [0, 1, 1, 2, 3]
    assert [step.gpus for step in STEPS] == [False, False, True, True, True]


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
    assert gpu_count(STEPS[3], "10tb", 16) == 10
    assert gpu_count(STEPS[4], "10tb", 16) == 30
    high = respond(4, material="10tb", concurrency=16)
    dropped = respond(1, material="10tb", concurrency=16, racks=3)
    assert high["gpus"] == 30
    assert dropped["gpus"] == 0
    assert dropped["racks"] == 2
    assert dropped["notes"]


def test_vast_is_allowed_and_not_required() -> None:
    design = respond(4, vast_allowed=True)
    assert design["vast_allowed"] is True
    assert design["vast_required"] is False
    assert design["vast_included"] is False
    assert design["hbom"]["allowed"][0]["name"] == "VAST enclosure"
    assert design["hbom"]["allowed"][0]["required"] is False
    assert respond(4, vast_allowed=False)["hbom"]["allowed"] == []
