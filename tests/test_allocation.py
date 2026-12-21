"""The population search stays inside the HermiT menu and publishes one row per chart."""

import json
from pathlib import Path

from signals_hardware.catalog.allocation import allocate_role, project_charts, shacl_errors
from signals_hardware.catalog.socket_inference import infer


def _epyc() -> dict:
    menu = infer("SP5", "EPYC 9005")
    return {"nodes": 1, "sockets": 2, "dimm_slots": 24, "menu": menu}


def test_graph_analysis_climbs_the_worker_menu_and_the_floor_does_not() -> None:
    shape = _epyc()
    quiet = allocate_role(shape, "worker", perform=False, min_cores=16, min_gb=128)
    busy = allocate_role(shape, "worker", perform=True, min_cores=16, min_gb=128)
    assert quiet["cores_per_socket"] == 16
    assert quiet["memory_gb"] >= 128
    assert busy["cores_per_socket"] == max(shape["menu"]["cores"])
    assert busy["cores_per_socket"] > 16
    assert busy["memory_gb"] == max(shape["menu"]["module_gb"]) * 24
    assert busy["status"] == "optimum"
    assert 96 not in shape["menu"]["module_gb"]


def test_shacl_rejects_a_turin_module_the_menu_does_not_contain() -> None:
    menu = infer("SP5", "EPYC 9005")
    rejected = shacl_errors(
        {"cores_per_socket": 16, "module_gb": 96, "fill": 2, "memory_gb": 192},
        menu,
        24,
        128,
    )
    accepted = shacl_errors(
        {"cores_per_socket": 16, "module_gb": 128, "fill": 1, "memory_gb": 128},
        menu,
        24,
        128,
    )
    assert rejected
    assert accepted == []


def test_the_projection_covers_every_chart_and_matches_the_socket_menu() -> None:
    charts = json.loads(Path("workers/zcfg/src/charts.json").read_text())
    projected = project_charts()
    assert set(projected["rows"]) >= {f"{key}|1000" for key in charts}
    busy = projected["rows"]["3|1|0|4|1|1001"]
    worker = next(row for row in busy["roles"] if row["role"] == "worker")
    menu = infer("LGA 4710", "Xeon 6")
    assert worker["cores_per_socket"] == max(menu["cores"])
    assert worker["cores_per_socket"] in menu["cores"]
    master = next(row for row in busy["roles"] if row["role"] == "master" and row["sku"] == "S1206-01")
    assert master["cores_per_socket"] >= 20
    assert master["memory_gb"] >= 256
    quiet = projected["rows"]["3|1|0|4|1|0000"]
    rested = next(row for row in quiet["roles"] if row["role"] == "worker")
    assert rested["cores_per_socket"] == 16
