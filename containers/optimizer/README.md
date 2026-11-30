# Optimizer container

UI sessions call this container for calculations. The tinybox runs the
vendor gather, which stocks `VendorSnapshot` with the systems, slots, and
options it found. `POST /estimate` composes a complete cluster from that
shelf with CP-SAT. The container keeps serving the latest snapshot when
the tinybox is unavailable.

`python -m signals_hardware.optimize_http` serves `POST /estimate` on port 8080.
Signals Airflow runs `hardware_catalog_space` weekly to confirm the shelf
can build one, two, and three rack clusters, each with and without inference.

The zcfg worker calls this service only when `OPTIMIZER_URL` is set. The
browser never receives the unused SKU list.
