"""SoftwareRequirementsFlow. Read vendor pages for host requirements.

A requirement or a product capability is written only when the fetched page contains its phrase.
CIQ product pages are crawled with the Cloudera and CoGuard pages. A CIQ field is kept
only as a sentence on that page, classed as an SDG offering, capability, upstream project,
or data engine. A catalog sentence the page no longer contains is an offering change.
A page or sitemap stem that cannot be recovered is written as recovery drift.
The lineup cards and the allocation floors read that record. The flow does
not invent a core count or a memory size.
"""

from __future__ import annotations

from metaflow import FlowSpec, step


class SoftwareRequirementsFlow(FlowSpec):
    @step
    def start(self):
        from signals_hardware.catalog.software_features import drift_signal, live_crawl, survey
        from signals_hardware.catalog.software_requirements import acquire, write_requirements

        self.record = acquire()
        report = survey()
        drift = list(self.record.get("drift") or []) + list(report.get("drift") or [])
        try:
            self.crawl = live_crawl(seeds=tuple(report.get("seeds") or []))
        except Exception as exc:
            self.crawl = {"capabilities": {}, "jobs": [], "error": exc.__class__.__name__}
            drift.append(drift_signal("unread", "browser-run/crawl", f"The crawl was not read ({exc.__class__.__name__})."))
        else:
            drift.extend(self.crawl.get("drift") or [])
        capabilities = dict(self.record.get("capabilities") or {})
        for product, rows in (self.crawl.get("capabilities") or {}).items():
            if rows:
                capabilities[product] = rows
        self.record["capabilities"] = capabilities
        self.record["crawl"] = self.crawl.get("jobs") or []
        self.record["drift"] = drift
        self.path = str(write_requirements(self.record))
        self.next(self.end)

    @step
    def end(self):
        kept = sum(len(rows) for rows in (self.record.get("products") or {}).values())
        absent = sum(1 for page in self.record.get("pages") or [] if page.get("status") == "absent")
        drift = len(self.record.get("drift") or [])
        print(f"SoftwareRequirementsFlow kept={kept} absent_pages={absent} drift={drift} -> {self.path}")


if __name__ == "__main__":
    SoftwareRequirementsFlow()
