"""Airflow DAG. Knative delivers dev.signals.hardware.profile.ready here.

The task runs ProfileReadyFlow. Install this file on the Signals Airflow
DAG path. The event publish sets Ce-Dagid to hardware_profile_ready.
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


def run_profile_ready(**context) -> str:
    """Airflow schedules ProfileReadyFlow. The flow checks the handoff packet."""
    import json
    import subprocess

    conf = {}
    dag_run = context.get("dag_run")
    if dag_run is not None and dag_run.conf:
        conf = dag_run.conf
    payload = conf.get("payload") or {}
    profile_id = str(payload.get("profile_id") or "")
    packet = payload.get("packet") or {}
    root = Path(__file__).resolve().parents[1]
    script = root / "src" / "signals_hardware" / "flows" / "profile_ready_flow.py"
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
            "--profile-id",
            profile_id,
            "--packet-json",
            json.dumps(packet),
        ],
        env=env,
        check=False,
        text=True,
        capture_output=True,
    )
    if completed.returncode != 0:
        raise RuntimeError((completed.stderr or completed.stdout)[-500:] or "ProfileReadyFlow failed")
    return profile_id


with DAG(
    dag_id="hardware_profile_ready",
    description="Metaflow ProfileReadyFlow for a hardware profile marked ready",
    default_args=DEFAULT_ARGS,
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    tags=["signals-hardware", "metaflow", "rsos"],
    max_active_runs=4,
) as dag:
    PythonOperator(task_id="profile_ready_flow", python_callable=run_profile_ready)
