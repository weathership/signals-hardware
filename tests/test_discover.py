"""Vendor discovery crawl. New hardware is hidden. ACP estimates missing physical specs."""

from pathlib import Path

import pytest

from signals_hardware.catalog.acp import AcpError
from signals_hardware.catalog.discover import (
    SEEDS,
    DiscoveryError,
    browser_token,
    crawl_request,
    products_from_records,
    store_manifest,
    survey,
    unexpected,
    _wait,
)
from signals_hardware.store import MemoryStore


def test_the_cerebras_seed_is_the_chip_page_and_a_blog_is_not_a_product() -> None:
    from signals_hardware.catalog.cerebras import CHIP_URL, DATASHEET_URL

    seed = next(row for row in SEEDS if row["vendor"] == "cerebras")
    assert seed["url"] == CHIP_URL
    assert all("/blog/" not in item for item in seed["include"])
    assert DATASHEET_URL not in seed["include"]
    calls = []

    def complete(prompt):
        calls.append(prompt)
        return "{}"

    blog = {
        "url": "https://www.cerebras.ai/blog/cerebras-february-2026-highlights",
        "status": "completed",
        "outcome": "success",
        "markdown": "CS-3 is mentioned. 900,000 cores. 1.2 Tb/s.",
        "metadata": {
            "title": "February highlights",
            "url": "https://www.cerebras.ai/blog/cerebras-february-2026-highlights",
        },
    }
    sheet = {
        "url": DATASHEET_URL,
        "status": "completed",
        "outcome": "success",
        "markdown": (
            "CS-3 System Specifications. Processor 1x Cerebras 3rd Gen Wafer-Scale Engine (WSE-3). "
            "Processor Memory 44 GB total, 21 PB/s SRAM bandwidth. "
            "System Power 27 kW max. System Dimensions 16 RU. "
            "CS-3 Rack Specifications. 2x Cerebras CS-3 systems. Total Power per Rack: 54 kW. 48RU."
        ),
        "metadata": {"title": "CS-3", "url": DATASHEET_URL},
    }
    found, notes = products_from_records("cerebras", [blog, sheet], complete)
    assert calls == []
    assert notes == []
    assert len(found) == 1
    assert found[0]["sku"] == "CS-3"
    assert found[0]["envelope"] == {"wafer_count": 1, "sram_gb": 44, "supply_w": 27000, "rack_u": 16}
    assert "cores" not in found[0]["envelope"]
    assert "drives_tb" not in found[0]["envelope"]
    chip = {
        "url": CHIP_URL,
        "status": "completed",
        "outcome": "success",
        "markdown": "The WSE-3 packs 900,000 AI cores and 44 GB of on-chip SRAM. 21 PB/s.",
        "metadata": {"title": "WSE-3", "url": CHIP_URL},
    }
    turbo = {
        "url": "https://www.cerebras.ai/system",
        "status": "completed",
        "outcome": "success",
        "markdown": "Three WSE-3 Turbo processors. 900,000 AI cores. 250 PFLOPS.",
        "metadata": {"title": "CS-4", "url": "https://www.cerebras.ai/system"},
    }
    blocked = {
        "url": DATASHEET_URL,
        "status": "disallowed",
        "markdown": " ",
        "metadata": {"title": "", "url": DATASHEET_URL},
    }
    chip_found, _notes = products_from_records("cerebras", [chip, turbo, blocked], complete)
    assert calls == []
    assert len(chip_found) == 1
    assert chip_found[0]["sku"] == "CS-3"
    assert chip_found[0]["envelope"] == {"sram_gb": 44}
    assert "cores" not in chip_found[0]["envelope"]


def test_the_crawl_request_is_a_bounded_reference_read() -> None:
    body = crawl_request({"vendor": "colfax", "url": "https://www.colfax-intl.com/Servers/", "include": ["https://www.colfax-intl.com/Servers/**"]})
    assert body["url"].startswith("https://www.colfax-intl.com/")
    assert body["formats"] == ["markdown"]
    assert body["contentUse"] == "reference"
    assert body["crawlPurposes"] == ["search"]
    assert body["limit"] == 25
    assert body["depth"] == 2
    assert "ai-train" not in body["crawlPurposes"]
    colfax = next(seed for seed in SEEDS if seed["vendor"] == "colfax")
    assert colfax["url"] == "https://www.colfax-intl.com/ServerList"


