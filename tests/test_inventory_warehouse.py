"""Hardware inventory projects the Kudu hot tier and the settled Iceberg tier."""

from signals_hardware.catalog.inventory_warehouse import (
    KUDU_TABLE,
    append_hours,
    capture_rows,
    drop_plan,
    drop_sql,
    project,
    union_sql,
)
from signals_hardware.catalog.vendors import page


def _line(vendor: str, sku: str, name: str, **extra) -> dict:
    row = {
        "vendor": vendor,
        "vendor_name": name,
        "sku": sku,
        "name": sku,
        "kind": "chassis",
        "source": f"https://example.test/{sku}",
        "physical": "published",
        "published": {"supply_w": 860, "rack_u": 1, "cores": [16]},
        "cpus": [{"name": "Intel Xeon 6 6511P 16C/32T 150W", "status": "published"}],
        "complete": True,
        "hidden": False,
    }
    row.update(extra)
    return row


def test_profile_is_not_stored_and_liqid_is() -> None:
    document = {
        "lines": [
            _line("profile", "mi350-static", "profile"),
            _line("liqid", "ultrastack-mi350p-4", "Liqid", published={"supply_w": 4950, "rack_u": 6}),
            _line("massed", "gpu_1x_h100", "MassedCompute", kind="rental", published={}),
        ]
    }
    rows = capture_rows(document, epoch_hour=498888, ts_ns=1_700_000_000_000_000_000)
    vendors = {row["vendor"] for row in rows}
    assert "profile" not in vendors
    assert vendors == {"liqid", "massed"}
    liqid = next(row for row in rows if row["vendor"] == "liqid")
    assert liqid["supply_w"] == 4950
    assert liqid["vendor_name"] == "Liqid"


def test_the_page_projection_keeps_the_latest_capture() -> None:
    older = {
        "epoch_hour": 100,
        "ts_ns": 1,
        "vendor": "liqid",
        "vendor_name": "Liqid",
        "sku": "ultrastack-mi350p-4",
        "name": "old",
        "kind": "chassis",
        "source": "https://www.liqid.com/products/ultrastack-amd-mi350p",
        "physical": "incomplete",
        "supply_w": None,
        "rack_u": 6,
        "bays": None,
        "cores": "",
        "cpus": "",
        "complete": 0,
        "hidden": 0,
    }
    newer = {**older, "epoch_hour": 124, "ts_ns": 9, "name": "Liqid UltraStack", "physical": "published"}
    profile = {**older, "vendor": "profile", "vendor_name": "profile", "sku": "mi350-static"}
    blog = {
        **older,
        "vendor": "cerebras",
        "vendor_name": "Cerebras",
        "sku": "cerebras-february-2026-highlights",
        "name": "February highlights",
        "source": "https://www.cerebras.ai/blog/cerebras-february-2026-highlights",
    }
    system = {**blog, "sku": "CS-3", "name": "CS-3", "physical": "disaggregated inference · 1 WSE-3"}
    listings = project([older, newer, profile, blog, system])
    assert [row["sku"] for row in listings] == ["CS-3", "ultrastack-mi350p-4"]
    liqid = next(row for row in listings if row["vendor"] == "liqid")
    assert liqid["name"] == "Liqid UltraStack"
    assert liqid["vendor_name"] == "Liqid"
    body = page(listings).decode()
    assert "Liqid" in body
    assert "February highlights" not in body
    assert "profile" not in body.split("Vendors")[-1]


def test_a_closed_day_settles_only_after_the_present_hours_match() -> None:
    assert append_hours({10: 2, 40: 1}, {10: 2}, now_hour=48) == [40]
    try:
        append_hours({10: 4}, {10: 1}, now_hour=48)
    except RuntimeError as exc:
        assert "iceberg 1 < kudu 4" in str(exc)
    else:
        raise AssertionError("a short iceberg copy was accepted")
    # Nine present hours, not a literal 24. Once those nine are verified the day drops.
    present = {0: set(range(9))}
    waiting = drop_plan(present, set(range(8)), now_hour=48)
    assert waiting[0]["drop"] is False
    assert waiting[0]["present"] == 9
    ready = drop_plan(present, set(range(9)), now_hour=48)
    assert ready[0]["drop"] is True
    assert ready[0]["drop_sql"] == drop_sql(0)
    assert f"ALTER TABLE {KUDU_TABLE} DROP RANGE PARTITION 0 <= VALUES < 24" == ready[0]["drop_sql"]
    assert drop_plan(present, set(range(9)), now_hour=10) == []


def test_the_union_masks_hours_that_are_still_on_kudu() -> None:
    sql = union_sql()
    assert "UNION ALL" in sql
    assert "hardware_inventory_tier0" in sql
    assert "hardware_inventory_tier1" in sql
    assert "NOT IN (SELECT epoch_hour FROM signals_dataproducts.hardware_inventory_tier0" in sql
    text = open("scripts/warehouse/inventory-fdw.sql", encoding="utf-8").read()
    assert "access 'kudu_scan'" in text
    assert "access 'impala_sql'" in text
    assert "DROP FOREIGN TABLE IF EXISTS zcfg_energy_tier0" not in text


def test_a_failed_drop_is_kept_when_the_range_is_still_there() -> None:
    from signals_hardware.catalog.inventory_settle import _drop

    class Conn:
        def __init__(self, left: int) -> None:
            self.left = left

        def cursor(self):
            return self

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, params=None):
            self.sql = sql
            self.params = params

        def fetchone(self):
            return (self.left,)

    def fail(sql: str) -> None:
        raise RuntimeError("hms reload")

    try:
        _drop(Conn(3), fail, 0)
    except RuntimeError as exc:
        assert "hms reload" in str(exc)
    else:
        raise AssertionError("a range that is still present was treated as dropped")
    _drop(Conn(0), fail, 0)
