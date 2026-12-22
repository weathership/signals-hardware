"""A software requirement is kept only when the vendor page states it."""

from signals_hardware.catalog.software_requirements import CAPABILITIES, REQUIREMENTS, acquire, bounds


def test_the_store_crawl_keeps_a_quote_only_when_the_page_states_it() -> None:
    from signals_hardware.catalog.software_requirements import STORE_CLAIMS, survey_stores

    pages = {row["url"]: f"<p>Unrelated.</p>" for row in STORE_CLAIMS}
    ozone = next(row for row in STORE_CLAIMS if row["id"] == "object-store-requires-ozone")
    ceph = next(row for row in STORE_CLAIMS if row["id"] == "cloud-core-ceph")
    base = next(row for row in STORE_CLAIMS if row["id"] == "base-ozone")
    within = next(row for row in STORE_CLAIMS if row["id"] == "cloud-core-within-awc")
    pages[ozone["url"]] = f"<p>Deploy the {ozone['quote']} group.</p>"
    pages[ceph["url"]] = f"<p>Check the storage cluster resource. {ceph['quote']}</p>"
    pages[base["url"]] = f"<p>{base['quote']}</p>"
    pages[within["url"]] = f"<p>{within['quote']}</p>"

    def fetch(url: str) -> str:
        if url not in pages:
            raise OSError(url)
        return pages[url]

    record = survey_stores(fetch)
    assert [row["product"] for row in record["requires_ozone"]] == ["object-store"]
    assert record["requires_ozone"][0]["quote"] == "Required Ozone Nodes"
    assert [row["product"] for row in record["includes_ceph"]] == ["cloud-core"]
    assert "rook-ceph" in record["includes_ceph"][0]["quote"]
    assert record["includes_ozone"][0]["product"] == "base"
    assert record["within"][0]["store"] == "awc"
    assert all(row["product"] != "awc" or row["store"] != "ceph" for row in record["includes_ceph"])
    missed = {row["detail"] for row in record["drift"]}
    assert "Anywhere Cloud includes Ceph" in missed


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
    ozone = next(row["url"] for row in REQUIREMENTS if row["id"] == "ozone-master")
    missed = {(row["kind"], row["target"], row["detail"]) for row in record["drift"]}
    assert ("unstated", ozone, "2 x 20c 256 GB") in missed
    assert not any(row["detail"] == "Recommended: 16 or more" for row in record["drift"])
    assert all(row["class"].endswith("RecoveryDrift") and row["status"] == "drift" for row in record["drift"])


def test_the_software_platform_module_keeps_drift_unasserted() -> None:
    from pathlib import Path

    from owlready2 import World, sync_reasoner_hermit

    from signals_hardware.catalog.software_features import clairic_fields

    path = Path("components/sdg-corpora/ontology/extensions/software-platform.owl").resolve()
    world = World()
    world.get_ontology(path.as_uri()).load()
    sync_reasoner_hermit(world)
    onto = world.get_ontology("https://signals.zndx.org/sdg")
    assert list(world.inconsistent_classes()) == []
    assert list(onto.FeatureDrift.instances()) == []
    assert list(onto.RecoveryDrift.instances()) == []
    assert [row.name for row in onto.DataWarehouseTrino.realizes] == ["ApacheTrino"]
    fields = clairic_fields()
    assert fields["engines"]["class"] == "https://signals.zndx.org/sdg#DataEngine"
    assert fields["feature_drift"]["class"] == "https://signals.zndx.org/sdg#FeatureDrift"
    assert onto.DataEngine.definition[0] == fields["engines"]["instructions"]
    assert onto.SoftwarePlatform.iri == "https://signals.zndx.org/sdg#SoftwarePlatform"

    def iris(cls):
        return {parent.iri for parent in cls.ancestors()}

    prescriptive = "https://www.commoncoreontologies.org/ont00000965"
    descriptive = "https://www.commoncoreontologies.org/ont00000853"
    assert prescriptive in iris(onto.SoftwarePlatform)
    assert "https://www.commoncoreontologies.org/ont00000653" in iris(onto.DataEngine)
    assert "http://purl.obolibrary.org/obo/BFO_0000031" in iris(onto.DataEngine)
    assert descriptive in iris(onto.Capability)
    assert descriptive in iris(onto.FeatureDrift)
    assert descriptive in iris(onto.RecoveryDrift)
    assert "http://purl.obolibrary.org/obo/BFO_0000051" in {parent.iri for parent in onto.offers.is_a}
    assert "https://www.commoncoreontologies.org/ont00001808" in {parent.iri for parent in onto.realizes.is_a}


