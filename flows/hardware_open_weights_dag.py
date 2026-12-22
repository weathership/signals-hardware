"""Airflow DAG. Signals Airflow is the scheduler. The task runs on RKE2.

Daily read of open-weight models from the Hugging Face Hub API.
The pod shape matches the vendor gather task. secretspec injects
HF_READ_TOKEN. The key is not in this file.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.providers.cncf.kubernetes.operators.pod import KubernetesPodOperator
from kubernetes.client import models as k8s

DAG_ID = "hardware_open_weights"
HOST_SCRIPT = "/home/rch/local/src/wxs/signals-hardware/scripts/open_weights_host.sh"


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
    description="Daily Hugging Face Hub read of open-weight models",
    schedule="@daily",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"owner": "signals-hardware", "retries": 0, "retry_delay": timedelta(minutes=5)},
    tags=["signals-hardware", "metaflow", "huggingface", "rke2"],
) as dag:
    KubernetesPodOperator(
        task_id="open_weights_flow",
        name="signals-hardware-open-weights",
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
            "yunikorn.apache.org/app-id": "signals-hardware-open-weights",
            "yunikorn.apache.org/queue": "root.platform",
            "zarf.dev/agent": "ignore",
        },
        labels={"app": "signals-hardware-open-weights"},
        security_context=k8s.V1PodSecurityContext(run_as_user=0),
        volumes=[item[0] for item in _MOUNTS],
        volume_mounts=[item[1] for item in _MOUNTS],
        on_finish_action="delete_pod",
    )
