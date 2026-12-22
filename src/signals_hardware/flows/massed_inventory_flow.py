"""MassedInventoryFlow. Signals Airflow schedules the hourly MassedCompute run.

``@schedule(hourly=True)`` is the time trigger ``airflow create`` reads.
The DAG hardware_massed_inventory runs that schedule as a pod on RKE2.
The step reads gpu_inventory_list. It does not launch a virtual machine.
Run it under secretspec so MASSEDCOMPUTE_READ_ONLY is set.
"""

from __future__ import annotations

from metaflow import FlowSpec, schedule, step

from signals_hardware.catalog.massed_inventory import read_inventory, write_catalog, write_snapshot


@schedule(hourly=True)
class MassedInventoryFlow(FlowSpec):
    @step
    def start(self):
        from signals_hardware.catalog.formal_inventory import refresh

        self.record = read_inventory()
        if self.record["status"] != "ok":
            raise RuntimeError(self.record.get("reason") or "inventory unavailable")
        self.path = str(write_snapshot(self.record))
        self.catalog = str(write_catalog(self.record))
        self.product = refresh()
        self.next(self.end)

    @step
    def end(self):
        quality = self.product["quality"]
        print(
            f"MassedInventoryFlow {self.record['offer_count']} offers -> {self.path} catalog={self.catalog} "
            f"inventory={quality['complete']}/{quality['lines']} complete"
        )


if __name__ == "__main__":
    MassedInventoryFlow()