def test_the_sitemap_picks_the_highest_base_version_and_drops_a_renamed_path() -> None:
    from signals_hardware.catalog.software_features import latest_sitemaps, seeds_from_maps

    index = """
    <sitemapindex>
      <sitemap><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.4/sitemap.xml</loc></sitemap>
      <sitemap><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/sitemap.xml</loc></sitemap>
      <sitemap><loc>https://docs.cloudera.com/cloudera-anywhere-cloud/2.0/sitemap.xml</loc></sitemap>
    </sitemapindex>
    """
    chosen = latest_sitemaps(index)
    assert chosen["cdp-private-cloud-base"].endswith("/7.3.5/sitemap.xml")
    pages = {
        chosen["cdp-private-cloud-base"]: """
        <urlset>
          <url><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/topics/old-name.html</loc></url>
          <url><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/topics/rt-runtime-component-versions-735.html</loc></url>
        </urlset>
        """,
        chosen["cloudera-anywhere-cloud"]: """
        <urlset><url><loc>https://docs.cloudera.com/cloudera-anywhere-cloud/2.0/index.html</loc></url></urlset>
        """,
    }
    seeds = seeds_from_maps(index, pages, "<urlset><url><loc>https://www.cloudera.com/products/anywhere-cloud.html</loc></url></urlset>")
    urls = [row["url"] for row in seeds]
    assert any("component-versions-735" in url for url in urls)
    assert all("7.3.4" not in url for url in urls)
    assert any(url.endswith("/cloudera-anywhere-cloud/2.0/index.html") for url in urls)
    assert any(url.endswith("/products/anywhere-cloud.html") for url in urls)


def test_a_requirements_flood_and_a_blog_do_not_become_seeds() -> None:
    from signals_hardware.catalog.software_features import seeds_from_maps

    noise = "\n".join(
        f"<url><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/topics/req-{index}-requirements.html</loc></url>"
        for index in range(30)
    )
    index = """
    <sitemapindex>
      <sitemap><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/sitemap.xml</loc></sitemap>
      <sitemap><loc>https://docs.cloudera.com/cloudera-data-engineering/2.0/sitemap.xml</loc></sitemap>
    </sitemapindex>
    """
    pages = {
        "https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/sitemap.xml": f"""
        <urlset>
          {noise}
          <url><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/topics/old-name.html</loc></url>
          <url><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/cdp-private-cloud-base-installation/topics/cdpdc-impala-requirements-installation.html</loc></url>
          <url><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/cdp-private-cloud-base-installation/topics/cdpdc-impala.html</loc></url>
          <url><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/private-release-notes/topics/rt-runtime-component-versions-735.html</loc></url>
        </urlset>
        """,
        "https://docs.cloudera.com/cloudera-data-engineering/2.0/sitemap.xml": """
        <urlset>
          <url><loc>https://docs.cloudera.com/cloudera-data-engineering/2.0/release-notes/topics/cde-migration-impact-of-runtime-version-changes.html</loc></url>
          <url><loc>https://docs.cloudera.com/cloudera-data-engineering/2.0/overview/topics/cde-on-awc.html</loc></url>
        </urlset>
        """,
    }
    www = """
    <urlset>
      <url><loc>https://www.cloudera.com/blog/business/why-native-observability-is-the-heart-of-anywhere-cloud.html</loc></url>
      <url><loc>https://www.cloudera.com/products/anywhere-cloud.html</loc></url>
    </urlset>
    """
    urls = [row["url"] for row in seeds_from_maps(index, pages, www)]
    assert any("component-versions-735" in url for url in urls)
    assert any(url.endswith("/cdpdc-impala.html") for url in urls)
    assert any(url.endswith("/cde-on-awc.html") for url in urls)
    assert any(url.endswith("/products/anywhere-cloud.html") for url in urls)
    assert not any(url.endswith("/apptainer-pro") for url in urls)
    assert not any("req-" in url or "old-name" in url or "/blog/" in url or "migration-impact" in url for url in urls)
    assert not any("impala-requirements" in url for url in urls)


