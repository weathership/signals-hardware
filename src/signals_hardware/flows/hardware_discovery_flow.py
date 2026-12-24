"""HardwareDiscoveryFlow. An ad hoc Airflow run surveys vendor web catalogs.

Cloudflare Browser Run /crawl reads the pages. The candidates step is a
prototype: one ACP session must name a Data Element candidate for every
crawled URL before extraction. That assignment is not a finished fact.
ACP also names an unexpected record, and estimates the chassis specs a
page does not publish. Those estimates stay estimates. Discovered
hardware is stored hidden and folded into the formal inventory.
MassedCompute is not a crawl seed.
"""

from __future__ import annotations

from metaflow import FlowSpec, step


class HardwareDiscoveryFlow(FlowSpec):
    @step
    def start(self):
        self.next(self.candidates)

    @step
    def candidates(self):
        from signals_hardware.catalog.discover import DiscoveryError, live_survey, store_manifest
        from signals_hardware.catalog.element_candidates import assign_candidates
        from signals_hardware.store import open_store

        from signals_hardware.catalog.formal_inventory import refresh

        self.manifest = live_survey(mediate=assign_candidates)
        store = open_store()
        self.stored = store_manifest(store, self.manifest)
        self.product = refresh(store=store, discovery=self.manifest.get("lines") or [])
        stopped = str(self.manifest.get("stopped") or "")
        if stopped:
            raise DiscoveryError(stopped)
        self.next(self.end)

    @step
    def end(self):
        print(
            f"HardwareDiscoveryFlow jobs={len(self.manifest.get('jobs') or [])} "
            f"lines={len(self.manifest.get('lines') or [])} hidden={self.stored} "
            f"inventory={self.product['quality']['complete']}/{self.product['quality']['lines']} complete"
        )


if __name__ == "__main__":
    HardwareDiscoveryFlow()
