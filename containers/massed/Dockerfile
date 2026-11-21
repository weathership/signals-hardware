FROM python:3.12-slim

# Hourly inventory pod. The read-only key is injected at runtime.
WORKDIR /app
RUN pip install --no-cache-dir "metaflow==2.19.0"
COPY src /app/src
ENV PYTHONPATH=/app/src
ENV METAFLOW_DEFAULT_DATASTORE=local
ENV METAFLOW_DEFAULT_METADATA=local
CMD ["python", "/app/src/signals_hardware/flows/massed_inventory_flow.py", "--datastore", "local", "run"]
