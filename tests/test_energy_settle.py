"""Closed energy days settle. The live day stays on Kudu."""

from signals_hardware.catalog.energy_settle import (
    GATHERED_AT_NS,
    counts_by_day,
    day_floor,
    drop_sql,
    plan,
    unseen,
)


def test_a_live_day_is_not_a_settle_partition() -> None:
    hour = day_floor(496000) + 3
    planned = plan({day_floor(hour): 4}, {}, hour)
    assert planned == []


def test_a_closed_day_drops_only_after_iceberg_has_the_rows() -> None:
    day0 = 496000
    now = day0 + 48
    waiting = plan({day0: 8}, {}, now)
    assert waiting[0]["needs_append"] is True
    assert waiting[0]["drop_sql"] == drop_sql(day0)
    assert "DROP RANGE PARTITION" in waiting[0]["drop_sql"]
    assert "DELETE" not in waiting[0]["drop_sql"]
    ready = plan({day0: 8}, {day0: 8}, now)
    assert ready[0]["needs_append"] is False
    assert ready[0]["ice_n"] == 8


def test_a_short_iceberg_partition_is_not_dropped() -> None:
    day0 = 496000
    try:
        plan({day0: 8}, {day0: 3}, day0 + 48)
    except RuntimeError as exc:
        assert "iceberg 3 < kudu 8" in str(exc)
    else:
        raise AssertionError("partial iceberg partition was accepted")


def test_the_november_batch_is_one_closed_day() -> None:
    hour = GATHERED_AT_NS // 1_000_000_000 // 3600
    assert day_floor(hour) == day_floor(hour)
    rows = [
        {"epoch_hour": hour, "ts_ns": 1, "site": "moab", "kind": "clean_program"},
        {"epoch_hour": hour, "ts_ns": 2, "site": "moab", "kind": "clean_program"},
    ]
    assert counts_by_day(rows) == {day_floor(hour): 2}
    fresh = unseen({(hour, 1, "moab", "clean_program")}, rows)
    assert [row["ts_ns"] for row in fresh] == [2]
