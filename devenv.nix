{ pkgs, ... }:

{
  # Hardware peer shell. The lattice library and its runtime floor live in
  # pyproject.toml. uv sync installs them into .devenv/state/venv.
  # This shell does not start the engine process yet.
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

  enterShell = ''
    echo "signals-hardware: $(python --version) — signals-engine @ 09e234a (grpcio >=1.84, protobuf >=7.35.1,<8)"
    echo "  just test"
  '';

  enterTest = ''
    python -m pytest
  '';
}
