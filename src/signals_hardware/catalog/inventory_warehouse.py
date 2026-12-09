"""Hardware inventory on the Signals tiered warehouse.

Hot rows live in ``signals_dataproducts.hardware_inventory_tier0`` (Kudu),
range-partitioned by ``epoch_hour`` in UTC days. A closed day settles to
``signals_dataproducts.hardware_inventory_tier1`` (Iceberg on RustFS). The
Impala view ``hardware_inventory`` is the union. A tier1 hour that is still
in Kudu is masked, so a settled day does not count twice. The admin pages
read that view through ``impala_fdw`` (``impala_sql``). Writes go to tier0
(``kudu_scan``). A hardware profile is not a vendor and is not stored.

The settle gate matches Gaius ``signal_settle``: drop a Kudu day only after
every hour that is actually present is verified in Iceberg, and only with
``DROP RANGE PARTITION``. A missing hour is a gap, not a reason to keep the
day forever.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

HOURS_PER_DAY = 24
KUDU_TABLE = "signals_dataproducts.hardware_inventory_tier0"
ICE_TABLE = "signals_dataproducts.hardware_inventory_tier1"
VIEW = "signals_dataproducts.hardware_inventory"
ICE_LOCATION = "s3://signals-dataproducts/iceberg/signals_dataproducts/zcfg/hardware_inventory_tier1"
FT_HOT = "hardware_inventory_tier0"
FT_COLD = "hardware_inventory_tier1"
FT_VIEW = "hardware_inventory"
COLUMNS = (
    "epoch_hour",
    "ts_ns",
    "vendor",
    "sku",
    "vendor_name",
    "name",
    "kind",
    "source",
    "physical",
    "supply_w",
    "rack_u",
    "bays",
    "cores",
    "cpus",
    "complete",
    "hidden",
)


def day_floor(epoch_hour: int) -> int:
    return (int(epoch_hour) // HOURS_PER_DAY) * HOURS_PER_DAY


def epoch_hour(when: datetime | None = None) -> int:
    moment = when or datetime.now(timezone.utc)
    return int(moment.timestamp()) // 3600


def drop_sql(day0: int) -> str:
    end = int(day0) + HOURS_PER_DAY
    return f"ALTER TABLE {KUDU_TABLE} DROP RANGE PARTITION {int(day0)} <= VALUES < {end}"


def union_sql() -> str:
    """Impala view. Tier1 hours still in Kudu stay hidden."""
    cols = ", ".join(COLUMNS)
    return (
        f"CREATE VIEW IF NOT EXISTS {VIEW} AS "
        f"SELECT {cols} FROM {KUDU_TABLE} "
        f"UNION ALL "
        f"SELECT {cols} FROM {ICE_TABLE} t1 "
        f"WHERE t1.epoch_hour NOT IN (SELECT epoch_hour FROM {KUDU_TABLE} GROUP BY 1)"
    )


def capture_rows(document: dict, *, epoch_hour: int, ts_ns: int) -> list[dict]:
    """One warehouse row per real vendor listing. Profile layouts are omitted."""
    from signals_hardware.catalog.formal_inventory import VENDOR_NAMES

    rows = []
    for line in document.get("lines") or []:
        vendor = str(line.get("vendor") or "")
        if vendor not in VENDOR_NAMES:
            continue
        published = line.get("published") or {}
        cores = published.get("cores") or []
        names = [part.get("name") for part in line.get("cpus") or [] if isinstance(part, dict) and part.get("name")]
        rows.append(
            {
                "epoch_hour": int(epoch_hour),
                "ts_ns": int(ts_ns),
                "vendor": vendor,
                "vendor_name": str(line.get("vendor_name") or vendor),
                "sku": str(line.get("sku") or ""),
                "name": str(line.get("name") or line.get("sku") or ""),
                "kind": str(line.get("kind") or "chassis"),
                "source": str(line.get("source") or ""),
                "physical": str(line.get("physical") or ""),
                "supply_w": _int_or_none(published.get("supply_w")),
                "rack_u": _int_or_none(published.get("rack_u")),
                "bays": _int_or_none(published.get("bays")),
                "cores": ",".join(str(int(item)) for item in cores if isinstance(item, int)),
                "cpus": "; ".join(names),
                "complete": 1 if line.get("complete") else 0,
                "hidden": 1 if line.get("hidden") else 0,
            }
        )
    return rows


def project(rows: list[dict]) -> list[dict]:
    """Latest capture of each vendor and SKU. The page does not replay history."""
    from signals_hardware.catalog.formal_inventory import VENDOR_NAMES

    latest: dict[tuple[str, str], dict] = {}
    for row in rows:
        vendor = str(row.get("vendor") or "")
        sku = str(row.get("sku") or "")
        if vendor not in VENDOR_NAMES or not sku:
            continue
        if vendor == "cerebras":
            from signals_hardware.catalog.hardware_class import cerebras_system

            if not cerebras_system(sku):
                continue
        if vendor == "icc":
            from signals_hardware.catalog.icc import is_server

            if not is_server(sku, str(row.get("name") or "")):
                continue
        if vendor == "liqid":
            from signals_hardware.catalog.liqid import is_listing

            if not is_listing(sku):
                continue
        key = (vendor, sku)
        previous = latest.get(key)
        stamp = (int(row.get("epoch_hour") or 0), int(row.get("ts_ns") or 0))
        if previous is None or stamp >= (int(previous["epoch_hour"]), int(previous["ts_ns"])):
            latest[key] = row
    return [as_listing(row) for row in sorted(latest.values(), key=lambda item: (item["vendor_name"], item["sku"].lower()))]


def as_listing(row: dict) -> dict:
    """The shape the inventory page already renders."""
    when = datetime.fromtimestamp(int(row["ts_ns"]) / 1_000_000_000, tz=timezone.utc)
    return {
        "entity_id": f"signals-hardware:{row['vendor']}:{row['sku']}",
        "vendor": row["vendor"],
        "vendor_name": row.get("vendor_name") or row["vendor"],
        "sku": row["sku"],
        "name": row.get("name") or row["sku"],
        "available": True,
        "verified_at": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "on_hand": None,
        "lead_time_days": None,
        "assigned": False,
        "hidden": bool(int(row.get("hidden") or 0)),
        "kind": row.get("kind") or "",
        "source": row.get("source") or "",
        "known": row.get("physical") or "",
        "envelope": None,
        "physical": row.get("physical") or "",
        "cpus": row.get("cpus") or "",
        "complete": bool(int(row.get("complete") or 0)),
    }


def append_hours(kudu_counts: dict[int, int], ice_counts: dict[int, int], now_hour: int) -> list[int]:
    """Closed hours whose Iceberg count is still zero. A short copy is refused."""
    today0 = day_floor(now_hour)
    hours = []
    for hour in sorted(kudu_counts):
        if day_floor(hour) >= today0:
            continue
        hot = int(kudu_counts[hour])
        if hot <= 0:
            continue
        cold = int(ice_counts.get(hour, 0))
        if 0 < cold < hot:
            raise RuntimeError(f"refuse settle hour {hour}: iceberg {cold} < kudu {hot}")
        if cold == 0:
            hours.append(int(hour))
    return hours


def drop_plan(present: dict[int, set[int]], verified: set[int], now_hour: int) -> list[dict]:
    """Days whose every present hour is verified. Gaps do not block the drop."""
    today0 = day_floor(now_hour)
    planned = []
    for day0 in sorted(present):
        hours = {int(hour) for hour in present[day0]}
        if day0 >= today0 or not hours:
            continue
        done = sum(1 for hour in hours if hour in verified)
        planned.append(
            {
                "day0": int(day0),
                "present": len(hours),
                "verified": done,
                "drop": done >= len(hours),
                "drop_sql": drop_sql(day0),
            }
        )
    return planned


def land(conn, rows: list[dict]) -> int:
    """Insert through the tier0 foreign table. None stays NULL."""
    if not rows:
        return 0
    columns = ", ".join(COLUMNS)
    placeholders = ", ".join(f"%({name})s" for name in COLUMNS)
    written = 0
    with conn.cursor() as cur:
        for row in rows:
            cur.execute(
                f"INSERT INTO {FT_HOT} ({columns}) VALUES ({placeholders})",
                {name: row.get(name) for name in COLUMNS},
            )
            written += 1
    return written


def read_rows(conn) -> list[dict]:
    """The unified view. Callers project the latest row themselves."""
    sql = f"SELECT {', '.join(COLUMNS)} FROM {FT_VIEW}"
    with conn.cursor() as cur:
        cur.execute(sql)
        found = []
        for record in cur.fetchall():
            found.append({name: value for name, value in zip(COLUMNS, record)})
    return found


def load_listings(conn=None) -> list[dict]:
    """Current listings from the warehouse. No database means an empty page."""
    own = conn is None
    if conn is None:
        url = (os.environ.get("HARDWARE_DATABASE_URL") or "").strip()
        if not url:
            return []
        import psycopg

        conn = psycopg.connect(url)
    try:
        return project(read_rows(conn))
    finally:
        if own:
            conn.close()


def _int_or_none(value) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value
