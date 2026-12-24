# Dependencies are the devenv venv (uv sync --extra dev).
# Local `*-flow` recipes are rapid development. Signals Airflow on RKE2
# is the operational runner: centralized DAGs, Metaflow in the metaflow
# namespace.

test:
    python -m pytest

engine:
    python -m signals_hardware.engine

config:
    python -m signals_hardware.app

# Refetch the Colfax, ICC, and Ceres pages. Acquisition objectives run as
# Metaflow steps, and each of those steps calls ACP.
catalog-inspect:
    python -m signals_hardware.catalog.inspect

# Write catalog/selection.textproto. Signals Airflow schedules the same flow.
catalog-space:
    METAFLOW_DEFAULT_DATASTORE=local METAFLOW_DEFAULT_METADATA=local uv run --no-project --with metaflow==2.19.0 python src/signals_hardware/flows/catalog_space_flow.py --datastore local run

optimizer:
    python -m signals_hardware.optimize_http

# Same flow the Airflow pod runs. secretspec injects MASSEDCOMPUTE_READ_ONLY.
massed-inventory:
    secretspec run -- uv run --no-project --with metaflow==2.19.0 python src/signals_hardware/flows/massed_inventory_flow.py --datastore local run

# Colfax and ICC bills plus one Massed inventory read. The snapshot stays local.
vendor-gather:
    secretspec run -- uv run --no-project --with metaflow==2.19.0 python src/signals_hardware/flows/vendor_gather_flow.py --datastore local run

# ── mdbook documentation ──────────────────────────────────────
#
# The book lives at ``docs/current/`` (standard ``mdbook init``
# layout): config at ``docs/current/book.toml``, sources under
# ``docs/current/src/``, theme at ``docs/current/theme/``, generated
# HTML at ``docs/current/book/``. Per-session scratch and archived
# chapters live outside this book root and are excluded from the
# build.
#
# These recipes pin the book path rather than relying on a relative
# cwd.

docs-build:
    mdbook build docs/current

docs-serve:
    mdbook serve docs/current --open

docs-clean:
    rm -rf docs/current/book docs/current/src/d2

# Install every hardware DAG on Signals Airflow and unpause it.
# The scheduler then runs the Metaflow flow on that DAG's schedule.
apply-workflows:
    python -m signals_hardware.workflows_apply

# Local Metaflow run of the flow Airflow schedules.
profile-ready PROFILE:
    METAFLOW_DEFAULT_DATASTORE=local METAFLOW_DEFAULT_METADATA=local uv run --no-project --with metaflow==2.19.0 python src/signals_hardware/flows/profile_ready_flow.py --datastore local run --profile-id {{PROFILE}} --packet-json '{"id":"{{PROFILE}}","flow":"ProfileReadyFlow","state":"ready_for_peer_review"}'
