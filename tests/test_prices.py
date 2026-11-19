from signals_hardware.catalog.prices import (
    COLFAX_CEPH_16_CENTS,
    COLFAX_CEPH_60_CENTS,
    COLFAX_CX22865G_BASE_CENTS,
    accelerator_gpus,
    ceph_line,
    estimate,
    liqid_msrp_cents,
    money,
)


def test_liqid_list_matches_the_published_range() -> None:
    assert liqid_msrp_cents(4) == 28_095_000
    assert liqid_msrp_cents(30) == 147_594_200
    assert money(liqid_msrp_cents(4)) == "$280,950"
    assert money(liqid_msrp_cents(30)) == "$1,475,942"
    assert liqid_msrp_cents(3) is None
    assert liqid_msrp_cents(5) is None


def test_two_racks_price_only_the_published_chassis_base() -> None:
    card = estimate(2, 0, "standard")
    assert card["hardware"]["published_cents"] == COLFAX_CX22865G_BASE_CENTS + COLFAX_CEPH_16_CENTS
    assert money(COLFAX_CX22865G_BASE_CENTS) == "$9,256.50"
    assert card["software"]["published_cents"] == 0
    assert card["software"]["lines"][0].label == "Base and Data Services"


def test_software_stays_out_of_the_hardware_total() -> None:
    card = estimate(3, 30, flow=True)
    hardware = {line.label for line in card["hardware"]["lines"]}
    software = {line.label for line in card["software"]["lines"]}
    assert hardware.isdisjoint(software)
    assert "Flow Management" in software
    assert "GPU acceleration" in software
    assert card["software"]["published_cents"] == 0
    assert card["hardware"]["published_cents"] == COLFAX_CX22865G_BASE_CENTS + COLFAX_CEPH_16_CENTS + 147_594_200


def test_ceph_uses_the_priced_colfax_shelf() -> None:
    assert ceph_line("tb").cents == COLFAX_CEPH_16_CENTS
    assert ceph_line("pb").cents == COLFAX_CEPH_60_CENTS
    assert ceph_line("2pb").cents == COLFAX_CEPH_60_CENTS
    assert money(COLFAX_CEPH_16_CENTS) == "$2,574.33"
    assert money(COLFAX_CEPH_60_CENTS) == "$9,389.29"


def test_racks_do_not_add_a_gpu_system() -> None:
    card = estimate(3, 0)
    assert accelerator_gpus(3, 0) == 0
    assert card["hardware"]["published_cents"] == COLFAX_CX22865G_BASE_CENTS + COLFAX_CEPH_16_CENTS
    with_gpus = estimate(3, 4)
    assert with_gpus["hardware"]["published_cents"] == COLFAX_CX22865G_BASE_CENTS + COLFAX_CEPH_16_CENTS + 28_095_000


def test_thirty_gpus_use_the_high_end_of_the_list() -> None:
    card = estimate(2, 30)
    assert card["hardware"]["published_cents"] == COLFAX_CX22865G_BASE_CENTS + COLFAX_CEPH_16_CENTS + 147_594_200
    assert "not applied" in card["software"]["lines"][-1].note


def test_vast_is_not_a_required_hardware_line() -> None:
    card = estimate(2, 0, "vast")
    assert all(not line.label.startswith("VAST") for line in card["hardware"]["lines"])
