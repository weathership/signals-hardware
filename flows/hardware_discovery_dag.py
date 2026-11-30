"""Airflow DAG. Ad hoc only: schedule is unset.

The task crawls vendor sites with Cloudflare Browser Run and stores the
manifest as hidden hardware. Trigger it with a dag run. It does not repeat.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.providers.cncf.kubernetes.operators.pod import KubernetesPodOperator
from kubernetes.client import models as k8s

DAG_ID = "hardware_discovery"
HOST_SCRIPT = "/home/rch/local/src/wxs/signals-hardware/scripts/hardware_discovery_host.sh"


def _host_mount(name: str, path: str, *, ro: bool = False) -> tuple[k8s.V1Volume, k8s.V1VolumeMount]:
    volume = k8s.V1Volume(
        name=name,
        host_path=k8s.V1HostPathVolumeSource(path=path, type="Directory"),
    )
    mount = k8s.V1VolumeMount(name=name, mount_path=path, read_only=ro)
    return volume, mount


_MOUNTS = [
    _host_mount("nix", "/nix/store", ro=True),
    _host_mount("home", "/home/rch"),
]


with DAG(
    dag_id=DAG_ID,
    description="Survey vendor sites and store new hardware as hidden",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"owner": "signals-hardware", "retries": 0, "retry_delay": timedelta(minutes=1)},
    tags=["signals-hardware", "metaflow", "discovery", "rke2"],
) as dag:
    KubernetesPodOperator(
        task_id="hardware_discovery_flow",
        name="signals-hardware-discovery",
        namespace="metaflow",
        service_account_name="metaflow-task",
        image="apache/airflow:3.1.7",
        image_pull_policy="IfNotPresent",
        cmds=["bash", "-lc", "bash " + HOST_SCRIPT],
        hostnetwork=True,
        dnspolicy="ClusterFirstWithHostNet",
        get_logs=True,
        log_events_on_failure=True,
        in_cluster=True,
        startup_timeout_seconds=600,
        annotations={
            "yunikorn.apache.org/app-id": "signals-hardware-discovery",
            "yunikorn.apache.org/queue": "root.platform",
            "zarf.dev/agent": "ignore",
        },
        labels={"app": "signals-hardware-discovery"},
        security_context=k8s.V1PodSecurityContext(run_as_user=0),
        volumes=[item[0] for item in _MOUNTS],
        volume_mounts=[item[1] for item in _MOUNTS],
        on_finish_action="delete_pod",
    )
