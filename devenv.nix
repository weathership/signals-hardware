{ pkgs, ... }:

{
  # Hardware peer shell. Libraries live in pyproject.toml. uv sync installs
  # them into .devenv/state/venv. `devenv up` serves the configuration page
  # and the lattice engine. The engine binds every interface and advertises
  # a LAN address, or the WARP CGNAT address when that is all the node has.
  # :9891 and :50951 have no public name. Shares are read at zcfg.zndx.org.
  #
  # Postgres :5600 holds this peer's application data and is the server that
  # can load Signals impala_fdw for the warehouse. ElectricSQL PGlite cannot
  # load that PGXS .so. PGlite is reserved for a future CAI deployment.

  services.postgres = {
    enable = true;
    package = pkgs.postgresql_16;
    port = 5600;
    listen_addresses = "127.0.0.1";
    extensions = extensions: [ extensions.postgis ];
    initialDatabases = [
      {
        name = "signals_hardware";
        initialSQL = ''
          CREATE EXTENSION IF NOT EXISTS postgis;
        '';
      }
    ];
  };
  packages = with pkgs; [
    curl
    geoserver
    gh
    git
    grpcurl
    jdk
    just
    martin
    osm2pgsql
    osmium-tool
    pmtiles
    protobuf
    tilemaker
    tippecanoe
    valhalla
  ];

  # Shared Signals RustFS. The zcfg prefix is this project's namespace.
  # Credentials are not copied into AWS_ACCESS_KEY_ID.
  env.ZCFG_RUSTFS_ENDPOINT = "127.0.0.1:9010";
  env.ZCFG_RUSTFS_ACCESS_KEY = "rustfsadmin";
  env.ZCFG_RUSTFS_SECRET_KEY = "rustfsadmin";
  env.ZCFG_RUSTFS_BUCKET = "signals-dataproducts";
  env.ZCFG_RUSTFS_PREFIX = "zcfg";
  # Warehouse client. The FDW uses this realm file and the zcfg principal.
  env.KRB5_CONFIG = "/home/rch/local/src/wxs/signals/.devenv/kdc/krb5.conf";
  env.ZCFG_KRB_PRINCIPAL = "zcfg@DEV.VISTA.ZNDX.ORG";
  env.ZCFG_KRB_KEYTAB = "/home/rch/local/src/wxs/signals/.devenv/kdc/zcfg.keytab";

  languages.python = {
    enable = true;
    package = pkgs.python312;
    uv.enable = true;
    uv.sync.enable = true;
    uv.sync.extras = [ "dev" ];
    venv.enable = true;
  };

  # Configuration page :9891, lattice engine :50951. Ports match
  # signals_hardware.engine.ENGINE_PORT and signals_hardware.app.HTTP_PORT.
  # :9893 is a static site on this lab host, so the page takes :9891.
  processes.hardware = {
    exec = "python -m signals_hardware.app";
    env.HARDWARE_DATABASE_URL = "postgresql://127.0.0.1:5600/signals_hardware";
    restart.on = "on_failure";
    ready = {
      http.get = {
        host = "127.0.0.1";
        port = 9891;
        path = "/health";
      };
      initial_delay = 1;
      period = 1;
      probe_timeout = 2;
      failure_threshold = 15;
      timeout = 30;
    };
  };

  # GIS. PostGIS stays the devenv Postgres on :5600. Valhalla answers
  # drive time. GeoServer publishes stored polygons. Martin serves vector
  # tiles of geometry columns. The basemap is a complete tile set; full
  # resolution is the interior-mountain focus in signals_hardware.gis.
  processes.valhalla = {
    exec = "bash scripts/gis_valhalla.sh";
    restart.on = "on_failure";
    ready = {
      http.get = {
        host = "127.0.0.1";
        port = 8002;
        path = "/status";
      };
      initial_delay = 1;
      period = 1;
      probe_timeout = 2;
      failure_threshold = 20;
      timeout = 30;
    };
  };

  processes.geoserver = {
    exec = "bash scripts/gis_geoserver.sh";
    restart.on = "on_failure";
    ready = {
      http.get = {
        host = "127.0.0.1";
        port = 8600;
        path = "/geoserver/web/";
      };
      initial_delay = 5;
      period = 3;
      probe_timeout = 3;
      failure_threshold = 40;
      timeout = 180;
    };
  };

  processes.martin = {
    exec = "bash scripts/gis_martin.sh";
    env.HARDWARE_DATABASE_URL = "postgresql://127.0.0.1:5600/signals_hardware";
    restart.on = "on_failure";
    ready = {
      http.get = {
        host = "127.0.0.1";
        port = 3700;
        path = "/catalog";
      };
      initial_delay = 1;
      period = 1;
      probe_timeout = 2;
      failure_threshold = 20;
      timeout = 30;
    };
  };

  processes.engine = {
    exec = "python -m signals_hardware.engine";
    env.HARDWARE_DATABASE_URL = "postgresql://127.0.0.1:5600/signals_hardware";
    after = [ "devenv:processes:hardware" ];
    restart.on = "on_failure";
    ready = {
      exec = "grpcurl -plaintext -max-time 2 127.0.0.1:50951 zndx.engine.v1.Engine/Status";
      initial_delay = 1;
      period = 2;
      probe_timeout = 3;
      failure_threshold = 15;
      timeout = 45;
    };
  };

  enterShell = ''
    echo "signals-hardware: $(python --version) — engine :50951, config :9891 (LAN and Warp), shares at zcfg.zndx.org"
    echo "  devenv up -d"
    echo "  secretspec run -- python -m signals_hardware.publish"
    echo "  just test"
  '';

  enterTest = ''
    python -m pytest
  '';
}
