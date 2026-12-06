"""VendorGatherFlow. Signals Airflow schedules the daily run.

Colfax and ICC pages supply the bill, the specs, and any published price.
MassedCompute is the same read-only gpu_inventory_list the hourly flow
uses. The run refreshes the formal inventory after the snapshot is written.
``ground`` opens one Grok agent ACP session that identifies each
discovered system as a Lattice entity under the SDG manufacturing concept.
HermiT entails the core counts and memory kinds so the same entity can be
checked again in a later configuration. The same bytes are checked against
the official Lattice entity proto. A dead harness, or bytes that are not
that entity, fails the run. The flow writes one snapshot. It does not
launch a virtual machine.
"""

from __future__ import annotations

from metaflow import FlowSpec, schedule, step

from signals_hardware.catalog.vendor_gather import gather, write_snapshot
from signals_hardware.catalog.zettle import publish_snapshot, rustfs_store


@schedule(daily=True)
class VendorGatherFlow(FlowSpec):
    @step
    def start(self):
        from signals_hardware.catalog.formal_inventory import refresh

        self.record = gather()
        self.path = str(write_snapshot(self.record))
        self.product = refresh()
        self.next(self.ground)

    @step
    def ground(self):
        from signals_hardware.catalog.ground import ground_snapshot

        self.grounding = ground_snapshot(self.record)
        try:
            self.zettle = publish_snapshot(self.record, rustfs_store())
        except Exception as exc:
            self.zettle = {"status": "unavailable", "reason": exc.__class__.__name__}
        self.next(self.end)

    @step
    def end(self):
        print(
            f"VendorGatherFlow entities={len(self.record.assets)} "
            f"absent={len(self.record.absent_url)} -> {self.path} "
            f"entities={len(self.grounding.get('entities') or [])} "
            f"lattice={((self.grounding.get('lattice') or {}).get('checked'))} "
            f"gaps={','.join((self.grounding.get('lattice') or {}).get('gaps') or [])} "
            f"agent={self.grounding.get('status')} zettle={self.zettle.get('status')} "
            f"inventory={self.product['quality']['complete']}/{self.product['quality']['lines']} complete"
        )


if __name__ == "__main__":
    VendorGatherFlow()
