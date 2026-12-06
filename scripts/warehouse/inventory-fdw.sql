-- Hardware inventory projection. Additive: this does not drop the energy
-- foreign table or the impala_fdw wrapper.
--
-- hardware_inventory_tier0  Kudu hot tier, written with kudu_scan
-- hardware_inventory_tier1  Iceberg on RustFS, read with impala_sql
-- hardware_inventory        Impala UNION view, read with impala_sql
--
-- Do not rebuild that UNION as a Postgres view over the two foreign tables.
-- The Iceberg scan then projects only the filter column and the measures
-- come back null. Clients SELECT hardware_inventory and do not choose a tier.
-- Writes stay on hardware_inventory_tier0.

DROP FOREIGN TABLE IF EXISTS hardware_inventory CASCADE;
DROP FOREIGN TABLE IF EXISTS hardware_inventory_tier1 CASCADE;
DROP FOREIGN TABLE IF EXISTS hardware_inventory_tier0 CASCADE;

CREATE FOREIGN TABLE hardware_inventory_tier0 (
  epoch_hour integer,
  ts_ns bigint,
  vendor text,
  sku text,
  vendor_name text,
  name text,
  kind text,
  source text,
  physical text,
  supply_w integer,
  rack_u integer,
  bays integer,
  cores text,
  cpus text,
  complete integer,
  hidden integer
) SERVER impala_kudu_srv OPTIONS (
  database 'signals_dataproducts',
  "table" 'hardware_inventory_tier0',
  kudu_table 'impala::signals_dataproducts.hardware_inventory_tier0',
  access 'kudu_scan'
);

CREATE FOREIGN TABLE hardware_inventory_tier1 (
  epoch_hour integer,
  ts_ns bigint,
  vendor text,
  sku text,
  vendor_name text,
  name text,
  kind text,
  source text,
  physical text,
  supply_w integer,
  rack_u integer,
  bays integer,
  cores text,
  cpus text,
  complete integer,
  hidden integer
) SERVER impala_kudu_srv OPTIONS (
  database 'signals_dataproducts',
  "table" 'hardware_inventory_tier1',
  access 'impala_sql'
);

CREATE FOREIGN TABLE hardware_inventory (
  epoch_hour integer,
  ts_ns bigint,
  vendor text,
  sku text,
  vendor_name text,
  name text,
  kind text,
  source text,
  physical text,
  supply_w integer,
  rack_u integer,
  bays integer,
  cores text,
  cpus text,
  complete integer,
  hidden integer
) SERVER impala_kudu_srv OPTIONS (
  database 'signals_dataproducts',
  "table" 'hardware_inventory',
  access 'impala_sql'
);

GRANT SELECT, INSERT ON hardware_inventory_tier0 TO zcfg;
GRANT SELECT ON hardware_inventory_tier1 TO zcfg;
GRANT SELECT ON hardware_inventory TO zcfg;
