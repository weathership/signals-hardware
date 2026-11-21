# Optimizer container

`python -m signals_hardware.optimize_http` serves `POST /estimate` on port 8080.
The image contains `catalog/selection.textproto`. That file is the output of
`CatalogSpaceFlow`, which Signals Airflow runs weekly as `hardware_catalog_space`.

The zcfg worker calls this service only when `OPTIMIZER_URL` is set. The
browser never receives the unused SKU list.
