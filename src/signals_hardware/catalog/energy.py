"""Clean-energy readings for the procurement facilities.

Amounts stay unset unless a cited page states them. A missing price is not
zero, and a site with no clean-energy reading is not ranked. The warehouse
row is signals_dataproducts.zcfg_energy_tier0 (Kudu). Iceberg settle is
zcfg_energy_tier1 under the zcfg prefix.
"""

from __future__ import annotations

import time
from typing import Any

from signals_hardware.catalog.lattice_bill import slug

SITES = (
    "Willcox",
    "Buena Vista",
    "Elko",
    "Albuquerque",
    "Moab",
    "Cheyenne",
)

# Cited observations. Wholesale day-ahead prices are not copied from memory.
OBSERVATIONS = (
    {
        "site": "Moab",
        "kind": "clean_program",
        "utility": "Rocky Mountain Power",
        "market": "retail",
        "amount": 4.0,
        "unit": "usd_per_month",
        "source_url": "https://www.moabcity.gov/589/Energy",
        "detail": "Community Clean Energy Program. Residential charge begins early 2027. Customers can opt out.",
    },
    {
        "site": "Moab",
        "kind": "market_day_ahead",
        "utility": "Rocky Mountain Power",
        "market": "edam",
        "amount": None,
        "unit": None,
        "source_url": "https://www.pacificorp.com/about/newsroom/news-releases/extended-day-ahead-market-live.html",
        "detail": "PacifiCorp joined CAISO EDAM on 1 May 2026. That price is the balancing area, not the Moab retail rate.",
    },
    {
        "site": "Willcox",
        "kind": "market_day_ahead",
        "utility": "Sulphur Springs Valley Electric Cooperative",
        "market": "weim",
        "amount": None,
        "unit": None,
        "source_url": "https://advancedenergyunited.org/united-in-the-news/rto-insider-aepco-wapa-team-up-on-day-ahead-market-decision/",
        "detail": "AEPCO supplies SSVEC and has been in the Western Energy Imbalance Market since April 2023. As of 15 October 2026 it had not chosen EDAM or Markets+.",
    },
    {
        "site": "Buena Vista",
        "kind": "market_day_ahead",
        "utility": "Sangre de Cristo Electric Association",
        "market": "contract",
        "amount": None,
        "unit": None,
        "source_url": "https://www.myelectric.coop/generation-transmission-cooperatives/",
        "detail": "SDCEA buys at least 95 percent of its power from Tri-State. No day-ahead price is published at the meter.",
    },
    {
        "site": "Elko",
        "kind": "market_day_ahead",
        "utility": "NV Energy",
        "market": "edam",
        "amount": None,
        "unit": None,
        "source_url": "https://www.caiso.com/about/news/news-releases/nv-energy-signs-agreement-to-join-extended-day-ahead-market",
        "detail": "NV Energy has been in the real-time imbalance market since 2015 and signed on to join EDAM in 2028. The airport parcel was not surveyed against the rural cooperatives.",
    },
    {
        "site": "Albuquerque",
        "kind": "market_day_ahead",
        "utility": "Public Service Company of New Mexico",
        "market": "edam",
        "amount": None,
        "unit": None,
        "source_url": "https://www.pacificorp.com/about/newsroom/news-releases/extended-day-ahead-market-live.html",
        "detail": "PNM is in the EDAM group scheduled for 1 October 2027. No day-ahead price is published for the Sunport yet.",
    },
    {
        "site": "Cheyenne",
        "kind": "market_day_ahead",
        "utility": "Cheyenne Light, Fuel and Power",
        "market": "markets_plus",
        "amount": None,
        "unit": None,
        "source_url": "https://www.marketsplus.org/current-participants/phase-two-participants",
        "detail": "Cheyenne Light is a Markets+ phase-two participant. That market is not clearing. Black Hills entered the real-time imbalance market in 2026.",
    },
    {
        "site": "Cheyenne",
        "kind": "availability",
        "utility": "Cheyenne Light, Fuel and Power",
        "market": None,
        "amount": 439.0,
        "unit": "mw_peak",
        "source_url": "https://www.utilitydive.com/news/cheyenne-light-microsoft-google-data-center-bright-horizon/875739/",
        "detail": "July peak was 439 MW. A data-center pipeline of about 3 GW is contracted or in talks and is not spare capacity.",
    },
)


def site_slug(name: str) -> str:
    return slug(name)


def stamp(rows: tuple[dict, ...] | list[dict], *, now_ns: int | None = None) -> list[dict]:
    """Copy the sourced rows onto one UTC hour. None amounts stay None."""
    ts_ns = int(time.time_ns() if now_ns is None else now_ns)
    epoch_hour = ts_ns // 1_000_000_000 // 3600
    stamped = []
    for index, row in enumerate(rows):
        item = dict(row)
        item["site"] = site_slug(str(row["site"]))
        item["epoch_hour"] = epoch_hour
        item["ts_ns"] = ts_ns + index
        if item.get("amount") is None:
            item["amount"] = None
            item["unit"] = None
        stamped.append(item)
    return stamped


def route(rows: list[dict]) -> list[dict]:
    """Sites with a stated clean-energy reading, newest first.

    A clean share with a number sorts ahead of a program that only names a
    product. Sites with neither are left out. A missing amount is not zero.
    """
    latest: dict[str, dict] = {}
    for row in rows:
        kind = row.get("kind")
        if kind == "clean_share":
            if row.get("amount") is None:
                continue
        elif kind == "clean_program":
            if not str(row.get("source_url") or "").strip():
                continue
        else:
            continue
        site = str(row["site"])
        previous = latest.get(site)
        if previous is None or int(row["ts_ns"]) >= int(previous["ts_ns"]):
            latest[site] = row

    def order(row: dict) -> tuple:
        if row.get("kind") == "clean_share" and row.get("amount") is not None:
            return (0, -float(row["amount"]), row["site"])
        return (1, 0.0, row["site"])

    return sorted(latest.values(), key=order)


def land(conn, rows: list[dict]) -> int:
    """Insert readings through the impala_fdw foreign table. None stays NULL."""
    written = 0
    with conn.cursor() as cur:
        for row in rows:
            cur.execute(
                """
                INSERT INTO zcfg_energy_tier0 (
                  epoch_hour, ts_ns, site, kind, utility, market,
                  amount, unit, source_url, detail
                ) VALUES (
                  %(epoch_hour)s, %(ts_ns)s, %(site)s, %(kind)s, %(utility)s, %(market)s,
                  %(amount)s, %(unit)s, %(source_url)s, %(detail)s
                )
                """,
                {
                    "epoch_hour": row["epoch_hour"],
                    "ts_ns": row["ts_ns"],
                    "site": row["site"],
                    "kind": row["kind"],
                    "utility": row.get("utility"),
                    "market": row.get("market"),
                    "amount": row.get("amount"),
                    "unit": row.get("unit"),
                    "source_url": row.get("source_url"),
                    "detail": row.get("detail"),
                },
            )
            written += 1
    conn.commit()
    return written


def reading_summary(rows: list[dict]) -> dict[str, Any]:
    priced = [row for row in rows if row.get("amount") is not None and row.get("kind") != "availability"]
    return {
        "readings": len(rows),
        "priced": len(priced),
        "route": [row["site"] for row in route(rows)],
    }
