"""A procurement is a process with a half-open window."""

from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import urlopen

from signals_hardware.app import serve
from signals_hardware.catalog.procurement import COLLECTION, PROCUREMENT, in_force, page, view


def test_an_unset_window_is_not_in_force() -> None:
    assert PROCUREMENT["start"] is None
    assert PROCUREMENT["end"] is None
    assert PROCUREMENT["cycle"] is None
    assert PROCUREMENT["status"] == "pending"
    assert in_force(PROCUREMENT, datetime(2026, 12, 1, tzinfo=timezone.utc)) is False


def test_the_window_is_half_open() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = datetime(2026, 4, 1, tzinfo=timezone.utc)
    bounded = {**PROCUREMENT, "start": start, "end": end}
    assert in_force(bounded, start) is True
    assert in_force(bounded, datetime(2026, 3, 31, tzinfo=timezone.utc)) is True
    assert in_force(bounded, end) is False


def test_the_collection_holds_the_three_rack_manifest() -> None:
    payload = view()
    assert payload["procurement"]["collection_id"] == COLLECTION["id"]
    assert payload["in_force"] is False
    manifests = payload["collection"]["manifests"]
    assert [row["id"] for row in manifests] == ["base-ozone-3rack"]
    assert manifests[0]["hosts"] == 24


def test_the_procurement_page_names_the_process() -> None:
    body = page().decode()
    assert "hasStartTime" in body
    assert "hasEndTime" in body
    assert "unset" in body
    assert "Commissioning" in body
    assert "Colfax Base" in body
    assert "base-ozone-3rack" in body
    assert "In force" in body
    assert ">no<" in body
    assert "href=\"/procurement\"" in body


def test_a_procurement_query_is_404() -> None:
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/procurement", timeout=2) as response:
            assert response.status == 200
            assert b"base-ozone-3rack" in response.read()
        try:
            urlopen(f"http://127.0.0.1:{port}/procurement?x=1", timeout=2)
            raise AssertionError("expected 404")
        except HTTPError as exc:
            assert exc.code == 404
    finally:
        httpd.shutdown()
