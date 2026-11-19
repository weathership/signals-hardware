"""The interview sizes a cluster without naming the platform pieces."""

from signals_hardware.catalog.interview import design


def test_perspective_changes_words_not_roles() -> None:
    chemistry = design("chemistry", "tb", 8, "overnight", "throughput")
    science = design("data-science", "tb", 8, "overnight", "throughput")
    assert chemistry.role_key() == science.role_key()
    assert "trajectories" in chemistry.summary
    assert "tables" in science.summary


def test_keyboard_and_modest_material_is_notebooks() -> None:
    result = design("data-science", "gb", 4, "keyboard", "memory")
    assert result.shape == "notebooks"
    assert result.masters == 0
    assert result.tablet_servers == 0
    assert result.executors == 0
    assert result.notebook_workers >= 1


def test_overnight_and_large_material_is_a_cluster() -> None:
    result = design("quantitative", "10tb", 8, "overnight", "throughput")
    assert result.shape == "cluster"
    assert result.masters == 3
    assert result.tablet_servers == 12
    assert result.executors >= 2


def test_gpu_adds_an_accelerator_and_memory_does_not() -> None:
    memory = design("mbse", "tb", 4, "overnight", "memory")
    gpu = design("chemistry", "tb", 4, "overnight", "gpu")
    assert memory.accelerator_gpus == 0
    assert gpu.accelerator_gpus == 4
    assert gpu.accelerator_chassis == 1


def test_warp_summary_hides_the_stack() -> None:
    text = design("chemistry", "tb", 8, "overnight", "gpu").summary
    for word in ("Kudu", "Spark", "DataFusion", "VAST", "Ceph", "Colfax", "ICC", "Liqid"):
        assert word not in text


def test_url_fields_round_trip() -> None:
    result = design("chemistry", "tb", 8, "overnight", "gpu")
    assert result.perspective == "chemistry"
    assert result.material == "tb"
    assert result.concurrency == 8
    assert result.pace == "overnight"
    assert result.resource == "gpu"
