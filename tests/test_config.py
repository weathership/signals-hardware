"""Catalog, power, redaction, share codes, and the peer-review packet."""

from __future__ import annotations

from signals_hardware.access_gate import allow
from signals_hardware.catalog.fixtures import LIQUID_MI350P_KW, by_id
from signals_hardware.config_api import ConfigApi, ConfigError
from signals_hardware.profile import new_profile, peer_packet, power_kw, redact
from signals_hardware.share import issue_code
from signals_hardware.store import MemoryStore


def _api() -> ConfigApi:
    return ConfigApi(MemoryStore())


def test_liqid_adds_24_15_kw_on_top_of_compute() -> None:
    profile = new_profile()
    profile["selected"] = ["colfax-compute", "liqid-mi350p"]
    assert power_kw(profile) == round(5.0 + LIQUID_MI350P_KW, 2)


def test_redacted_snapshot_drops_operator_offers() -> None:
    profile = new_profile()
    profile["selected"] = ["signals-platform", "margin-floor", "liqid-mi350p"]
    snapshot = redact(profile)
    assert "margin-floor" not in snapshot["selected"]
    assert "margin" not in str(snapshot).lower()
    assert snapshot["rsl_request"]["citations"][0]["offer_id"] == "liqid-mi350p"
    assert "purchased" not in snapshot["rsl_request"]


def test_share_code_is_required_and_checked() -> None:
    api = _api()
    saved = api.save_profile({"selected": ["signals-platform", "cloudera-cdp"], "power_cap_kw": 40})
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
    profile["selected"] = ["container-class", "colfax-compute", "liqid-mi350p", "cloudera-cdp", "margin-floor"]
    profile["enclosure"] = "container"
    packet = peer_packet(profile)
    assert packet["cloudera"]["cdp_license_required"] is True
    assert packet["cloudera"]["ce_aws"].endswith("cloudera-ce-aws")
    cited = {row["offer_id"] for row in packet["rsl_request"]["citations"]}
    assert cited == {"colfax-compute", "liqid-mi350p"}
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
    under = api.save_profile(
        {"selected": ["colfax-compute"], "power_cap_kw": 10}
    )
    assert api.check_fit(under["id"])["feasible"] is True
    over = api.save_profile(
        {"selected": ["colfax-compute", "liqid-mi350p"], "power_cap_kw": 10}
    )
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
    saved = api.save_profile({"selected": ["cloudera-cdp", "colfax-compute"], "power_cap_kw": 40})

    def launch(profile_id: str, packet: dict) -> dict:
        assert profile_id == saved["id"]
        assert packet["dag_id"] == "hardware_profile_ready"
        assert packet["flow"] == "ProfileReadyFlow"
        return {"mode": "airflow", "dag_id": "hardware_profile_ready"}

    packet = api.mark_peer_review(saved["id"], launch)
    assert packet["workflow"]["mode"] == "airflow"
    assert api.get_profile(saved["id"])["state"] == "ready_for_peer_review"
