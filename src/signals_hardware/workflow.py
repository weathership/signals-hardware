"""Peer review runs as ProfileReadyFlow, scheduled by Airflow.

The CloudEvent ``dev.signals.hardware.profile.ready`` carries
``Ce-Dagid: hardware_profile_ready``. The Airflow DAG is the scheduler.
Its task runs this Metaflow flow. When the broker cannot accept the event,
the same flow runs once in this process's Metaflow local mode. The profile
is already saved either way. Mistral is not a substitute.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from pathlib import Path

from signals_hardware.profile import DAG_ID, EVENT_TYPE

log = logging.getLogger("signals_hardware.workflow")

_SIGNALS_PUBLISH = Path.home() / "local/src/wxs/signals/scripts/signals_events_publish.sh"
_FLOW = Path(__file__).with_name("flows") / "profile_ready_flow.py"


def launch_profile_ready(profile_id: str, packet: dict) -> dict:
    published = _publish(profile_id, packet)
    if published:
        return {"mode": "airflow", "dag_id": DAG_ID, "flow": "ProfileReadyFlow", "event_type": EVENT_TYPE}
    local = _run_metaflow_local(profile_id, packet)
    if local["ok"]:
        return {
            "mode": "metaflow-local",
            "dag_id": DAG_ID,
            "flow": "ProfileReadyFlow",
            "detail": "Airflow did not admit the event. The flow ran locally.",
        }
    return {
        "mode": "not-admitted",
        "dag_id": DAG_ID,
        "flow": "ProfileReadyFlow",
        "detail": local["detail"] or "Airflow did not admit the event and the local Metaflow run failed.",
    }


def _publish(profile_id: str, packet: dict) -> bool:
    if not _SIGNALS_PUBLISH.is_file() or shutil.which("kubectl") is None:
        log.info("profile %s not published: broker helper or kubectl is absent", profile_id)
        return False
    body = json.dumps({"profile_id": profile_id, "packet": packet}).replace("'", "\u2019")
    env = os.environ.copy()
    env["SIGNALS_EVENTS_DAGID"] = DAG_ID
    env["SIGNALS_EVENTS_SOURCE"] = "dev.signals.hardware"
    env["SIGNALS_EVENTS_SUBJECT"] = profile_id
    try:
        completed = subprocess.run(
            ["bash", str(_SIGNALS_PUBLISH), EVENT_TYPE, body],
            env=env,
            text=True,
            capture_output=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warning("profile %s event publish failed: %s", profile_id, exc)
        return False
    text = f"{completed.stdout}\n{completed.stderr}"
    # The broker answers HTTP 202 when it accepts the event. That is not the
    # sink's proof that Airflow started hardware_profile_ready.
    admitted = f'"dag_id": "{DAG_ID}"' in text and '"ok": true' in text
    if admitted:
        log.info("profile %s admitted to Airflow dag %s", profile_id, DAG_ID)
        return True
    log.info("profile %s event was not admitted by Airflow: %s", profile_id, text.strip()[:400])
    return False


def _run_metaflow_local(profile_id: str, packet: dict) -> dict:
    env = os.environ.copy()
    env["METAFLOW_DEFAULT_DATASTORE"] = "local"
    env["METAFLOW_DEFAULT_METADATA"] = "local"
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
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
                "--profile-id",
                profile_id,
                "--packet-json",
                json.dumps(packet),
            ],
            env=env,
            text=True,
            capture_output=True,
            timeout=180,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "detail": str(exc)}
    if completed.returncode == 0:
        return {"ok": True, "detail": ""}
    return {"ok": False, "detail": (completed.stderr or completed.stdout)[-400:]}
