"""Admin chrome. Controls and type are Kumo.

Subpages share one shell: a title, a one-line summary, an app row, and one
visible module. Tokens come from the Kumo stylesheet served at /kumo.css.
"""

from __future__ import annotations

_CSS = """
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
  background: var(--color-kumo-base);
  border-bottom: 1px solid var(--color-kumo-line);
  color: var(--text-color-kumo-strong);
}
.atelier-chrome a { color: var(--text-color-kumo-subtle); text-decoration: none; }
.atelier-chrome a:hover { color: var(--text-color-kumo-strong); text-decoration: none; }
.brand { display: flex; align-items: center; gap: 10px; color: var(--text-color-kumo-strong); font-weight: 600; font-size: 18px; letter-spacing: 0.5px; }
.brand-mark { width: 18px; height: 18px; border-radius: 3px; background: var(--color-kumo-brand); display: block; }
.nav { display: flex; gap: 4px; margin-left: 8px; flex: 1; }
.nav a { padding: 4px 12px; border-radius: 4px; font-size: 14px; }
.nav a.active, .nav a:hover { color: var(--text-color-kumo-strong); background: var(--color-kumo-fill); }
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
.cog-toolbar > .grid { min-width: 9rem; flex: 1; }
.cog-error {
  background: var(--color-kumo-elevated); border: 1px solid var(--color-kumo-line);
  color: var(--text-color-kumo-danger); padding: 0.65rem 0.8rem; border-radius: 8px; margin-bottom: 0.75rem; font-size: 0.82rem;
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
.app-page { padding: 1.25rem clamp(12px, 2vw, 24px) 2.5rem; display: flex; flex-direction: column; gap: 1rem; }
.app-row { display: flex; flex-wrap: wrap; gap: 0.5rem; margin: 0; }
.app-row label {
  display: inline-flex; align-items: center; gap: 0.45rem;
  margin: 0; padding: 0.45rem 0.8rem; border-radius: 8px;
  background: var(--color-kumo-base); border: 1px solid var(--color-kumo-line);
  color: var(--text-color-kumo-default); cursor: pointer;
}
.app-row input { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
.app-row .count { color: var(--text-color-kumo-subtle); font-variant-numeric: tabular-nums; }
.app-module { display: none; }
.app-module header { margin: 0 0 0.75rem; }
.app-module h2 { margin: 0; font-size: 1.25rem; font-weight: 600; color: var(--text-color-kumo-strong); }
.app-module header p { margin: 0.2rem 0 0; color: var(--text-color-kumo-subtle); }
.app-module form { max-width: 42rem; }
.app-module form + form { margin-top: 1rem; }
.kumo-choices { min-inline-size: 0; }
label.kumo-card:has(input:checked) {
  background: var(--color-kumo-tint);
  border-color: var(--color-kumo-interact);
}
label:has(input:disabled) { cursor: not-allowed; opacity: 0.5; }
label:has(input[type="radio"]:checked) > .kumo-dot {
  background: var(--color-kumo-contrast);
  box-shadow: inset 0 0 0 3px var(--color-kumo-base), 0 0 0 1px var(--color-kumo-contrast);
}
label:has(input[type="checkbox"]:checked) > .kumo-box {
  background: var(--color-kumo-contrast);
  box-shadow: 0 0 0 1px var(--color-kumo-contrast);
}
label:has(input[type="checkbox"]:checked) > .kumo-box::after {
  content: "";
  width: 0.45rem; height: 0.22rem;
  border-left: 2px solid var(--text-color-kumo-inverse);
  border-bottom: 2px solid var(--text-color-kumo-inverse);
  transform: rotate(-45deg) translateY(-1px);
}
label:has(input:focus-visible) > .kumo-dot,
label:has(input:focus-visible) > .kumo-box { outline: 2px solid var(--color-kumo-brand); outline-offset: 2px; }
.kumo-segment { min-height: 2.125rem; }
.kumo-segmented label.kumo-segment:has(input:checked) {
  color: var(--text-color-kumo-inverse);
  background: var(--color-kumo-contrast);
}
.kumo-switch { width: 2.25rem; height: 1.125rem; border-radius: 5px; flex: none; }
.kumo-switch-thumb {
  top: 0; bottom: 0; left: 0; width: 1.125rem; border-radius: 5px;
  box-shadow: 0 0 1px 0.5px var(--color-kumo-shadow-edge), 0 1px 2px var(--color-kumo-shadow-drop);
}
.sign-in-control { position: relative; display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.kumo-switch-label { display: inline-flex; align-items: center; gap: 0.5rem; cursor: pointer; }
.kumo-switch-hit {
  position: absolute; left: 0; top: 0; z-index: 1;
  width: 2.25rem; height: 1.125rem; margin: 0; padding: 0;
  opacity: 0; cursor: pointer;
}
input.kumo-switch-hit:checked + .kumo-switch-label > .kumo-switch {
  background: var(--color-kumo-brand);
  box-shadow: 0 0 0 1px var(--color-kumo-brand);
}
input.kumo-switch-hit:checked + .kumo-switch-label > .kumo-switch > .kumo-switch-thumb { left: 1.125rem; }
#sign-in-status { margin: 0; color: var(--text-color-kumo-subtle); }
label.kumo-tab:has(input:checked) {
  color: var(--text-color-kumo-default);
  background: var(--color-kumo-base);
  box-shadow: 0 0 0 1px var(--color-kumo-line);
}
.auth-panel { display: none; }
form:has(input[name="provider"][value="github"]:checked) .auth-panel[data-provider="github"],
form:has(input[name="provider"][value="fusionauth"]:checked) .auth-panel[data-provider="fusionauth"] {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}
.auth-steps {
  margin: 0; padding-left: 1.25rem;
  display: flex; flex-direction: column; gap: 0.75rem;
  color: var(--text-color-kumo-default);
}
.auth-steps li { line-height: 1.45; }
.auth-steps .mono { color: var(--text-color-kumo-strong); }
.card { background: var(--color-kumo-base); border: 1px solid var(--color-kumo-line); border-radius: 8px; padding: 0.75rem 0.9rem; margin: 0.5rem 0; }
.card h2 { margin: 0 0 0.4rem; font-size: 0.95rem; }
pre.card { overflow: auto; font-size: 0.78rem; }
.chrome-right { margin-left: auto; display: flex; align-items: center; gap: 0.35rem; }
.ask-panel {
  position: fixed; z-index: 40; top: 3.2rem; right: 0.75rem; bottom: 0.75rem;
  width: min(24rem, calc(100vw - 1.5rem));
  display: flex; flex-direction: column;
  background: var(--color-kumo-base);
  border: 1px solid var(--color-kumo-line);
  border-radius: 12px;
  box-shadow: 0 8px 28px rgba(0, 0, 0, 0.18);
}
.ask-panel[hidden] { display: none; }
.ask-head, .waffle-head { display: flex; align-items: center; gap: 0.5rem; padding: 0.7rem 0.8rem; border-bottom: 1px solid var(--color-kumo-line); }
.ask-head h2, .waffle-head span { margin: 0; font-size: 0.95rem; flex: 1; }
.ask-context, .waffle-empty { margin: 0; color: var(--text-color-kumo-subtle); font-size: 0.78rem; }
.ask-log { flex: 1; overflow: auto; padding: 0.75rem; display: flex; flex-direction: column; gap: 0.55rem; }
.ask-turn { margin: 0; white-space: pre-wrap; }
.ask-turn.user { color: var(--text-color-kumo-strong); }
.ask-compose { display: flex; gap: 0.4rem; padding: 0.65rem; border-top: 1px solid var(--color-kumo-line); }
.ask-compose textarea { flex: 1; resize: vertical; min-height: 2.6rem; }
.waffle-rail {
  position: fixed; z-index: 40; top: 3.2rem; right: 0.75rem; width: min(18rem, calc(100vw - 1.5rem));
  background: var(--color-kumo-base); border: 1px solid var(--color-kumo-line); border-radius: 12px;
  box-shadow: 0 8px 28px rgba(0, 0, 0, 0.18);
}
.waffle-rail[hidden] { display: none; }
.waffle-list { list-style: none; margin: 0; padding: 0.35rem 0 0.6rem; }
.waffle-list a { display: block; padding: 0.45rem 0.85rem; color: inherit; text-decoration: none; }
.waffle-list a:hover { background: var(--color-kumo-elevated); }
.waffle-empty { padding: 0.35rem 0.85rem 0.75rem; }
.details-panel { right: 0.75rem; }
.details-list { list-style: none; margin: 0; padding: 0.35rem 0; overflow: auto; flex: 1; }
.details-item { padding: 0.55rem 0.85rem; border-left: 2px solid transparent; }
.details-item:hover { background: var(--color-kumo-elevated); }
.details-title { font-size: 0.82rem; color: var(--text-color-kumo-strong); }
.details-meta { display: flex; justify-content: space-between; gap: 0.5rem; margin-top: 0.15rem; font-size: 0.68rem; color: var(--text-color-kumo-subtle); }
.details-kind { letter-spacing: 0.04em; color: var(--color-kumo-success); }
.details-summary { margin: 0.25rem 0 0; font-size: 0.78rem; color: var(--text-color-kumo-default); }
.details-empty { padding: 0.85rem; margin: 0; color: var(--text-color-kumo-subtle); font-size: 0.82rem; }
.chrome-icon {
  display: flex; align-items: center; justify-content: center;
  width: 30px; height: 30px; border-radius: 6px;
  border: 1px solid var(--color-kumo-line); color: var(--text-color-kumo-subtle);
}
.chrome-icon:hover, .chrome-icon.active { color: var(--text-color-kumo-strong); background: var(--color-kumo-fill); text-decoration: none; }
button.chrome-icon { font: inherit; background: transparent; padding: 0; cursor: pointer; }
.icon-sun, .icon-moon { display: none; }
html[data-mode="dark"] .icon-sun,
html:not([data-mode="light"]) .icon-sun { display: block; }
html[data-mode="light"] .icon-moon { display: block; }
.keep-page { padding: 1rem clamp(12px, 2vw, 24px) 2.5rem; }
.admin-map-wrap {
  position: relative;
  height: 52vh;
  min-height: 340px;
  margin: 0 0 1rem;
  border: 1px solid var(--color-kumo-line);
  border-radius: 12px;
  overflow: hidden;
  background: #38435C;
}
#admin-map { width: 100%; height: 100%; }
.map-credit {
  position: absolute;
  z-index: 2;
  right: 0.6rem;
  bottom: 0.55rem;
  margin: 0;
  padding: 0.25rem 0.5rem;
  background: rgba(22, 28, 54, 0.82);
  color: hsl(195, 25%, 76%);
  border-radius: 6px;
}
#drive-time {
  position: absolute;
  z-index: 3;
  left: 0.75rem;
  bottom: 0.7rem;
  width: min(20rem, calc(100% - 1.5rem));
  margin: 0;
  padding: 0.7rem 0.85rem 0.55rem;
  background: var(--color-kumo-base);
  border-radius: 8px;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.18), 0 0 0 1px var(--color-kumo-line);
}
@media (max-width: 720px) {
  #drive-time { bottom: 2.6rem; }
}
.kumo-range {
  -webkit-appearance: none;
  appearance: none;
  display: block;
  width: 100%;
  height: 32px;
  margin: 0.35rem 0 0.15rem;
  border: 0;
  border-radius: 8px;
  background:
    linear-gradient(var(--color-kumo-overlay), var(--color-kumo-overlay)) left / var(--drive, 0%) 100% no-repeat,
    var(--color-kumo-recessed);
  box-shadow: inset 0 0 0 1px var(--color-kumo-line);
  cursor: grab;
}
.kumo-range:focus-visible {
  outline: 2px solid var(--color-kumo-brand);
  outline-offset: 2px;
}
.kumo-range::-webkit-slider-runnable-track {
  height: 32px;
  background: transparent;
  border: 0;
}
.kumo-range::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 16px;
  height: 26px;
  margin-top: 3px;
  border: 0;
  border-radius: 6px;
  background: var(--color-kumo-base);
  box-shadow: inset 0 0 0 1px var(--color-kumo-line), 0 1px 2px rgba(0, 0, 0, 0.18);
  cursor: grab;
}
.kumo-range::-moz-range-track {
  height: 32px;
  background: transparent;
  border: 0;
}
.kumo-range::-moz-range-thumb {
  width: 16px;
  height: 26px;
  border: 0;
  border-radius: 6px;
  background: var(--color-kumo-base);
  box-shadow: inset 0 0 0 1px var(--color-kumo-line);
  cursor: grab;
}
.reach-block { margin: 0 0 1.25rem; }
.reach-block h2 { margin: 0 0 0.65rem; }
.facility-toggles { display: flex; flex-wrap: wrap; gap: 0.75rem 1.25rem; }
.industry-status { margin: 0 0 0.75rem; color: var(--text-color-kumo-subtle); }
.industry-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 0.75rem;
}
.industry-card {
  background: var(--color-kumo-elevated);
  border: 1px solid var(--color-kumo-line);
  border-radius: 12px;
  padding: 0.85rem 1rem 1rem;
}
.industry-card h3 { margin: 0 0 0.35rem; font-size: 1rem; }
.industry-card p { margin: 0.15rem 0; }
.industry-product { font-weight: 600; }
.industry-what, .industry-meta, .industry-within { color: var(--text-color-kumo-subtle); }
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
.settings-page { max-width: 880px; margin: 0 auto; padding: 1.5rem clamp(12px, 2vw, 24px) 3rem; display: flex; flex-direction: column; gap: 1.25rem; }
.settings-row { display: grid; grid-template-columns: 1fr auto; gap: 0.75rem; align-items: start; margin: 0.75rem 0; }
@media (max-width: 720px) {
  .cog-page { flex-direction: column; }
  .cog-rail { width: 100%; max-height: 40vh; border-right: 0; border-bottom: 1px solid var(--color-kumo-line); }
  .cog-stats { grid-template-columns: repeat(2, 1fr); }
  body:has(.cog-page) .shell-main { height: auto; overflow: visible; }
}
"""


