"""MassedInventoryFlow. Airflow runs this hourly on local RKE2.

The step reads gpu_inventory_list. It does not launch a virtual machine.
A local run uses METAFLOW_DEFAULT_DATASTORE=local. Run it under secretspec
so MASSEDCOMPUTE_READ_ONLY is set.
"""

from __future__ import annotations

from metaflow import FlowSpec, step

from signals_hardware.catalog.massed_inventory import read_inventory, write_snapshot


class MassedInventoryFlow(FlowSpec):
    @step
    def start(self):
        self.record = read_inventory()
        if self.record["status"] != "ok":
            raise RuntimeError(self.record.get("reason") or "inventory unavailable")
        self.path = str(write_snapshot(self.record))
        self.next(self.end)

    @step
    def end(self):
        print(f"MassedInventoryFlow {self.record['offer_count']} offers -> {self.path}")


if __name__ == "__main__":
    MassedInventoryFlow()
