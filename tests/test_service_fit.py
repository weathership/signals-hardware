from signals_hardware.catalog.service_fit import crosswalk


def _row(service: str, need: str):
    return next(row for row in crosswalk() if row.service == service and row.need == need)


def test_colfax_menus_meet_the_published_core_minimums_and_icc_does_not_say() -> None:
    impala = _row("Impala daemon", "cores")
    assert "16" in impala.colfax
    assert "8-core" in impala.colfax
    assert "inherits the Turin" in impala.icc
    assert "4" in _row("HBase region server", "cores").published
    assert "1 core" in _row("Ranger admin", "cores").published


def test_drive_and_memory_gaps_stay_unpublished() -> None:
    ozone = _row("Ozone datanode", "disks")
    assert "15.36" in ozone.colfax
    assert "16 TB is not" in ozone.colfax
    assert "cannot be checked" in ozone.icc
    assert "24 bays" in ozone.icc
    meta = _row("Ozone master", "meta disks")
    assert "4 TB is not" in meta.colfax
    database = _row("PostgreSQL", "admin database")
    assert "500 GB" in database.published
    assert "480 GB" in database.colfax
    assert "standby" in database.colfax
    assert "S1206-01" in database.icc
    assert "256 GB" in _row("Ozone master", "memory").icc
    assert "128 GB" in _row("Impala daemon", "memory").icc
    assert "does not divide" in _row("Impala daemon", "memory").icc
