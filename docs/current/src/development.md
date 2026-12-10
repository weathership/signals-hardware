# Development

The shell is devenv. Python dependencies are declared in
`pyproject.toml` and installed with uv into the devenv virtualenv.
Docs tooling is `mdbook`, `mdbook-d2`, `mdbook-katex`,
`mdbook-mermaid`, and `d2`.

```bash
just test
just config
just engine
just docs-build
just docs-serve
```

Pytest is `python -m pytest` from the devenv virtualenv. Prefer
`uv run` when a recipe needs a tool that is not already on the path.

## Facility tools

Ask attaches the facility tools in-process. The same tools are a stdio
MCP server, `python -m signals_hardware.facility_mcp`, for an ACP
client that keeps that process open. The server lists facilities,
looks up airports, creates a facility from an identifier that lookup
returned, and archives a live facility by its display name. The
airport list for a session stays in the server, so a later turn can
create from an identifier the lookup already returned. The create
tool does not accept coordinates. Archive keeps the row and writes a
placement. Facility tiles include only live rows, and those tiles are
not cached, so an archive leaves the zoom the map opens on. Ask
can also list the peers that are answering and call a capability or
an agent they advertise. The project name is the handle. The dial
address stays on the engine.

## This book

The book root is `docs/current/`. Configuration is `book.toml`.
Sources are `docs/current/src/`. Theme overrides are
`docs/current/theme/`. `mdbook build` writes HTML to
`docs/current/book/` and the D2 preprocessor writes SVGs to
`docs/current/src/d2/`. Both are generated and gitignored.

```bash
just docs-build
just docs-serve
just docs-clean
```

Scratch notes for a session go in `docs/scratch/YYYY-MM-DD/`, with a
filename that starts with the time as `HHMMSS_`. Archived chapters go
in `docs/archive/`. Neither directory is inside the book root, so the
build does not pick them up. Scratch is gitignored.

Diagrams are D2 fences. The theme opens a diagram in a new tab on
click. Math, when a chapter needs it, is MathJax via
`theme/mathjax.js`. The KaTeX and Mermaid preprocessors are installed
and left disabled. Those preprocessors do not parse cleanly with
the mdBook version this book uses.

GitHub Actions publishes the book on a push to `main` that touches
`docs/` or the workflow. The workflow builds `docs/current` and
deploys the HTML with GitHub Pages.
