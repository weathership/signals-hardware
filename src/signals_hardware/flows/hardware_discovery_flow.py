"""HardwareDiscoveryFlow. An ad hoc Airflow run surveys vendor web catalogs.

Cloudflare Browser Run /crawl reads the pages. ACP is used only when a
record is unexpected. Discovered hardware is stored hidden.
"""

from __future__ import annotations

from metaflow import FlowSpec, step


class HardwareDiscoveryFlow(FlowSpec):
    @step
    def start(self):
        from signals_hardware.catalog.discover import live_survey, store_manifest
        from signals_hardware.store import open_store

        self.manifest = live_survey()
        self.stored = store_manifest(open_store(), self.manifest)
        self.next(self.end)

    @step
    def end(self):
        print(
            f"HardwareDiscoveryFlow jobs={len(self.manifest.get('jobs') or [])} "
            f"lines={len(self.manifest.get('lines') or [])} hidden={self.stored}"
        )


if __name__ == "__main__":
    HardwareDiscoveryFlow()