_APPEARANCE_BOOT = """<script>
(function () {
  var mode = "dark", light = "positron", dark = "fiord";
  try {
    var savedMode = localStorage.getItem("hardware-mode");
    if (savedMode === "light" || savedMode === "dark") mode = savedMode;
    var savedLight = localStorage.getItem("hardware-style-light");
    if (savedLight === "positron") light = savedLight;
    var savedDark = localStorage.getItem("hardware-style-dark");
    if (savedDark === "fiord" || savedDark === "dark-matter") dark = savedDark;
  } catch (e) {}
  document.documentElement.setAttribute("data-mode", mode);
  window.hardwareAppearance = {mode: mode, light: light, dark: dark};
})();
</script>"""

_APPEARANCE = """<script>
(function () {
  var state = window.hardwareAppearance || {mode: "dark", light: "positron", dark: "fiord"};
  function write() {
    try {
      localStorage.setItem("hardware-mode", state.mode);
      localStorage.setItem("hardware-style-light", state.light);
      localStorage.setItem("hardware-style-dark", state.dark);
    } catch (e) {}
  }
  function apply() {
    document.documentElement.setAttribute("data-mode", state.mode);
    window.hardwareAppearance = state;
    var btn = document.getElementById("mode-toggle");
    if (btn) {
      var label = state.mode === "light" ? "Switch to dark" : "Switch to light";
      btn.title = label;
      btn.setAttribute("aria-label", label);
    }
    document.querySelectorAll('input[name="style_light"]').forEach(function (input) {
      input.checked = input.value === state.light;
    });
    document.querySelectorAll('input[name="style_dark"]').forEach(function (input) {
      input.checked = input.value === state.dark;
    });
    document.dispatchEvent(new CustomEvent("hardware-appearance"));
  }
  apply();
  var btn = document.getElementById("mode-toggle");
  if (btn) btn.addEventListener("click", function () {
    state.mode = state.mode === "light" ? "dark" : "light";
    write();
    apply();
  });
  document.querySelectorAll('input[name="style_light"], input[name="style_dark"]').forEach(function (input) {
    input.addEventListener("change", function () {
      if (!input.checked) return;
      if (input.name === "style_light") state.light = input.value;
      else state.dark = input.value;
      write();
      apply();
    });
  });
})();
</script>"""


