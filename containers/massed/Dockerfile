# The hourly run is scripts/massed_inventory_host.sh, started by Signals
# Airflow as a pod in the metaflow namespace. That script uses secretspec.
# This file is not the scheduler.
FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "metaflow==2.19.0"
COPY src /app/src
ENV PYTHONPATH=/app/src
CMD ["python", "/app/src/signals_hardware/flows/massed_inventory_flow.py", "--datastore", "local", "run"]
