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
        from signals_hardware.catalog.software_features import live_crawl
        from signals_hardware.catalog.software_requirements import acquire, write_requirements

        self.record = acquire()
        try:
            self.crawl = live_crawl()
        except Exception as exc:
            self.crawl = {"capabilities": {}, "jobs": [], "error": exc.__class__.__name__}
        capabilities = dict(self.record.get("capabilities") or {})
        for product, rows in (self.crawl.get("capabilities") or {}).items():
            if rows:
                capabilities[product] = rows
        self.record["capabilities"] = capabilities
        self.record["crawl"] = self.crawl.get("jobs") or []
        self.path = str(write_requirements(self.record))
        self.next(self.end)

    @step
    def end(self):
        kept = sum(len(rows) for rows in (self.record.get("products") or {}).values())
        absent = sum(1 for page in self.record.get("pages") or [] if page.get("status") == "absent")
        print(f"SoftwareRequirementsFlow kept={kept} absent_pages={absent} -> {self.path}")


if __name__ == "__main__":
    SoftwareRequirementsFlow()
