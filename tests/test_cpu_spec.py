"""A CPU spec is its own type and can be offered by more than one server."""

from signals_hardware.catalog.cpu_spec import land_cpus, parse_cpu, spec_line
from signals_hardware.catalog.formal_inventory import cpu_part
from signals_hardware.store import SCHEMA, MemoryStore


def test_a_colfax_cpu_string_keeps_every_published_figure() -> None:
    spec = parse_cpu("Intel Xeon 6 6710E 64C/64T 2.4Ghz 96mb 205W 5600Mhz 4TB")
    assert spec is not None
    assert spec["family"] == "Xeon 6"
    assert spec["model"] == "6710E"
    assert spec["cores"] == 64
    assert spec["threads"] == 64
    assert spec["base_mhz"] == 2400
    assert spec["cache_mb"] == 96
    assert spec["tdp_w"] == 205
    assert spec["memory_mhz"] == 5600
    assert spec["max_memory_tb"] == 4
    assert spec["architecture"] == "Xeon 6"
    epyc = parse_cpu("AMD EPYC Zen 5 (Turin) 9555 64C/128T 3.2Ghz 256mb 6000Mhz 360W")
    assert epyc is not None
    assert epyc["family"] == "EPYC"
    assert epyc["model"] == "9555"
    assert epyc["architecture"] == "Zen 5"
    assert epyc["codename"] == "Turin"
    assert epyc["base_mhz"] == 3200
    assert epyc["cache_mb"] == 256
    assert epyc["threads"] == 128
    assert "max_memory_tb" not in epyc
    assert parse_cpu("1x Intel Xeon 6, LGA 4710, 6700E, 6700P, or 6500P") is None
    echoed = parse_cpu("AMD EPYC Zen 5 (Turin) 9255 24C/48T 3.25Ghz 128mb 6000Mhz 200W AMD EPYC Zen 5")
    assert echoed is not None
    assert echoed["name"].endswith("200W")
    assert echoed["model"] == "9255"
    assert echoed["base_mhz"] == 3250
    assert echoed["codename"] == "Turin"
    gold = parse_cpu("Intel Xeon Gold 5520+ 28C/56T 2.2Ghz 52.5mb 205w 4800Mhz 4TB")
    assert gold is not None
    assert gold["model"] == "5520+"
    assert gold["cache_mb"] == 52.5
    assert gold["family"] == "Xeon"
    part = cpu_part("Intel Xeon 6 6511P 16C/32T 150W")
    assert part["model"] == "6511P"
    assert part["cores"] == 16
    assert part["threads"] == 32
    assert part["tdp_w"] == 150
    assert part["status"] == "published"


def test_one_cpu_type_is_associated_with_each_server_that_offers_it() -> None:
    assert "CREATE TABLE IF NOT EXISTS cpu_specs" in SCHEMA
    assert "CREATE TABLE IF NOT EXISTS server_cpus" in SCHEMA
    assert "REFERENCES cpu_specs" in SCHEMA
    xeon = parse_cpu("Intel Xeon 6 6710E 64C/64T 2.4Ghz 96mb 205W 5600Mhz 4TB")
    assert xeon is not None
    xeon["quantity"] = 2
    store = MemoryStore()
    summary = land_cpus(
        store,
        [
            {"entity_id": "signals-hardware:colfax:CX-A", "cpus": [xeon]},
            {"entity_id": "signals-hardware:colfax:CX-B", "cpus": [xeon]},
            {"entity_id": "signals-hardware:colfax:CX-C", "cpus": [{"name": "Xeon 6"}]},
        ],
    )
    assert summary == {"cpus": 2, "servers": 2}
    offered = store.cpus_for("signals-hardware:colfax:CX-A")
    assert offered[0]["id"] == xeon["id"]
    assert offered[0]["quantity"] == 2
    assert offered[0]["cache_mb"] == 96
    assert store.cpus_for("signals-hardware:colfax:CX-B")[0]["id"] == xeon["id"]
    assert store.cpus_for("signals-hardware:colfax:CX-C") == []
    assert spec_line(offered[0]) == "2× Xeon 6 6710E · 64C/64T · 2.4 GHz · 205 W · 96 MB · 5600 MT/s · 4 TB"
