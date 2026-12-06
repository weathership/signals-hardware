from pathlib import Path

from signals_hardware.catalog_space import CATALOG_PATH, estimate, load_prototext, write_prototext


def test_prototext_round_trip_matches_the_checked_in_catalog(tmp_path: Path) -> None:
    written = write_prototext(tmp_path / "selection.textproto")
    assert written.read_text() == CATALOG_PATH.read_text()
    catalog = load_prototext(written)
    skus = {row.sku for row in catalog.option}
    assert "CX22865g-X6" in skus
    assert "ICC-2U-4N-LGA4710" in skus
    assert "CX4220LPs-S24-X9" in skus
    icc = next(row for row in catalog.option if row.sku == "ICC-2U-4N-LGA4710")
    assert icc.price_published is False
    assert icc.on_control_surface is False
    assert icc.ontology.platform_type == "compute"
    assert icc.ontology.template == "TEMPLATE_ASSET"


def test_power_graph_keeps_cpu_and_memory_unpublished() -> None:
    from signals_hardware.catalog_space import ozone_datanode_count

    bill = estimate({"racks": 2, "material": "tb", "millions": 1})
    graph = {row["label"]: row for row in bill["power_graph"]}
    datanodes = ozone_datanode_count(1)
    assert graph["Supply"] == {"label": "Supply", "watts": 2 * 3000 + datanodes * 1200, "published": True}
    assert graph["CPU"]["published"] is False
    assert graph["Memory"]["published"] is False
    assert graph["GPU"]["published"] is False
    armed = estimate({"racks": 2, "material": "tb", "millions": 1, "tenstorrent": True, "tenstorrent_units": 5})
    assert {row["label"]: row["watts"] for row in armed["power_graph"] if row["published"]}["Supply"] == 2 * 3000 + datanodes * 1200 + 5 * 12000


def test_power_follows_racks_and_published_datanode_supplies() -> None:
    from signals_hardware.catalog_space import ozone_datanode_count

    two = estimate({"racks": 2, "material": "tb", "millions": 1})
    three = estimate({"racks": 3, "material": "pb", "millions": 1})
    self_support = estimate({"racks": 3, "material": "pb", "millions": 0})
    assert three["published_power_w"] > two["published_power_w"]
    assert three["published_power_w"] > self_support["published_power_w"]
    assert self_support["published_power_w"] == 3 * 3000
    quantities = {row["sku"]: row["quantity"] for row in three["lines"]}
    assert quantities["CX22865g-X6"] == 3
    assert quantities["CX4220LPs-S24-X9"] == 9
    assert ozone_datanode_count(1000) == 9
    assert ozone_datanode_count(2000) == 9
    assert ozone_datanode_count(4000) == 16


def test_estimate_prices_only_published_rows_and_keeps_the_spectrum() -> None:
    bill = estimate(
        {
            "racks": 2,
            "material": "pb",
            "millions": 0,
            "flow": True,
            "vast": True,
            "inference": True,
            "gpu_units": 4,
            "tenstorrent": True,
            "tenstorrent_units": 5,
            "extra_sku": ["ICC-2U-4N-LGA4710", "not-a-sku"],
        }
    )
    skus = {row["sku"] for row in bill["lines"]}
    assert "CX22865g-X6" in skus
    assert "CX46012s-P12-JBOD" in skus
    assert "CX1150s-S4-X6" in skus
    assert "VAST-CERES" in skus
    assert "LIQID-ULTRASTACK-MI350P" in skus
    assert "TENSTORRENT-GALAXY" in skus
    assert "ICC-2U-4N-LGA4710" in skus
    assert "CX4220LPs-S24-X9" in bill["spectrum_sku"]
    assert "not-a-sku" in bill["unknown_sku"]
    assert bill["price_complete"] is False
    assert bill["published_cents"] > 0
    assert "networking" in bill["classes_without_captured_options"]
    paid = estimate({"racks": 1, "material": "tb", "millions": 1})
    assert all(row["sku"] != "CX31612s-E1-JBOD" for row in paid["lines"])


def test_the_phone_power_table_matches_the_engine() -> None:
    import json
    from pathlib import Path

    table = json.loads(Path("workers/zcfg/src/rack-power.json").read_text())
    page = Path("workers/zcfg/src/index.js").read_text()
    bill = estimate({"racks": 2, "material": "tb", "millions": 1})
    assert table["2|tb|1|0|0|0|0"]["watts"] == bill["published_power_w"]
    assert "Racks" in page
    assert "Bill " not in page
    assert '"CPU"' in page and '"Memory"' in page and '"GPU"' in page and '"Supply"' in page


def test_the_phone_worker_does_not_embed_the_catalog() -> None:
    text = Path("workers/zcfg/src/index.js").read_text()
    assert "selection.textproto" not in text
    assert "spectrum_sku" not in text
    assert "/estimate" in text
    assert "OPTIMIZER_URL" in text
    assert "rlc: answer.rlc" in text
    assert "baseRequired(step)" in text
