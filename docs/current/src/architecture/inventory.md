# Inventory

The formal product is `signals_dataproducts.hardware_inventory`. The
display name for the Massed Compute source is MassedCompute. The wire
id is `massed`. A profile is a layout, not a vendor.

Physical status is one of published, inferred, estimated, missing, or
not applicable. A published figure wins over an inferred one. An
inferred figure wins over an estimate for the same field. An estimate
cannot invent a CPU name. A chassis-named CPU stays beside the core
count.

## Words

An HBOM is the parts of one assembly. A manifest is one
shipping-container-scale deployment. A collection is a set of
complementary manifests. Procurement is a process with a half-open
window. `on_hand` and `lead_time_days` stay empty. A vendor lead time
is written on the physical line.

Ozone is the supported object store. Ceph is self-support only.
Signals RustFS is not the racked store.

## Warehouse

The hot table is Kudu `signals_dataproducts.hardware_inventory_tier0`.
The cold table is Iceberg `hardware_inventory_tier1`. Impala exposes
a UNION view through `impala_fdw`. The admin reads that product
through its own engine. It does not open the warehouse itself, and it
does not rebuild the UNION as a Postgres view of two foreign tables.

The inventory page opens on Colfax. ICC inventory is the server SKUs.
Cables, optics, PDUs, switches, and racks are not in that list.
Cerebras inventory is the CS-3: one WSE-3, 44 GB of SRAM, no DRAM,
16U, 27 kW max. The wafer's core count is not stored as CPU cores.
