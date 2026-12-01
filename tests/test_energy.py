"""Clean-energy readings stay unset until a source states them."""

from pathlib import Path

from signals_hardware.catalog.energy import OBSERVATIONS, route, site_slug, stamp


def test_only_a_stated_clean_program_is_routable() -> None:
    rows = stamp(OBSERVATIONS, now_ns=1_700_000_000_000_000_000)
    ranked = route(rows)
    assert [row["site"] for row in ranked] == ["moab"]
    assert ranked[0]["amount"] == 4.0
    assert ranked[0]["unit"] == "usd_per_month"
    assert "willcox" not in [row["site"] for row in ranked]
    assert all(row["amount"] is None for row in rows if row["kind"] == "market_day_ahead")


def test_a_missing_share_does_not_rank_as_zero() -> None:
    rows = stamp(
        (
            {
                "site": "Moab",
                "kind": "clean_share",
                "utility": "Rocky Mountain Power",
                "market": "retail",
                "amount": None,
                "unit": None,
                "source_url": "https://example.invalid/unset",
                "detail": "The page did not state a share.",
            },
            {
                "site": "Elko",
                "kind": "clean_share",
                "utility": "NV Energy",
                "market": "retail",
                "amount": 0.4,
                "unit": "share",
                "source_url": "https://example.invalid/stated",
                "detail": "A page stated this share.",
            },
        ),
        now_ns=1_700_000_000_000_000_000,
    )
    ranked = route(rows)
    assert [row["site"] for row in ranked] == ["elko"]


def test_the_warehouse_contract_uses_the_zcfg_principal() -> None:
    sql = Path("scripts/warehouse/energy-fdw.sql").read_text()
    install = Path("scripts/warehouse/install_impala_fdw.sh").read_text()
    assert "zcfg_energy_tier0" in sql
    assert "access 'kudu_scan'" in sql
    assert "__PRINCIPAL__" in sql
    assert "signals@" not in sql
    assert "zcfg@DEV.VISTA.ZNDX.ORG" in install
    assert "zcfg.keytab" in install
    gss = Path("scripts/warehouse/pg-gss.sh").read_text()
    kudu = Path("scripts/warehouse/kudu-kinit.sh").read_text()
    assert "krb_server_keyfile" in gss
    assert "map=krb_map" in gss
    assert "method gss" not in gss
    assert " gss " in gss
    assert "kinit -kt" in kudu
    assert "rpc_authentication" in Path("scripts/warehouse/pg-gss.sh").read_text()
    assert site_slug("Buena Vista") == "buena-vista"
