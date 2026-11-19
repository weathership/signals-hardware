"""CatalogAcquisitionFlow. One acquire step per acquisition objective.

``start`` chooses the objectives from the inspection. ``acquire`` is the
ACP step and may run more than once. ``join`` keeps the bindings that
passed the class check. A local run uses ``METAFLOW_DEFAULT_DATASTORE=local``.
"""

from __future__ import annotations

import json
from pathlib import Path

from metaflow import FlowSpec, Parameter, step

from signals_hardware.catalog.acquire import merge_segments, objectives_for, run_objective


class CatalogAcquisitionFlow(FlowSpec):
    report_path = Parameter("report-path", help="inspection report JSON")
    excerpts_path = Parameter("excerpts-path", help="page excerpts JSON")
    out_json = Parameter("out-json", default="", help="where to write the merged segment")

    @step
    def start(self):
        self.report = json.loads(Path(str(self.report_path)).read_text(encoding="utf-8"))
        self.excerpts = json.loads(Path(str(self.excerpts_path)).read_text(encoding="utf-8"))
        names = list(objectives_for(self.report))
        self.objectives = names or ["product-api"]
        self.next(self.acquire, foreach="objectives")

    @step
    def acquire(self):
        name = self.input
        if name == "product-api" or self.report.get("json_catalog"):
            self.segment = {
                "objective": name,
                "status": "skipped",
                "reason": "product-api",
                "mode": "deterministic",
                "transport": "acp",
                "runner": "metaflow",
                "bindings": [],
                "proposals": [],
            }
        else:
            self.segment = run_objective(name, self.report, self.excerpts)
        self.next(self.join)

    @step
    def join(self, inputs):
        self.segments = [item.segment for item in inputs]
        self.merge_artifacts(inputs, exclude=["segment"])
        self.merged = merge_segments(self.segments)
        self.next(self.end)

    @step
    def end(self):
        if str(self.out_json):
            Path(str(self.out_json)).write_text(json.dumps(self.merged), encoding="utf-8")
        print(
            json.dumps(
                {
                    "status": self.merged.get("status"),
                    "objectives": self.merged.get("objectives"),
                }
            )
        )


if __name__ == "__main__":
    CatalogAcquisitionFlow()
