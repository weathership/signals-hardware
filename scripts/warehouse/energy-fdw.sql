-- zcfg energy readings on signals-hardware Postgres.
-- Placeholders: __FDW_SO__ __KEYTAB__ __HS2_HOST__ __KUDU_MASTERS__ __PRINCIPAL__
-- The Kudu table is signals_dataproducts.zcfg_energy_tier0.
-- Iceberg zcfg_energy_tier1 is registered in the Signals catalog at
-- s3a://signals-dataproducts/zcfg/iceberg/zcfg_energy_tier1. Impala cannot
-- write that settle table yet, so this client reads and writes tier0 only.

DROP FOREIGN TABLE IF EXISTS zcfg_energy_tier0 CASCADE;
DROP USER MAPPING IF EXISTS FOR CURRENT_USER SERVER impala_kudu_srv;
DROP SERVER IF EXISTS impala_kudu_srv CASCADE;
DROP FOREIGN DATA WRAPPER IF EXISTS impala_fdw CASCADE;
DROP FUNCTION IF EXISTS impala_fdw_exec(text, text) CASCADE;
DROP FUNCTION IF EXISTS impala_fdw_validator(text[], oid) CASCADE;
DROP FUNCTION IF EXISTS impala_fdw_handler() CASCADE;

CREATE FUNCTION impala_fdw_handler()
RETURNS fdw_handler
AS '__FDW_SO__'
LANGUAGE C STRICT;

CREATE FUNCTION impala_fdw_validator(text[], oid)
RETURNS void
AS '__FDW_SO__'
LANGUAGE C STRICT;

CREATE FOREIGN DATA WRAPPER impala_fdw
  HANDLER impala_fdw_handler
  VALIDATOR impala_fdw_validator;

CREATE FUNCTION impala_fdw_exec(server_name text, sql text)
RETURNS text
AS '__FDW_SO__'
LANGUAGE C STRICT;

CREATE SERVER impala_kudu_srv
  FOREIGN DATA WRAPPER impala_fdw
  OPTIONS (
    host '__HS2_HOST__',
    port '21050',
    auth 'kerberos',
    kudu_masters '__KUDU_MASTERS__',
    default_access 'auto'
  );

CREATE USER MAPPING FOR CURRENT_USER SERVER impala_kudu_srv
  OPTIONS (
    principal '__PRINCIPAL__',
    keytab '__KEYTAB__'
  );

DO $$
BEGIN
  CREATE ROLE zcfg LOGIN;
EXCEPTION
  WHEN duplicate_object THEN NULL;
END
$$;

GRANT CONNECT ON DATABASE signals_hardware TO zcfg;
GRANT USAGE ON FOREIGN SERVER impala_kudu_srv TO zcfg;

DROP USER MAPPING IF EXISTS FOR zcfg SERVER impala_kudu_srv;
CREATE USER MAPPING FOR zcfg SERVER impala_kudu_srv
  OPTIONS (
    principal '__PRINCIPAL__',
    keytab '__KEYTAB__'
  );

CREATE FOREIGN TABLE zcfg_energy_tier0 (
  epoch_hour integer,
  ts_ns bigint,
  site text,
  kind text,
  utility text,
  market text,
  amount double precision,
  unit text,
  source_url text,
  detail text
) SERVER impala_kudu_srv OPTIONS (
  database 'signals_dataproducts',
  "table" 'zcfg_energy_tier0',
  kudu_table 'impala::signals_dataproducts.zcfg_energy_tier0',
  access 'kudu_scan'
);

CREATE SCHEMA IF NOT EXISTS warehouse;

-- Projection only. kudu_scan does not evaluate a local WHERE, so the
-- sustainable-region ranking stays in catalog.energy.route. A null amount
-- is not zero.
CREATE OR REPLACE VIEW warehouse.v_zcfg_energy AS
SELECT
  site,
  kind,
  utility,
  market,
  amount,
  unit,
  source_url,
  detail,
  to_timestamp(ts_ns / 1000000000.0) AT TIME ZONE 'UTC' AS observed_at
FROM zcfg_energy_tier0;

DROP VIEW IF EXISTS warehouse.v_zcfg_energy_route;

GRANT SELECT, INSERT ON zcfg_energy_tier0 TO zcfg;
GRANT USAGE ON SCHEMA warehouse TO zcfg;
GRANT SELECT ON warehouse.v_zcfg_energy TO zcfg;
