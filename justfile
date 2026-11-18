# Dependencies are the devenv venv (uv sync --extra dev).

test:
    python -m pytest

engine:
    python -m signals_hardware.engine

config:
    python -m signals_hardware.app
