"""Keiretsu chrome shared with the Gaius cognition page.

The layout is the cognition surface: a sticky header, a left rail, and
panels on the kumo ramp. Elevation is lightness. Brand stays on the link
and the focus ring.
"""

from __future__ import annotations

_CSS = """
[data-theme="keiretsu"] {
  color-scheme: dark;
  --color-kumo-canvas: #090b0e;
  --color-kumo-base: #101418;
  --color-kumo-elevated: #191d22;
  --color-kumo-recessed: #21272d;
  --color-kumo-line: #30363c;
  --color-kumo-brand: #96a2fc;
  --text-color-kumo-default: #d4d8dd;
  --text-color-kumo-strong: #e5e8ec;
  --text-color-kumo-subtle: #9fa5ac;
  --text-color-kumo-link: #96a2fc;
  --chrome-text: #e5e8ec;
  --chrome-dim: #9fa5ac;
  --chrome-fill: #21272d;
  --chrome-bg: #101418;
  --chrome-line: #30363c;
}
* { box-sizing: border-box; }
html, body {
  margin: 0; min-height: 100%;
  font-family: system-ui, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  background: var(--color-kumo-canvas);
  color: var(--text-color-kumo-default);
  line-height: 1.45;
}
a { color: var(--text-color-kumo-link); text-decoration: none; }
a:hover { text-decoration: underline; }
.atelier-chrome {
  position: sticky; top: 0; z-index: 50;
  display: flex; align-items: center; gap: 16px;
  padding: 0 clamp(12px, 2vw, 24px); height: 56px;
  background: var(--chrome-bg);
  border-bottom: 1px solid var(--chrome-line);
  color: var(--chrome-text);
}
.atelier-chrome a { color: var(--chrome-dim); text-decoration: none; }
.atelier-chrome a:hover { color: var(--chrome-text); text-decoration: none; }
.brand { display: flex; align-items: center; gap: 10px; color: var(--chrome-text); font-weight: 600; font-size: 18px; letter-spacing: 0.5px; }
.brand-mark { width: 18px; height: 18px; border-radius: 3px; background: var(--color-kumo-brand); display: block; }
.nav { display: flex; gap: 4px; margin-left: 8px; flex: 1; }
.nav a { padding: 4px 12px; border-radius: 4px; font-size: 14px; }
.nav a.active, .nav a:hover { color: var(--chrome-text); background: var(--chrome-fill); }
body:has(.cog-page) .shell-main {
  max-width: none; margin: 0; padding: 0;
  height: calc(100vh - 56px); display: flex; flex-direction: column; overflow: hidden;
}
.cog-page { display: flex; flex: 1; min-height: 0; background: var(--color-kumo-canvas); }
.cog-rail {
  width: 280px; flex-shrink: 0;
  border-right: 1px solid var(--color-kumo-line);
  background: var(--color-kumo-base);
  display: flex; flex-direction: column; min-height: 0;
}
.cog-rail-head { padding: 0.75rem 0.85rem 0.55rem; border-bottom: 1px solid var(--color-kumo-line); }
.cog-kicker { font-size: 0.68rem; letter-spacing: 0.06em; font-weight: 650; color: var(--text-color-kumo-subtle); }
.cog-rail-list { list-style: none; margin: 0; padding: 0.35rem 0; overflow: auto; flex: 1; }
.cog-rail-item { padding: 0.45rem 0.85rem; border-left: 2px solid transparent; }
.cog-rail-item:hover { background: var(--color-kumo-elevated); }
.cog-rail-title { font-size: 0.82rem; color: var(--text-color-kumo-strong); }
.cog-rail-meta { display: flex; justify-content: space-between; gap: 0.5rem; font-size: 0.68rem; margin-top: 0.15rem; color: var(--text-color-kumo-subtle); }
.cog-rail-empty { padding: 0.85rem; font-size: 0.82rem; color: var(--text-color-kumo-subtle); }
.cog-rail-foot { margin-top: auto; padding: 0.45rem 0.85rem; border-top: 1px solid var(--color-kumo-line); font-size: 0.68rem; color: var(--text-color-kumo-subtle); }
.cog-main { flex: 1; min-width: 0; overflow: auto; padding: 0.85rem 1rem 1.5rem; }
.cog-toolbar { display: flex; align-items: flex-end; gap: 0.65rem; flex-wrap: wrap; margin-bottom: 0.75rem; }
.cog-toolbar label { font-size: 0.78rem; color: var(--text-color-kumo-subtle); display: flex; flex-direction: column; gap: 0.25rem; }
.cog-toolbar input, .field input {
  background: var(--color-kumo-recessed); color: var(--text-color-kumo-strong);
  border: 1px solid var(--color-kumo-line); border-radius: 6px; padding: 0.35rem 0.5rem; font: inherit; font-size: 0.85rem;
}
.btn, button {
  background: var(--color-kumo-recessed); color: var(--text-color-kumo-strong);
  border: 1px solid var(--color-kumo-line); border-radius: 6px;
  padding: 0.4rem 0.75rem; cursor: pointer; font: inherit; font-size: 13px;
}
button:hover { border-color: var(--color-kumo-brand); }
.cog-error {
  background: var(--color-kumo-elevated); border: 1px solid var(--color-kumo-line);
  color: #d99d54; padding: 0.65rem 0.8rem; border-radius: 8px; margin-bottom: 0.75rem; font-size: 0.82rem;
}
.cog-stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.65rem; margin-bottom: 0.85rem; }
.landing-stat { background: var(--color-kumo-elevated); border: 1px solid var(--color-kumo-line); border-radius: 10px; padding: 0.85rem 1rem; }
.landing-stat-label { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-color-kumo-subtle); margin-bottom: 0.35rem; }
.landing-stat-value { font-size: 1.45rem; font-weight: 600; color: var(--text-color-kumo-strong); font-variant-numeric: tabular-nums; }
.cog-panel { background: var(--color-kumo-elevated); border: 1px solid var(--color-kumo-line); border-radius: 10px; padding: 0.75rem 0.9rem 0.95rem; margin-bottom: 0.75rem; }
.cog-panel-head { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 0.55rem; gap: 0.75rem; }
.cog-panel-head h2, .cog-panel-head h3 { margin: 0; font-size: 0.95rem; color: var(--text-color-kumo-strong); }
.muted { color: var(--text-color-kumo-subtle); }
.mono { font-family: ui-monospace, "SF Mono", monospace; }
table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
th, td { text-align: left; padding: 0.45rem 0.4rem; border-bottom: 1px solid var(--color-kumo-line); }
th { font-size: 0.72rem; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-color-kumo-subtle); font-weight: 650; }
fieldset { border: 1px solid var(--color-kumo-line); border-radius: 8px; margin: 0.5rem 0; padding: 0.6rem 0.8rem; }
legend { color: var(--text-color-kumo-subtle); font-size: 0.72rem; letter-spacing: 0.04em; text-transform: uppercase; }
label { display: block; margin: 0.35rem 0; }
.card { background: var(--color-kumo-base); border: 1px solid var(--color-kumo-line); border-radius: 8px; padding: 0.75rem 0.9rem; margin: 0.5rem 0; }
.card h2 { margin: 0 0 0.4rem; font-size: 0.95rem; }
pre.card { overflow: auto; font-size: 0.78rem; }
.chrome-right { margin-left: auto; display: flex; align-items: center; }
.chrome-icon {
  display: flex; align-items: center; justify-content: center;
  width: 30px; height: 30px; border-radius: 6px;
  border: 1px solid var(--color-kumo-line); color: var(--chrome-dim);
}
.chrome-icon:hover, .chrome-icon.active { color: var(--chrome-text); background: var(--chrome-fill); text-decoration: none; }
.keep-page { padding: 1rem clamp(12px, 2vw, 24px) 2.5rem; }
.keep-mosaic { column-width: 260px; column-gap: 0.75rem; }
.keep-card {
  break-inside: avoid; margin: 0 0 0.75rem;
  background: var(--color-kumo-elevated);
  border: 1px solid var(--color-kumo-line);
  border-radius: 12px; padding: 0.85rem 1rem 1rem;
}
.keep-card h2 { margin: 0.2rem 0 0.4rem; font-size: 1.02rem; font-weight: 600; color: var(--text-color-kumo-strong); }
.keep-kicker { font-size: 0.68rem; letter-spacing: 0.06em; font-weight: 650; text-transform: uppercase; color: var(--text-color-kumo-subtle); }
.keep-card p { margin: 0; font-size: 0.88rem; }
.settings-page { max-width: 880px; margin: 0 auto; padding: 1.5rem clamp(12px, 2vw, 24px) 3rem; }
.settings-card {
  margin: 1.25rem 0; padding: 1.1rem 1.2rem;
  border: 1px solid var(--color-kumo-line); border-radius: 8px;
  background: var(--color-kumo-elevated);
}
.settings-row { display: grid; grid-template-columns: 1fr auto; gap: 0.75rem; align-items: start; margin: 0.75rem 0; }
.settings-error { color: #f28881; }
.saved-hint { color: #4ec491; }
@media (max-width: 720px) {
  .cog-page { flex-direction: column; }
  .cog-rail { width: 100%; max-height: 40vh; border-right: 0; border-bottom: 1px solid var(--color-kumo-line); }
  .cog-stats { grid-template-columns: repeat(2, 1fr); }
  body:has(.cog-page) .shell-main { height: auto; overflow: visible; }
}
"""


