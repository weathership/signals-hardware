from signals_hardware.catalog.acquire import OBJECTIVES
from signals_hardware.catalog.inspect import ENDPOINTS, WATCHED
from signals_hardware.catalog.recon import FAMILIES


def test_recon_families_cover_the_hardware_sources() -> None:
    names = [family.name for family in FAMILIES]
    assert names[:4] == ["colfax", "icc", "rsl", "massed"]
    assert "tenstorrent" in names
    watched = {row[0] for row in WATCHED}
    assert {item.name for item in OBJECTIVES} == watched
    assert "rsl-pricing-rack-unit" in watched
    assert "rsl-provided-hardware" in watched
    assert "small-rented-massed" in watched
    assert "icc-high-density" in watched
    endpoints = {row[0] for row in ENDPOINTS}
    assert "rsl-pricing" in endpoints
    assert "massed-mcp-docs" in endpoints
    assert "colfax-api-servers" in endpoints
    assert "icc-products-json" in endpoints
    assert "tenstorrent-galaxy" in endpoints
    assert "rsl-home" in endpoints
    assert "rsl-deployments" in watched
    assert "recon-tenstorrent" in watched
    assert "ciq-rlc-pricing" in watched
    assert "cloudera-edge-management" in watched
    assert "cloudera-streaming-analytics" in watched
