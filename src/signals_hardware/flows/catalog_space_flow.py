"""CatalogSpaceFlow. The Airflow DAG hardware_catalog_space runs this file.

One step writes catalog/selection.textproto from the captured option list.
It does not start an agent and it does not fetch vendor pages. A later
inspection can change the captured list; this flow only serializes it.
"""

from __future__ import annotations

from metaflow import FlowSpec, step

from signals_hardware.catalog_space import write_prototext


class CatalogSpaceFlow(FlowSpec):
    @step
    def start(self):
        self.path = str(write_prototext())
        self.next(self.end)

    @step
    def end(self):
        print(f"CatalogSpaceFlow wrote {self.path}")


if __name__ == "__main__":
    CatalogSpaceFlow()