def document(*, title: str, active: str, body: str) -> str:
    """Full page. ``active`` is inventory, vendors, facilities, procurement, or configurations."""
    inv = "active" if active == "inventory" else ""
    ven = "active" if active == "vendors" else ""
    conf = "active" if active == "configurations" else ""
    fac = "active" if active == "facilities" else ""
    proc = "active" if active == "procurement" else ""
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="keiretsu" data-mode="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title} · Hardware</title>
  <style>{_CSS}</style>
</head>
<body>
  <header class="atelier-chrome">
    <a class="brand" href="/"><span class="brand-mark"></span><span class="brand-name">Hardware</span></a>
    <nav class="nav">
      <a href="/inventory" class="{inv}">Inventory</a>
      <a href="/vendors" class="{ven}">Vendors</a>
      <a href="/facilities" class="{fac}">Facilities</a>
      <a href="/procurement" class="{proc}">Procurement</a>
      <a href="/configurations" class="{conf}">Configurations</a>
    </nav>
    <div class="chrome-right">
      <a class="chrome-icon{ ' active' if active == 'settings' else '' }" href="/settings" aria-label="Settings" title="Settings">
        <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
          <path fill="currentColor" d="M19.4 13.5a7.7 7.7 0 0 0 .1-1.5 7.7 7.7 0 0 0-.1-1.5l2-1.6a.5.5 0 0 0 .1-.6l-1.9-3.3a.5.5 0 0 0-.6-.2l-2.4 1a7.3 7.3 0 0 0-2.6-1.5l-.4-2.5A.5.5 0 0 0 13.2 1h-3.8a.5.5 0 0 0-.5.4l-.4 2.5a7.3 7.3 0 0 0-2.6 1.5l-2.4-1a.5.5 0 0 0-.6.2L.9 7.9a.5.5 0 0 0 .1.6l2 1.6a7.7 7.7 0 0 0 0 3l-2 1.6a.5.5 0 0 0-.1.6l1.9 3.3a.5.5 0 0 0 .6.2l2.4-1a7.3 7.3 0 0 0 2.6 1.5l.4 2.5a.5.5 0 0 0 .5.4h3.8a.5.5 0 0 0 .5-.4l.4-2.5a7.3 7.3 0 0 0 2.6-1.5l2.4 1a.5.5 0 0 0 .6-.2l1.9-3.3a.5.5 0 0 0-.1-.6l-2-1.6zM11.3 15.5a3.5 3.5 0 1 1 0-7 3.5 3.5 0 0 1 0 7z"/>
        </svg>
      </a>
    </div>
  </header>
  <main class="shell-main">
    {body}
  </main>
</body>
</html>
"""
