"""The SDG extensions keep the local quality profile, and the projection names its gaps."""

from pathlib import Path

from signals_hardware.catalog.projection_quality import (
    BUCKETS,
    EXTENSIONS,
    degraded,
    extension_profile,
    field_provenance,
    load_baseline,
)


def test_this_project_does_not_import_aegir() -> None:
    hits = []
    for folder in ("src", "tests", "scripts", "flows", "workers"):
        for path in Path(folder).rglob("*"):
            if "node_modules" in path.parts or path.name == "test_projection_quality.py":
                continue
            if path.suffix not in {".py", ".js", ".sh", ".nix"}:
                continue
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                stripped = line.strip()
                if stripped.startswith("import aegir") or stripped.startswith("from aegir") or "/zndx/aegir" in stripped:
                    hits.append(f"{path}: {stripped}")
    assert hits == []


def test_extension_rates_match_the_recorded_baseline() -> None:
    recorded = load_baseline()["extensions"]
    hardware = extension_profile(EXTENSIONS / "hardware-socket.owl", "https://signals.zndx.org/sdg/hardware#")
    software = extension_profile(EXTENSIONS / "software-platform.owl", "https://signals.zndx.org/sdg#")
    assert hardware["definitional_completeness"] == recorded["hardware"]["definitional_completeness"]
    assert hardware["bfo_grounded"] == recorded["hardware"]["bfo_grounded"]
    assert hardware["consistent"] is True
    assert software["bfo_grounded"] == recorded["software"]["bfo_grounded"]
    assert software["definitional_completeness"] == 0.0
    assert degraded({"hardware": {**recorded["hardware"], "bfo_grounded": 0.4}}, recorded) == ["hardware.bfo_grounded"]


def test_a_field_is_counted_in_one_coverage_bucket() -> None:
    vendor = {"vendor": "colfax", "sku": "CX1", "basis": []}
    assert field_provenance(vendor, "rack_u", {"status": "published", "value": 2}) == "vendor"
    assert field_provenance(vendor, "rack_u", {"status": "published", "value": 2, "provenance": "cross_reference"}) == "cross_reference"
    implied = {"vendor": "colfax", "sku": "CX1", "basis": ["ASUS RS2U"]}
    assert field_provenance(implied, "rack_u", {"status": "inferred", "value": 2}) == "relationship"
    entailed = {"vendor": "icc", "sku": "card", "basis": ["EPYC 9005"]}
    assert field_provenance(entailed, "cores", {"status": "inferred", "value": [16, 32]}) == "inference"
    galaxy = {"vendor": "tenstorrent", "sku": "galaxy-blackhole", "basis": []}
    assert field_provenance(galaxy, "dram_gb", {"status": "published", "value": 1024}) == "inference"
    assert field_provenance(vendor, "supply_w", {"status": "missing"}) == "agent"
    assert field_provenance(vendor, "supply_w", {"status": "estimated", "value": 800}) == "agent"
    assert field_provenance({"vendor": "vast", "sku": "ceres-v2", "basis": []}, "capacity_pb", {"status": "inferred", "value": [1, 2]}) == "agent"
    assert field_provenance(vendor, "cpus", {"status": "not_applicable"}) == ""


def test_the_public_page_uses_the_recorded_ontology_rates() -> None:
    import json
    from pathlib import Path

    recorded = load_baseline()["extensions"]
    shown = json.loads(Path("workers/zcfg/src/quality.json").read_text())
    page = Path("workers/zcfg/src/index.js").read_text()
    for name in ("hardware", "software"):
        for metric in ("definitional_completeness", "bfo_grounded", "def_annotation_coverage", "realizable_machinery", "consistent"):
            assert shown[name][metric] == recorded[name][metric]
    assert "import quality from \"./quality.json\"" in page
    assert "function lineupCoverage" in page


def test_the_baseline_names_every_bucket_and_the_open_gaps() -> None:
    record = load_baseline()
    projection = record["projection"]
    assert set(BUCKETS) <= set(projection)
    assert sum(projection[name] for name in BUCKETS) == projection["fields"]
    assert projection["cross_reference"] == 0
    assert projection["agent"] > projection["inference"]
    assert projection["vendor"] > projection["agent"]
