"""EnergyWatchFlow. Land sourced readings, then settle closed Kudu days.

The 30 Nov 2026 batch keeps that day's partition. A later gather passes a
new timestamp and lands on its own day. Settle appends one closed day to
Iceberg and drops that Kudu range only after the counts match. The live day
stays on Kudu.
"""

from __future__ import annotations

import os
import time

from metaflow import FlowSpec, step

DATABASE_URL = os.environ.get(
    "HARDWARE_DATABASE_URL",
    "postgresql://rch@127.0.0.1:5600/signals_hardware",
)


def existing_keys(conn) -> set[tuple]:
    with conn.cursor() as cur:
        cur.execute("SELECT epoch_hour, ts_ns, site, kind FROM zcfg_energy_tier0")
        return {(int(a), int(b), str(c), str(d)) for a, b, c, d in cur.fetchall()}


def kudu_rows(conn) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT epoch_hour, ts_ns, site, kind, utility, market,
                   amount, unit, source_url, detail
              FROM zcfg_energy_tier0
            """
        )
        columns = [desc[0] for desc in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]


def drop_day(conn, day0: int) -> None:
    from signals_hardware.catalog.energy_settle import drop_sql

    sql = drop_sql(day0)
    with conn.cursor() as cur:
        try:
            cur.execute("SELECT impala_fdw_exec('impala_kudu_srv', %s)", (sql,))
        except Exception:
            conn.rollback()
        else:
            conn.commit()
            return
    # HMS-free Impala can drop the Kudu range and then fail the metadata
    # reload. The range is gone when a rescan no longer sees the day.
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT count(*) FROM zcfg_energy_tier0
             WHERE epoch_hour >= %s AND epoch_hour < %s
            """,
            (day0, day0 + 24),
        )
        left = int(cur.fetchone()[0])
    if left:
        raise RuntimeError(f"DROP RANGE day {day0} left {left} Kudu rows")


class EnergyWatchFlow(FlowSpec):
    @step
    def start(self):
        import psycopg

        from signals_hardware.catalog.energy import OBSERVATIONS, land, reading_summary, stamp
        from signals_hardware.catalog.energy_settle import (
            GATHERED_AT_NS,
            append_day,
            counts_by_day,
            ensure_iceberg,
            ice_counts,
            plan,
            rows_for_day,
            unseen,
        )

        stamped = stamp(OBSERVATIONS, now_ns=GATHERED_AT_NS)
        self.summary = reading_summary(stamped)
        with psycopg.connect(DATABASE_URL) as conn:
            fresh = unseen(existing_keys(conn), stamped)
            self.stored = land(conn, fresh) if fresh else 0
            rows = kudu_rows(conn)
            table = ensure_iceberg()
            now_hour = int(time.time()) // 3600
            decided = plan(counts_by_day(rows), ice_counts(table), now_hour)
            self.settled = []
            for item in decided:
                day_rows = rows_for_day(rows, item["day0"])
                if item["needs_append"]:
                    append_day(table, day_rows)
                if int(ice_counts(table).get(item["day0"], 0)) < item["kudu_n"]:
                    raise RuntimeError(f"iceberg day {item['day0']} did not match Kudu")
                drop_day(conn, item["day0"])
                self.settled.append(item["day0"])
        self.next(self.end)

    @step
    def end(self):
        days = ",".join(str(day) for day in self.settled) or "none"
        print(
            f"EnergyWatchFlow stored={self.stored} "
            f"readings={self.summary['readings']} priced={self.summary['priced']} "
            f"route={','.join(self.summary['route']) or 'none'} settled={days}"
        )


if __name__ == "__main__":
    EnergyWatchFlow()
