"""A software requirement is kept only when the vendor page states it."""

from signals_hardware.catalog.software_requirements import REQUIREMENTS, acquire, bounds


def test_a_requirement_is_dropped_when_the_page_does_not_state_it() -> None:
    def fetch(url: str) -> str:
        if "impala" in url:
            return "Recommended: 16 or more. Recommended: 128 GB."
        return "This page has no host sizes."

    record = acquire(fetch)
    kept = {row["id"] for row in record["products"].get("base") or []}
    assert "impala-cores" in kept
    assert "ozone-master" not in kept
    assert bounds("worker", {"base"}, record) == (16, 128)
    assert bounds("worker", set(), record) == (1, 1)


def test_the_ozone_master_row_raises_the_master_floor() -> None:
    def fetch(url: str) -> str:
        return next(row["phrase"] for row in REQUIREMENTS if row["url"] == url)

    record = acquire(fetch)
    assert bounds("master", {"base"}, record) == (20, 256)
    assert bounds("master", {"apptainer"}, record) == (1, 1)
