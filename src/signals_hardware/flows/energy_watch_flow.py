"""EnergyWatchFlow. Land sourced clean-energy readings in the zcfg warehouse.

Brave search and the Cloudflare crawl find the pages. This flow does not
invent a price for a page that does not state one. Rows go to Kudu
zcfg_energy_tier0 through impala_fdw.
"""

from __future__ import annotations

import os

from metaflow import FlowSpec, step


class EnergyWatchFlow(FlowSpec):
    @step
    def start(self):
        import psycopg

        from signals_hardware.catalog.energy import OBSERVATIONS, land, reading_summary, stamp

        self.rows = stamp(OBSERVATIONS)
        self.summary = reading_summary(self.rows)
        url = os.environ.get(
            "HARDWARE_DATABASE_URL",
            "postgresql://rch@127.0.0.1:5600/signals_hardware",
        )
        with psycopg.connect(url) as conn:
            self.stored = land(conn, self.rows)
        self.next(self.end)

    @step
    def end(self):
        print(
            f"EnergyWatchFlow stored={self.stored} "
            f"readings={self.summary['readings']} priced={self.summary['priced']} "
            f"route={','.join(self.summary['route']) or 'none'}"
        )


if __name__ == "__main__":
    EnergyWatchFlow()