def test_a_completed_page_becomes_hidden_hardware_without_acp() -> None:
    calls = []

    def complete(prompt):
        calls.append(prompt)
        return "{}"

    records = [
        {
            "url": "https://www.colfax-intl.com/Servers/CX9999.aspx",
            "status": "completed",
            "outcome": "success",
            "markdown": "CX9999 tower",
            "metadata": {"title": "CX9999", "url": "https://www.colfax-intl.com/Servers/CX9999.aspx"},
        }
    ]
    found, notes = products_from_records("colfax", records, complete)
    assert len(calls) == 1
    assert "Missing: supply_w" in calls[0]
    assert notes == []
    assert found[0]["sku"] == "CX9999"
    assert "supply_w" not in found[0]["envelope"]
    assert found[0]["hidden"] is True
    assert found[0]["assigned"] is False


def test_skipped_links_and_an_untitled_index_are_not_products() -> None:
    calls = []

    def complete(prompt):
        calls.append(prompt)
        return "{}"

    records = [
        {"url": "https://www.colfax-intl.com/about/contact.aspx", "status": "skipped"},
        {
            "url": "https://www.colfax-intl.com/ServerList",
            "status": "completed",
            "outcome": "success",
            "markdown": "many servers",
            "metadata": {"title": "", "url": "https://www.colfax-intl.com/ServerList"},
        },
    ]
    found, notes = products_from_records("colfax", records, complete)
    assert found == []
    assert notes == []
    assert calls == []
    assert unexpected(records[0]) is False


def test_an_errored_record_asks_acp_and_keeps_only_a_name_on_the_page() -> None:
    record = {
        "url": "https://www.icc-usa.com/products/s-99999",
        "status": "errored",
        "outcome": "page_error",
        "markdown": "S-99999 rack server",
        "metadata": {"title": ""},
    }
    assert unexpected(record) is True

    def complete(prompt):
        if "estimates" in prompt:
            return '{"estimates": {"supply_w": 800000, "cores": [16, 24], "drives_tb": [7.68], "bays": 12, "rack_u": 2}, "note": "class estimate"}'
        assert "unexpected" in prompt
        return '{"offer": true, "name": "S-99999 rack server", "sku": "S-99999", "watts": 99999}'

    found, notes = products_from_records("icc", [record], complete)
    assert found[0]["sku"] == "S-99999"
    assert found[0]["hidden"] is True
    assert found[0]["envelope"]["estimates"]["cores"] == [16, 24]
    assert "supply_w" not in found[0]["envelope"]["estimates"]
    assert notes[0]["offer"] is True


def test_a_complete_page_does_not_ask_for_an_estimate() -> None:
    record = {
        "url": "https://www.colfax-intl.com/servers/CX4220LPs-S24-X9",
        "status": "completed",
        "outcome": "success",
        "markdown": "4U 24 bays 1200 W 16 TB 12 cores",
        "metadata": {"title": "CX4220LPs-S24-X9", "url": "https://www.colfax-intl.com/servers/CX4220LPs-S24-X9"},
    }

    def complete(prompt):
        raise AssertionError(prompt)

    found, notes = products_from_records("colfax", [record], complete)
    assert notes == []
    assert found[0]["envelope"]["supply_w"] == 1200
    assert "estimates" not in found[0]["envelope"]


def test_a_dead_harness_fails_the_unexpected_record() -> None:
    def complete(prompt):
        raise AcpError("harness down")

    with pytest.raises(DiscoveryError):
        products_from_records("liqid", [{"url": "https://www.liqid.com/x", "status": "errored"}], complete)


def test_a_stalled_status_poll_is_retried() -> None:
    calls = {"n": 0}

    def get(path):
        calls["n"] += 1
        if calls["n"] == 1:
            raise DiscoveryError("Cloudflare crawl request timed out")
        if "limit=1" in path:
            return {"status": "completed"}
        return {
            "status": "completed",
            "records": [
                {
                    "url": "https://www.liqid.com/products/board",
                    "status": "completed",
                    "outcome": "success",
                    "markdown": "board",
                    "metadata": {"title": "Board", "url": "https://www.liqid.com/products/board"},
                }
            ],
        }

    result = _wait(get, "job-1", lambda _seconds: None)
    assert result["records"][0]["metadata"]["title"] == "Board"
    assert calls["n"] == 3


def test_an_unfinished_crawl_names_its_last_status() -> None:
    def get(path):
        assert "limit=1" in path
        return {"status": "running"}

    with pytest.raises(DiscoveryError, match="job-9 did not finish \\(last status running\\)"):
        _wait(get, "job-9", lambda _seconds: None)


def test_a_rejected_crawl_is_not_retried() -> None:
    def get(path):
        raise DiscoveryError("Cloudflare crawl GET returned 401")

    with pytest.raises(DiscoveryError, match="401"):
        _wait(get, "job-1", lambda _seconds: None)


