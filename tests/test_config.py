"""Catalog, power, redaction, share codes, and the peer-review packet."""

from __future__ import annotations

from signals_hardware.access_gate import allow
from signals_hardware.catalog.fixtures import by_id
from signals_hardware.config_api import ConfigApi, ConfigError
from signals_hardware.profile import new_profile, peer_packet, power_kw, redact
from signals_hardware.share import issue_code
from signals_hardware.store import MemoryStore


def _api() -> ConfigApi:
    return ConfigApi(MemoryStore())


def test_user_tradeoff_binds_to_a_provider_on_the_local_side() -> None:
    import json
    from pathlib import Path

    from signals_hardware.catalog.demand import default_ids, public_offer
    from signals_hardware.catalog.fixtures import systems

    assert default_ids("higher", ["base", "ai"]) == ("colfax-8", "liqid-30")
    assert default_ids("standard", ["base", "warehouse"]) == ("colfax-5", "")
    rows = {row["id"]: row for row in systems()}
    offer = public_offer(
        ["base", "warehouse", "engineering", "ai"],
        "standard",
        rows["colfax-5"],
        rows["liqid-4"],
    )
    assert offer["planning_power_kw"] == 17.45
    assert "Colfax" not in str(offer)
    assert "Liqid" not in str(offer)
    published = json.loads(Path("workers/zcfg/src/offers.json").read_text())
    match = next(row for row in published if row["id"] == "standard-ai")
    assert match["planning_power_kw"] == offer["planning_power_kw"]
    assert match["accelerator"]["gpus"] == 4


def test_worker_lists_the_same_systems() -> None:
    from pathlib import Path

    package = Path("src/signals_hardware/catalog/systems.json").read_text()
    worker = Path("workers/zcfg/src/systems.json").read_text()
    assert package == worker


def test_liqid_hbom_is_the_published_system() -> None:
    from signals_hardware.catalog.fixtures import systems
    from signals_hardware.catalog.hbom import MFG_STRUCTURE, hbom

    system = next(row for row in systems() if row["id"] == "liqid-30")
    tree = hbom(system)
    assert tree["concept"] == MFG_STRUCTURE
    assert tree["notation"] == "10.1"
    names = {row["name"]: row["quantity"] for row in tree["parts"]}
    assert names["Supermicro dual-socket AMD EPYC 9005 server"] == 1
    assert names["LIQID HBA cards in the server"] is None
    chassis = next(row for row in tree["parts"] if row["name"].startswith("LIQID EX-Series"))
    assert chassis["quantity"] == 3
    assert chassis["parts"][0]["quantity"] == 30
    assert tree["rack_u"] == 14
    small = hbom(next(row for row in systems() if row["id"] == "liqid-4"))
    assert small["parts"][-1]["quantity"] == 1
    assert small["parts"][-1]["parts"][0]["quantity"] == 4


def test_unpublished_liqid_power_is_not_treated_as_zero() -> None:
    api = _api()
    saved = api.save_profile({"selected": ["liqid-10"], "power_cap_kw": 40})
    result = api.check_fit(saved["id"])
    assert result["constraint"] == "power_unpublished"


def test_five_colfax_servers_are_12_5_kw() -> None:
    profile = new_profile()
    profile["selected"] = ["colfax-5"]
    assert power_kw(profile) == 12.5
    offer = by_id()["colfax-5"]
    assert offer.attributes["base_nodes"] == 3
    assert offer.attributes["awc_nodes"] == 2
    assert offer.attributes["platform"] == "Cloudera Base + AWC"


def test_user_snapshot_hides_providers() -> None:
    profile = new_profile()
    profile["selected"] = ["colfax-5", "margin-floor"]
    profile["components"] = ["base", "warehouse"]
    profile["tradeoff"] = "standard"
    snapshot = redact(profile)
    text = str(snapshot).lower()
    assert "margin" not in text
    assert "colfax" not in text
    assert "icc" not in text
    assert "liqid" not in text
    assert snapshot["platform"] == "Cloudera Base + AWC"
    assert snapshot["components"] == ["base", "warehouse"]


def test_share_code_is_required_and_checked() -> None:
    api = _api()
    saved = api.save_profile({"selected": ["colfax-5"], "power_cap_kw": 40})
    try:
        api.open_share(saved["id"], "nope")
        raise AssertionError("expected a code failure")
    except ConfigError as exc:
        assert exc.code == "code"
    api.create_share(saved["id"], "north-code")
    opened = api.open_share(saved["id"], "north-code")
    assert opened["id"] == saved["id"]
    try:
        api.open_share(saved["id"], "other-code")
        raise AssertionError("wrong code was accepted")
    except ConfigError as exc:
        assert exc.code == "code"


def test_peer_review_packet_cites_references_and_hides_margin() -> None:
    profile = new_profile()
    profile["selected"] = ["icc-5", "margin-floor"]
    packet = peer_packet(profile)
    assert packet["cloudera"]["cdp_license_required"] is True
    assert packet["cloudera"]["ce_aws"].endswith("cloudera-ce-aws")
    cited = {row["offer_id"] for row in packet["rsl_request"]["citations"]}
    assert cited == {"icc-5"}
    assert "purchased" not in packet["rsl_request"]
    assert "margin" not in str(packet).lower()
    assert "site" in packet["rsl_request"]["questions"]


def test_empty_onsite_fields_stay_questions() -> None:
    profile = new_profile()
    profile["site"] = ""
    profile["connectivity"] = ""
    packet = peer_packet(profile)
    assert packet["rsl_request"]["checklist"]["site"] == ""
    assert packet["rsl_request"]["questions"] == ["site", "connectivity"]


def test_fit_under_and_over_the_cap() -> None:
    api = _api()
    under = api.save_profile({"selected": ["colfax-5"], "power_cap_kw": 40})
    assert api.check_fit(under["id"])["feasible"] is True
    over = api.save_profile({"selected": ["icc-8"], "power_cap_kw": 10})
    result = api.check_fit(over["id"])
    assert result["feasible"] is False
    assert result["constraint"] == "power_cap"


def test_catalog_hides_operator_rows() -> None:
    offers = _api().list_catalog()["offers"]
    assert "margin-floor" not in {row["id"] for row in offers}
    assert by_id()["margin-floor"].visibility == "operator"


def test_access_header_is_required_before_the_code() -> None:
    salt, digest = issue_code("north-code")
    assert allow(None, "north-code", salt, digest) is False
    assert allow("jwt", "wrong", salt, digest) is False
    assert allow("jwt", "north-code", salt, digest) is True


def test_mark_peer_review_records_the_airflow_mode() -> None:
    api = _api()
    saved = api.save_profile({"selected": ["colfax-5"], "power_cap_kw": 40})

    def launch(profile_id: str, packet: dict) -> dict:
        assert profile_id == saved["id"]
        assert packet["dag_id"] == "hardware_profile_ready"
        assert packet["flow"] == "ProfileReadyFlow"
        return {"mode": "airflow", "dag_id": "hardware_profile_ready"}

    packet = api.mark_peer_review(saved["id"], launch)
    assert packet["workflow"]["mode"] == "airflow"
    assert api.get_profile(saved["id"])["state"] == "ready_for_peer_review"