def app_page_body(
    *,
    kicker: str,
    summary: str,
    apps: list[tuple],
    notice: str = "",
    banner: str = "",
    selected: str = "",
) -> str:
    """One title, one app row, one visible module.

    Each app is ``(id, label, description, body)`` or
    ``(id, label, count, description, body)``. ``selected`` checks that app.
    The first app is checked when ``selected`` is empty or unknown.
    """
    from html import escape

    from signals_hardware.kumo import text

    keys = [app[0] for app in apps]
    chosen = selected if selected in keys else (keys[0] if keys else "")
    labels = []
    modules = []
    rules = []
    for app in apps:
        if len(app) == 5:
            key, label, count, description, content = app
        else:
            key, label, description, content = app
            count = None
        checked = " checked" if key == chosen else ""
        count_html = f" <span class='count'>{int(count)}</span>" if count is not None else ""
        labels.append(
            f'<label data-app="{escape(key)}">'
            f'<input class="sr-only" type="radio" name="app" value="{escape(key)}"{checked}>'
            f"{escape(label)}{count_html}</label>"
        )
        modules.append(
            f'<section class="app-module" id="{escape(key)}" data-app="{escape(key)}">'
            "<header>"
            f"<h2>{escape(label)}</h2>"
            f"<p>{escape(description)}</p>"
            "</header>"
            f"{content}</section>"
        )
        css_key = str(key).replace("\\", "\\\\").replace('"', '\\"')
        rules.append(
            f'.app-page:has(.app-row input[value="{css_key}"]:checked) section[data-app="{css_key}"] {{ display: block; }}'
            f'.app-page:has(.app-row input[value="{css_key}"]:checked) label[data-app="{css_key}"] '
            "{ background: var(--color-kumo-tint); border-color: var(--color-kumo-interact); color: var(--text-color-kumo-strong); }"
        )
    note = text(notice, variant="error") if notice else ""
    style = f"<style>{''.join(rules)}</style>" if rules else ""
    return f"""
<div class="app-page">
  {style}
  {text(kicker, variant="title")}
  {text(summary, variant="secondary")}
  {banner}
  {note}
  <nav class="app-row" aria-label="{escape(kicker)}">{''.join(labels)}</nav>
  {''.join(modules)}
</div>
"""


