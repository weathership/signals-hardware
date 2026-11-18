{ pkgs, ... }:

{
  # Hardware peer shell. Libraries live in pyproject.toml. uv sync installs
  # them into .devenv/state/venv. `devenv up` serves the configuration page
  # and the lattice engine. The engine binds every interface and advertises
  # a LAN address, or the WARP CGNAT address when that is all the node has.
  packages = with pkgs; [
    curl
    gh
    git
    grpcurl
    just
    protobuf
  ];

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

  processes.engine = {
    exec = "python -m signals_hardware.engine";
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
    echo "signals-hardware: $(python --version) — engine :50951, config :9891, signals-engine @ 09e234a"
    echo "  devenv up -d    lattice join (LAN address, or WARP CGNAT if that is the only one)"
    echo "  just test"
  '';

  enterTest = ''
    python -m pytest
  '';
}