def test_a_rate_limit_keeps_the_vendors_already_crawled() -> None:
    calls = {"n": 0}

    def post(path, payload):
        del path, payload
        calls["n"] += 1
        if calls["n"] == 2:
            raise DiscoveryError("Cloudflare crawl POST returned 429")
        return {"result": "job-1"}

    def get(path):
        if "limit=1" in path:
            return {"status": "completed"}
        url = "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx"
        return {
            "status": "completed",
            "records": [
                {
                    "url": url,
                    "status": "completed",
                    "outcome": "success",
                    "markdown": "CX22865g-X6",
                    "metadata": {"title": "CX22865g-X6", "url": url},
                }
            ],
        }

    manifest = survey(post, get, lambda _prompt: "{}", sleep=lambda _seconds: None)
    assert calls["n"] == 2
    assert manifest["stopped"].startswith("icc:")
    assert [row["vendor"] for row in manifest["jobs"]] == ["colfax"]
    assert manifest["lines"]
    flow = Path("src/signals_hardware/flows/hardware_discovery_flow.py").read_text()
    assert 'manifest.get("stopped")' in flow


def test_survey_polls_until_completed_and_does_not_hide_an_offered_sku(monkeypatch) -> None:
    jobs = {}

    def post(path, payload):
        assert path == "/browser-run/crawl"
        assert payload["contentUse"] == "reference"
        job = "job-" + payload["url"].split("/")[2]
        jobs[job] = payload["url"]
        return {"result": job}

    def get(path):
        job = path.split("/")[3].split("?")[0]
        if "limit=1" in path:
            return {"status": "completed"}
        host = jobs[job].split("/")[2]
        if "colfax" in host:
            url = "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx"
            sku_title = "CX22865g-X6"
        else:
            leaf = host.split(".")[0]
            url = f"https://{host}/products/{leaf}-board"
            sku_title = f"{leaf}-board"
        return {
            "status": "completed",
            "records": [
                {
                    "url": url,
                    "status": "completed",
                    "outcome": "success",
                    "markdown": sku_title,
                    "metadata": {"title": sku_title, "url": url},
                }
            ],
        }

    manifest = survey(post, get, lambda prompt: "{}", sleep=lambda _seconds: None)
    assert len(manifest["jobs"]) == 6
    store = MemoryStore()
    stored = store_manifest(store, manifest)
    hidden = [row for row in store.inventory_stock().values() if row["hidden"]]
    assert stored == len(hidden)
    assert all(row["assigned"] is False for row in hidden)
    offered = [line for line in manifest["lines"] if line["sku"] == "CX22865g-X6"]
    assert offered and offered[0]["hidden"] is True
    assert not any(key.endswith("cx22865g-x6") for key in store.inventory_stock())


def test_a_text_target_is_asked_only_for_its_data_element() -> None:
    from signals_hardware.catalog.discover import data_element_for
    from signals_hardware.catalog.extensions import GALAXY_URL
    from signals_hardware.catalog.hardware_class import HARDWARE, element_fields
    from signals_hardware.catalog.vendor_gather import COLFAX_PRODUCTS

    galaxy = element_fields(data_element_for(GALAXY_URL))
    loud = element_fields(data_element_for("https://tenstorrent.com/hardware/tt-loudbox"))
    home = element_fields(data_element_for("https://www.rollingstock.net/"))
    hosted = element_fields(data_element_for("https://www.rollingstock.net/products/rsru/"))
    server = element_fields(data_element_for(COLFAX_PRODUCTS[0][1]))
    assert galaxy == loud
    assert set(galaxy) == {
        "rack_units",
        "supply",
        "dram",
        "sram_gb",
        "sram_mb",
        "ddr5",
        "tensix_cores",
        "architecture",
    }
    assert galaxy["sram_gb"]["class"] == HARDWARE + "sramTenths"
    from signals_hardware.catalog.hardware_class import ACCELERATOR_MEMORY, DataElement

    memory = next(field.element for field in data_element_for(GALAXY_URL).fields if field.element is not None)
    assert isinstance(memory, DataElement)
    assert memory is ACCELERATOR_MEMORY
    assert {field.name for field in memory.fields} == {"dram", "sram_gb", "sram_mb", "ddr5"}
    assert galaxy["ddr5"]["class"] == HARDWARE + "ddr5Gibibytes"
    assert set(home) == set(hosted) == {"hosted", "onsite"}
    assert set(server) == {"supply", "rack_units", "bays", "drives_tb", "processor"}
    assert server["processor"]["class"] == HARDWARE + "hasProcessorClass"
    assert data_element_for("https://www.rollingstock.net/pricing/") is None