_ASK = """<script>
(function () {
  var session = "";
  var busy = false;
  function $(id) { return document.getElementById(id); }
  function setAsk(on) {
    var panel = $("ask-panel");
    var btn = $("ask-toggle");
    if (!panel) return;
    panel.hidden = !on;
    if (btn) { btn.classList.toggle("active", on); btn.setAttribute("aria-pressed", on ? "true" : "false"); }
    var ctx = $("ask-context");
    if (ctx) ctx.textContent = "Looking at " + location.pathname;
    if (on) {
      var waffle = $("waffle-rail");
      if (waffle) waffle.hidden = true;
      var details = $("details-panel");
      if (details) details.hidden = true;
    }
    if (on && $("ask-input")) $("ask-input").focus();
  }
  function line(role, text) {
    var node = document.createElement("p");
    node.className = "ask-turn " + role;
    node.textContent = text;
    $("ask-log").appendChild(node);
    node.scrollIntoView();
  }
  var askBtn = $("ask-toggle");
  if (askBtn) askBtn.addEventListener("click", function () { setAsk($("ask-panel").hidden); });
  var closeAsk = $("ask-close");
  if (closeAsk) closeAsk.addEventListener("click", function () { setAsk(false); });
  var newer = $("ask-new");
  if (newer) newer.addEventListener("click", function () {
    session = "";
    var log = $("ask-log");
    if (log) log.replaceChildren();
  });
  var form = $("ask-form");
  if (form) form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (busy) return;
    var input = $("ask-input");
    var text = (input.value || "").trim();
    if (!text) return;
    if (!session) session = Math.random().toString(16).slice(2) + Date.now().toString(16);
    input.value = "";
    line("user", text);
    busy = true;
    var body = "session=" + encodeURIComponent(session) + "&page=" + encodeURIComponent(location.pathname) + "&text=" + encodeURIComponent(text);
    fetch("/agent/turn", {method: "POST", headers: {"content-type": "application/x-www-form-urlencoded"}, body: body})
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (payload) {
        line("assistant", payload && payload.text ? payload.text : "The engine did not answer.");
        if (payload && payload.created && window.hardwareAddFacility) window.hardwareAddFacility(payload.created);
      })
      .catch(function () { line("assistant", "The engine did not answer."); })
      .then(function () { busy = false; });
  });
  function setWaffle(on) {
    var rail = $("waffle-rail");
    var btn = $("waffle-toggle");
    if (!rail) return;
    rail.hidden = !on;
    if (btn) { btn.classList.toggle("active", on); btn.setAttribute("aria-pressed", on ? "true" : "false"); }
    if (!on) return;
    setAsk(false);
    var detailsOff = $("details-panel");
    if (detailsOff) detailsOff.hidden = true;
    fetch("/federation").then(function (res) { return res.ok ? res.json() : {apps: []}; }).then(function (payload) {
      var list = $("waffle-list");
      var empty = $("waffle-empty");
      list.replaceChildren();
      var apps = payload && payload.apps || [];
      empty.hidden = apps.length > 0;
      apps.forEach(function (app) {
        var item = document.createElement("li");
        var link = document.createElement("a");
        link.href = app.url;
        link.target = "_blank";
        link.rel = "noopener";
        link.textContent = app.name || app.url;
        item.appendChild(link);
        list.appendChild(item);
      });
    }).catch(function () { $("waffle-empty").hidden = false; });
  }
  var waffleBtn = $("waffle-toggle");
  if (waffleBtn) waffleBtn.addEventListener("click", function () { setWaffle($("waffle-rail").hidden); });
  var waffleClose = $("waffle-close");
  if (waffleClose) waffleClose.addEventListener("click", function () { setWaffle(false); });
  function when(ms) {
    if (!ms) return "";
    var delta = Date.now() - Number(ms);
    var min = Math.round(delta / 60000);
    if (min < 1) return "just now";
    if (min < 60) return min + "m ago";
    var hr = Math.round(min / 60);
    if (hr < 48) return hr + "h ago";
    return Math.round(hr / 24) + "d ago";
  }
  function openDetails(name) {
    setAsk(false);
    setWaffle(false);
    var panel = $("details-panel");
    if (!panel) return;
    panel.hidden = false;
    $("details-title").textContent = name;
    $("details-note").textContent = "Reading traces.";
    var list = $("details-list");
    list.replaceChildren();
    fetch("/facility/traces?name=" + encodeURIComponent(name))
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (payload) {
        if (!payload) { $("details-note").textContent = "The engine did not answer."; return; }
        var traces = payload.traces || [];
        var where = "";
        if (payload.latitude != null && payload.longitude != null) {
          where = " · " + Number(payload.latitude).toFixed(4) + ", " + Number(payload.longitude).toFixed(4);
        }
        $("details-note").textContent = traces.length
          ? traces.length + (traces.length === 1 ? " trace" : " traces") + where
          : (payload.note || "No agent traces for this facility.");
        traces.forEach(function (trace) {
          var item = document.createElement("li");
          item.className = "details-item";
          var title = document.createElement("div");
          title.className = "details-title";
          title.textContent = trace.title || "(untitled)";
          var meta = document.createElement("div");
          meta.className = "details-meta";
          var kind = document.createElement("span");
          kind.className = "details-kind";
          kind.textContent = (trace.kind || "trace").toUpperCase();
          var age = document.createElement("span");
          age.textContent = when(trace.at_ms);
          meta.appendChild(kind);
          meta.appendChild(age);
          item.appendChild(title);
          item.appendChild(meta);
          if (trace.summary) {
            var summary = document.createElement("p");
            summary.className = "details-summary";
            summary.textContent = trace.summary;
            item.appendChild(summary);
          }
          list.appendChild(item);
        });
      })
      .catch(function () { $("details-note").textContent = "The engine did not answer."; });
  }
  window.hardwareDetails = openDetails;
  var detailsClose = $("details-close");
  if (detailsClose) detailsClose.addEventListener("click", function () { $("details-panel").hidden = true; });
})();
</script>"""


