FROM python:3.12-slim

# The catalog and the solver stay in this image. The phone bundle does not
# include them. Cloudflare Containers run the same command.
WORKDIR /app
RUN pip install --no-cache-dir "protobuf>=7.35.1,<8"
COPY src /app/src
COPY catalog/selection.textproto /app/catalog/selection.textproto
ENV PYTHONPATH=/app/src
ENV HARDWARE_CATALOG=/app/catalog/selection.textproto
EXPOSE 8080
CMD ["python", "-m", "signals_hardware.optimize_http"]
