from signals_hardware.catalog.finance import (
    FIVE_MILLION_CENTS,
    full_post_train_fits,
    full_post_train_gb,
    hbm_gb,
    serving_fits,
    statement,
)
from signals_hardware.catalog.prices import liqid_msrp_cents


def test_capabilities_do_not_sum_to_five_million() -> None:
    result = statement(True, True, True, units=8)
    assert result["implies_five_million"] is False
    assert result["published_software_cents"] == 0
    assert result["published_software_cents"] != FIVE_MILLION_CENTS


def test_eight_units_hold_ml4_and_the_price_is_the_liqid_list() -> None:
    assert hbm_gb(6) < 1061
    assert serving_fits(8)
    assert liqid_msrp_cents(8) == 44_888_200


def test_full_post_training_does_not_fit_the_priced_cards() -> None:
    assert full_post_train_gb() == 16_000
    assert hbm_gb(30) == 4_320
    assert full_post_train_fits(30) is False


def test_adapter_post_training_reuses_a_stack_that_holds_the_weights() -> None:
    held = statement(False, False, True, units=8)
    short = statement(False, False, True, units=4)
    assert held["adapter_reuses_stack"] is True
    assert short["adapter_reuses_stack"] is False
    assert short["inference_cents"] == liqid_msrp_cents(4)