def test_rolling_stock_keeps_hosted_and_onsite_only_as_page_spans() -> None:
    from signals_hardware.catalog.discover import RSL_HOME
    from signals_hardware.catalog.software_features import confirm_spans

    page = "Hosting your hardware by the Rack Unit using power we source. Hosting your hardware Onsite using power you source."

    def extract(text: str, fields=None) -> dict:
        return {
            "confirmed": confirm_spans(
                text,
                {
                    "hosted": {"value": ["by the Rack Unit using power we source", "12 kW"]},
                    "onsite": {"value": ["Onsite", "outside the Rack Unit offering"]},
                },
            )
        }

    def complete(_prompt: str) -> str:
        raise AssertionError("the page is not parsed by a pattern")

    record = {
        "url": RSL_HOME,
        "status": "completed",
        "outcome": "success",
        "markdown": page,
        "metadata": {"title": "Rolling Stock", "url": RSL_HOME},
    }
    found, notes = products_from_records("rsl", [record], complete, extract)
    assert notes == []
    quotes = {row["sku"]: row["quotes"] for row in found}
    assert quotes["hosted"] == {"hosted": ["by the Rack Unit using power we source"]}
    assert quotes["onsite"] == {"onsite": ["Onsite"]}
    other = {
        "url": "https://www.rollingstock.net/pricing/",
        "status": "completed",
        "outcome": "success",
        "markdown": page,
        "metadata": {"title": "Pricing", "url": "https://www.rollingstock.net/pricing/"},
    }
    assert products_from_records("rsl", [other], complete, extract)[0] == []


def test_tenstorrent_keeps_a_quoted_span_and_drops_a_number_the_page_does_not_say() -> None:
    from signals_hardware.catalog.extensions import GALAXY_URL
    from signals_hardware.catalog.software_features import confirm_spans

    page = "Tenstorrent Galaxy. The system is 6U and draws 12 kW. Memory is 1,024 GB GDDR6."

    def extract(text: str) -> dict:
        return {
            "confirmed": confirm_spans(
                text,
                {
                    "supply": {"value": ["12 kW", "280 W"]},
                    "rack_units": {"value": ["6U"]},
                    "memory": {"value": ["32 cores", "1,024 GB GDDR6"]},
                },
            )
        }

    def complete(_prompt: str) -> str:
        raise AssertionError("the page is not parsed by a pattern or a gap estimate")

    record = {
        "url": GALAXY_URL,
        "status": "completed",
        "outcome": "success",
        "markdown": page,
        "metadata": {"title": "Galaxy", "url": GALAXY_URL},
    }
    found, notes = products_from_records("tenstorrent", [record], complete, extract)
    assert notes == []
    assert len(found) == 1
    assert found[0]["sku"] == "galaxy-blackhole"
    assert found[0]["quotes"] == {
        "supply": ["12 kW"],
        "rack_units": ["6U"],
        "memory": ["1,024 GB GDDR6"],
    }
    assert "envelope" not in found[0]
    other = {
        "url": "https://tenstorrent.com/hardware/tt-loudbox",
        "status": "completed",
        "outcome": "success",
        "markdown": "32 cores 280 W 1 TB",
        "metadata": {"title": "LoudBox", "url": "https://tenstorrent.com/hardware/tt-loudbox"},
    }
    missed, _notes = products_from_records("tenstorrent", [other], complete, extract)
    assert missed == []
    bare, _notes = products_from_records("tenstorrent", [record], complete)
    assert bare == []


def test_the_browser_token_comes_from_secretspec_not_the_script(monkeypatch) -> None:
    monkeypatch.delenv("CLOUDFLARE_BROWSER_USE", raising=False)
    with pytest.raises(DiscoveryError, match="CLOUDFLARE_BROWSER_USE"):
        browser_token()
    spec = Path("secretspec.toml").read_text()
    host = Path("scripts/hardware_discovery_host.sh").read_text()
    dag = Path("flows/hardware_discovery_dag.py").read_text()
    assert "CLOUDFLARE_BROWSER_USE" in spec
    assert "CLOUDFLARE_ACCOUNT_ID" in spec
    assert "--provider" in host
    assert "dotenv:///home/rch/local/.env" in host
    assert "0.17.0" in host
    assert "HARDWARE_GROK_BIN=/home/rch/.local/bin/grok" in host
    assert 'schedule="0 8 * * 1"' in dag
    assert "Bearer" not in host
