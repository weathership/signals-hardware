"""HardwareDiscoveryFlow. An ad hoc Airflow run surveys vendor web catalogs.

Cloudflare Browser Run /crawl reads the pages. The candidates step is a
prototype: one ACP session must name a Data Element candidate for every
crawled URL before extraction. That assignment is not a finished fact.
``self.lineage`` is the Metaflow artifact for the mapping. The same JSON,
and the crawled text addressed by its hash, is written under the zcfg
RustFS prefix. The scheduled run's Metaflow datastore is local. Atlas
does not read that datastore. The step sends one OpenLineage run
through ``zndx.engine.v1.Engine/RecordLineage`` on the signals peer.
That peer writes Atlas, and Marquez-web shows it. This project does
not call Atlas. The run's output is
``zcfg.extraction.de_mapping``. The zcfg projection at zcfg.zndx.org is
the product that mapping feeds. This step does not publish the projection.
ACP also names an unexpected record, and estimates the chassis specs a
page does not publish. Those estimates stay estimates. Discovered
hardware is stored hidden and folded into the formal inventory.
MassedCompute is not a crawl seed.
"""

from __future__ import annotations

from metaflow import FlowSpec, step


class HardwareDiscoveryFlow(FlowSpec):
    @step
    def start(self):
        self.next(self.candidates)

    @step
    def candidates(self):
        from signals_hardware.catalog.discover import DiscoveryError, live_survey, store_manifest
        from signals_hardware.catalog.element_candidates import assign_candidates
        from signals_hardware.store import open_store

        from signals_hardware.catalog.formal_inventory import refresh

        self.manifest = live_survey(mediate=assign_candidates)
        self.lineage = self.manifest.get("lineage")
        texts = (self.lineage or {}).pop("texts", {}) if isinstance(self.lineage, dict) else {}
        try:
            from signals_hardware.catalog.element_candidates import publish_lineage
            from signals_hardware.catalog.zettle import rustfs_store

            self.lineage_rustfs = (
                publish_lineage({**(self.lineage or {}), "texts": texts}, rustfs_store())
                if self.lineage
                else {"status": "empty"}
            )
        except Exception as exc:
            self.lineage_rustfs = {"status": "unavailable", "reason": exc.__class__.__name__}
        self.lineage_ol = {"status": "empty"}
        if isinstance(self.lineage, dict) and self.lineage_rustfs.get("tx_id"):
            from signals_hardware.catalog.openlineage import post_run_event, run_event

            event = run_event(
                self.lineage,
                run_id=self.lineage_rustfs["tx_id"],
                data_uri=self.lineage_rustfs.get("data_uri") or "",
            )
            self.lineage_event = event
            self.lineage_ol = post_run_event(event)
        from signals_hardware.catalog.semantica_decisions import record_decisions

        try:
            from metaflow import current

            run_id = str(getattr(current, "run_id", "") or "")
        except Exception:
            run_id = ""
        decisions = []
        assignment = self.manifest.get("assignment") if isinstance(self.manifest, dict) else None
        if isinstance(assignment, dict):
            decisions = list(assignment.get("decisions") or [])
        self.semantica_decisions = record_decisions(
            decisions,
            run_id=run_id,
            tx_id=str((self.lineage_rustfs or {}).get("tx_id") or ""),
        )
        store = open_store()
        self.stored = store_manifest(store, self.manifest)
        self.product = refresh(store=store, discovery=self.manifest.get("lines") or [])
        stopped = str(self.manifest.get("stopped") or "")
        if stopped:
            raise DiscoveryError(stopped)
        self.next(self.end)

    @step
    def end(self):
        print(
            f"HardwareDiscoveryFlow jobs={len(self.manifest.get('jobs') or [])} "
            f"lines={len(self.manifest.get('lines') or [])} hidden={self.stored} "
            f"inventory={self.product['quality']['complete']}/{self.product['quality']['lines']} complete"
        )


if __name__ == "__main__":
    HardwareDiscoveryFlow()
