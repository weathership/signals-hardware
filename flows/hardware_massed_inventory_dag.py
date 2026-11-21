"""Airflow DAG. Signals Airflow runs MassedInventoryFlow every hour on RKE2.

The task is a pod on the local RKE2 cluster. The pod reads
MASSEDCOMPUTE_READ_ONLY from the signals-hardware secret. The value is not
in this file. Install this DAG on the Signals Airflow DAG path. The
scheduler needs the cncf kubernetes provider.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from airflow import DAG
from airflow.providers.cncf.kubernetes.operators.pod import KubernetesPodOperator
from kubernetes.client import models as k8s

DEFAULT_ARGS = {
    "owner": "signals-hardware",
    "retries": 0,
    "retry_delay": timedelta(minutes=5),
}

IMAGE = os.environ.get("SIGNALS_HARDWARE_MASSED_IMAGE", "signals-hardware-massed:local")
NAMESPACE = os.environ.get("SIGNALS_HARDWARE_NAMESPACE", "signals-hardware")
IN_CLUSTER = os.environ.get("AIRFLOW_IN_CLUSTER", "").strip().lower() in {"1", "true", "yes"}
RKE2_KUBECONFIG = os.environ.get("RKE2_KUBECONFIG", "/etc/rancher/rke2/rke2.yaml")


def _pod() -> KubernetesPodOperator:
    key = k8s.V1EnvVar(
        name="MASSEDCOMPUTE_READ_ONLY",
        value_from=k8s.V1EnvVarSource(
            secret_key_ref=k8s.V1SecretKeySelector(name="signals-hardware", key="MASSEDCOMPUTE_READ_ONLY")
        ),
    )
    return KubernetesPodOperator(
        task_id="massed_inventory_flow",
        name="massed-inventory",
        namespace=NAMESPACE,
        image=IMAGE,
        cmds=["python", "/app/src/signals_hardware/flows/massed_inventory_flow.py", "--datastore", "local", "run"],
        env_vars=[key, k8s.V1EnvVar(name="PYTHONPATH", value="/app/src"), k8s.V1EnvVar(name="METAFLOW_DEFAULT_DATASTORE", value="local"), k8s.V1EnvVar(name="METAFLOW_DEFAULT_METADATA", value="local")],
        config_file=None if IN_CLUSTER else RKE2_KUBECONFIG,
        in_cluster=IN_CLUSTER,
        get_logs=True,
        is_delete_operator_pod=True,
        startup_timeout_seconds=300,
    )


with DAG(
    dag_id="hardware_massed_inventory",
    description="Hourly read-only Massed Compute GPU inventory via Metaflow on RKE2",
    default_args=DEFAULT_ARGS,
    schedule="0 * * * *",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    tags=["signals-hardware", "metaflow", "massed", "rke2"],
    max_active_runs=1,
) as dag:
    _pod()
