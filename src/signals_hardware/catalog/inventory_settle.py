"""Settle closed hardware-inventory days from Kudu into Iceberg on RustFS.

A day still in progress stays on Kudu. Each closed hour is appended once.
The Kudu range is dropped only after every hour that is actually present in
that day has the same count in Iceberg. The drop is ``DROP RANGE PARTITION``.
On an HMS-free Impala the alter can reload metadata and then fail after Kudu
has already dropped the range. A following hot-tier count of zero means the
drop landed.

The Iceberg location is the Polaris-allowed prefix
``s3://signals-dataproducts/iceberg/signals_dataproducts/zcfg/``.
"""

from __future__ import annotations

import os

from signals_hardware.catalog.inventory_warehouse import (
    COLUMNS,
    HOURS_PER_DAY,
    ICE_LOCATION,
    ICE_TABLE,
    KUDU_TABLE,
    append_hours,
    day_floor,
    drop_plan,
    drop_sql,
)


def ensure_iceberg():
    from pyiceberg.catalog import load_catalog
    from pyiceberg.exceptions import NoSuchTableError, TableAlreadyExistsError
    from pyiceberg.partitioning import PartitionField, PartitionSpec
    from pyiceberg.schema import Schema
    from pyiceberg.transforms import IdentityTransform
    from pyiceberg.types import IntegerType, LongType, NestedField, StringType

    fields = [NestedField(index + 1, name, _ice_type(name), required=name in {"epoch_hour", "ts_ns", "vendor", "sku"}) for index, name in enumerate(COLUMNS)]
    fields.append(NestedField(len(COLUMNS) + 1, "epoch_day", IntegerType(), required=True))
    schema = Schema(*fields)
    source = schema.find_field("epoch_day")
    spec = PartitionSpec(
        PartitionField(source_id=source.field_id, field_id=1000, transform=IdentityTransform(), name="epoch_day")
    )
    catalog = _catalog(load_catalog)
    if ("signals_dataproducts",) not in set(catalog.list_namespaces()):
        catalog.create_namespace(("signals_dataproducts",))
    try:
        return catalog.load_table(ICE_TABLE)
    except NoSuchTableError:
        pass
    try:
        return catalog.create_table(
            identifier=ICE_TABLE,
            schema=schema,
            partition_spec=spec,
            location=ICE_LOCATION,
            properties={
                "signals.tier": "1",
                "signals.prefix": "zcfg",
                "signals.product": "zcfg.hardware_inventory",
                "write.parquet.compression-codec": "zstd",
            },
        )
    except TableAlreadyExistsError:
        return catalog.load_table(ICE_TABLE)


def ice_counts(table) -> dict[int, int]:
    counts: dict[int, int] = {}
    scan = table.scan().to_arrow()
    if scan.num_rows == 0:
        return counts
    for hour in scan.column("epoch_hour").to_pylist():
        counts[int(hour)] = counts.get(int(hour), 0) + 1
    return counts


def append_hour(table, rows: list[dict]) -> None:
    import pyarrow as pa

    payload = []
    for row in rows:
        item = {name: row.get(name) for name in COLUMNS}
        item["epoch_hour"] = int(row["epoch_hour"])
        item["ts_ns"] = int(row["ts_ns"])
        item["epoch_day"] = day_floor(int(row["epoch_hour"]))
        payload.append(item)
    table.append(pa.Table.from_pylist(payload, schema=_arrow_schema()))


def settle(conn, *, now_hour: int, table=None, execute=None) -> dict:
    """Append closed hours, then drop a day whose present hours are verified."""
    rows = _hot_rows(conn)
    counts: dict[int, int] = {}
    present: dict[int, set[int]] = {}
    for row in rows:
        hour = int(row["epoch_hour"])
        counts[hour] = counts.get(hour, 0) + 1
        present.setdefault(day_floor(hour), set()).add(hour)
    cold = ice_counts(table) if table is not None else {}
    hours = append_hours(counts, cold, now_hour)
    appended = []
    if table is not None:
        for hour in hours:
            batch = [row for row in rows if int(row["epoch_hour"]) == hour]
            append_hour(table, batch)
            appended.append(hour)
            cold[hour] = cold.get(hour, 0) + len(batch)
    verified = {hour for hour, hot in counts.items() if int(cold.get(hour, 0)) >= hot and day_floor(hour) < day_floor(now_hour)}
    dropped = []
    run = execute or (lambda sql: _exec(conn, sql))
    for item in drop_plan(present, verified, now_hour):
        if not item["drop"]:
            continue
        _drop(conn, run, item["day0"])
        dropped.append(item["day0"])
    return {"appended": appended, "dropped": dropped}


def _drop(conn, execute, day0: int) -> None:
    try:
        execute(drop_sql(day0))
    except Exception:
        left = _remaining(conn, day0)
        if left != 0:
            raise
    return None


def _remaining(conn, day0: int) -> int:
    end = int(day0) + HOURS_PER_DAY
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT count(*) FROM hardware_inventory_tier0 WHERE epoch_hour >= %s AND epoch_hour < %s",
            (int(day0), end),
        )
        row = cur.fetchone()
    return int(row[0] if row else 0)


def _exec(conn, sql: str) -> None:
    with conn.cursor() as cur:
        cur.execute("SELECT impala_fdw_exec('impala_kudu_srv', %s)", (sql,))


def _hot_rows(conn) -> list[dict]:
    from signals_hardware.catalog.inventory_warehouse import FT_HOT

    with conn.cursor() as cur:
        cur.execute(f"SELECT {', '.join(COLUMNS)} FROM {FT_HOT}")
        return [{name: value for name, value in zip(COLUMNS, record)} for record in cur.fetchall()]


def _catalog(load_catalog):
    uri = os.environ.get("SIGNALS_POLARIS_URI", "http://127.0.0.1:8181/api/catalog")
    warehouse = os.environ.get("POLARIS_CATALOG_NAME", "signals")
    return load_catalog(
        warehouse,
        **{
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
        },
    )


def _ice_type(name: str):
    from pyiceberg.types import IntegerType, LongType, StringType

    if name in {"epoch_hour", "supply_w", "rack_u", "bays", "complete", "hidden"}:
        return IntegerType()
    if name == "ts_ns":
        return LongType()
    return StringType()


def _arrow_schema():
    import pyarrow as pa

    fields = []
    for name in COLUMNS:
        if name in {"epoch_hour", "supply_w", "rack_u", "bays", "complete", "hidden"}:
            fields.append(pa.field(name, pa.int32(), nullable=name not in {"epoch_hour", "complete", "hidden"}))
        elif name == "ts_ns":
            fields.append(pa.field(name, pa.int64(), nullable=False))
        else:
            fields.append(pa.field(name, pa.string(), nullable=name not in {"vendor", "sku"}))
    fields.append(pa.field("epoch_day", pa.int32(), nullable=False))
    return pa.schema(fields)


# Re-export so a caller can see which Kudu table a drop targets.
__all__ = ["KUDU_TABLE", "append_hour", "ensure_iceberg", "ice_counts", "settle"]
