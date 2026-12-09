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
    assert summary["cpus"] == 1
    assert summary["servers"] == 2
    assert summary["icc"] == 0
    offered = store.cpus_for("signals-hardware:colfax:CX-A")
    assert offered[0]["id"] == xeon["id"]
    assert offered[0]["quantity"] == 2
    assert offered[0]["cache_mb"] == 96
    assert store.cpus_for("signals-hardware:colfax:CX-B")[0]["id"] == xeon["id"]
    assert store.cpus_for("signals-hardware:colfax:CX-C") == []
    assert spec_line(offered[0]) == "2× Xeon 6 6710E · 64C/64T · 2.4 GHz · 205 W · 96 MB · 5600 MT/s · 4 TB"
    assert offered[0]["basis"] == "offered"


def test_an_icc_server_receives_the_colfax_cpus_in_its_class() -> None:
    from signals_hardware.catalog.cpu_spec import compatible, processor_class

    turin = parse_cpu("AMD EPYC Zen 5 (Turin) 9255 24C/48T 3.25Ghz 128mb 6000Mhz 200W")
    pair_only = parse_cpu("AMD EPYC Zen 5 (Turin) 9555P 64C/128T 3.2Ghz 256mb 6000Mhz 360W")
    genoa = parse_cpu("AMD EPYC (Genoa) 9354P 32C/64T 3.25Ghz 256mb 4800Mhz 280W")
    xeon6 = parse_cpu("Intel Xeon 6 6710E 64C/64T 2.4Ghz 96mb 205W 5600Mhz 4TB")
    xeon6900 = parse_cpu("Intel Xeon 6 6952P 96C/192T 2.1Ghz 480mb 400W 6400MT/s 3Tb")
    gold = parse_cpu("Intel Xeon Gold 5520+ 28C/56T 2.2Ghz 52.5mb 205w 4800Mhz 4TB")
    am5 = parse_cpu("AMD EPYC 4465P 12C/24T 3.4Ghz 64mb 5600 MT/s 65W")
    assert turin and pair_only and genoa and xeon6 and xeon6900 and gold and am5
    assert processor_class(turin) == "sp5-9005"
    assert processor_class(genoa) == "sp5-9004"
    assert processor_class(xeon6900) == "lga7529-xeon6"
    assert processor_class(gold) is None
    dual = {"socket": "sp5-9005", "sockets": 2, "tdp_w": 360}
    assert compatible(turin, dual) is True
    assert compatible(pair_only, dual) is False
    assert compatible(genoa, dual) is False
    assert compatible(xeon6, dual) is False
    single = {"socket": "lga4710-xeon6", "sockets": 1, "tdp_w": 350}
    assert compatible(xeon6, single) is True
    assert compatible(xeon6900, single) is False
    assert compatible(gold, single) is False
    hot = {"socket": "lga4710-xeon6", "sockets": 1, "tdp_w": 200}
    assert compatible(xeon6, hot) is False
    assert compatible(am5, {"socket": "am5-4004", "sockets": 1, "tdp_w": None}) is True
    store = MemoryStore()
    land_cpus(
        store,
        [
            {"entity_id": "signals-hardware:colfax:CX-EPYC", "vendor": "colfax", "sku": "CX-EPYC", "cpus": [turin, pair_only, genoa]},
            {"entity_id": "signals-hardware:colfax:CX-XEON", "vendor": "colfax", "sku": "CX-XEON", "cpus": [xeon6, xeon6900, gold, am5]},
            {
                "entity_id": "signals-hardware:icc:S1206-01",
                "vendor": "icc",
                "sku": "S1206-01",
                "name": "S1206-01",
                "cpus": [],
            },
            {
                "entity_id": "signals-hardware:icc:s1102-01",
                "vendor": "icc",
                "sku": "s1102-01",
                "name": "4 Bay 1U AM5",
                "cpus": [],
            },
        ],
    )
    shared = store.cpus_for("signals-hardware:icc:S1206-01")
    assert [row["model"] for row in shared] == ["9255"]
    assert shared[0]["basis"] == "class"
    assert shared[0]["tdp_w"] == 200
    assert spec_line(shared[0]).startswith("compatible · 2 sockets · EPYC 9255")
    am5_rows = store.cpus_for("signals-hardware:icc:s1102-01")
    assert [row["model"] for row in am5_rows] == ["4465P"]
