"""CatalogSpaceFlow. The Airflow DAG hardware_catalog_space runs this file.

The step checks that the stocked shelf can build a one-rack, two-rack, and
three-rack Cloudera cluster, each with and without inference capacity.
It also refreshes the legacy selection prototext and the formal inventory
from the shelf it just checked. It does not fetch vendor pages. The daily
vendor gather stocks the shelf.
"""

from __future__ import annotations

from metaflow import FlowSpec, step

from signals_hardware.catalog.compose import designs
from signals_hardware.catalog_space import write_prototext


class CatalogSpaceFlow(FlowSpec):
    @step
    def start(self):
        from signals_hardware.catalog.formal_inventory import refresh

        self.path = str(write_prototext())
        self.product = refresh()
        self.designs = designs()
        blocked = [
            f"{row['racks']} racks inference={row['inference']}: {row['summary']}"
            for row in self.designs
            if not row["feasible"] or row["racks_used"] != row["racks"]
        ]
        if blocked:
            raise RuntimeError("Shelf cannot build the multi-rack clusters. " + " | ".join(blocked))
        self.next(self.end)

    @step
    def end(self):
        for row in self.designs:
            print(f"racks={row['racks']} inference={row['inference']} {row['summary']}")
        quality = self.product["quality"]
        print(
            f"CatalogSpaceFlow wrote {self.path} "
            f"inventory={quality['complete']}/{quality['lines']} complete"
        )


if __name__ == "__main__":
    CatalogSpaceFlow()
