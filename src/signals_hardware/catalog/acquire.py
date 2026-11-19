"""Acquisition objectives, realized by one Metaflow step each.

A step may call ACP. The fetch and the class check stay outside the
agent. ``CatalogAcquisitionFlow`` runs one ``acquire`` step per objective,
then joins the bindings. A product JSON catalog has no objectives and
does not start the harness.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from signals_hardware.catalog.agent_segment import plan, run_segment
from signals_hardware.catalog.ccu import CCU_SOURCES
from signals_hardware.catalog.navigation import NAV_SOURCES
from signals_hardware.catalog.small_inference import SOURCES

_FLOW = Path(__file__).resolve().parents[1] / "flows" / "catalog_acquisition_flow.py"
_SRC = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Objective:
    name: str
    focus: str


OBJECTIVES: tuple[Objective, ...] = (
    Objective(
        "cx22865g-3000w",
        "Acquire the published supply watts and rack units of the four-node chassis.",
    ),
    Objective(
        "cx1150s-860w",
        "Acquire the published supply of the 1U single-socket page. It is not an HA master.",
    ),
    Objective(
        "vast-ceres-max-850w",
        "Acquire the published maximum draw and rack units of one Ceres enclosure.",
    ),
    *(Objective(source.name, source.focus) for source in (*SOURCES, *NAV_SOURCES, *CCU_SOURCES)),
)


def objectives_for(report: dict) -> tuple[str, ...]:
    """One or more objective names, or none when a product API is present."""
    if plan(report) == "product-api":
        return ()
    watched = {row.get("name") for row in report.get("watched") or []}
    chosen = tuple(item.name for item in OBJECTIVES if item.name in watched)
    if chosen:
        return chosen
    return tuple(item.name for item in OBJECTIVES)


def focus_for(name: str) -> str:
    for item in OBJECTIVES:
        if item.name == name:
            return item.focus
    return ""


def run_objective(name: str, report: dict, excerpts: dict[str, str] | None = None, complete=None) -> dict:
    """One acquisition step. ACP runs only when that objective has a page."""
    pages = excerpts or {}
    rows = [row for row in report.get("watched") or [] if row.get("name") == name]
    base = {
        "objective": name,
        "runner": "metaflow",
        "mode": "agent-mediated",
        "transport": "acp",
        "harness": "grok",
        "model_capability": "thinking",
        "billing": "local",
    }
    if not rows:
        return {**base, "status": "skipped", "reason": "no-page", "bindings": [], "proposals": []}
    url = str(rows[0].get("url") or "")
    narrowed = {"json_catalog": False, "endpoints": [], "watched": rows}
    segment = run_segment(
        narrowed,
        {url: pages.get(url, "")} if url else {},
        complete=complete,
        focus=focus_for(name),
    )
    segment["objective"] = name
    segment["runner"] = "metaflow"
    return segment


def merge_segments(parts: list[dict]) -> dict:
    bindings = []
    proposals = []
    steps = []
    for part in parts:
        bindings.extend(part.get("bindings") or [])
        proposals.extend(part.get("proposals") or [])
        steps.append({"objective": part.get("objective"), "status": part.get("status")})
    statuses = [step["status"] for step in steps]
    if not statuses:
        status = "skipped"
    elif "ok" in statuses:
        status = "ok"
    else:
        status = statuses[0]
    return {
        "mode": "agent-mediated" if status != "skipped" else "deterministic",
        "status": status,
        "transport": "acp",
        "harness": "grok",
        "model_capability": "thinking",
        "billing": "local",
        "runner": "metaflow",
        "objectives": [step["objective"] for step in steps],
        "steps": steps,
        "bindings": bindings,
        "proposals": proposals,
    }


def _skipped(reason: str) -> dict:
    return {
        "mode": "deterministic",
        "status": "skipped",
        "reason": reason,
        "transport": "acp",
        "harness": "grok",
        "model_capability": "thinking",
        "billing": "local",
        "runner": "metaflow",
        "objectives": [],
        "steps": [],
        "bindings": [],
        "proposals": [],
    }


def run_acquisition_flow(report: dict, excerpts: dict[str, str] | None = None) -> dict:
    """Run CatalogAcquisitionFlow. Each objective is one ACP step."""
    if plan(report) == "product-api":
        return _skipped("product-api")
    if not _FLOW.is_file():
        return {**_skipped("no-flow"), "status": "unavailable", "mode": "agent-mediated"}
    work = tempfile.mkdtemp(prefix="catalog-acquire-")
    report_path = Path(work) / "report.json"
    excerpts_path = Path(work) / "excerpts.json"
    out_path = Path(work) / "segment.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    excerpts_path.write_text(json.dumps(excerpts or {}), encoding="utf-8")
    env = os.environ.copy()
    env["METAFLOW_DEFAULT_DATASTORE"] = "local"
    env["METAFLOW_DEFAULT_METADATA"] = "local"
    env["PYTHONPATH"] = str(_SRC)
    try:
        try:
            completed = subprocess.run(
                [
                    "uv",
                    "run",
                    "--no-project",
                    "--with",
                    "metaflow==2.19.0",
                    "python",
                    str(_FLOW),
                    "--datastore",
                    "local",
                    "run",
                    "--report-path",
                    str(report_path),
                    "--excerpts-path",
                    str(excerpts_path),
                    "--out-json",
                    str(out_path),
                ],
                env=env,
                text=True,
                capture_output=True,
                timeout=400,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {
                **_skipped("flow-failed"),
                "mode": "agent-mediated",
                "status": "unavailable",
                "reason": str(exc),
            }
        if out_path.is_file():
            return json.loads(out_path.read_text(encoding="utf-8"))
        detail = (completed.stderr or completed.stdout or "CatalogAcquisitionFlow failed")[-400:]
        return {
            **_skipped("flow-failed"),
            "mode": "agent-mediated",
            "status": "unavailable",
            "reason": detail,
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)
