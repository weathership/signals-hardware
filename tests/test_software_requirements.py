"""A software requirement is kept only when the vendor page states it."""

from signals_hardware.catalog.software_requirements import CAPABILITIES, REQUIREMENTS, acquire, bounds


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


def test_the_software_platform_module_keeps_drift_unasserted() -> None:
    from pathlib import Path

    from owlready2 import World, sync_reasoner_hermit

    from signals_hardware.catalog.software_features import clairic_fields

    path = Path("components/sdg-corpora/ontology/extensions/software-platform.owl").resolve()
    world = World()
    onto = world.get_ontology(path.as_uri()).load()
    sync_reasoner_hermit(world)
    assert list(world.inconsistent_classes()) == []
    assert list(onto.FeatureDrift.instances()) == []
    assert [row.name for row in onto.DataWarehouseTrino.realizes] == ["ApacheTrino"]
    fields = clairic_fields()
    assert fields["engines"]["class"].endswith("DataEngine")
    assert fields["feature_drift"]["class"].endswith("FeatureDrift")
    assert onto.DataEngine.definition[0] == fields["engines"]["instructions"]


def test_the_suite_covers_anywhere_cloud_and_the_current_base_runtime() -> None:
    from signals_hardware.catalog.software_features import BASE_RUNTIME, SEEDS

    urls = [row["url"] for row in SEEDS]
    assert BASE_RUNTIME == "7.3.4"
    assert any("cloudera-anywhere-cloud/2.0" in url for url in urls)
    assert any("7.3.4" in url and "component-versions" in url for url in urls)
    assert all(row["include"] == [row["url"]] for row in SEEDS)


def test_the_engine_field_rejects_site_search_widgets() -> None:
    from signals_hardware.catalog.software_features import clairic_fields

    text = clairic_fields()["engines"]["instructions"]
    assert "query engine" in text
    assert "site-search widget" in text


def test_a_crawl_request_stays_on_the_seed_url() -> None:
    from signals_hardware.catalog.software_features import limited_crawl_request

    body = limited_crawl_request({"product": "awc", "url": "https://example.test/warehouse", "include": ["https://example.test/**"]})
    assert body["depth"] == 0
    assert body["limit"] == 1
    assert body["options"]["includePatterns"] == ["https://example.test/warehouse"]


def test_windows_cover_the_tail_of_a_long_page() -> None:
    from signals_hardware.catalog.software_features import merge_confirmed, text_windows

    page = ("a" * 10500) + " SPARK LATE " + ("b" * 2000)
    parts = text_windows(page, size=10000, overlap=2000)
    assert len(parts) == 2
    assert "SPARK LATE" not in parts[0]
    assert "SPARK LATE" in parts[1]
    assert parts[-1].endswith(page[-10:])
    merged = merge_confirmed([{"upstream_projects": ["Apache Spark"]}, {"upstream_projects": ["Apache Spark", "Apache Iceberg"]}])
    assert merged["upstream_projects"] == ["Apache Spark", "Apache Iceberg"]


def test_clairic_spans_that_are_not_in_the_page_are_dropped() -> None:
    from signals_hardware.catalog.software_features import confirm_spans

    state = "Tour Apache Trino for federated SQL."
    answers = {
        "upstream_projects": {"type": "list", "value": ["Apache Trino", "Mistral Medium 3.5"]},
        "feature_drift": {"type": "list", "value": None, "p_null": 1},
    }
    kept = confirm_spans(state, answers)
    assert kept["upstream_projects"] == ["Apache Trino"]
    assert kept["feature_drift"] == []


def test_a_crawled_feature_is_kept_only_when_its_sentence_was_crawled() -> None:
    from signals_hardware.catalog.software_features import accept

    sentences = [{"n": 1, "text": "Tour Apache Trino for federated SQL across systems.", "url": "https://example.test/warehouse"}]
    payload = {"features": [{"label": "Apache Trino", "n": 1}, {"label": "Mistral", "n": 9}]}
    kept = accept("awc", payload, sentences)
    assert [row["label"] for row in kept] == ["Apache Trino"]
    assert kept[0]["detail"].startswith("Tour Apache Trino")


def test_the_ozone_master_row_raises_the_master_floor() -> None:
    def fetch(url: str) -> str:
        return next(row["phrase"] for row in REQUIREMENTS if row["url"] == url)

    record = acquire(fetch)
    assert bounds("master", {"base"}, record) == (20, 256)
    assert bounds("master", {"apptainer"}, record) == (1, 1)


def test_awc_keeps_trino_and_mistral_only_when_the_page_states_them() -> None:
    def fetch(url: str) -> str:
        if "data-warehouse" in url:
            return "Tour Apache Trino. Apache Spark on Iceberg."
        if "mistral-ai-suite" in url:
            return "Mistral Medium 3.5 or Mistral Large 4"
        return "no capability"

    record = acquire(fetch)
    kept = {row["id"] for row in record["capabilities"].get("awc") or []}
    assert kept == {"trino", "spark", "mistral"}
    assert {row["phrase"] for row in CAPABILITIES} >= {"Tour Apache Trino", "Mistral Medium 3.5 or Mistral Large 4"}