def test_a_ciq_field_is_kept_only_when_its_sentence_was_crawled() -> None:
    from signals_hardware.catalog.software_features import SOFTWARE, accept_ontology, offering_deltas

    sentences = [
        {"n": 1, "text": "Warewulf Pro provisions stateless HPC nodes over iPXE and HTTP.", "url": "https://ciq.com/products/warewulfpro"},
        {"n": 2, "text": "Images are prebuilt for Slurm and OpenPBS.", "url": "https://ciq.com/products/warewulfpro"},
    ]
    kept = accept_ontology(
        {
            "offering": [{"label": "Warewulf Pro", "n": 1}],
            "capabilities": [{"label": "Stateless provisioning", "n": 1}, {"label": "Missing", "n": 9}],
            "upstream": [{"label": "Slurm", "n": 2}],
            "engines": [],
        },
        sentences,
    )
    assert [row["label"] for row in kept] == ["Warewulf Pro", "Stateless provisioning", "Slurm"]
    assert kept[0]["class"] == SOFTWARE + "SupportedOffering"
    assert kept[1]["class"] == SOFTWARE + "Capability"
    assert kept[2]["class"] == SOFTWARE + "UpstreamProject"
    assert kept[1]["detail"] == sentences[0]["text"]
    page = "Warewulf Pro provisions stateless HPC nodes over iPXE and HTTP."
    deltas = offering_deltas(
        "warewulf",
        [{"url": "https://ciq.com/products/warewulfpro", "markdown": page, "status": "ok"}],
        "https://ciq.com/products/warewulfpro",
        prior=["Provision over iPXE and HTTP.", page],
    )
    assert [row["detail"] for row in deltas] == ["Provision over iPXE and HTTP."]
    assert deltas[0]["kind"] == "unstated"
    assert deltas[0]["class"].endswith("RecoveryDrift")
    assert offering_deltas("warewulf", [], "https://ciq.com/products/warewulfpro", prior=["Provision over iPXE and HTTP."]) == []


def test_coguard_drift_is_kept_only_when_the_sentence_was_crawled() -> None:
    from signals_hardware.catalog.software_features import SOFTWARE, accept_drift

    sentences = [{"n": 1, "text": "CoGuard scans GitHub repositories.", "url": "https://www.coguard.io/developer"}]
    kept = accept_drift({"drift": [{"label": "GitHub scan", "n": 1}, {"label": "Invented", "n": 9}]}, sentences)
    assert kept == [{
        "id": "github-scan",
        "label": "GitHub scan",
        "detail": "CoGuard scans GitHub repositories.",
        "url": "https://www.coguard.io/developer",
        "status": "published",
        "class": SOFTWARE + "FeatureDrift",
    }]
    assert accept_drift({"drift": [{"label": "Missing", "n": 2}]}, sentences) == []


