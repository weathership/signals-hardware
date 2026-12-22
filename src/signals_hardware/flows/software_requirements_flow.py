"""SoftwareRequirementsFlow. Read vendor pages for host requirements.

A requirement or a product capability is written only when the fetched page contains its phrase.
The lineup cards and the allocation floors read that record. The flow does
not invent a core count or a memory size.
"""

from __future__ import annotations

from metaflow import FlowSpec, step


class SoftwareRequirementsFlow(FlowSpec):
    @step
    def start(self):
        from signals_hardware.catalog.software_requirements import acquire, write_requirements

        self.record = acquire()
        self.path = str(write_requirements(self.record))
        self.next(self.end)

    @step
    def end(self):
        kept = sum(len(rows) for rows in (self.record.get("products") or {}).values())
        absent = sum(1 for page in self.record.get("pages") or [] if page.get("status") == "absent")
        print(f"SoftwareRequirementsFlow kept={kept} absent_pages={absent} -> {self.path}")


if __name__ == "__main__":
    SoftwareRequirementsFlow()
