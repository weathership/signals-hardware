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

## Data Element mapping

`zcfg.extraction.de_mapping` is the evolving map from a crawled URL to
the Data Elements asked of that text. Each discovery run appends one
immutable object, `s3://signals-dataproducts/zcfg/de-mapping/{tx_id}.json`.
`tx_id` is a UUID version 7. The object records the page-text hash, the
element ids, the ontology terms those elements asked for, the
`hardware-socket.owl` hash, and the SDG corpora git revision. The page
bytes sit at `de-text/{sha256}.md`. Metaflow keeps the same JSON as
`self.lineage` on `HardwareDiscoveryFlow.candidates`. The scheduled
Metaflow datastore is local, so Atlas does not see the artifact by
itself. The candidates step sends one OpenLineage run through
`zndx.engine.v1.Engine/RecordLineage` on the signals lattice peer.
That peer writes Atlas. Marquez-web reads Atlas. This project does
not call Atlas. The run's inputs are the
crawled page texts and `hardware-socket.owl`. Its output is
`zcfg.extraction.de_mapping`. The zcfg projection a person uses at
zcfg.zndx.org is the product that mapping feeds. This run does not
publish the projection. The same step records the session's Data Element
assignments and any Brave searches as Semantica decisions, through
`zndx.semantica.v1.Decisions/Record` on the semantica lattice peer.
Caller identity is gRPC metadata. This peer does not call Semantica
HTTP. Signals owns the
warehouse tables. This peer does not copy them. There is no Iceberg
table for this product yet. The object is the record.

The inventory page opens on Colfax. ICC inventory is the server SKUs.
Cables, optics, PDUs, switches, and racks are not in that list.
Cerebras inventory is the CS-3: one WSE-3, 44 GB of SRAM, no DRAM,
16U, 27 kW max. The wafer's core count is not stored as CPU cores.
