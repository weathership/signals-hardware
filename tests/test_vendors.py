"""Vendor roster and which scheduled workflows read each one."""

from urllib.error import HTTPError
from urllib.request import urlopen

from signals_hardware.app import serve
from signals_hardware.catalog.vendors import roster


def test_liqid_is_known_and_not_read_by_a_scheduled_workflow() -> None:
    rows = {row["id"]: row for row in roster()}
    assert set(rows) == {"colfax", "icc", "liqid", "massed", "tenstorrent", "cerebras", "rsl"}
    liqid = rows["liqid"]
    assert "UltraStack" in liqid["known"]
    assert liqid["source"].endswith("ultrastack-amd-mi350p")
    assert {item["dag_id"] for item in liqid["workflows"]} == {"hardware_discovery"}
    assert liqid["covered"] is True
    assert {item["dag_id"] for item in rows["colfax"]["workflows"]} == {
        "hardware_vendor_gather",
        "hardware_discovery",
    }
    assert {item["dag_id"] for item in rows["massed"]["workflows"]} == {
        "hardware_vendor_gather",
        "hardware_massed_inventory",
    }
    assert rows["icc"]["covered"] is True
    assert rows["tenstorrent"]["covered"] is True
    assert rows["cerebras"]["covered"] is True


def test_the_vendors_page_names_liqid_and_its_coverage() -> None:
    from signals_hardware.catalog.vendors import page

    shown = page(
        [
            {
                "vendor": "liqid",
                "vendor_name": "Liqid",
                "sku": "ultrastack-mi350p-4",
                "source": "https://www.liqid.com/products/ultrastack-amd-mi350p",
                "known": "UltraStack",
            },
            {
                "vendor": "massed",
                "vendor_name": "MassedCompute",
                "sku": "gpu_1x_h100",
                "source": "https://vm.massedcompute.com/api/mcp",
                "known": "",
            },
            {"vendor": "profile", "vendor_name": "profile", "sku": "mi350-static", "source": "", "known": ""},
        ]
    ).decode()
    assert "Liqid" in shown
    assert "hardware_discovery" in shown
    assert "MassedCompute" in shown
    assert "mi350-static" not in shown
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/vendors", timeout=2) as response:
            body = response.read().decode()
        assert response.status == 200
        assert "127.0.0.1" not in body
        try:
            urlopen(f"http://127.0.0.1:{port}/vendors?x=1", timeout=2)
            raise AssertionError("query string was accepted")
        except HTTPError as exc:
            assert exc.code == 404
    finally:
        httpd.shutdown()
