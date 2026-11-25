# Optimizer container

UI sessions call this container for calculations. The tinybox runs recon,
Massed inventory, and `CatalogSpaceFlow`, and those jobs refresh
`catalog/selection.textproto`. The container keeps serving the latest
snapshot when the tinybox is unavailable.

`python -m signals_hardware.optimize_http` serves `POST /estimate` on port 8080.
Signals Airflow runs `hardware_catalog_space` weekly.

The zcfg worker calls this service only when `OPTIMIZER_URL` is set. The
browser never receives the unused SKU list.
