"""Install every hardware DAG on Signals Airflow.

The ConfigMap ``signals-airflow-dags`` is shared. This merge adds the files
in ``flows/`` and leaves every other key in place. A DAG file is visible only
when the pod also mounts that key, so missing ``subPath`` mounts are added to
the components that already mount the ConfigMap. Airflow then runs the
Metaflow flow on the schedule written in the DAG.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAMESPACE = os.environ.get("AIRFLOW_NAMESPACE", "airflow")
CONFIGMAP = "signals-airflow-dags"
DEPLOYMENTS = (
    "airflow-api-server",
    "airflow-scheduler",
    "airflow-dag-processor",
    "airflow-triggerer",
)
VOLUME = "signals-dags"
DAG_ID = re.compile(r"""(?:dag_id|DAG_ID)\s*=\s*['"]([^'"]+)['"]""")


def dag_files(root: Path | None = None) -> list[Path]:
    return sorted((root or ROOT).joinpath("flows").glob("hardware_*_dag.py"))


def dag_ids(paths: list[Path]) -> list[str]:
    found = []
    for path in paths:
        match = DAG_ID.search(path.read_text(encoding="utf-8"))
        if match is None:
            raise SystemExit(f"{path.name} does not name a dag_id")
        found.append(match.group(1))
    return found


def merged_configmap(existing: dict, paths: list[Path]) -> dict:
    """Return ConfigMap data with the hardware DAGs added. Other keys stay."""
    data = dict(existing)
    for path in paths:
        data[path.name] = path.read_text(encoding="utf-8")
    return data


def missing_mounts(mounts: list[dict], names: list[str]) -> list[dict]:
    """subPath mounts still needed on a container that already uses the DAG volume."""
    if not any(item.get("name") == VOLUME for item in mounts):
        return []
    present = {item.get("subPath") for item in mounts}
    return [
        {
            "name": VOLUME,
            "mountPath": f"/opt/airflow/dags/{name}",
            "subPath": name,
            "readOnly": True,
        }
        for name in names
        if name not in present
    ]


def _kubeconfig() -> None:
    current = os.environ.get("KUBECONFIG", "")
    if current and os.access(current, os.R_OK):
        return
    home = Path.home() / ".kube" / "config"
    if home.is_file():
        os.environ["KUBECONFIG"] = str(home)


def _kubectl(*args: str, input_text: str | None = None) -> str:
    completed = subprocess.run(
        ["kubectl", "-n", NAMESPACE, *args],
        input=input_text,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()
        raise SystemExit(detail or f"kubectl {' '.join(args)} failed")
    return completed.stdout


def _apply_configmap(paths: list[Path]) -> None:
    current = json.loads(_kubectl("get", "configmap", CONFIGMAP, "-o", "json"))
    data = merged_configmap(current.get("data") or {}, paths)
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        for key, text in data.items():
            (folder / key).write_text(text, encoding="utf-8")
        manifest = subprocess.run(
            ["kubectl", "-n", NAMESPACE, "create", "configmap", CONFIGMAP, f"--from-file={folder}", "--dry-run=client", "-o", "yaml"],
            text=True,
            capture_output=True,
            check=False,
        )
        if manifest.returncode != 0:
            raise SystemExit(manifest.stderr.strip() or "configmap dry-run failed")
        _kubectl("apply", "-f", "-", input_text=manifest.stdout)
    print(f"configmap {CONFIGMAP}: {len(paths)} hardware DAGs, {len(data)} keys")


def _apply_mounts(names: list[str]) -> None:
    for deployment in DEPLOYMENTS:
        document = json.loads(_kubectl("get", "deployment", deployment, "-o", "json"))
        changed = False
        for container in document["spec"]["template"]["spec"].get("containers") or []:
            mounts = container.setdefault("volumeMounts", [])
            extra = missing_mounts(mounts, names)
            if extra:
                mounts.extend(extra)
                changed = True
                print(f"{deployment}/{container['name']}: mount {', '.join(item['subPath'] for item in extra)}")
        if changed:
            _kubectl("apply", "-f", "-", input_text=json.dumps(document))


def _restart() -> None:
    for deployment in DEPLOYMENTS:
        _kubectl("rollout", "restart", f"deployment/{deployment}")
    for deployment in DEPLOYMENTS:
        print(f"waiting {deployment}")
        _kubectl("rollout", "status", f"deployment/{deployment}", "--timeout=600s")


def _token() -> str:
    body = json.dumps({"username": "admin", "password": "admin"}).encode()
    request = urllib.request.Request(
        "http://127.0.0.1:30800/auth/token",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode() or "{}")
    token = str(payload.get("access_token") or "")
    if not token:
        raise SystemExit("Airflow did not return a token")
    return token


def _api(token: str, method: str, path: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(
        "http://127.0.0.1:30800" + path,
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode() or "{}")


def _unpause(ids: list[str]) -> None:
    token = _token()
    wanted = set(ids)
    deadline = time.time() + 180
    seen: dict[str, dict] = {}
    while time.time() < deadline:
        document = _api(token, "GET", "/api/v2/dags?limit=100")
        seen = {row.get("dag_id"): row for row in document.get("dags") or []}
        if wanted <= set(seen):
            break
        time.sleep(5)
    missing = sorted(wanted - set(seen))
    if missing:
        raise SystemExit("Airflow has not parsed: " + ", ".join(missing))
    for dag_id in ids:
        if seen[dag_id].get("is_paused"):
            _api(token, "PATCH", f"/api/v2/dags/{dag_id}", {"is_paused": False})
            seen[dag_id]["is_paused"] = False
        schedule = seen[dag_id].get("timetable_summary") or seen[dag_id].get("schedule_interval") or "none"
        print(f"{dag_id}\tpaused={seen[dag_id].get('is_paused')}\tschedule={schedule}")


def main() -> None:
    _kubeconfig()
    paths = dag_files()
    if not paths:
        raise SystemExit("no hardware DAG files")
    names = [path.name for path in paths]
    ids = dag_ids(paths)
    _apply_configmap(paths)
    _apply_mounts(names)
    _restart()
    _unpause(ids)


if __name__ == "__main__":
    main()
