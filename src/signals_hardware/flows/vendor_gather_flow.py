"""VendorGatherFlow. Signals Airflow schedules the daily run.

Colfax and ICC pages supply the bill, the specs, and any published price.
Massed Compute is the same read-only gpu_inventory_list the hourly flow
uses. The step writes one snapshot. It does not launch a virtual machine.
"""

from __future__ import annotations

from metaflow import FlowSpec, schedule, step

from signals_hardware.catalog.vendor_gather import gather, write_snapshot


@schedule(daily=True)
class VendorGatherFlow(FlowSpec):
    @step
    def start(self):
        self.record = gather()
        self.path = str(write_snapshot(self.record))
        self.next(self.end)

    @step
    def end(self):
        vendors = self.record["vendors"]
        print(
            "VendorGatherFlow "
            f"colfax={len(vendors['colfax']['systems'])} "
            f"icc={len(vendors['icc']['systems'])} "
            f"massed={vendors['massed']['status']} "
            f"-> {self.path}"
        )


if __name__ == "__main__":
    VendorGatherFlow()