def document(*, title: str, active: str, body: str, extra_head: str = "") -> str:
    """Full page. ``active`` is inventory, vendors, facilities, procurement, or configurations."""
    inv = "active" if active == "inventory" else ""
    ven = "active" if active == "vendors" else ""
    conf = "active" if active == "configurations" else ""
    fac = "active" if active == "facilities" else ""
    proc = "active" if active == "procurement" else ""
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="kumo" data-mode="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title} · Hardware</title>
  <link rel="stylesheet" href="/kumo.css" />
  {_APPEARANCE_BOOT}
  {extra_head}
  <style>{_CSS}</style>
</head>
<body class="isolate bg-kumo-canvas text-kumo-default">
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
      <button type="button" id="waffle-toggle" class="chrome-icon" aria-label="Federated apps" aria-pressed="false" title="Federated apps">
        <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false">
          <circle cx="5" cy="5" r="1.7" fill="currentColor"/>
          <circle cx="12" cy="5" r="1.7" fill="currentColor"/>
          <circle cx="19" cy="5" r="1.7" fill="currentColor"/>
          <circle cx="5" cy="12" r="1.7" fill="currentColor"/>
          <circle cx="12" cy="12" r="1.7" fill="currentColor"/>
          <circle cx="19" cy="12" r="1.7" fill="currentColor"/>
          <circle cx="5" cy="19" r="1.7" fill="currentColor"/>
          <circle cx="12" cy="19" r="1.7" fill="currentColor"/>
          <circle cx="19" cy="19" r="1.7" fill="currentColor"/>
        </svg>
      </button>
      <button type="button" id="ask-toggle" class="chrome-icon" aria-label="Ask" aria-pressed="false" title="Ask">
        <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false">
          <path fill="currentColor" d="M4 5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9.2L5 19.6V16H6a2 2 0 0 1-2-2V5zm3.2 3.25h9.6v1.3H7.2V8.25zm0 3.1h6.8v1.3H7.2v-1.3z"/>
        </svg>
      </button>
      <button type="button" id="mode-toggle" class="chrome-icon" aria-label="Switch to light" title="Switch to light">
        <svg class="icon-sun" viewBox="0 0 256 256" width="16" height="16" aria-hidden="true" focusable="false">
          <path fill="currentColor" d="M116,36V20a12,12,0,0,1,24,0V36a12,12,0,0,1-24,0Zm80,92a68,68,0,1,1-68-68A68.07,68.07,0,0,1,196,128Zm-24,0a44,44,0,1,0-44,44A44.05,44.05,0,0,0,172,128ZM51.51,68.49a12,12,0,1,0,17-17l-12-12a12,12,0,0,0-17,17Zm0,119-12,12a12,12,0,0,0,17,17l12-12a12,12,0,1,0-17-17ZM196,72a12,12,0,0,0,8.49-3.51l12-12a12,12,0,0,0-17-17l-12,12A12,12,0,0,0,196,72Zm8.49,115.51a12,12,0,0,0-17,17l12,12a12,12,0,0,0,17-17ZM48,128a12,12,0,0,0-12-12H20a12,12,0,0,0,0,24H36A12,12,0,0,0,48,128Zm80,80a12,12,0,0,0-12,12v16a12,12,0,0,0,24,0V220A12,12,0,0,0,128,208Zm108-92H220a12,12,0,0,0,0,24h16a12,12,0,0,0,0-24Z"/>
        </svg>
        <svg class="icon-moon" viewBox="0 0 256 256" width="16" height="16" aria-hidden="true" focusable="false">
          <path fill="currentColor" d="M236.37,139.4a12,12,0,0,0-12-3A84.07,84.07,0,0,1,119.6,31.59a12,12,0,0,0-15-15A108.86,108.86,0,0,0,49.69,55.07,108,108,0,0,0,136,228a107.09,107.09,0,0,0,64.93-21.69,108.86,108.86,0,0,0,38.44-54.94A12,12,0,0,0,236.37,139.4Zm-49.88,47.74A84,84,0,0,1,68.86,69.51,84.93,84.93,0,0,1,92.27,48.29Q92,52.13,92,56A108.12,108.12,0,0,0,200,164q3.87,0,7.71-.27A84.79,84.79,0,0,1,186.49,187.14Z"/>
        </svg>
      </button>
      <a class="chrome-icon{ ' active' if active == 'settings' else '' }" href="/settings" aria-label="Settings" title="Settings — deployment configuration">
        <svg viewBox="64 64 896 896" width="16" height="16" focusable="false" aria-hidden="true">
          <path fill="currentColor" d="M924.8 625.7l-65.5-56c3.1-19 4.7-38.4 4.7-57.8s-1.6-38.8-4.7-57.8l65.5-56a32.03 32.03 0 009.3-35.2l-.9-2.6a443.74 443.74 0 00-79.7-137.9l-1.8-2.1a32.12 32.12 0 00-35.1-9.5l-81.3 28.9c-30-24.6-63.5-44-99.7-57.6l-15.7-85a32.05 32.05 0 00-25.8-25.7l-2.7-.5c-52.1-9.4-106.9-9.4-159 0l-2.7.5a32.05 32.05 0 00-25.8 25.7l-15.8 85.4a351.86 351.86 0 00-99 57.4l-81.9-29.1a32 32 0 00-35.1 9.5l-1.8 2.1a446.02 446.02 0 00-79.7 137.9l-.9 2.6c-4.5 12.5-.8 26.5 9.3 35.2l66.3 56.6c-3.1 18.8-4.6 38-4.6 57.1 0 19.2 1.5 38.4 4.6 57.1L99 625.5a32.03 32.03 0 00-9.3 35.2l.9 2.6c18.1 50.4 44.9 96.9 79.7 137.9l1.8 2.1a32.12 32.12 0 0035.1 9.5l81.9-29.1c29.8 24.5 63.1 43.9 99 57.4l15.8 85.4a32.05 32.05 0 0025.8 25.7l2.7.5a449.4 449.4 0 00159 0l2.7-.5a32.05 32.05 0 0025.8-25.7l15.7-85a350 350 0 0099.7-57.6l81.3 28.9a32 32 0 0035.1-9.5l1.8-2.1c34.8-41.1 61.6-87.5 79.7-137.9l.9-2.6c4.5-12.3.8-26.3-9.3-35zM788.3 465.9c2.5 15.1 3.8 30.6 3.8 46.1s-1.3 31-3.8 46.1l-6.6 40.1 74.7 63.9a370.03 370.03 0 01-42.6 73.6L721 702.8l-31.4 25.8c-23.9 19.6-50.5 35-79.3 45.8l-38.1 14.3-17.9 97a377.5 377.5 0 01-85 0l-17.9-97.2-37.8-14.5c-28.5-10.8-55-26.2-78.7-45.7l-31.4-25.9-93.4 33.2c-17-22.9-31.2-47.6-42.6-73.6l75.5-64.5-6.5-40c-2.4-14.9-3.7-30.3-3.7-45.5 0-15.3 1.2-30.6 3.7-45.5l6.5-40-75.5-64.5c11.3-26.1 25.6-50.7 42.6-73.6l93.4 33.2 31.4-25.9c23.7-19.5 50.2-34.9 78.7-45.7l37.9-14.3 17.9-97.2c28.1-3.2 56.8-3.2 85 0l17.9 97 38.1 14.3c28.7 10.8 55.4 26.2 79.3 45.8l31.4 25.8 92.8-32.9c17 22.9 31.2 47.6 42.6 73.6L781.8 426l6.5 39.9zM512 326c-97.2 0-176 78.8-176 176s78.8 176 176 176 176-78.8 176-176-78.8-176-176-176zm79.2 255.2A111.6 111.6 0 01512 614c-29.9 0-58-11.7-79.2-32.8A111.6 111.6 0 01400 502c0-29.9 11.7-58 32.8-79.2C454 401.6 482.1 390 512 390c29.9 0 58 11.6 79.2 32.8A111.6 111.6 0 01624 502c0 29.9-11.7 58-32.8 79.2z"/>
        </svg>
      </a>
    </div>
  </header>
  <aside id="waffle-rail" class="waffle-rail" hidden>
    <div class="waffle-head"><span>Federation</span>
      <button type="button" id="waffle-close" class="chrome-icon" aria-label="Close">×</button>
    </div>
    <ul id="waffle-list" class="waffle-list"></ul>
    <p id="waffle-empty" class="waffle-empty">No peers advertising a primary UI.</p>
  </aside>
  <aside class="ask-panel details-panel" id="details-panel" hidden>
    <header class="ask-head">
      <div>
        <h2 id="details-title">Facility</h2>
        <p class="ask-context" id="details-note">Agent traces</p>
      </div>
      <button type="button" id="details-close" class="chrome-icon" aria-label="Close">×</button>
    </header>
    <ul id="details-list" class="details-list"></ul>
  </aside>
  <aside class="ask-panel" id="ask-panel" hidden>
    <header class="ask-head">
      <div><h2>Ask</h2><p class="ask-context" id="ask-context">Looking at this page</p></div>
      <button type="button" id="ask-new" class="chrome-icon" aria-label="New conversation" title="New">+</button>
      <button type="button" id="ask-close" class="chrome-icon" aria-label="Close">×</button>
    </header>
    <div class="ask-log" id="ask-log"></div>
    <form class="ask-compose" id="ask-form">
      <textarea id="ask-input" rows="3" placeholder="Ask about what you are looking at…"></textarea>
      <button type="submit" class="chrome-icon" id="ask-send" aria-label="Send" title="Send">→</button>
    </form>
  </aside>
  <main class="shell-main">
    {body}
  </main>
  {_APPEARANCE}
  {_ASK}
</body>
</html>
"""
