"""OpenWeightsFlow. Signals Airflow schedules the daily read.

The step calls the Hugging Face Hub models API for Nvidia, Mistral,
Thinking Machines, and Prime Intellect. HF_READ_TOKEN comes from
secretspec. The flow writes the model list the configuration page reads.
It does not crawl a site and it does not upload a model.
"""

from __future__ import annotations

from metaflow import FlowSpec, schedule, step


@schedule(daily=True)
class OpenWeightsFlow(FlowSpec):
    @step
    def start(self):
        from signals_hardware.catalog.open_weights import survey, write_models

        self.record = survey()
        self.path = str(write_models(self.record))
        self.next(self.end)

    @step
    def end(self):
        counts = ", ".join(f"{row['slug']}={len(row['models'])}" for row in self.record["providers"])
        print(f"OpenWeightsFlow {counts} -> {self.path}")


if __name__ == "__main__":
    OpenWeightsFlow()
