# Dependencies are the devenv venv (uv sync --extra dev).

test:
    python -m pytest

engine:
    python -m signals_hardware.engine

config:
    python -m signals_hardware.app

# Refetch the Colfax, ICC, and Ceres pages. Without a product API, bind
# them through the ACP harness on the local thinking model.
catalog-inspect:
    python -m signals_hardware.catalog.inspect

# Local Metaflow run of the flow Airflow schedules.
profile-ready PROFILE:
    METAFLOW_DEFAULT_DATASTORE=local METAFLOW_DEFAULT_METADATA=local uv run --no-project --with metaflow==2.19.0 python src/signals_hardware/flows/profile_ready_flow.py --datastore local run --profile-id {{PROFILE}} --packet-json '{"id":"{{PROFILE}}","flow":"ProfileReadyFlow","state":"ready_for_peer_review"}'
