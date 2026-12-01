"""Move one closed Kudu day of zcfg energy readings into Iceberg.

The hot table is range-partitioned by ``epoch_hour`` in UTC days, the same
grain ``signal_tier0`` uses. A day still in progress stays on Kudu. A closed
day is appended to ``signals_dataproducts.zcfg_energy_tier1`` (Polaris, files
under the ``zcfg`` prefix on RustFS). The Kudu range is dropped only after
the Iceberg count for that day is at least the Kudu count. Rows are never
deleted one by one.

Guru pattern: #SL.00000026.SETTLE
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

HOURS_PER_DAY = 24
KUDU_TABLE = "signals_dataproducts.zcfg_energy_tier0"
ICE_TABLE = "signals_dataproducts.zcfg_energy_tier1"
# Polaris allows s3://signals-dataproducts/iceberg/signals_dataproducts/
# only. The zcfg prefix is the directory under that root.
ICE_LOCATION = "s3://signals-dataproducts/iceberg/signals_dataproducts/zcfg/zcfg_energy_tier1"
NAMESPACE = "signals_dataproducts"

# The cited regional batch was assembled 30 Nov 2026. Re-runs of that batch
# keep this hour so they do not look like a new day's market.
GATHERED_AT = datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)
GATHERED_AT_NS = int(GATHERED_AT.timestamp() * 1_000_000_000)


def day_floor(epoch_hour: int) -> int:
    return (int(epoch_hour) // HOURS_PER_DAY) * HOURS_PER_DAY


def drop_sql(day0: int) -> str:
    end = int(day0) + HOURS_PER_DAY
    return (
        f"ALTER TABLE {KUDU_TABLE} "
        f"DROP RANGE PARTITION {int(day0)} <= VALUES < {end}"
    )


def plan(
    kudu_counts: dict[int, int],
    ice_counts: dict[int, int],
    now_hour: int,
) -> list[dict[str, Any]]:
    """Closed days only. The live day is absent from the plan."""
    today0 = day_floor(now_hour)
    planned: list[dict[str, Any]] = []
    for day0 in sorted(kudu_counts):
        if day0 >= today0:
            continue
        kudu_n = int(kudu_counts[day0])
        if kudu_n <= 0:
            continue
        ice_n = int(ice_counts.get(day0, 0))
        item = {
            "day0": day0,
            "kudu_n": kudu_n,
            "ice_n": ice_n,
            "needs_append": ice_n == 0,
            "drop_sql": drop_sql(day0),
        }
        if 0 < ice_n < kudu_n:
            raise RuntimeError(
                f"refuse settle day {day0}: iceberg {ice_n} < kudu {kudu_n}"
            )
        planned.append(item)
    return planned


def counts_by_day(rows: list[dict]) -> dict[int, int]:
    counts: dict[int, int] = {}
    for row in rows:
        day0 = day_floor(int(row["epoch_hour"]))
        counts[day0] = counts.get(day0, 0) + 1
    return counts


def unseen(existing: set[tuple], rows: list[dict]) -> list[dict]:
    """Skip a row whose (epoch_hour, ts_ns, site, kind) is already stored."""
    fresh = []
    for row in rows:
        key = (
            int(row["epoch_hour"]),
            int(row["ts_ns"]),
            str(row["site"]),
            str(row["kind"]),
        )
        if key not in existing:
            fresh.append(row)
    return fresh


def _catalog():
    from pyiceberg.catalog import load_catalog

    uri = os.environ.get("SIGNALS_POLARIS_URI", "http://127.0.0.1:8181/api/catalog")
    warehouse = os.environ.get("POLARIS_CATALOG_NAME", "signals")
    props = {
        "type": "rest",
        "uri": uri.rstrip("/"),
        "warehouse": warehouse,
        "credential": os.environ.get("SIGNALS_POLARIS_CREDENTIAL", "admin:admin"),
        "scope": "PRINCIPAL_ROLE:ALL",
        "header.X-Iceberg-Access-Delegation": "",
        "s3.endpoint": os.environ.get("SIGNALS_RUSTFS_ENDPOINT", "http://127.0.0.1:9010"),
        "s3.access-key-id": os.environ.get("RUSTFS_ACCESS_KEY", "rustfsadmin"),
        "s3.secret-access-key": os.environ.get("RUSTFS_SECRET_KEY", "rustfsadmin"),
        "s3.path-style-access": "true",
        "s3.region": "us-east-1",
    }
    catalog = load_catalog(warehouse, **props)
    if (NAMESPACE,) not in set(catalog.list_namespaces()):
        catalog.create_namespace((NAMESPACE,))
    return catalog


def _schema():
    from pyiceberg.schema import Schema
    from pyiceberg.types import DoubleType, IntegerType, LongType, NestedField, StringType

    return Schema(
        NestedField(1, "epoch_hour", IntegerType(), required=True),
        NestedField(2, "ts_ns", LongType(), required=True),
        NestedField(3, "site", StringType(), required=True),
        NestedField(4, "kind", StringType(), required=True),
        NestedField(5, "utility", StringType(), required=False),
        NestedField(6, "market", StringType(), required=False),
        NestedField(7, "amount", DoubleType(), required=False),
        NestedField(8, "unit", StringType(), required=False),
        NestedField(9, "source_url", StringType(), required=False),
        NestedField(10, "detail", StringType(), required=False),
        NestedField(11, "epoch_day", IntegerType(), required=True),
    )


def _spec(schema):
    from pyiceberg.partitioning import PartitionField, PartitionSpec
    from pyiceberg.transforms import IdentityTransform

    source = schema.find_field("epoch_day")
    return PartitionSpec(
        PartitionField(
            source_id=source.field_id,
            field_id=1000,
            transform=IdentityTransform(),
            name="epoch_day",
        )
    )


def ensure_iceberg():
    from pyiceberg.exceptions import NoSuchTableError, TableAlreadyExistsError

    catalog = _catalog()
    table_id = ICE_TABLE
    try:
        return catalog.load_table(table_id)
    except NoSuchTableError:
        pass
    schema = _schema()
    try:
        return catalog.create_table(
            identifier=table_id,
            schema=schema,
            partition_spec=_spec(schema),
            location=ICE_LOCATION,
            properties={
                "signals.tier": "1",
                "signals.prefix": "zcfg",
                "write.parquet.compression-codec": "zstd",
            },
        )
    except TableAlreadyExistsError:
        return catalog.load_table(table_id)


def ice_counts(table) -> dict[int, int]:
    counts: dict[int, int] = {}
    scan = table.scan().to_arrow()
    if scan.num_rows == 0:
        return counts
    for day0 in scan.column("epoch_day").to_pylist():
        counts[int(day0)] = counts.get(int(day0), 0) + 1
    return counts


def append_day(table, rows: list[dict]) -> None:
    import pyarrow as pa

    schema = pa.schema(
        [
            pa.field("epoch_hour", pa.int32(), nullable=False),
            pa.field("ts_ns", pa.int64(), nullable=False),
            pa.field("site", pa.string(), nullable=False),
            pa.field("kind", pa.string(), nullable=False),
            pa.field("utility", pa.string()),
            pa.field("market", pa.string()),
            pa.field("amount", pa.float64()),
            pa.field("unit", pa.string()),
            pa.field("source_url", pa.string()),
            pa.field("detail", pa.string()),
            pa.field("epoch_day", pa.int32(), nullable=False),
        ]
    )
    payload = []
    for row in rows:
        amount = row.get("amount")
        payload.append(
            {
                "epoch_hour": int(row["epoch_hour"]),
                "ts_ns": int(row["ts_ns"]),
                "site": str(row["site"]),
                "kind": str(row["kind"]),
                "utility": row.get("utility"),
                "market": row.get("market"),
                "amount": None if amount is None else float(amount),
                "unit": row.get("unit"),
                "source_url": row.get("source_url"),
                "detail": row.get("detail"),
                "epoch_day": day_floor(int(row["epoch_hour"])),
            }
        )
    table.append(pa.Table.from_pylist(payload, schema=schema))


def rows_for_day(rows: list[dict], day0: int) -> list[dict]:
    return [row for row in rows if day_floor(int(row["epoch_hour"])) == int(day0)]