def test_an_unread_cloudera_sitemap_keeps_the_coguard_pages() -> None:
    from signals_hardware.catalog.software_features import current_seeds

    index = """
    <sitemapindex>
      <sitemap><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.4/sitemap.xml</loc></sitemap>
      <sitemap><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/sitemap.xml</loc></sitemap>
    </sitemapindex>
    """
    nested = """
    <sitemapindex>
      <sitemap><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/notes/sitemap.xml</loc></sitemap>
    </sitemapindex>
    """
    chapter = """
    <urlset>
      <url><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/notes/topics/rt-runtime-component-versions-735.html</loc></url>
    </urlset>
    """

    def fetch(url: str) -> str:
        if url.endswith("docs.cloudera.com/sitemap.xml"):
            return index
        if url.endswith("/7.3.5/sitemap.xml"):
            return nested
        if url.endswith("/notes/sitemap.xml"):
            return chapter
        if "www.cloudera.com" in url:
            raise OSError("www sitemap missing")
        raise OSError(url)

    urls = [row["url"] for row in current_seeds(fetch)]
    assert any("component-versions-735" in url for url in urls)
    assert all("7.3.4" not in url for url in urls)
    assert not any("apptainer" in url and "ciq.com" not in url for url in urls)

    def down(_url: str) -> str:
        raise OSError("sitemap down")

    from signals_hardware.catalog.software_features import DOCS_SITEMAP, survey

    from signals_hardware.catalog.ciq import PRODUCTS
    from signals_hardware.catalog.software_features import COGUARD_PAGES

    declared = list(COGUARD_PAGES) + [row["url"] for row in PRODUCTS]
    report = survey(down)
    assert [row["url"] for row in report["seeds"]] == declared
    assert [row["product"] for row in report["seeds"][:2]] == ["coguard", "coguard"]
    assert [row["product"] for row in report["seeds"][2:]] == [row["slug"] for row in PRODUCTS]
    assert [(row["kind"], row["target"]) for row in report["drift"]] == [("unread", DOCS_SITEMAP)]
    assert report["drift"][0]["detail"] == "The docs sitemap was not read (OSError)."
    assert [row["url"] for row in current_seeds(lambda _url: "")] == declared


def test_a_missing_stem_and_an_unread_page_are_drift() -> None:
    from signals_hardware.catalog.software_features import recovery_from_jobs, survey

    index = """
    <sitemapindex>
      <sitemap><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/sitemap.xml</loc></sitemap>
      <sitemap><loc>https://docs.cloudera.com/cloudera-data-engineering/2.0/sitemap.xml</loc></sitemap>
    </sitemapindex>
    """
    base = """
    <urlset>
      <url><loc>https://docs.cloudera.com/cdp-private-cloud-base/7.3.5/cdp-private-cloud-base-installation/topics/cdpdc-impala.html</loc></url>
    </urlset>
    """

    def fetch(url: str) -> str:
        if url.endswith("docs.cloudera.com/sitemap.xml"):
            return index
        if url.endswith("/7.3.5/sitemap.xml"):
            return base
        if "cloudera-data-engineering" in url:
            raise OSError("product map down")
        if "www.cloudera.com" in url:
            return "<urlset></urlset>"
        raise OSError(url)

    report = survey(fetch)
    kinds = {(row["kind"], row["target"]) for row in report["drift"]}
    assert ("missing", "component-versions") in kinds
    assert ("unread", "https://docs.cloudera.com/cloudera-data-engineering/2.0/sitemap.xml") in kinds
    assert ("missing", "anywhere") in kinds
    assert ("missing", "data-engineering") not in kinds
    assert any(url.endswith("/cdpdc-impala.html") for url in (row["url"] for row in report["seeds"]))
    seeds = report["seeds"] + [{"product": "awc", "url": "https://example.test/later"}]
    jobs = [{"product": "base", "url": report["seeds"][0]["url"], "stopped": "429", "records": 0}]
    missed = recovery_from_jobs(seeds, jobs)
    assert missed[0]["detail"] == "The crawl stopped at HTTP 429."
    assert missed[0]["target"] == report["seeds"][0]["url"]
    assert [row["detail"] for row in missed[1:]] == ["The crawl did not read this page."] * (len(seeds) - 1)


def test_an_unread_requirement_page_is_recovery_drift() -> None:
    def fetch(url: str) -> str:
        if "ozone" in url:
            raise OSError("timed out")
        return "Recommended: 16 or more. Recommended: 128 GB. Minimum 4 dedicated cores. Tour Apache Trino. Apache Spark on Iceberg. Mistral Medium 3.5 or Mistral Large 4."

    record = acquire(fetch)
    assert [row["kind"] for row in record["drift"]] == ["unread"]
    assert "ozone" in record["drift"][0]["target"]
    assert record["drift"][0]["detail"] == "The page was not read (OSError)."
    assert "ozone-master" not in {row["id"] for row in record["products"].get("base") or []}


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
