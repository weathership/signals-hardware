"""apply-workflows merges hardware DAGs onto Airflow without dropping other keys."""

from pathlib import Path

from signals_hardware.workflows_apply import dag_files, dag_ids, merged_configmap, missing_mounts


def test_every_hardware_dag_is_included() -> None:
    paths = dag_files()
    names = {path.name for path in paths}
    assert names == {
        "hardware_catalog_space_dag.py",
        "hardware_discovery_dag.py",
        "hardware_facility_seed_dag.py",
        "hardware_massed_inventory_dag.py",
        "hardware_open_weights_dag.py",
        "hardware_profile_ready_dag.py",
        "hardware_vendor_gather_dag.py",
    }
    assert set(dag_ids(paths)) == {
        "hardware_catalog_space",
        "hardware_discovery",
        "hardware_facility_seed",
        "hardware_massed_inventory",
        "hardware_open_weights",
        "hardware_profile_ready",
        "hardware_vendor_gather",
    }
    text = Path("justfile").read_text()
    assert "apply-workflows:" in text
    assert "python -m signals_hardware.workflows_apply" in text


def test_the_configmap_keeps_signals_dags_and_adds_hardware() -> None:
    existing = {"signals_ci_dag.py": "signals", "hardware_discovery_dag.py": "old"}
    sample = Path("flows/hardware_discovery_dag.py")
    merged = merged_configmap(existing, [sample])
    assert merged["signals_ci_dag.py"] == "signals"
    assert "hardware_discovery" in merged["hardware_discovery_dag.py"]
    mounts = [{"name": "signals-dags", "subPath": "signals_ci_dag.py", "mountPath": "/opt/airflow/dags/signals_ci_dag.py"}]
    extra = missing_mounts(mounts, ["signals_ci_dag.py", "hardware_open_weights_dag.py"])
    assert [item["subPath"] for item in extra] == ["hardware_open_weights_dag.py"]
    assert missing_mounts([], ["hardware_open_weights_dag.py"]) == []
