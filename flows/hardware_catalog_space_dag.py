"""Airflow DAG. Signals Airflow runs CatalogSpaceFlow on a weekly schedule.

Install this file on the Signals Airflow DAG path. The flow checks that the
stocked shelf builds one, two, and three rack clusters, with and without
inference. It does not call the acquisition agent.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from airflow import DAG
from airflow.operators.python import PythonOperator

DEFAULT_ARGS = {
    "owner": "signals-hardware",
    "retries": 0,
    "retry_delay": timedelta(minutes=1),
}


def run_catalog_space(**_context) -> str:
    """Airflow schedules CatalogSpaceFlow."""
    import subprocess

    root = Path(__file__).resolve().parents[1]
    script = root / "src" / "signals_hardware" / "flows" / "catalog_space_flow.py"
    env = os.environ.copy()
    env["METAFLOW_DEFAULT_DATASTORE"] = "local"
    env["METAFLOW_DEFAULT_METADATA"] = "local"
    env["PYTHONPATH"] = str(root / "src")
    completed = subprocess.run(
        [
            "uv",
            "run",
            "--no-project",
            "--with",
            "metaflow==2.19.0",
            "python",
            str(script),
            "--datastore",
            "local",
            "run",
        ],
        env=env,
        check=False,
        text=True,
        capture_output=True,
    )
    if completed.returncode != 0:
        raise RuntimeError((completed.stderr or completed.stdout)[-500:] or "CatalogSpaceFlow failed")
    return "catalog/selection.textproto"


with DAG(
    dag_id="hardware_catalog_space",
    description="Weekly check that the shelf builds multi-rack clusters, with and without inference",
    default_args=DEFAULT_ARGS,
    schedule="0 6 * * 1",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    tags=["signals-hardware", "metaflow", "catalog"],
    max_active_runs=1,
) as dag:
    PythonOperator(task_id="catalog_space_flow", python_callable=run_catalog_space)
