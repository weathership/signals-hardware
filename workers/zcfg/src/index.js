// A GitHub sign-in is required before a configuration is shown. The page shows published hardware figures and says when a Cloudera rate is not published.
// The page is the software stops, the racks, the store, and the capabilities.
// Tradeoff sentences come from the same heuristics as the catalog. The page does not interview a second time.
import React from "react";
import { renderToString } from "react-dom/server.edge";
import { Badge, Breadcrumbs, ClipboardText, Grid, LayerCard, Link, LinkButton, Meter, Text } from "@cloudflare/kumo";
import { gate, recordSynopsis, takeStamp } from "./github.js";
import envelopes from "./envelopes.json" with { type: "json" };
import charts from "./charts.json" with { type: "json" };
import chassis from "./chassis.json" with { type: "json" };
import software from "./software.json" with { type: "json" };
import socketTable from "./socket.json" with { type: "json" };
import allocation from "./allocation.json" with { type: "json" };
import rack from "./rack.json" with { type: "json" };
import softwareRequirements from "./software_requirements.json" with { type: "json" };
import storeRequirements from "./store_requirements.json" with { type: "json" };
import openWeights from "./models.json" with { type: "json" };
import massedOffers from "./massed.json" with { type: "json" };
import cerebrasCatalog from "./cerebras.json" with { type: "json" };
import quality from "./quality.json" with { type: "json" };
import kumoCss from "@cloudflare/kumo/styles/standalone";

function Brand() {
  return <Link href="/">zcfg</Link>;
}

function Footer() {
  return (
    <footer className="mt-8 border-t border-kumo-line pt-4">
      <Text><Brand /></Text>
      <Text>A configuration plan. Published figures stay separate from estimates and from rates that are not published.</Text>
    </footer>
  );
}

// Same-origin choices swap the main column and the address bar. The document,
// stylesheet, and scroll position stay. Modified clicks and external links still navigate.
const NAV = `(function () {
  var root = document.getElementById("app");
  var flight = null;
  function internal(url) {
    return url.origin === location.origin && url.pathname !== "/kumo.css";
  }
  function show(html, url, push) {
    var doc = new DOMParser().parseFromString(html, "text/html");
    var next = doc.getElementById("app");
    if (!next) { location.assign(url.pathname); return; }
    var y = window.scrollY;
    root.replaceWith(next);
    root = next;
    document.title = doc.title;
    if (push) history.pushState(null, "", url.pathname);
    window.scrollTo(0, y);
    snapLineup();
    snapCrumbs();
    askEngine();
  }
  function snapLineup() {
    var row = document.querySelector("[data-lineup]");
    if (!row || !row.lastElementChild) return;
    row.scrollLeft = row.lastElementChild.offsetLeft;
  }
  function snapCrumbs() {
    var bar = document.querySelector("[data-crumbs] nav");
    if (!bar) return;
    bar.scrollLeft = bar.scrollWidth;
  }
  function formatChartWatts(watts) {
    if (watts >= 1000 && watts % 1000 === 0) return (watts / 1000) + " kW";
    if (watts >= 1000) return (watts / 1000).toFixed(1) + " kW";
    return watts + " W";
  }
  function shownWatts(row) {
    if (row.estimated && Number(row.estimated_w)) return Number(row.estimated_w);
    if (row.published) return Number(row.watts) || 0;
    if (row.estimated) return Number(row.watts) || 0;
    return 0;
  }
  function paintCharts(body) {
    var rows = body.power_graph || [];
    if (!rows.length) return;
    var total = rows.reduce(function (sum, row) { return sum + shownWatts(row); }, 0);
    var published = rows.reduce(function (sum, row) { return sum + (row.published ? (Number(row.watts) || 0) : 0); }, 0);
    rows.forEach(function (row) {
      var node = document.querySelector('[data-rack-meter="' + row.label + '"]');
      if (!node) return;
      var watts = shownWatts(row);
      var pct = total ? Math.round((100 * watts) / total) : 0;
      var text = watts ? ((row.estimated && !row.published) ? "estimated " + formatChartWatts(watts) : formatChartWatts(watts)) : "not published";
      node.setAttribute("aria-valuenow", String(pct));
      node.setAttribute("aria-valuetext", text);
      var value = node.querySelector(".tabular-nums");
      if (value) value.textContent = text;
      var bar = node.querySelector("[style*='width']");
      if (bar) bar.style.width = pct + "%";
    });
    var heading = document.getElementById("rack-power-total");
    if (heading) heading.textContent = published ? "Racks " + formatChartWatts(published) : "Racks";
  }
  function askEngine() {
    fetch("/estimate", {method: "POST", headers: {"content-type": "application/json"}, body: JSON.stringify({pathname: location.pathname})}).then(function (res) {
      return res.ok ? res.json() : null;
    }).then(function (body) {
      if (!body) return;
      paintCharts(body);
      if (!body.summary) return;
      var node = document.getElementById("engine-estimate");
      if (!node) {
        node = document.createElement("p");
        node.id = "engine-estimate";
        root.appendChild(node);
      }
      node.textContent = body.summary;
    }).catch(function () {});
  }
  function go(url, push) {
    if (flight) flight.abort();
    flight = new AbortController();
    root.setAttribute("aria-busy", "true");
    fetch(url.pathname, { signal: flight.signal, headers: { accept: "text/html" } }).then(function (res) {
      if (!res.ok) { location.assign(url.pathname); return ""; }
      return res.text();
    }).then(function (html) {
      if (html) show(html, url, push);
    }).catch(function (err) {
      if (err && err.name === "AbortError") return;
      location.assign(url.pathname);
    });
  }
  document.addEventListener("click", function (event) {
    // ClipboardText is server HTML. Copy is wired here because the page is not hydrated.
    var copy = event.target.closest && event.target.closest("[data-selection] button");
    if (copy) {
      event.preventDefault();
      var field = copy.closest("[data-selection]");
      var value = field ? field.getAttribute("data-selection") || "" : "";
      if (value && navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(value).then(function () {
          copy.setAttribute("aria-label", "Copied");
          window.setTimeout(function () { copy.setAttribute("aria-label", "Copy to clipboard"); }, 1500);
        }).catch(function () {});
      }
      return;
    }
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    var link = event.target.closest && event.target.closest("a[href]");
    if (!link || link.target === "_blank" || link.hasAttribute("download")) return;
    var url = new URL(link.href, location.href);
    if (!internal(url) || url.pathname === location.pathname) return;
    event.preventDefault();
    go(url, true);
  });
  window.addEventListener("popstate", function () {
    go(new URL(location.href), false);
  });
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form || form.id !== "synopsis-form") return;
    event.preventDefault();
    var status = document.getElementById("synopsis-status");
    var email = new FormData(form).get("email");
    if (status) status.textContent = "Sending the synopsis.";
    fetch("/synopsis", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email: email, pathname: form.pathname.value }) }).then(function (res) {
      return res.json().then(function (body) { return body || {}; });
    }).then(function (body) {
      if (status) status.textContent = body.message || "The synopsis was not sent.";
    }).catch(function () { form.submit(); });
  });
  snapLineup();
  snapCrumbs();
  askEngine();
})();`;

function shell(title, node) {
  const body = renderToString(<>{node}<Footer /></>);
  return `<!DOCTYPE html><html lang="en" data-theme="kumo" data-mode="dark"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${title}</title>
<link rel="stylesheet" href="/kumo.css">
<style>[data-selection]{display:block;width:100%;max-width:100%;min-width:0}[data-selection] > div{display:flex !important;height:auto !important;min-height:0 !important;width:100% !important;max-width:100% !important;align-items:flex-start !important;overflow:visible !important;white-space:normal !important;font-family:inherit;background:transparent;box-shadow:none}[data-selection] .truncate{min-width:0 !important;flex:1 1 auto !important;white-space:normal !important;overflow:visible !important;text-overflow:clip !important;word-break:break-word;line-height:1.5}[data-selection] button{flex:0 0 auto !important}[data-crumbs]{position:sticky;top:0;z-index:30;margin:0 -1rem 0.75rem;padding:0 1rem;background:var(--color-kumo-canvas)}[data-crumbs] nav{min-height:2.75rem;overflow-x:auto !important;overflow-y:hidden !important;margin-inline-end:0 !important;-webkit-overflow-scrolling:touch;scrollbar-width:none}[data-crumbs] nav > .sm\\:hidden{display:none !important}[data-crumbs] nav > .hidden{display:flex !important;flex-wrap:nowrap;align-items:center;width:max-content;min-width:100%}[data-crumbs] nav a{min-height:2.75rem}[data-crumbs] nav a:first-child{position:sticky;left:0;z-index:1;background:var(--color-kumo-canvas);padding-right:0.25rem}[data-lineup]{display:flex;height:calc(100dvh - 8rem);margin-top:0.75rem;overflow-x:auto;overflow-y:hidden;scroll-snap-type:x mandatory;scroll-behavior:smooth;-webkit-overflow-scrolling:touch}[data-lineup]>*{flex:0 0 100%;width:100%;height:100%;scroll-snap-align:start;scroll-snap-stop:always;overflow-y:auto;box-sizing:border-box}#synopsis-form input,#synopsis-form button{font:inherit}#synopsis-form input{color:inherit}</style>
</head><body class="isolate bg-kumo-canvas text-kumo-default"><main id="app" class="mx-auto w-full max-w-lg px-4 pb-16 pt-4 sm:px-6 md:max-w-3xl lg:max-w-6xl lg:px-8">${body}</main><script>${NAV}</script></body></html>`;
}

function lineupCrumbLabel(trail) {
  const layer = trail[0];
  if (trail.length === 1) {
    if (layer === "software") return "Software";
    if (layer === "hardware") return "Hardware";
    return "Resources";
  }
  if (layer === "hardware" && trail.length === 2) return trail[1] === "allowance" ? "Allowance" : `Rack ${trail[1]}`;
  if (layer === "hardware" && trail.length === 3) {
    const [role, sku] = String(trail[2]).split("~");
    const named = role ? `${role.charAt(0).toUpperCase()}${role.slice(1)}` : "";
    return sku ? `${named} ${sku}` : trail[2];
  }
  if (layer === "hardware") {
    const sku = String(trail[2] || "").split("~")[1];
    const part = ((chassis[sku] && chassis[sku].parts) || []).find((row) => row.id === trail[3]);
    return part ? part.label : trail[3];
  }
  if (layer === "software" && trail.length === 2) {
    const group = (software.groups || []).find((row) => row.id === trail[1]);
    return group ? group.label : trail[1];
  }
  if (layer === "software") {
    const product = software.products && software.products[trail[2]];
    return product ? product.label : trail[2];
  }
  return trail[trail.length - 1];
}

function configurationCrumbs(here, step) {
  // The configuration page is one node. Its address already carries every
  // selection. Each lineup panel after that is its own node.
  const config = pathFor({ ...here, summary: false, ccu: false, lineup: false, lineupTrail: [] });
  const items = [{ href: config, label: step.title }];
  if (!here.lineup) return items;
  const tokens = pathFor(here).split("/").filter(Boolean);
  const lineupAt = tokens.indexOf("lineup");
  if (lineupAt < 0) return items;
  items.push({ href: `/${tokens.slice(0, lineupAt + 1).join("/")}`, label: "Lineup" });
  for (let index = lineupAt + 1; index < tokens.length; index += 1) {
    const trail = tokens.slice(lineupAt + 1, index + 1);
    items.push({ href: `/${tokens.slice(0, index + 1).join("/")}`, label: lineupCrumbLabel(trail) });
  }
  return items;
}

function ConfigurationCrumbs({ here, step }) {
  const items = configurationCrumbs(here, step);
  if (items.length < 2) return null;
  const nodes = [];
  items.forEach((item, at) => {
    if (at) nodes.push(<Breadcrumbs.Separator key={`sep-${item.href}`} />);
    if (at === items.length - 1) nodes.push(<Breadcrumbs.Current key="current">{item.label}</Breadcrumbs.Current>);
    else nodes.push(<Breadcrumbs.Link key={item.href} href={item.href}>{item.label}</Breadcrumbs.Link>);
  });
  return (
    <div data-crumbs>
      <Breadcrumbs size="sm" aria-label="Configuration">{nodes}</Breadcrumbs>
    </div>
  );
}

function ChoiceLink({ href, on, children, title, fill = false, disabled = false }) {
  const fit = fill ? "min-h-11 w-full justify-center" : "min-h-11 shrink-0 justify-center";
  return <LinkButton href={href} variant={on ? "primary" : "secondary"} title={title} className={fit} disabled={disabled}>{children}</LinkButton>;
}

const BUDGETS = [
  { millions: 0, inference: false, title: "Self-support", story: "Open source still needs hardware. Weathership supports it." },
  { millions: 1, inference: false, title: "Supported", story: "One million USD in software. The same hardware." },
  { millions: 1, inference: true, title: "Inference", story: "One million USD in software, plus inference hardware." },
  // Labels after Inference may change. The number on the stop stays the dollar amount.
  { millions: 2, inference: true, title: "Performance", story: "Two million USD in software, along with inference hardware." },
  { millions: 3, inference: true, title: "Collaboration", story: "Three million USD in software, along with inference hardware." },
  { millions: 5, inference: true, title: "Scale", story: "Five million USD in software, along with inference hardware." },
  { millions: 8, inference: true, title: "Enterprise", story: "Eight million USD in software, along with inference hardware." },
];

function budgetOf(index) {
  const at = Math.max(0, Math.min(BUDGETS.length - 1, Number(index) || 0));
  return { index: at, ...BUDGETS[at] };
}

// One dark rack per stop from 2 million through the selected stop. These are
// capacity the page does not configure, so they stay off the bill and the path.
const DARK_STOPS = [2, 3, 5, 8];

function darkStops(step) {
  return DARK_STOPS.filter((millions) => millions <= step.millions);
}

function footprintOptions(here, step, material) {
  const options = [];
  const add = (id, weight, enabled) => { if (enabled) options.push({ id, weight: Math.min(1, Math.max(0, weight)) }); };
  add("weathership", here.weathership ? 1 : 0, true);
  for (const slug of ["awc", "base", "cai", "efm", "cfm", "csa", "csm"]) {
    add(slug, here[slug] ? 1 : 0, clouderaEnabled(slug, step, Boolean(here.base)));
  }
  const rlcOpen = RLC.some(([slug]) => rlcEnabled(slug, step));
  add("rlc", here.rlc && rlcEnabled(here.rlc, step) ? 1 : 0, rlcOpen);
  for (const [slug] of CIQ) add(slug, here[slug] ? 1 : 0, true);
  add("appliance", here.vastAllowed || here.ddn ? 1 : 0, material === "pb" || material === "2pb");
  add("liqid", here.liqid ? 1 : 0, true);
  const gpuMax = GPU_STOPS[GPU_STOPS.length - 1];
  const cxlMax = CXL_STOPS[CXL_STOPS.length - 1];
  add("gpus", here.liqid && here.gpus ? here.gpus / gpuMax : 0, true);
  add("cxl", here.liqid && here.cxl ? here.cxl / cxlMax : 0, true);
  return options;
}

function extraRackFill(selected, available, extraRacks) {
  if (!selected || !available || !extraRacks) return 0;
  return (selected / available) * extraRacks;
}

function gpuCeiling(step) {
  if (!step.inference) return 0;
  return { 1: 4, 2: 10, 3: 30, 5: 30, 8: 30 }[step.millions];
}

const ML4_UNITS = 8;

function galaxyDetail(allowed, unlocked) {
  if (!unlocked) return "Tenstorrent is rarer than VAST. It is an extension past the inference card, so this stop does not offer it.";
  if (!allowed) return "Allow Tenstorrent for an intended inference workload. The solver places Galaxy systems from the certified specification and that workload. A Galaxy lists at $160,000, and that price stays off the bill.";
  return "Tenstorrent is allowed. The solver places Galaxy systems from the certified specification and the intended workload. HermiT certifies one system as 6U, with 1,024 GB of GDDR6 and 6.2 GB of SRAM. Mistral Large 4 is the inference workload with a published checkpoint. The model card lists 1.05 trillion parameters and 52 billion active, with a 1 million token context. The FP8 checkpoint is about 1,061 GB. The active parameters at 4 bits are 26 GB. Graph analysis, data science, and post-training publish no Galaxy memory figure. The published eight-Galaxy gpt-oss-120b result is a smaller model and is not this size. A Galaxy lists at $160,000. That price stays off the bill, and the 12 kW maximum stays off the HVAC figure.";
}

function cerebrasDetail(allowed) {
  if (!allowed) return "Allow Cerebras models on the inference API. Clusters are available by request. The published result is GPT-OSS-120B, which is not the sizing model. The CS-3 count for Mistral Large 4 is not published, and the allowance stays off the bill.";
  return "Cerebras inference API models are selected. Clusters are available by request. The published 5× tokens per megawatt result is for GPT-OSS-120B, not Mistral Large 4. The CS-3 count for the 1,061 GB checkpoint is not published, and the allowance stays off the bill.";
}

const RLC = [
  ["plus", "RLC+"],
  ["pro", "RLC Pro"],
  ["ai", "RLC Pro AI"],
  ["hardened", "RLC Pro Hardened"],
];

function rlcEnabled(slug, step) {
  if (slug === "plus") return true;
  if (slug === "pro") return step.millions >= 1;
  if (slug === "ai") return Boolean(step.inference) && step.millions >= 1;
  if (slug === "hardened") return step.millions > 3;
  return false;
}

function rlcTitle(slug) {
  if (slug === "pro") return "Available from the one million supported stop.";
  if (slug === "ai") return "Available when one million inference is selected.";
  if (slug === "hardened") return "Available above three million.";
  return undefined;
}

const CLOUDERA = [
  ["weathership", "Weathership"],
  ["awc", "AWC"],
  ["base", "CDP Base"],
  ["cai", "CAI"],
  ["efm", "EFM"],
  ["cfm", "CFM"],
  ["csa", "CSA"],
  ["csm", "CSM"],
];

function clouderaEnabled(slug, step, base) {
  if (slug === "weathership") return true;
  if (slug === "awc" || slug === "base") return step.millions >= 1;
  const covered = Boolean(base);
  if (slug === "cai") return Boolean(step.inference) && step.millions >= 1 && covered;
  if (slug === "efm") return step.millions > 2 && covered;
  if (slug === "cfm") return step.millions >= 3;
  if (slug === "csa") return step.millions >= 5;
  if (slug === "csm") return step.millions >= 8;
  return false;
}

const CIQ_ORCHESTRATION = [
  ["fuzzball", "Fuzzball"],
  ["stratum", "Stratum Pro"],
  ["apptainer", "Apptainer Pro"],
];
const CIQ_AUTOMATION = [
  ["warewulf", "Warewulf Pro"],
  ["ascender", "Ascender Pro"],
];
const CIQ = [...CIQ_ORCHESTRATION, ...CIQ_AUTOMATION];

function selectionProjection(step, here, answer) {
  const named = (slugs, rows) => slugs
    .filter((slug) => here[slug])
    .map((slug) => rows.find((row) => row[0] === slug)[1]);
  const parts = [step.title];
  if (here.weathership) parts.push("Weathership");
  const cloudera = named(["awc", "base", "cai", "efm"], CLOUDERA);
  if (cloudera.length) parts.push(`Cloudera: ${cloudera.join(", ")}`);
  const operators = named(["cfm", "csa", "csm"], CLOUDERA);
  if (operators.length) parts.push(`Operators: ${operators.join(", ")}`);
  const coguard = [];
  if (here.coguardCli) coguard.push("CLI");
  if (here.coguardGithub) coguard.push("GitHub");
  if (here.coguardCloudera) coguard.push("Cloudera");
  if (coguard.length) parts.push(`CoGuard ISPM: ${coguard.join(", ")}`);
  if (here.rlc) parts.push(RLC.find((row) => row[0] === here.rlc)[1]);
  const orchestration = CIQ_ORCHESTRATION.filter(([slug]) => here[slug]).map((row) => row[1]);
  if (orchestration.length) parts.push(`Orchestration: ${orchestration.join(", ")}`);
  const automation = CIQ_AUTOMATION.filter(([slug]) => here[slug]).map((row) => row[1]);
  if (automation.length) parts.push(`Automation: ${automation.join(", ")}`);
  parts.push(`${here.racks} ${Number(here.racks) === 1 ? "rack" : "racks"}`);
  const store = STORE.find((row) => row[0] === (here.material || "tb"));
  if (store) parts.push(store[1]);
  const appliance = [];
  if (here.vastAllowed) appliance.push("VAST");
  if (here.ddn) appliance.push("DDN");
  if (appliance.length) parts.push(`Appliance: ${appliance.join(", ")}`);
  if (here.rsl === "hosted") parts.push("RSL Hosted");
  if (here.rsl === "onsite") parts.push("RSL Onsite");
  if (here.liqid) {
    const sized = ["Liqid"];
    if (here.gpus) sized.push(`${here.gpus} GPUs`);
    if (here.cxl) sized.push(`CXL ${here.cxl}`);
    parts.push(sized.join(", "));
  }
  if (here.workstationAllowed) parts.push("Workstation");
  if (here.dataScience) parts.push("Data science");
  if (here.graphAnalysis) parts.push("Graph analysis");
  if (here.postTraining) parts.push("Post-training");
  if (here.flow) parts.push("Flow management");
  const cerebrasNames = cerebrasSelected(here.cerebras).map((id) => {
    if (id === "clusters") return cerebrasCatalog.clusters.label;
    const model = (cerebrasCatalog.models || []).find((row) => row.id === id);
    return model ? model.name : "";
  }).filter(Boolean);
  if (cerebrasNames.length) parts.push(`Cerebras: ${cerebrasNames.join(", ")}`);
  const tenstorrent = tenstorrentSelected(here.tenstorrent);
  if (tenstorrent.includes("servers")) parts.push("Tenstorrent Servers");
  if (tenstorrent.includes("workstations")) parts.push("Tenstorrent Workstations");
  if (tenstorrent.includes("cards")) parts.push("Tenstorrent Cards");
  for (const provider of openWeights.providers) {
    const picked = (here.models && here.models[provider.slug] || []).map((token) => {
      const model = provider.models.find((row) => row.token === token);
      return model ? model.label : "";
    }).filter(Boolean);
    if (picked.length) parts.push(`${provider.label}: ${picked.join(", ")}`);
  }
  if (here.massed) {
    const offer = MASSED.find((row) => row.slug === here.massed);
    if (offer) parts.push(offer.label);
  }
  return `${parts.join(". ")}.`;
}

function clouderaTitle(slug, step) {
  if (slug === "awc" || slug === "base") return "Available from the one million supported stop.";
  if (slug === "cai") return "Available when one million inference is selected.";
  if (slug === "efm") return "Available above two million.";
  if (slug === "cfm") return "Available from the three million stop.";
  if (slug === "csa") return "Available from the five million stop.";
  if (slug === "csm") return "Available at eight million.";
  return undefined;
}

const MASSED = massedOffers.offers || [];

function formatWatts(watts) {
  if (watts >= 1000 && watts % 1000 === 0) return `${watts / 1000} kW`;
  if (watts >= 1000) return `${(watts / 1000).toFixed(1)} kW`;
  return `${watts} W`;
}

function envelopeOption(sku) {
  return (envelopes.options || []).find((row) => row.sku === sku);
}

function medianPart(rows, key) {
  const usable = (rows || []).filter((row) => row[key] > 0).slice().sort((a, b) => a[key] - b[key] || String(a.name).localeCompare(String(b.name)));
  if (!usable.length) return null;
  return usable[Math.floor(usable.length / 2)];
}

function heuristicDraw(pop) {
  const cpu = medianPart((envelopes.parts || {}).cpus, "cores");
  const dimm = medianPart((envelopes.parts || {}).dimms, "gb");
  const sockets = Number(pop && pop.sockets) || 0;
  const slots = Number(pop && pop.dimm_slots) || 0;
  return {
    cpu: cpu && cpu.tdp_w ? sockets * cpu.tdp_w : 0,
    memory: dimm && dimm.watts ? slots * dimm.watts : 0,
  };
}

function projectionKey(here, step, fit) {
  const racks = Number(fit.racks);
  const gpu = step.inference ? gpuCount(step) : 0;
  const flow = step.millions > 0 && Boolean(here.flow);
  const liqid = step.inference && here.liqid ? 1 : 0;
  const bits = `${here.graphAnalysis ? 1 : 0}${here.postTraining ? 1 : 0}${here.dataScience ? 1 : 0}${here.base ? 1 : 0}`;
  return `${racks}|${step.inference ? 1 : 0}|${flow ? 1 : 0}|${gpu}|${liqid}|${bits}`;
}

function projection(here, step, fit) {
  return (allocation.rows || {})[projectionKey(here, step, fit)] || null;
}

function rolePlan(plan, role) {
  return ((plan && plan.roles) || []).find((row) => row.role === role) || null;
}

function requirementsFor(id) {
  return (softwareRequirements.products || {})[id] || [];
}

function capabilitiesFor(id) {
  return (softwareRequirements.capabilities || {})[id] || [];
}

function driftRows() {
  return softwareRequirements.drift || [];
}

function allocationSentence(row) {
  if (!row) return "";
  if (row.status === "missing") return row.gap || "";
  const mark = row.status === "inferred" ? "Inferred" : "Optimum";
  return `${row.cores_per_socket} cores per socket. ${row.memory_gb} GB allocated. ${mark}.`;
}

function clusterChart(step, fit, here) {
  const racks = Number(fit.racks);
  const gpu = step.inference ? gpuCount(step) : 0;
  const flow = step.millions > 0 && Boolean(here.flow);
  const liqid = step.inference && here.liqid ? 1 : 0;
  return charts[`${racks}|${step.inference ? 1 : 0}|${flow ? 1 : 0}|${gpu}|${liqid}`] || null;
}

function envelopePower(here, step, fit) {
  const graph = { CPU: 0, Memory: 0, GPU: 0, Supply: 0 };
  const seen = { CPU: false, Memory: false, GPU: false, Supply: false };
  const estimated = { CPU: false, Memory: false, GPU: false, Supply: false };
  const estimatedW = { CPU: 0, Memory: 0, GPU: 0, Supply: 0 };
  const entry = clusterChart(step, fit, here) || {};
  const solved = entry.graph || [];
  const live = heuristicDraw(entry.population);
  for (const row of solved) {
    graph[row.label] = row.watts;
    seen[row.label] = Boolean(row.published);
    estimated[row.label] = Boolean(row.estimated);
    estimatedW[row.label] = Number(row.estimated_w) || 0;
  }
  if (live.cpu) {
    estimated.CPU = true;
    estimatedW.CPU = live.cpu;
  }
  if (live.memory) {
    estimated.Memory = true;
    estimatedW.Memory = live.memory;
  }
  if (here.vastAllowed && (here.material === "pb" || here.material === "2pb")) {
    const vast = envelopeOption("VAST-CERES");
    if (vast && vast.supply_w) {
      graph.Supply += vast.supply_w;
      seen.Supply = true;
    }
  }
  const gpuEstimate = here.liqid && here.gpus ? Math.round(gpuFootprint(here.gpus).kw * 1000) : 0;
  if (gpuEstimate) {
    graph.GPU = 0;
    seen.GPU = false;
    estimated.GPU = true;
    estimatedW.GPU = gpuEstimate;
  }
  const publishedWatts = graph.CPU + graph.Memory + graph.GPU + graph.Supply;
  const chartWatts = (row) => (row.published ? row.watts : (row.estimated ? row.estimated_w || row.watts : 0));
  const chartTotal = ["CPU", "Memory", "GPU", "Supply"].reduce((sum, label) => sum + chartWatts({
    label,
    watts: graph[label],
    published: seen[label],
    estimated: Boolean(estimated[label]),
    estimated_w: estimatedW[label],
  }), 0);
  return {
    watts: publishedWatts,
    chartTotal,
    estimated: Boolean(graph.estimated),
    graph: ["CPU", "Memory", "GPU", "Supply"].map((label) => ({
      label,
      watts: graph[label],
      published: seen[label],
      estimated: Boolean(estimated[label]),
      estimated_w: estimatedW[label],
    })),
  };
}

function massedHourly(cents) {
  const dollars = Math.floor(cents / 100);
  const rem = String(cents % 100).padStart(2, "0");
  return `$${dollars}.${rem}/h`;
}

function gpuCount(step) {
  const cap = gpuCeiling(step);
  if (!cap) return 0;
  if (cap < ML4_UNITS) return cap;
  return ML4_UNITS;
}

// Published UltraStack stops. The slider's in-between counts stay off the path.
const GPU_STOPS = [4, 10, 20, 30];
// SmartStack sizes. The rack bars show the claimed share. Chassis power is a
// range, so this page does not invent a watt.
const CXL_STOPS = [10, 20, 40];

function gpuFootprint(gpus) {
  const chassis = Math.ceil(gpus / 10);
  const hundredths = gpus * 60 + chassis * 180 + 75;
  return { rackU: chassis * 4 + 2, kw: hundredths / 100, hbmGb: gpus * 144 };
}

function massedArchitectures() {
  return ["Blackwell", "Hopper", "Ada", "Ampere"].filter((name) => MASSED.some((row) => row.architecture === name));
}

function optimizedMassed(slug) {
  return MASSED.find((row) => row.architecture.toLowerCase() === slug) || null;
}

function cerebrasOrder() {
  return [...(cerebrasCatalog.models || []).map((row) => row.id), "clusters"];
}

function cerebrasSelected(value) {
  const raw = Array.isArray(value) ? value : (value ? [value] : []);
  return cerebrasOrder().filter((item) => raw.includes(item));
}

function tenstorrentSelected(value) {
  const order = ["servers", "workstations", "cards"];
  const raw = Array.isArray(value) ? value : (order.includes(value) ? [value] : []);
  return order.filter((item) => raw.includes(item));
}

function selectedModels(value) {
  const raw = value && typeof value === "object" && !Array.isArray(value) ? value : {};
  const out = {};
  for (const provider of openWeights.providers) {
    const allowed = provider.models.map((model) => model.token);
    const wanted = Array.isArray(raw[provider.slug]) ? raw[provider.slug] : [];
    const picked = allowed.filter((token) => wanted.includes(token));
    if (picked.length) out[provider.slug] = picked;
  }
  return out;
}

function modelPath(value) {
  const selected = selectedModels(value);
  const parts = [];
  for (const provider of openWeights.providers) {
    const picked = selected[provider.slug];
    if (picked && picked.length) parts.push(provider.slug, ...picked);
  }
  return parts;
}

function pathFor(state) {
  const step = budgetOf(state.budget);
  let parts = [];
  if (step.index === 1) parts = ["1m"];
  else if (step.index === 2) parts = ["1m", "inf"];
  else if (step.index > 2) parts = [`${step.millions}m`];
  const covered = Boolean(state.base);
  for (const [slug] of CLOUDERA) {
    if (state[slug] && clouderaEnabled(slug, step, covered)) parts.push(slug);
  }
  const coguard = [];
  if (state.coguardCli) coguard.push("cli");
  if (state.coguardGithub) coguard.push("github");
  if (state.coguardCloudera && CLOUDERA.some(([slug]) => slug !== "weathership" && state[slug] && clouderaEnabled(slug, step, covered))) coguard.push("cloudera");
  if (coguard.length) parts.push("coguard", ...coguard);
  if (RLC.some((row) => row[0] === state.rlc) && rlcEnabled(state.rlc, step)) parts.push("rlc", state.rlc);
  for (const [slug] of CIQ) {
    if (state[slug]) parts.push(slug);
  }
  const racks = Number(state.racks) || 1;
  if (racks !== 1) parts.push("racks", String(Math.min(3, Math.max(2, racks))));
  const material = state.material || "tb";
  if (material === "pb" || material === "2pb") parts.push("store", material);
  const vastOn = Boolean(state.vastAllowed) && (material === "pb" || material === "2pb");
  const ddnOn = Boolean(state.ddn) && material === "2pb";
  if (vastOn && !ddnOn) parts.push("vast");
  else if (ddnOn && !vastOn) parts.push("ddn");
  if (state.rsl === "hosted" || state.rsl === "onsite") parts.push("rsl", state.rsl);
  if (state.liqid) {
    parts.push("liqid");
    const gpus = Number(state.gpus) || 0;
    if (GPU_STOPS.includes(gpus)) parts.push("gpus", String(gpus));
    const cxl = Number(state.cxl) || 0;
    if (CXL_STOPS.includes(cxl)) parts.push("cxl", String(cxl));
  }
  const cerebras = cerebrasSelected(state.cerebras);
  if (cerebras.length) parts.push("cerebras", ...cerebras);
  const tenstorrent = tenstorrentSelected(state.tenstorrent);
  if (!tenstorrent.length && state.galaxyAllowed && !Array.isArray(state.tenstorrent)) tenstorrent.push("servers");
  if (tenstorrent.length) parts.push("tenstorrent", ...tenstorrent);
  if (state.workstationAllowed) parts.push("workstation");
  if (massedArchitectures().some((name) => name.toLowerCase() === state.massed)) parts.push("massed", state.massed);
  if (state.flow) parts.push("flow");
  if (state.dataScience) parts.push("data-science");
  if (state.graphAnalysis) parts.push("graph-analysis");
  if (state.postTraining) parts.push("post-training");
  const modelParts = modelPath(state.models);
  if (modelParts.length) parts.push("models", ...modelParts);
  if (state.lineup) {
    parts.push("lineup");
    for (const token of canonicalTrail(state)) parts.push(token);
  } else if (state.summary) parts.push("summary");
  else if (state.ccu) parts.push("ccu");
  if (step.index === 0) parts = ["self-support", ...parts];
  return `/${parts.join("/")}`;
}

function stateFromPath(pathname) {
  const parts = pathname.split("/").filter(Boolean);
  const state = {
    budget: 0, racks: "1", vastAllowed: false, ddn: false, rsl: "", liqid: false, gpus: 0, cxl: 0, workstationAllowed: false, cerebrasAllowed: false, cerebras: [], galaxyAllowed: false, tenstorrent: [], models: {}, coguardCli: false, coguardGithub: false, coguardCloudera: false, massed: "", rlc: "", weathership: false, awc: false, base: false, cai: false, efm: false, cfm: false, csa: false, csm: false, fuzzball: false, stratum: false, apptainer: false, warewulf: false, ascender: false, dataScience: false, graphAnalysis: false, postTraining: false, flow: false, summary: false, ccu: false, lineup: false, lineupTrail: [],
    material: "tb",
  };
  if (!parts.length) return state;
  const slug = parts.shift();
  if (slug === "self-support") state.budget = 0;
  else if (slug === "1m") state.budget = parts[0] === "inf" ? (parts.shift(), 2) : 1;
  else if (/^[0-9]+m$/.test(slug)) {
    const millions = Number(slug.slice(0, -1));
    const found = BUDGETS.findIndex((row, index) => index > 1 && row.millions === millions);
    if (found < 0) return state;
    state.budget = found;
  } else return state;
  while (parts[0] && CLOUDERA.some((row) => row[0] === parts[0])) {
    const slug = parts[0];
    const covered = Boolean(state.base);
    if (!clouderaEnabled(slug, budgetOf(state.budget), covered)) break;
    state[slug] = true;
    parts.shift();
  }
  if (parts[0] === "coguard") {
    parts.shift();
    const order = ["cli", "github", "cloudera"];
    const selected = [];
    while (parts[0] && order.includes(parts[0])) selected.push(parts.shift());
    const clouderaOn = ["awc", "base", "cai", "efm", "cfm", "csa", "csm"].some((slug) => state[slug]);
    if (!selected.length || selected.join() !== [...new Set(selected)].sort((a, b) => order.indexOf(a) - order.indexOf(b)).join() || (selected.includes("cloudera") && !clouderaOn)) return state;
    state.coguardCli = selected.includes("cli");
    state.coguardGithub = selected.includes("github");
    state.coguardCloudera = selected.includes("cloudera");
  }
  if (parts[0] === "rlc" && RLC.some((row) => row[0] === parts[1]) && rlcEnabled(parts[1], budgetOf(state.budget))) {
    state.rlc = parts[1];
    parts.splice(0, 2);
  }
  while (parts[0] && CIQ.some((row) => row[0] === parts[0])) {
    state[parts[0]] = true;
    parts.shift();
  }
  if (parts[0] === "racks" && ["1", "2", "3"].includes(parts[1])) {
    state.racks = parts[1];
    parts.splice(0, 2);
  }
  if (parts[0] === "store" && ["tb", "pb", "2pb"].includes(parts[1])) {
    state.material = parts[1];
    parts.splice(0, 2);
  }
  if (parts[0] === "vast") {
    state.vastAllowed = true;
    parts.shift();
  } else if (parts[0] === "ddn") {
    state.ddn = true;
    parts.shift();
  }
  if (parts[0] === "rsl" && (parts[1] === "hosted" || parts[1] === "onsite")) {
    state.rsl = parts[1];
    parts.splice(0, 2);
  }
  if (parts[0] === "liqid") {
    state.liqid = true;
    parts.shift();
    if (parts[0] === "gpus" && GPU_STOPS.includes(Number(parts[1]))) {
      state.gpus = Number(parts[1]);
      parts.splice(0, 2);
    }
    if (parts[0] === "cxl" && CXL_STOPS.includes(Number(parts[1]))) {
      state.cxl = Number(parts[1]);
      parts.splice(0, 2);
    }
  }
  if (parts[0] === "cerebras") {
    parts.shift();
    const order = cerebrasOrder();
    const selected = [];
    while (parts[0] && order.includes(parts[0])) selected.push(parts.shift());
    if (!selected.length || selected.join() !== order.filter((item) => selected.includes(item)).join()) return state;
    state.cerebras = selected;
    state.cerebrasAllowed = true;
  }
  if (parts[0] === "tenstorrent") {
    parts.shift();
    const order = ["servers", "workstations", "cards"];
    const selected = [];
    while (parts[0] && order.includes(parts[0])) selected.push(parts.shift());
    if (!selected.length || selected.join() !== order.filter((item) => selected.includes(item)).join()) return state;
    state.tenstorrent = selected;
    state.galaxyAllowed = selected.includes("servers");
  }
  if (parts[0] === "workstation") {
    state.workstationAllowed = true;
    parts.shift();
  }
  if (parts[0] === "massed" && massedArchitectures().some((name) => name.toLowerCase() === parts[1])) {
    state.massed = parts[1];
    parts.splice(0, 2);
  }
  if (parts[0] === "flow") {
    state.flow = true;
    parts.shift();
  }
  if (parts[0] === "data-science") {
    state.dataScience = true;
    parts.shift();
  }
  if (parts[0] === "graph-analysis") {
    state.graphAnalysis = true;
    parts.shift();
  }
  if (parts[0] === "post-training") {
    state.postTraining = true;
    parts.shift();
  }
  if (parts[0] === "models") {
    parts.shift();
    const chosen = {};
    let index = 0;
    while (parts[0] && index < openWeights.providers.length) {
      const provider = openWeights.providers[index];
      index += 1;
      if (parts[0] !== provider.slug) continue;
      parts.shift();
      const allowed = provider.models.map((model) => model.token);
      const picked = [];
      while (parts[0] && allowed.includes(parts[0])) picked.push(parts.shift());
      if (!picked.length || picked.join() !== allowed.filter((token) => picked.includes(token)).join()) return state;
      chosen[provider.slug] = picked;
    }
    if (!Object.keys(chosen).length) return state;
    state.models = chosen;
  }
  if (parts[0] === "lineup") {
    state.lineup = true;
    parts.shift();
    state.lineupTrail = [];
    while (parts.length && state.lineupTrail.length < 4) state.lineupTrail.push(parts.shift());
  } else if (parts[0] === "summary") {
    state.summary = true;
    parts.shift();
  } else if (parts[0] === "ccu") {
    state.ccu = true;
    parts.shift();
  }
  return state;
}

function racksFor(step, asked) {
  const racks = Math.min(3, Math.max(1, Number(asked) || 1));
  if (!step.inference && racks > 2) {
    return { racks: 2, note: "This budget has no accelerator, so the third rack is off the bill." };
  }
  return { racks, note: "" };
}

const STORE = [
  ["tb", "Terabytes"],
  ["pb", "Petabytes"],
  ["2pb", "Exabytes"],
];

function synopsisLines(answer) {
  const step = budgetOf(answer.budget);
  const fit = racksFor(step, answer.racks);
  const plan = projection(answer, step, fit);
  const lines = [
    "zcfg quantitative synopsis",
    selectionProjection(step, answer, answer),
    "",
    "Rack region",
    rack.certified
      ? `The ontology lists ${rack.units.length} rack units. A yard fills ${rack.yard.join(" and ")}. ${rack.free.length} units remain. HermiT certified that reservation.`
      : "The rack region was not certified.",
    "The yard is optional. When it is selected, CP-SAT may assign machines only to the free units. HermiT accepts the layout only when that filling is consistent.",
    answer.rsl === "hosted"
      ? `Hosted is selected. The yard reserves the certified units, and this page adds ${0.5 * Number(fit.racks)} kW for the Rack Unit allowance. That allowance is not the yard's rack units.`
      : answer.rsl === "onsite"
        ? "Onsite is selected. It is outside the Rack Unit offering, so the yard is not reserved in these racks and the Rack Unit allowance is not added."
        : "No Rolling Stock deployment is selected. The yard stays off this configuration, and the Rack Unit allowance is not added.",
    "",
    "Optimization",
    plan ? plan.objective : "No allocation row is published for this chart.",
  ];
  if (plan) {
    lines.push(plan.objective_roles.length ? `Roles in the CCU objective: ${plan.objective_roles.join(", ")}.` : "No workload puts a role in the CCU objective.");
    lines.push(plan.flash ? "Post-training or data science asks for flash." : "Flash is not requested.");
    lines.push("CCU times 12 equals 2 times cores per socket times sockets, plus allocated GB, times nodes. The solver maximizes that integer on the roles in the objective. Other roles stay at the service floor.");
    for (const row of plan.roles || []) {
      if (row.status === "missing") {
        lines.push(`${row.role} ${row.sku || ""}: missing. ${row.gap || "No processor-class menu is published."}`.replace(/\s+/g, " ").trim());
        continue;
      }
      const mark = row.status === "inferred" ? "Inferred. The legal menu had one value." : "Optimum. CP-SAT chose this value inside the HermiT menu.";
      lines.push(`${row.role} ${row.sku}: ${row.cores_per_socket} cores per socket, ${row.memory_gb} GB, ${row.nodes} nodes, ${row.sockets} sockets. CCU times 12 is ${row.ccu_times_12}. ${mark}`);
    }
  }
  lines.push("");
  lines.push("Ontology inference");
  lines.push("HermiT supplies the processor-class menu for cores, memory modules, and bus speed. A published figure wins over an inference. An inference wins over an estimate. The allocation status above is the result of that menu.");
  lines.push("A drive bay is a hot-swap receptacle. An M.2 position is a slot. A DIMM socket and a PCIe slot are slots. Those classes are disjoint.");
  return lines;
}

function wrapSynopsis(text) {
  const words = String(text || "").replace(/[^\x20-\x7E]/g, " ").split(/\s+/).filter(Boolean);
  const lines = [];
  let line = "";
  for (const word of words) {
    const next = line ? `${line} ${word}` : word;
    if (next.length > 90) {
      if (line) lines.push(line);
      line = word;
    } else {
      line = next;
    }
  }
  if (line) lines.push(line);
  return lines.length ? lines : [""];
}

function pdfBytes(paragraphs) {
  const lines = paragraphs.flatMap((paragraph) => wrapSynopsis(paragraph));
  const pages = [];
  for (let index = 0; index < lines.length; index += 48) pages.push(lines.slice(index, index + 48));
  const objects = [];
  const add = (body) => {
    objects.push(body);
    return objects.length;
  };
  const font = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>");
  const pageIds = pages.map((pageLines) => {
    const commands = ["BT", "/F1 10 Tf", "54 750 Td", "14 TL"];
    pageLines.forEach((line, index) => {
      const safe = line.replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)");
      if (index) commands.push("T*");
      commands.push(`(${safe}) Tj`);
    });
    commands.push("ET");
    const stream = commands.join("\n");
    const content = add(`<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`);
    return add(`<< /Type /Page /Parent PAGES /MediaBox [0 0 612 792] /Contents ${content} 0 R /Resources << /Font << /F1 ${font} 0 R >> >> >>`);
  });
  const pagesId = add(`<< /Type /Pages /Kids [${pageIds.map((id) => `${id} 0 R`).join(" ")}] /Count ${pageIds.length} >>`);
  const catalog = add(`<< /Type /Catalog /Pages ${pagesId} 0 R >>`);
  let body = "%PDF-1.4\n";
  const offsets = [0];
  for (const object of objects) {
    offsets.push(body.length);
    body += `${offsets.length - 1} 0 obj\n${object.replace("PAGES", `${pagesId} 0 R`)}\nendobj\n`;
  }
  const xref = body.length;
  body += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (let index = 1; index < offsets.length; index += 1) body += `${String(offsets[index]).padStart(10, "0")} 00000 n \n`;
  body += `trailer\n<< /Size ${objects.length + 1} /Root ${catalog} 0 R >>\nstartxref\n${xref}\n%%EOF`;
  return new TextEncoder().encode(body);
}

async function synopsisResponse(request, env) {
  const json = (request.headers.get("content-type") || "").includes("application/json");
  let email = "";
  let pathname = "/";
  if (json) {
    let body = {};
    try { body = await request.json(); } catch (err) { body = {}; }
    email = String(body.email || "");
    pathname = typeof body.pathname === "string" && body.pathname.startsWith("/") ? body.pathname : "/";
  } else {
    const fields = await request.formData();
    email = String(fields.get("email") || "");
    const posted = String(fields.get("pathname") || "");
    pathname = posted.startsWith("/") ? posted : "/";
  }
  const reply = async (status, message, outcome) => {
    const cookies = await recordSynopsis(request, env, pathname, outcome);
    const headers = new Headers({ "content-type": json ? "application/json" : "text/html; charset=utf-8" });
    for (const item of cookies || []) headers.append("set-cookie", item);
    if (json) return new Response(JSON.stringify({ ok: status < 400, message }), { status, headers });
    const back = pathname.startsWith("/") && !pathname.includes("?") ? pathname : "/";
    return new Response(`<!DOCTYPE html><html lang="en"><body><p>${message}</p><p><a href="${back}">Back to the configuration</a></p></body></html>`, { status, headers });
  };
  if (!/^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/.test(email) || email.length > 254) {
    return reply(400, "Enter an email address.", "invalid");
  }
  const answer = pathname === "/" ? stateFromPath("/self-support") : stateFromPath(pathname);
  if (pathname !== "/" && pathFor(answer) !== pathname) return reply(404, "That configuration was not found.", "unknown");
  const pdf = pdfBytes(synopsisLines(answer));
  if (!env || !env.EMAIL || typeof env.EMAIL.send !== "function") {
    return reply(503, "The synopsis was built. Mail is not configured on this worker.", "unconfigured");
  }
  try {
    await env.EMAIL.send({
      to: email,
      from: { email: "hello@zcfg.dev", name: "zcfg" },
      subject: "zcfg quantitative synopsis",
      text: "The quantitative synopsis for this configuration is attached.",
      attachments: [{
        content: pdf,
        filename: "zcfg-synopsis.pdf",
        type: "application/pdf",
        disposition: "attachment",
      }],
    });
  } catch (err) {
    const code = err && err.code;
    if (code === "E_SENDER_DOMAIN_NOT_AVAILABLE" || code === "E_SENDER_DOMAIN_NOT_CONFIGURED" || code === "E_EMAIL_SENDING_NOT_READY") {
      return reply(502, "The synopsis was built. zcfg.dev is not onboarded for Email Sending yet.", "not_onboarded");
    }
    if (code === "E_RECIPIENT_PLAN_RESTRICTED" || code === "E_RECIPIENT_NOT_ALLOWED") {
      return reply(502, "The synopsis was built. That address is not a verified destination.", "destination");
    }
    return reply(502, "The synopsis was built. The message was not sent.", "failed");
  }
  return reply(200, "The synopsis was sent.", "sent");
}

async function estimateResponse(request, env) {
  let body = {};
  try {
    body = await request.json();
  } catch (err) {
    body = {};
  }
  const pathname = typeof body.pathname === "string" && body.pathname.startsWith("/") ? body.pathname : "/";
  const answer = pathname === "/" ? stateFromPath("/self-support") : stateFromPath(pathname);
  if (pathname !== "/" && pathFor(answer) !== pathname) {
    return new Response(JSON.stringify({ available: false }), { status: 404, headers: { "content-type": "application/json" } });
  }
  const target = env && env.OPTIMIZER_URL;
  if (!target) {
    return new Response(JSON.stringify({ available: false }), { status: 503, headers: { "content-type": "application/json" } });
  }
  const step = budgetOf(answer.budget);
  const fit = racksFor(step, answer.racks);
  const payload = {
    racks: Number(fit.racks),
    material: answer.material || "tb",
    millions: step.millions,
    flow: step.millions > 0 && Boolean(answer.flow),
    inference: Boolean(step.inference),
    gpu_units: gpuCount(step),
    liqid: Boolean(answer.liqid),
    gpus: answer.liqid && GPU_STOPS.includes(Number(answer.gpus)) ? Number(answer.gpus) : 0,
    vast: Boolean(answer.vastAllowed) && (answer.material === "pb" || answer.material === "2pb") && !(answer.ddn && answer.material === "2pb"),
    ddn: Boolean(answer.ddn) && answer.material === "2pb",
    tenstorrent: tenstorrentSelected(answer.tenstorrent).includes("servers"),
    models: modelPath(answer.models),
    rsl: answer.rsl === "hosted",
    rlc: answer.rlc || "",
    weathership: Boolean(answer.weathership),
    awc: Boolean(answer.awc),
    base: Boolean(answer.base),
    cai: Boolean(answer.cai),
    data_science: Boolean(answer.dataScience),
    graph_analysis: Boolean(answer.graphAnalysis),
    post_training: Boolean(answer.postTraining),
    efm: Boolean(answer.efm),
    cfm: Boolean(answer.cfm),
    csa: Boolean(answer.csa),
    csm: Boolean(answer.csm),
    fuzzball: Boolean(answer.fuzzball),
    stratum: Boolean(answer.stratum),
    apptainer: Boolean(answer.apptainer),
    warewulf: Boolean(answer.warewulf),
    ascender: Boolean(answer.ascender),
  };
  const upstream = await fetch(String(target).replace(/\/$/, "") + "/estimate", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  const result = await upstream.json();
  const publicResult = {
    available: Boolean(result.available),
    summary: result.summary || "",
    published_cents: result.published_cents || 0,
    published_rack_u: result.published_rack_u || 0,
    published_power_w: result.published_power_w || 0,
    power_graph: result.power_graph || [],
  };
  return new Response(JSON.stringify(publicResult), { status: upstream.status, headers: { "content-type": "application/json" } });
}

export default {
  async fetch(request, env) {
    const denied = await gate(request, env);
    if (denied) return denied;
    const stamp = (response) => {
      for (const item of takeStamp(request)) response.headers.append("set-cookie", item);
      return response;
    };
    const url = new URL(request.url);
    if (url.pathname === "/kumo.css") {
      return stamp(new Response(kumoCss, { headers: { "content-type": "text/css; charset=utf-8", "cache-control": "public, max-age=86400" } }));
    }
    if (url.pathname === "/estimate" && request.method === "POST") {
      return stamp(await estimateResponse(request, env));
    }
    if (url.pathname === "/synopsis" && request.method === "POST") {
      return synopsisResponse(request, env);
    }
    if (url.search) {
      return stamp(new Response("Not found\n", { status: 404, headers: { "content-type": "text/plain; charset=utf-8" } }));
    }
    const answer = url.pathname === "/" ? stateFromPath("/self-support") : stateFromPath(url.pathname);
    if (url.pathname !== "/" && pathFor(answer) !== url.pathname) {
      return stamp(new Response("Not found\n", { status: 404, headers: { "content-type": "text/plain; charset=utf-8" } }));
    }
    return stamp(new Response(page(answer), {
      headers: { "content-type": "text/html; charset=utf-8" },
    }));
  },
};

function summaryDocument(step, here) {
  const back = pathFor({ ...here, summary: false });
  const enterprise = step.inference && step.millions >= 1;
  const rows = [];
  if (step.millions > 0) {
    rows.push(["Software", "Cloudera pricing", "https://www.cloudera.com/products/pricing.html", "The stop is the street value. This page is not a priced quote."]);
  }
  if (step.millions > 0 || here.dataScience) {
    const note = step.millions === 0
      ? "Overview for the capability. Self-support does not buy this subscription."
      : here.dataScience
        ? "Aligned with data science. The page is an overview, not a cart."
        : "Assumed for a complete supported system. The page is an overview, not a cart.";
    rows.push(["Software", "Data Engineering", "https://www.cloudera.com/products/data-engineering.html", note]);
  }
  if (here.dataScience) {
    rows.push(["Software", "Machine learning", "https://www.cloudera.com/products/enterprise-ai/ai.html", "Machine learning overview. Not a priced subscription."]);
  }
  if (here.material === "tb") {
    rows.push(["Cluster", "16-bay shelf", "https://www.colfax-intl.com/servers/cx31612s-jbod.aspx", "The configure tab lists a Seagate Exos hard drive for each of the 16 bays. None is selected, and no drive price is published."]);
  } else {
    rows.push(["Cluster", "60-bay shelf", "https://www.colfax-intl.com/servers/cx46012s-p12-jbod.aspx", "The priced Colfax shelf is the enclosure. Drives are not included, and the shelf is empty until the bays have disks."]);
  }
  if ((here.material === "pb" || here.material === "2pb") && here.vastAllowed) {
    rows.push(["Cluster", "VAST enclosure", "https://docs.vastdata.com/reference/docs/dbox-df-3015v2df-3060v2-ceres-datasheet.md", "Allowance. The price is not in the schedule."]);
  }
  if (here.material === "2pb" && here.ddn) {
    rows.push(["Cluster", "DDN", "", "Exabyte store. The price is not in the schedule."]);
  }
  if (enterprise) {
    rows.push(["Inference", "Inference system", "https://www.liqid.com/products/ultrastack-amd-mi350p", "Published card for this stop. Tenstorrent and Cerebras are separate allowances. TPUs are the same class and are not listed here."]);
  }
  if (here.cerebrasAllowed) {
    rows.push(["API", "Cerebras", "https://www.cerebras.ai/blog/cerebras-launches-disaggregated-inference", "Inference API models. Clusters are available by request. The count for Mistral Large 4 is not published."]);
  }
  if (enterprise && here.galaxyAllowed) {
    rows.push(["Extensions", "Tenstorrent", "https://tenstorrent.com/hardware/galaxy", "Allowance. The solver places Galaxy systems from the certified specification and the intended workload. The $160,000 list stays off the bill."]);
  }
  if (!enterprise || here.workstationAllowed) {
    const tinyNote = enterprise
      ? "Additional step. The configurator does not publish a stable priced link."
      : "Recommended configurator. A priced build is not a stable link.";
    const macNote = enterprise
      ? "Additional step. The store does not keep this design as a cart."
      : "Recommended product line. The store does not keep this design as a cart.";
    rows.push(["Inference", "Tinybox", "https://tinygrad.org/", tinyNote]);
    rows.push(["Inference", "Mac Studio", "https://www.apple.com/mac-studio", macNote]);
  }
  if (here.graphAnalysis) {
    rows.push(["Capabilities", "Graph analysis", "", "In the Cloudera ask. A separate overview is not published."]);
  }
  if (here.flow && step.millions > 0) {
    rows.push(["Capabilities", "Flow Management", "https://www.cloudera.com/products/data-in-motion/dataflow.html", "On-premises flow. This page is not a priced subscription."]);
  }
  if (here.postTraining) {
    rows.push(["Capabilities", "Post-training", "", "Reuses the inference system above."]);
  }
  const groups = [];
  for (const [name, label, url, note] of rows) {
    const current = groups[groups.length - 1];
    if (!current || current.name !== name) groups.push({ name, items: [{ label, url, note }] });
    else current.items.push({ label, url, note });
  }
  return shell(`${step.title} summary`, <>
    <ConfigurationCrumbs here={here} step={step} />
    <Brand />
    <Text variant="heading" size="lg" as="h1">{step.title}</Text>
    <Text>{step.story}</Text>
    <LinkButton href={back} variant="secondary" className="w-full justify-center sm:w-auto">Design</LinkButton>
    <Text variant="secondary">These pages are the closest published targets. They are not a priced cart.</Text>
    <div className="mt-6 grid items-start gap-4 md:grid-cols-2 lg:grid-cols-3">
      {groups.map((group) => <LayerCard key={group.name} className="p-4">
        <Text as="h2" bold>{group.name}</Text>
        {group.items.map((item) => {
          const external = Boolean(item.url) && item.url.startsWith("http");
          return <div key={item.label} className="mt-3">
            {item.url
              ? <Link href={item.url} target={external ? "_blank" : undefined} rel={external ? "noopener noreferrer" : undefined}>{item.label}{external ? <> <Link.ExternalIcon /></> : null}</Link>
              : <Text as="strong">{item.label}</Text>}
            <Text variant="secondary">{item.note}</Text>
          </div>;
        })}
      </LayerCard>)}
    </div>
  </>);
}

function storageChoice(step, racks, material, dataScience, graphAnalysis, postTraining, vast, base) {
  const flash = dataScience || postTraining;
  const operational = dataScience || graphAnalysis;
  const installed = step.millions > 0;
  let detail = "";
  let sku = "";
  let prefer = "";
  // CDP Base offers Ozone. AWC does not. A selected VAST store is not Ozone.
  if (step.millions >= 1 && base && !vast) {
    prefer = "storage-server"; sku = "CX4220LPs-S24-X9";
    detail = "From the one million supported stop, Ozone is the object store for ECS and Data Services. The layout is 3 masters, each 1U with 2x20 cores, 256 GB, and 2x4 TB NVMe, plus at least 9 DataNodes. CX4220LPs-S24-X9 is the closest captured DataNode: dual Xeon, 24 bays. S3 gateways sit on the DataNodes. A JBOD is not a DataNode, and Ceph is the store only below this threshold. Nine DataNodes is the published minimum for erasure coding RS(6,3). Cores on the captured server are not published, so this CCU is not published. Their price is not in the schedule.";
  } else if (!installed && !operational && (material === "pb" || material === "2pb")) {
    prefer = "jbod"; sku = "CX46012s-P12-JBOD";
    detail = "Self-support uses Ceph. The priced shelf is the 60-bay JBOD. It adds no CCU.";
  } else if (operational && material === "tb") {
    prefer = "storage-server"; sku = "CX2220LPs-S12-X9";
    detail = "Operational tables follow the HBase layout: the region server sits on the same machine as its disks, with at least 4 dedicated cores and 4 or more spindles. A JBOD has no CPU, so it cannot be that region server. CX2220LPs-S12-X9 is a dual-Xeon storage server with 12 bays and optional NVMe. The density check is at least 4 dedicated cores and typically one core per spindle, which is 12 for this server. The core count is not published, so that check is open. It enters the CCU population. Its price is not in the schedule.";
  } else if (operational && (material === "pb" || material === "2pb")) {
    prefer = "storage-server"; sku = "CX4220LPs-S24-X9";
    detail = "Operational tables keep each region server on its own disks. A 60-bay shelf asks for more cores per machine than this layout uses. CX4220LPs-S24-X9 stays at 24 bays, inside the 12 to 24 spindle range, with at least 4 dedicated cores. Petabytes need more than one of these servers, and that count is not published. Each one enters the CCU population. The price is not in the schedule.";
  } else if (flash && material === "tb" && racks === 1) {
    prefer = "wd-flash"; sku = "OpenFlex-Data24";
    detail = "One rack has no worker chassis, and the 16-bay configure list is hard drives only. OpenFlex Data24 is the flash platform: 24 NVMe drives in 2U. Its price is not in the schedule.";
  } else if (flash && material === "tb" && racks >= 2) {
    prefer = "jbod"; sku = "CX31612s-E1-JBOD";
    detail = "Workers can host the 16-bay JBOD, which is the priced shelf. Data science or post-training also wants flash, and that list has no solid-state drive. OpenFlex Data24 is the flash platform, and its price is not in the schedule.";
  } else if (!flash && material === "tb" && racks === 1 && installed) {
    prefer = "storage-server"; sku = "CX2220LPs-S12-X9";
    detail = "One rack would put the store on the masters. A storage server keeps that compute on CX2220LPs-S12-X9, dual Xeon, 12 bays. It would enter the CCU population. Its price is not in the schedule.";
  } else if (!flash && material === "tb" && racks === 1) {
    prefer = "jbod"; sku = "CX31612s-E1-JBOD";
    detail = "Self-support at one rack uses the 16-bay JBOD, the priced shelf. It adds no CCU.";
  } else if (material === "tb" && racks >= 2) {
    prefer = "jbod"; sku = "CX31612s-E1-JBOD";
    detail = "The 16-bay JBOD is the priced shelf. Workers host it, and it adds no CCU.";
  } else if (material === "pb" && racks === 1 && installed) {
    prefer = "storage-server"; sku = "CX4110LPs-S60";
    detail = "One rack would put a petabyte shelf on the masters. CX4110LPs-S60 is a storage server with up to 60 bays and its own Xeon. It would enter the CCU population. Its price is not in the schedule.";
  } else if (material === "pb" && racks >= 2) {
    prefer = "jbod"; sku = "CX46012s-P12-JBOD";
    detail = "The 60-bay JBOD is the priced shelf for petabytes. Workers host it, and it adds no CCU.";
  } else if (material === "pb" && racks === 1) {
    prefer = "wd-hdd"; sku = "Ultrastar-Data60";
    detail = "Self-support at one rack uses Ultrastar Data60: up to 60 drives in 4U, no server CPU. Its price is not in the schedule.";
  } else if (material === "2pb" && racks === 1 && installed) {
    prefer = "storage-server"; sku = "CX4110LPs-S90";
    detail = "One rack at 2 PB prefers CX4110LPs-S90, up to 90 bays with its own Xeon, so the masters are not the store. It would enter the CCU population. Its price is not in the schedule.";
  } else if (material === "2pb" && flash) {
    prefer = "wd-hdd"; sku = "Ultrastar-Data102";
    detail = "Two petabytes prefer Ultrastar Data102: up to 102 drives in 4U, no server CPU. The priced line remains the 60-bay JBOD. Data science or post-training also wants OpenFlex Data24 for flash. Neither WD price is in the schedule.";
  } else if (material === "2pb") {
    prefer = "wd-hdd"; sku = "Ultrastar-Data102";
    detail = "Two petabytes prefer Ultrastar Data102: up to 102 drives in 4U, no server CPU. The priced line remains the 60-bay JBOD. The Data102 price is not in the schedule.";
  } else {
    prefer = "jbod"; sku = "CX31612s-E1-JBOD";
    detail = "The 16-bay JBOD is the priced shelf. Workers host it, and it adds no CCU.";
  }
  const choice = { detail, sku, prefer };
  if (vast) choice.detail = `${detail} VAST remains an allowance and is not this Colfax choice.`;
  return choice;
}

function dumDetail(step, choice, vast) {
  if (step.millions === 0) return "Cloudera is not installed, so data under management is 0.";
  const labels = {
    jbod: "JBOD",
    "storage-server": "storage server",
    "wd-hdd": "WD hard-drive platform",
    "wd-flash": "WD flash platform",
  };
  let text = `Data under management covers the ${labels[choice.prefer]} (${choice.sku}). Cloudera Base on premises prices compute and data under management together. The on-premises rate for data under management is not published, so this stop is not adjusted.`;
  if (vast) text += " VAST is included. Third-party storage counts.";
  return text;
}

function ccuDocument(step, here, billedRacks, flowOn) {
  const installed = step.millions > 0;
  const vast = (here.material === "pb" || here.material === "2pb") && here.vastAllowed;
  const rows = [[
    "Masters",
    "3",
    installed ? "In the total" : "Outside",
    installed
      ? "Three Colfax or ICC servers. No master platform publishes cores and memory, so this CCU is not published."
      : "Three Colfax or ICC servers. Cloudera is not installed, so they are outside the CCU total.",
  ]];
  if (Number(billedRacks) >= 2) {
    rows.push([
      "Worker chassis",
      "4",
      installed ? "In the total" : "Outside",
      installed
        ? "CX22865g-X6: 4 nodes, 2 sockets, 16 DIMMs per node, cores unpublished, PCIe 5. Cores are not published, so this CCU is not published."
        : "CX22865g-X6: 4 nodes, 2 sockets, 16 DIMMs per node, cores unpublished, PCIe 5. Cloudera is not installed, so these servers are outside the CCU total.",
    ]);
  }
  if (flowOn) {
    rows.push(["Flow hosts", "3", "In the total", "CX1150s-S4-X6: 1 node, 1 socket, 8 DIMMs per node, cores unpublished, PCIe 5. Not an HA master. Cores are not published."]);
  }
  if (here.workstationAllowed) {
    rows.push(["Workstation", "1", "Outside", "A Tinybox or a Mac Studio. Workstations do not count toward the Cloudera CCU total."]);
  }
  rows.push(["Ceph shelf", "1", "Outside", "A disk shelf, not a server running Cloudera. The enclosure is empty until the bays have disks."]);
  rows.push(["Polaris", "0", "Outside", "Polaris needs server-grade compute for the Iceberg REST catalog. That compute is not a disk and is not a Cloudera CCU. The host count is not published, so nothing is added here."]);
  if (vast) {
    rows.push(["VAST", "1", "Outside", "Partnership data platform, not a CCU node. The price is not in this schedule."]);
  }
  const absent = "Captured platforms share a physical bin only when sockets, DIMMs, cores, memory, and PCIe generation match. They do not publish a core count, so CCU pressure is absent. The stop is not adjusted.";
  let hosts = 0;
  if (installed) hosts += 3;
  if (installed && Number(billedRacks) >= 2) hosts += 4;
  if (flowOn) hosts += 3;
  const flash = here.dataScience || here.postTraining;
  const ozone = step.millions >= 1 && here.base && !vast;
  const operational = here.dataScience || here.graphAnalysis;
  const storageServer = installed && !ozone && (
    operational
    || (Number(billedRacks) === 1 && ((here.material === "tb" && !flash) || here.material === "pb" || here.material === "2pb"))
  );
  if (ozone) hosts += 9;
  else if (storageServer) hosts += 1;
  const rate = installed ? String(Math.round((hosts / step.millions) * 100) / 100).replace(/\.0+$/, "").replace(/(\.\d)0$/, "$1") : "";
  let lead = installed
    ? `This stop carries ${hosts} server-grade machines, ${rate} per million. ${absent}`
    : "Cloudera is not installed on this stop, so the CCU total is 0. Only Colfax or ICC servers with Cloudera installed would enter it. Workstations stay outside that total.";
  if (vast) {
    lead += " VAST is a Cloudera partnership for the AI data platform. It does not add CCUs, and its price is not in this schedule.";
  }
  const hostLines = rows.map((row) => <Text key={row[0]}><strong>{row[0]}</strong>, {row[1]}. {row[2]}. {row[3]}</Text>);
  const back = pathFor({ ...here, ccu: false });
  return shell(`${step.title} software rates`, <>
    <ConfigurationCrumbs here={here} step={step} />
    <Brand />
    <Text variant="heading" size="lg" as="h1">Software rates</Text>
    <Text>{step.story}</Text>
    <LinkButton href={back} variant="secondary" className="w-full justify-center sm:w-auto">Design</LinkButton>
    <Text>{lead}</Text>
    <Text>{dumDetail(step, storageChoice(step, Number(billedRacks), here.material, here.dataScience, here.graphAnalysis, here.postTraining, vast), vast)}</Text>
    <div className="mt-6 grid items-start gap-4 md:grid-cols-2">
      <LayerCard className="p-4">
        <Text as="h2" bold>Use cases</Text>
        <Text>{installed ? "Data engineering is active. " : ""}{here.dataScience ? "Data science is active. " : "Data science uses the worker bin when it is selected. "}{flowOn ? "Flow management is active." : "Flow management uses the edge bin when it is selected."}</Text>
        <Text as="h2" bold>Worker bin</Text>
        <Text>CX22865g-X6 and CX22865g-NVMe4-X9. 4 nodes, 2 sockets, 16 DIMMs per node, cores unpublished, PCIe 5.</Text>
        <Text>ICC-2U-4N-LGA4710. 4 nodes, 1 socket, 16 DIMMs per node, cores unpublished, PCIe unpublished. A different physical bin, and it is not added on top of the Colfax chassis.</Text>
      </LayerCard>
      <LayerCard className="p-4">
        <Text as="h2" bold>Edge bin</Text>
        <Text>CX1150s-S4-X6. 1 node, 1 socket, 8 DIMMs per node, cores unpublished, PCIe 5. Not an HA master.</Text>
        <Text>For a published server, 24 cores and 48 GB is 24/6 + 48/12 = 8 CCU. No Colfax or ICC base platform on this bill publishes that configuration.</Text>
        <Text>Public-cloud rates, such as $0.07 and $0.20 per CCU, are a different meter and are not applied.</Text>
        <Text><Link href="https://www.cloudera.com/legal/commercial-terms-and-conditions/cloudera-licensed-metrics.html" target="_blank" rel="noopener noreferrer">Cloudera Compute Unit <Link.ExternalIcon /></Link></Text>
        {vast ? <Text><Link href="https://www.cloudera.com/about/news-and-blogs/press-releases/2026-07-14-cloudera-and-vast-data-announce-strategic-partnership-to-deliver-ai-data-platform-anywhere.html" target="_blank" rel="noopener noreferrer">Cloudera and VAST partnership <Link.ExternalIcon /></Link></Text> : null}
        {hostLines}
      </LayerCard>
    </div>
  </>);
}

const ROLE_REASON = {
  worker: "One worker system occupies each budgeted rack.",
  storage: "The storage seat for this configuration.",
  utility: "Utility hosts for the base cluster.",
  gateway: "Gateway hosts. Flow adds three.",
  master: "HA masters are dual-socket one-node servers.",
  gpu: "Racked GPUs. Liqid composes the PCIe server. Otherwise this is the Colfax HGX.",
  appliance: "Tenstorrent Galaxy is not a GPU. CAI serves its model to Cloudera or Weathership.",
  rental: "The optimizer selects this Massed Compute part for the chosen architecture. It is not installed in a rack.",
};

function allocatedLines(state) {
  const step = budgetOf(state.budget);
  const fit = racksFor(step, state.racks);
  const entry = clusterChart(step, fit, state) || {};
  const lines = (entry.lines || []).map((row) => ({ ...row }));
  const material = state.material || "tb";
  if (state.vastAllowed && (material === "pb" || material === "2pb")) {
    lines.push({ sku: "VAST-CERES", role: "storage", quantity: 1, rack_u: 0, power_w: 850, rack: 0 });
  }
  if (state.ddn && material === "2pb") {
    lines.push({ sku: "DDN", role: "appliance", quantity: 1, rack_u: 0, power_w: 0, rack: 0 });
  }
  if (state.massed) {
    const offer = optimizedMassed(state.massed);
    if (offer) lines.push({ sku: offer.sku, role: "rental", quantity: 1, rack_u: 0, power_w: 0, rack: 0, name: offer.label });
  }
  return lines;
}

function canonicalTrail(state) {
  const trail = state.lineupTrail || [];
  if (!["software", "hardware", "resources"].includes(trail[0])) return [];
  const out = [trail[0]];
  if (trail[0] === "software") {
    const picked = softwareSelected(state);
    const groups = new Set(picked.map((row) => row.group));
    if (!trail[1] || !groups.has(trail[1])) return out;
    out.push(trail[1]);
    if (trail[2] && picked.some((row) => row.group === trail[1] && row.id === trail[2])) out.push(trail[2]);
    return out;
  }
  if (trail[0] !== "hardware") return out;
  const lines = allocatedLines(state);
  const racks = new Set(lines.map((row) => String(row.rack || "allowance")));
  if (!trail[1] || !racks.has(String(trail[1]))) return out;
  out.push(String(trail[1]));
  const pieces = String(trail[2] || "").split("~");
  const line = lines.find((row) => String(row.rack || "allowance") === String(trail[1]) && `${row.role}~${row.sku}` === trail[2]);
  if (!line || pieces.length !== 2) return out;
  out.push(trail[2]);
  const parts = (chassis[line.sku] && chassis[line.sku].parts) || [];
  if (trail[3] && parts.some((part) => part.id === trail[3])) out.push(trail[3]);
  return out;
}

function softwareSelected(here) {
  const ids = [];
  if (here.weathership) ids.push("weathership");
  for (const [slug] of CLOUDERA) if (here[slug]) ids.push(slug);
  if (here.rlc) ids.push(here.rlc);
  for (const [slug] of CIQ) if (here[slug]) ids.push(slug);
  return ids.map((id) => ({ id, ...software.products[id] })).filter((row) => row.label);
}

function classifyCpu(text) {
  const low = String(text || "").toLowerCase();
  if (low.includes("epyc 9005") && !low.includes("epyc 9004") && !low.includes("9004/9005")) return socketTable.epyc9005;
  if ((low.includes("xeon 6") || low.includes("lga 4710")) && !low.includes("epyc")) return socketTable.xeon6;
  return null;
}

function publishedSpec(row) {
  if (row.id === "system_gb" && /^\d+$/.test(row.spec)) return `${row.spec} GB`;
  return row.spec;
}

function undividedMemory(parts) {
  const total = parts.find((row) => row.id === "system_gb");
  const sockets = parts.find((row) => row.id === "memory");
  if (!total || !sockets || !/^\d+$/.test(total.spec)) return null;
  const match = String(sockets.spec).match(/(\d+)\s+DDR5/);
  if (!match) return null;
  const count = Number(match[1]);
  const gb = Number(total.spec);
  if (!count || gb % count === 0) return null;
  return { gb, count };
}

function lineupCoverage(state) {
  const counts = { vendor: 0, cross_reference: 0, relationship: 0, inference: 0, agent: 0 };
  for (const line of allocatedLines(state)) {
    const parts = (chassis[line.sku] && chassis[line.sku].parts) || [];
    if (!parts.length) {
      if (line.role === "rental") counts.vendor += 1;
      else if (line.sku === "VAST-CERES") {
        counts.vendor += 1;
        counts.agent += 1;
      } else counts.agent += 1;
      continue;
    }
    const cpu = parts.find((row) => row.id === "cpu");
    const entailed = classifyCpu(cpu && cpu.spec);
    const gap = undividedMemory(parts);
    for (const part of parts) {
      if (part.spec) counts.vendor += 1;
      else counts.agent += 1;
      if ((part.id === "cpu" || part.id === "memory" || part.id === "system_gb") && entailed) counts.inference += 1;
      if (part.id === "system_gb" && gap) counts.agent += 1;
      if (part.id === "tdp" || part.id === "power" || part.id === "form" || part.id === "drives") counts.agent += 1;
      if (!["tdp", "cpu", "memory", "system_gb", "power", "form", "drives"].includes(part.id)) counts.agent += 1;
    }
  }
  return counts;
}

function configurationSentence(here, step) {
  const picks = [];
  for (const [slug, label] of CLOUDERA) if (here[slug]) picks.push(label);
  if (here.rlc) picks.push((RLC.find((row) => row[0] === here.rlc) || [])[1] || here.rlc);
  for (const [slug, label] of CIQ) if (here[slug]) picks.push(label);
  picks.push(`${here.racks} ${String(here.racks) === "1" ? "rack" : "racks"}`);
  if (here.liqid && here.gpus) picks.push(`Liqid ${here.gpus} GPUs`);
  if (here.cxl) picks.push(`${here.cxl} CXL`);
  if (here.graphAnalysis) picks.push("graph analysis");
  if (here.postTraining) picks.push("post-training");
  if (here.dataScience) picks.push("data science");
  if (here.flow) picks.push("flow management");
  return `${step.title}. ${picks.join(", ")}.`;
}

function SpecSheet({ sheet, part, server, here, step, fit }) {
  const parts = (sheet && sheet.parts) || [];
  const cpu = parts.find((row) => row.id === "cpu");
  const entailed = classifyCpu((part.id === "cpu" ? part.spec : cpu && cpu.spec) || "");
  const gap = undividedMemory(parts);
  const vendor = ({ colfax: "Colfax", icc: "ICC", liqid: "Liqid", vast: "VAST", tenstorrent: "Tenstorrent" })[sheet && sheet.vendor] || (sheet && sheet.vendor) || "Vendor";
  const opened = publishedSpec(part);
  const bearer = entailed ? `${entailed.processor} on ${entailed.socket}` : "";
  return <>
    <Text as="h2" bold>{part.label}</Text>
    <Text>{server.quantity} × {server.sku}. {ROLE_REASON[server.role] || "Deployed in this enclosure."} {server.rack === 0 || server.rack === "allowance" ? "Allowance." : `Rack ${server.rack}.`}</Text>
    <Text>{configurationSentence(here, step)}</Text>
    {allocationSentence(rolePlan(projection(here, step, fit), server.role)) ? <Text>Applied cores and memory. {allocationSentence(rolePlan(projection(here, step, fit), server.role))}</Text> : null}
    <div className="mt-3 flex flex-col gap-4">
      <div>
        <Text bold>{part.label}</Text>
        <Text><Badge>Published</Badge> {opened}</Text>
        {part.used ? <Text>The placement uses this spec.</Text> : <Text>The vendor card publishes this. The placement does not select it.</Text>}
      </div>
      {part.id === "tdp" ? <div>
        <Text bold>Processor class</Text>
        {bearer ? <Text><Badge>Inferred</Badge> {bearer}.</Text> : <Text><Badge>Missing</Badge> This CPU line is not a processor class in the socket module.</Text>}
        <Text bold>Thermal design power</Text>
        <Text><Badge>Missing</Badge> The module has no thermal design power on that class.</Text>
        <Text>Supply watts is a different property. Other systems carry it. It is not this ceiling, and the printed ceiling is not copied onto the class.</Text>
      </div> : null}
      {part.id === "cpu" && entailed ? <div>
        <Text bold>Processor class</Text>
        <Text><Badge>Inferred</Badge> {bearer}.</Text>
        <Text bold>Supported core counts</Text>
        <Text><Badge>Inferred</Badge> {entailed.cores.join(", ")}.</Text>
        <Text>The processor class supports these counts. This is not an installed core count.</Text>
      </div> : null}
      {part.id === "memory" && entailed ? <div>
        <Text bold>Memory kind</Text>
        <Text><Badge>Inferred</Badge> {entailed.memory_kinds.join(", ")}.</Text>
        <Text>The {entailed.socket} socket entails these kinds for {entailed.processor}. This is not an installed DIMM.</Text>
      </div> : null}
      {part.id === "system_gb" ? <>
        {gap ? <div>
          <Text bold>Module size</Text>
          <Text><Badge>Missing</Badge> Not published.</Text>
          <Text>{gap.gb} GB does not divide across {gap.count} sockets, so no module size is inferred.</Text>
        </div> : null}
        {entailed ? <div>
          <Text bold>Supported module capacities</Text>
          <Text><Badge>Inferred</Badge> {entailed.module_gb.join(", ")} GB.</Text>
          <Text>The processor class supports these capacities. None of them is the installed module.</Text>
        </div> : null}
      </> : null}
      {part.id === "power" ? <div>
        <Text bold>Supply watts</Text>
        <Text><Badge>Missing</Badge> This chassis is not an individual in the socket module.</Text>
        <Text>The module has supply watts on other systems. It does not carry this chassis.</Text>
      </div> : null}
      {part.id === "form" ? <div>
        <Text bold>Rack units</Text>
        <Text><Badge>Missing</Badge> This chassis is not an individual in the socket module.</Text>
        <Text>The module has rack units on other systems. It does not carry this chassis.</Text>
      </div> : null}
      {part.id === "drives" ? <div>
        <Text bold>Drive bays</Text>
        <Text><Badge>Missing</Badge> This chassis is not an individual in the socket module.</Text>
        <Text>The module has a drive-bay count. It does not carry this chassis.</Text>
      </div> : null}
      {!["tdp", "cpu", "memory", "system_gb", "power", "form", "drives"].includes(part.id) ? <div>
        <Text bold>Ontology</Text>
        <Text><Badge>Missing</Badge> The socket module has no class for this part.</Text>
      </div> : null}
    </div>
    {sheet && String(sheet.url || "").startsWith("http") ? <div className="mt-3"><Link href={sheet.url} target="_blank" rel="noopener noreferrer">{vendor} product page</Link></div> : null}
  </>;
}

function lineupDocument(step, here, fit) {
  const plan = projection(here, step, fit);
  const lines = allocatedLines(here);
  const trail = canonicalTrail(here);
  const layer = trail[0];
  const rackKey = trail[1];
  const back = pathFor({ ...here, lineup: false, lineupTrail: [] });
  const panel = { height: "100%", overflow: "auto", boxSizing: "border-box" };
  const open = (next) => pathFor({ ...here, lineup: true, lineupTrail: next });
  const power = envelopePower(here, step, fit);
  const racks = [...new Set(lines.map((row) => String(row.rack || "allowance")))].sort((a, b) => (a === "allowance") - (b === "allowance") || Number(a) - Number(b));
  const inRack = (key) => lines.filter((row) => String(row.rack || "allowance") === key);
  const summary = (key) => {
    const rows = inRack(key);
    const units = rows.reduce((sum, row) => sum + row.quantity * (row.rack_u || 0), 0);
    const watts = rows.reduce((sum, row) => sum + row.quantity * (row.power_w || 0), 0);
    return { count: rows.reduce((sum, row) => sum + row.quantity, 0), units, watts };
  };
  const chosen = rackKey ? inRack(rackKey) : [];
  const serverKey = trail[2];
  const server = chosen.find((row) => `${row.role}~${row.sku}` === serverKey);
  const parts = server ? ((chassis[server.sku] && chassis[server.sku].parts) || []) : [];
  const part = parts.find((row) => row.id === trail[3]);
  const sheet = server ? chassis[server.sku] : null;
  const picked = softwareSelected(here);
  const softwareGroups = software.groups
    .map((group) => ({ ...group, products: picked.filter((row) => row.group === group.id) }))
    .filter((group) => group.products.length);
  const softwareGroup = softwareGroups.find((group) => group.id === trail[1]);
  const softwareProduct = softwareGroup && softwareGroup.products.find((row) => row.id === trail[2]);
  return shell(`${step.title} lineup`, <>
    <ConfigurationCrumbs here={here} step={step} />
    <div data-lineup aria-label="Lineup">
      <LayerCard className="p-4" style={panel}>
        <Brand />
        <div className="mt-3"><Link href={back}>Configuration</Link></div>
        <Text as="h2" bold>{step.title}</Text>
        <Text>What this configuration already includes.</Text>
        <Grid variant="2up" gap="sm">
          <LayerCard className="mt-3">
            <LayerCard.Secondary>
              <Text bold>Software layer</Text>
              {layer === "software" ? <Badge>Open</Badge> : null}
            </LayerCard.Secondary>
            <LayerCard.Primary>
              <div className="flex flex-col gap-3">
                <Text>{picked.length ? `${picked.length} selected. ${picked.map((row) => row.label).join(", ")}.` : "No software products are selected."}</Text>
                {plan ? <Text>{plan.objective_roles.length ? `Graph analysis puts ${plan.objective_roles.join(", ")} in the CCU objective.` : "No workload puts a role in the CCU objective."} {plan.flash ? "Post-training or data science asks for flash." : ""}</Text> : null}
                {here.base ? <Text>CDP Base publishes 16 cores and 128 GB for the Impala daemon on the worker, and 20 cores with 256 GB for the Ozone master.</Text> : null}
                <LinkButton href={open(["software"])} variant={layer === "software" ? "primary" : "secondary"}>Details</LinkButton>
              </div>
            </LayerCard.Primary>
          </LayerCard>
          <LayerCard className="mt-3">
            <LayerCard.Secondary>
              <Text bold>Hardware layer</Text>
              {layer === "hardware" ? <Badge>Open</Badge> : null}
            </LayerCard.Secondary>
            <LayerCard.Primary>
              <div className="flex flex-col gap-3">
                <Text>{`${racks.filter((key) => key !== "allowance").length} budgeted ${racks.filter((key) => key !== "allowance").length === 1 ? "rack" : "racks"}. ${lines.reduce((sum, row) => sum + row.quantity, 0)} systems. ${lines.reduce((sum, row) => sum + row.quantity * (row.rack_u || 0), 0)}U${lines.some((row) => row.power_w) ? `. ${formatWatts(lines.reduce((sum, row) => sum + row.quantity * (row.power_w || 0), 0))} published.` : "."}`}</Text>
                {here.galaxyAllowed ? <Text>Tenstorrent servers are selected. The solver places Galaxy systems from the certified specification and the intended workload.</Text> : null}
                {rolePlan(plan, "worker") ? <Text>Worker. {allocationSentence(rolePlan(plan, "worker"))}</Text> : null}
                <LinkButton href={open(["hardware"])} variant={layer === "hardware" ? "primary" : "secondary"}>Details</LinkButton>
              </div>
            </LayerCard.Primary>
          </LayerCard>
          <LayerCard className="mt-3">
            <LayerCard.Secondary>
              <Text bold>Resources layer</Text>
              {layer === "resources" ? <Badge>Open</Badge> : null}
            </LayerCard.Secondary>
            <LayerCard.Primary>
              <div className="flex flex-col gap-3">
                <Text>{power.watts ? `Published supply ${formatWatts(power.watts)}.` : "No published supply."} {power.graph.filter((row) => row.estimated && row.estimated_w).map((row) => `${row.label} estimated ${formatWatts(row.estimated_w)}.`).join(" ")}</Text>
                <LinkButton href={open(["resources"])} variant={layer === "resources" ? "primary" : "secondary"}>Details</LinkButton>
              </div>
            </LayerCard.Primary>
          </LayerCard>
        </Grid>
      </LayerCard>
      {layer === "software" ? <LayerCard className="p-4" style={panel}>
        <Text as="h2" bold>Selected products</Text>
        <Text>Prices stay off the hardware bill.</Text>
        {driftRows().map((row) => <Text key={`${row.kind}:${row.target}:${row.detail}`}>
          <Badge>Drift</Badge> {row.detail} {String(row.target || "").startsWith("http") ? <Link href={row.target} target="_blank" rel="noopener noreferrer">{row.target}</Link> : row.target}
        </Text>)}
        {softwareGroups.length ? <Grid variant="2up" gap="sm">
          {softwareGroups.map((group) => <LayerCard key={group.id} className="mt-3">
            <LayerCard.Secondary>
              <Text bold>{group.label}</Text>
              {softwareGroup && softwareGroup.id === group.id ? <Badge>Open</Badge> : null}
            </LayerCard.Secondary>
            <LayerCard.Primary>
              <div className="flex flex-col gap-3">
                <Text>{group.products.map((row) => row.label).join(", ")}.</Text>
                <LinkButton href={open(["software", group.id])} variant={softwareGroup && softwareGroup.id === group.id ? "primary" : "secondary"}>Details</LinkButton>
              </div>
            </LayerCard.Primary>
          </LayerCard>)}
        </Grid> : <Text>No software products are selected.</Text>}
      </LayerCard> : null}
      {softwareGroup ? <LayerCard className="p-4" style={panel}>
        <Text as="h2" bold>{softwareGroup.label}</Text>
        <Grid variant="2up" gap="sm">
          {softwareGroup.products.map((row) => <LayerCard key={row.id} className="mt-3">
            <LayerCard.Secondary>
              <Text bold>{row.label}</Text>
              {softwareProduct && softwareProduct.id === row.id ? <Badge>Open</Badge> : null}
            </LayerCard.Secondary>
            <LayerCard.Primary>
              <div className="flex flex-col gap-3">
                <Text>{row.value}</Text>
                {capabilitiesFor(row.id).length ? <Text>{capabilitiesFor(row.id).map((item) => item.label).join(", ")}.</Text> : null}
                {requirementsFor(row.id).length ? <Text>{requirementsFor(row.id).map((item) => item.detail).join(" ")}</Text> : <Text>No core or memory requirement is published for this product.</Text>}
                <LinkButton href={open(["software", softwareGroup.id, row.id])} variant={softwareProduct && softwareProduct.id === row.id ? "primary" : "secondary"}>Details</LinkButton>
              </div>
            </LayerCard.Primary>
          </LayerCard>)}
        </Grid>
      </LayerCard> : null}
      {softwareProduct ? <LayerCard className="p-4" style={panel}>
        <LayerCard.Secondary>
          <Text as="h2" bold>{softwareProduct.label}</Text>
        </LayerCard.Secondary>
        <LayerCard.Primary>
          <div className="flex flex-col gap-3">
            <Text>{softwareProduct.value}</Text>
            {(softwareProduct.features || []).map((feature) => <Text key={feature}>{feature}</Text>)}
            <Text>{softwareProduct.note}</Text>
            {plan ? <Text>{plan.objective} {plan.objective_roles.length ? `Roles in the objective: ${plan.objective_roles.join(", ")}.` : "No role is in the CCU objective."} {plan.flash ? "Flash is requested." : ""}</Text> : null}
            <Text>Not on the hardware bill.</Text>
            {capabilitiesFor(softwareProduct.id).map((item) => <div key={item.id}>
              <Text bold>{item.label}</Text>
              <Text><Badge>Published</Badge> {item.detail}</Text>
              <Link href={item.url} target="_blank" rel="noopener noreferrer">Product page</Link>
            </div>)}
            {requirementsFor(softwareProduct.id).length ? requirementsFor(softwareProduct.id).map((item) => <div key={item.id}>
              <Text bold>{item.label}</Text>
              <Text><Badge>Published</Badge> {item.detail}</Text>
              <Link href={item.url} target="_blank" rel="noopener noreferrer">Requirement page</Link>
            </div>) : <Text>No core or memory requirement is published for this product.</Text>}
            {String(softwareProduct.url || "").startsWith("http") ? <Link href={softwareProduct.url} target="_blank" rel="noopener noreferrer">{softwareProduct.label} product page</Link> : null}
          </div>
        </LayerCard.Primary>
      </LayerCard> : null}
      {layer === "hardware" ? <LayerCard className="p-4" style={panel}>
        <Text as="h2" bold>Racks</Text>
        <Text>What is deployed in each enclosure. Details opens that rack.</Text>
        <Grid variant="2up" gap="sm">
          {racks.map((key) => {
            const row = summary(key);
            const title = key === "allowance" ? "Allowance" : `Rack ${key}`;
            const formOf = (sku) => ((chassis[sku] && chassis[sku].parts) || []).find((item) => item.id === "form");
            return <LayerCard key={key} className="mt-3">
              <LayerCard.Secondary>
                <Text bold>{title}</Text>
                <Text>{row.count} systems. {row.units}U{row.watts ? `. ${formatWatts(row.watts)} published` : ""}.</Text>
                {rackKey === key ? <Badge>Open</Badge> : null}
              </LayerCard.Secondary>
              <LayerCard.Primary>
                <div className="flex flex-col gap-3">
                  {inRack(key).map((line) => <div key={`${line.role}~${line.sku}`}>
                    <Text bold>{line.quantity} × {line.sku}</Text>
                    <Text><Badge>{line.role}</Badge>{formOf(line.sku) ? ` ${formOf(line.sku).spec}` : ""}{line.power_w ? `. ${formatWatts(line.power_w)} each` : ""}</Text>
                    {allocationSentence(rolePlan(plan, line.role)) ? <Text>{allocationSentence(rolePlan(plan, line.role))}</Text> : null}
                  </div>)}
                  <LinkButton href={open(["hardware", key])} variant={rackKey === key ? "primary" : "secondary"}>Details</LinkButton>
                </div>
              </LayerCard.Primary>
            </LayerCard>;
          })}
        </Grid>
      </LayerCard> : null}
      {layer === "hardware" && rackKey ? <LayerCard className="p-4" style={panel}>
        <Text as="h2" bold>{rackKey === "allowance" ? "Allowance" : `Rack ${rackKey}`}</Text>
        <Text>{summary(rackKey).count} systems. {summary(rackKey).units}U{summary(rackKey).watts ? `. ${formatWatts(summary(rackKey).watts)} published` : ""}.</Text>
        <Grid variant="2up" gap="sm">
          {chosen.map((row) => {
            const key = `${row.role}~${row.sku}`;
            const sheetFor = chassis[row.sku];
            const form = sheetFor && (sheetFor.parts || []).find((item) => item.id === "form");
            const supply = sheetFor && (sheetFor.parts || []).find((item) => item.id === "power");
            return <LayerCard key={key} className="mt-3">
              <LayerCard.Secondary>
                <Text bold>{row.quantity} × {row.sku}</Text>
                {serverKey === key ? <Badge>Open</Badge> : null}
              </LayerCard.Secondary>
              <LayerCard.Primary>
                <div className="flex flex-col gap-3">
                  <Text><Badge>{row.role}</Badge> {ROLE_REASON[row.role] || "Deployed in this enclosure."}</Text>
                  {allocationSentence(rolePlan(plan, row.role)) ? <Text>{allocationSentence(rolePlan(plan, row.role))}</Text> : null}
                  {form ? <Text>{form.spec}</Text> : null}
                  {supply ? <Text>{supply.spec}</Text> : (row.power_w ? <Text>{formatWatts(row.power_w)} on the placement.</Text> : null)}
                  <LinkButton href={open(["hardware", rackKey, key])} variant={serverKey === key ? "primary" : "secondary"}>Details</LinkButton>
                </div>
              </LayerCard.Primary>
            </LayerCard>;
          })}
        </Grid>
      </LayerCard> : null}
      {server ? <LayerCard className="p-4" style={panel}>
        <Text as="h2" bold>{server.sku}</Text>
        <Text><Badge>{server.role}</Badge> {server.quantity} in this enclosure.</Text>
        {sheet && String(sheet.url || "").startsWith("http") ? <div className="mt-2"><Link href={sheet.url} target="_blank" rel="noopener noreferrer">{({ colfax: "Colfax", icc: "ICC", liqid: "Liqid", vast: "VAST", tenstorrent: "Tenstorrent" })[sheet.vendor] || sheet.vendor} product page</Link></div> : null}
        <Grid variant="2up" gap="sm">
          {parts.map((row) => <LayerCard key={row.id} className="mt-3">
            <LayerCard.Secondary>
              <Text bold>{row.label}</Text>
              {part && part.id === row.id ? <Badge>Open</Badge> : null}
            </LayerCard.Secondary>
            <LayerCard.Primary>
              <div className="flex flex-col gap-3">
                <Text>{row.id === "system_gb" && /^\d+$/.test(row.spec) ? `${row.spec} GB` : row.spec}</Text>
                {row.id === "cpu" || row.id === "memory" || row.id === "system_gb" ? <Text>{allocationSentence(rolePlan(plan, server.role))}</Text> : null}
                <Text><Badge>Published</Badge></Text>
                <LinkButton href={open(["hardware", rackKey, serverKey, row.id])} variant={part && part.id === row.id ? "primary" : "secondary"}>Details</LinkButton>
              </div>
            </LayerCard.Primary>
          </LayerCard>)}
        </Grid>
      </LayerCard> : null}
      {part ? <LayerCard className="p-4" style={panel}>
        <SpecSheet sheet={sheet} part={part} server={server} here={here} step={step} fit={fit} />
      </LayerCard> : null}
      {layer === "resources" ? <LayerCard className="p-4" style={panel}>
        <Text as="h2" bold>Resources</Text>
        <Text>{power.watts ? `Published supply ${formatWatts(power.watts)}` : "No published supply."} The chassis supply is not split.</Text>
        {power.graph.map((row) => {
          const shown = row.estimated && row.estimated_w ? row.estimated_w : (row.published ? row.watts : 0);
          return <Meter key={row.label} label={row.label} value={power.chartTotal ? Math.round((100 * shown) / power.chartTotal) : 0} customValue={shown ? (row.estimated && !row.published ? `estimated ${formatWatts(shown)}` : formatWatts(shown)) : "not published"} showValue={false} />;
        })}
      </LayerCard> : null}
    </div>
  </>);
}

function DecisionCard({ title, figure, heuristic, children }) {
  return (
    <LayerCard className="p-4" data-heuristic={heuristic || undefined}>
      <Text as="h2" bold>{title}</Text>
      {figure ? <div className="mt-2"><Badge>{figure}</Badge></div> : null}
      <div className="mt-2">{children}</div>
    </LayerCard>
  );
}

function page(answer) {
  const step = budgetOf(answer.budget);
  const askedRacks = String(Math.min(3, Math.max(1, Number(answer.racks) || 1)));
  const fit = racksFor(step, askedRacks);
  const askedFlow = Boolean(answer.flow);
  const billedFlow = step.millions > 0 && askedFlow;
  const billedRacks = String(fit.racks);
  const sizedGpus = answer.liqid && GPU_STOPS.includes(Number(answer.gpus)) ? Number(answer.gpus) : 0;
  const gpus = sizedGpus || gpuCount(step);
  const material = answer.material || "tb";
  const flowNote = askedFlow && !billedFlow ? "Flow management is a Cloudera subscription. Self-support leaves it off." : "";
  const here = {
    budget: step.index,
    racks: askedRacks,
    vastAllowed: Boolean(answer.vastAllowed) && (material === "pb" || material === "2pb") && !(answer.ddn && material === "2pb"),
    ddn: Boolean(answer.ddn) && material === "2pb" && !answer.vastAllowed,
    rsl: answer.rsl === "hosted" || answer.rsl === "onsite" ? answer.rsl : "",
    liqid: Boolean(answer.liqid),
    gpus: answer.liqid && GPU_STOPS.includes(Number(answer.gpus)) ? Number(answer.gpus) : 0,
    cxl: answer.liqid && CXL_STOPS.includes(Number(answer.cxl)) ? Number(answer.cxl) : 0,
    workstationAllowed: Boolean(answer.workstationAllowed),
    cerebras: cerebrasSelected(answer.cerebras),
    cerebrasAllowed: cerebrasSelected(answer.cerebras).length > 0,
    tenstorrent: tenstorrentSelected(answer.tenstorrent).length ? tenstorrentSelected(answer.tenstorrent) : (answer.galaxyAllowed ? ["servers"] : []),
    galaxyAllowed: tenstorrentSelected(answer.tenstorrent).includes("servers") || Boolean(answer.galaxyAllowed),
    models: selectedModels(answer.models),
    coguardCli: Boolean(answer.coguardCli),
    coguardGithub: Boolean(answer.coguardGithub),
    coguardCloudera: Boolean(answer.coguardCloudera) && ["awc", "base", "cai", "efm", "cfm", "csa", "csm"].some((slug) => answer[slug]),
    massed: massedArchitectures().some((name) => name.toLowerCase() === answer.massed) ? answer.massed : "",
    rlc: RLC.some((row) => row[0] === answer.rlc) && rlcEnabled(answer.rlc, step) ? answer.rlc : "",
    weathership: Boolean(answer.weathership) && clouderaEnabled("weathership", step, Boolean(answer.base)),
    awc: Boolean(answer.awc) && clouderaEnabled("awc", step, Boolean(answer.base)),
    base: Boolean(answer.base) && clouderaEnabled("base", step, true),
    cai: Boolean(answer.cai) && clouderaEnabled("cai", step, Boolean(answer.base)),
    efm: Boolean(answer.efm) && clouderaEnabled("efm", step, Boolean(answer.base)),
    cfm: Boolean(answer.cfm) && clouderaEnabled("cfm", step, Boolean(answer.base)),
    csa: Boolean(answer.csa) && clouderaEnabled("csa", step, Boolean(answer.base)),
    csm: Boolean(answer.csm) && clouderaEnabled("csm", step, Boolean(answer.base)),
    fuzzball: Boolean(answer.fuzzball),
    stratum: Boolean(answer.stratum),
    apptainer: Boolean(answer.apptainer),
    warewulf: Boolean(answer.warewulf),
    ascender: Boolean(answer.ascender),
    summary: false,
    dataScience: Boolean(answer.dataScience),
    graphAnalysis: Boolean(answer.graphAnalysis),
    postTraining: Boolean(answer.postTraining),
    flow: askedFlow,
    material,
  };
  const rslKw = here.rsl === "hosted" ? 0.5 * Number(billedRacks) : 0;
  const rackChoices = [1, 2, 3].map((count) => ({
    href: pathFor({ ...here, racks: String(count) }),
    on: String(count) === askedRacks,
    label: `${count} ${count === 1 ? "rack" : "racks"}`,
  }));
  const storeChoices = STORE.map(([id, label]) => ({
    href: pathFor({ ...here, material: id }),
    on: material === id,
    label,
  }));
  const vastHref = pathFor({ ...here, vastAllowed: !here.vastAllowed, ddn: false });
  const ddnHref = pathFor({ ...here, ddn: !here.ddn, vastAllowed: false });
  const cerebrasChoice = (id) => {
    const selected = cerebrasSelected(here.cerebras);
    const next = selected.includes(id) ? selected.filter((item) => item !== id) : selected.concat(id);
    return { href: pathFor({ ...here, cerebras: next, cerebrasAllowed: next.length > 0 }), on: selected.includes(id) };
  };
  const massedChoice = (name) => {
    const slug = name.toLowerCase();
    return { href: pathFor({ ...here, massed: here.massed === slug ? "" : slug }), on: here.massed === slug };
  };
  const massedOffer = optimizedMassed(here.massed);
  const tenstorrentChoice = (category) => {
    const selected = tenstorrentSelected(here.tenstorrent);
    const next = selected.includes(category) ? selected.filter((item) => item !== category) : selected.concat(category);
    return {
      href: pathFor({ ...here, tenstorrent: next, galaxyAllowed: next.includes("servers") }),
      on: selected.includes(category),
      label: category === "servers" ? "Servers" : category === "workstations" ? "Workstations" : "Cards",
    };
  };
  const modelChoice = (slug, token) => {
    const current = (here.models && here.models[slug]) || [];
    const next = current.includes(token) ? current.filter((item) => item !== token) : current.concat(token);
    const models = { ...here.models, [slug]: next };
    if (!next.length) delete models[slug];
    return { href: pathFor({ ...here, models }), on: current.includes(token) };
  };
  const enterprise = step.inference && step.millions >= 1;
  const rslChoice = (deployment) => ({
    href: pathFor({ ...here, rsl: here.rsl === deployment ? "" : deployment }),
    on: here.rsl === deployment,
    label: deployment === "hosted" ? "Hosted" : "Onsite",
  });
  const liqidChoice = {
    href: pathFor({ ...here, liqid: !here.liqid, gpus: here.liqid ? 0 : here.gpus, cxl: here.liqid ? 0 : here.cxl }),
    on: here.liqid,
    label: here.liqid ? "Liqid on" : "Liqid",
  };
  const gpuChoices = GPU_STOPS.map((count) => ({
    href: here.liqid ? pathFor({ ...here, gpus: here.gpus === count ? 0 : count }) : pathFor(here),
    on: here.gpus === count,
    label: String(count),
  }));
  const cxlChoices = CXL_STOPS.map((size) => ({
    href: here.liqid ? pathFor({ ...here, cxl: here.cxl === size ? 0 : size }) : pathFor(here),
    on: here.cxl === size,
    label: String(size),
  }));
  const capabilityChoices = [
    { href: pathFor({ ...here, dataScience: !here.dataScience }), on: here.dataScience, label: here.dataScience ? "Data science on" : "Data science" },
    { href: pathFor({ ...here, graphAnalysis: !here.graphAnalysis }), on: here.graphAnalysis, label: here.graphAnalysis ? "Graph analysis on" : "Graph analysis" },
    { href: pathFor({ ...here, postTraining: !here.postTraining }), on: here.postTraining, label: here.postTraining ? "Post-training on" : "Post-training" },
    { href: pathFor({ ...here, flow: !askedFlow }), on: askedFlow, label: askedFlow ? "Flow management on" : "Add flow management" },
  ];
  const budgetChoices = BUDGETS.map((row, index) => ({
    href: pathFor({ ...here, budget: index }),
    on: index === step.index,
    label: String(row.millions),
    title: row.title,
  }));
  // Liqid size card, 14 Oct 2026: base + per GPU + per chassis + memory bundles.
  const liqid = { base: 7625000, perGpu: 3700000, perChassis: 5670000, perMem: 1993200 };
  const liqidCents = (units) => {
    if (units < 4 || units > 30 || (units - 4) % 2) return null;
    const chassis = Math.ceil(units / 10);
    const bundles = Math.max(0, Math.floor((units - 4) / 4));
    return liqid.base + units * liqid.perGpu + chassis * liqid.perChassis + bundles * liqid.perMem;
  };
  const money = (cents) => {
    const dollars = Math.floor(cents / 100);
    const rem = cents % 100;
    const body = dollars.toLocaleString("en-US");
    return rem ? `$${body}.${String(rem).padStart(2, "0")}` : `$${body}`;
  };
  const priceRows = [];
  if (Number(billedRacks) >= 2) {
    priceRows.push(["Four-node chassis, base platform", 925650, "Colfax CX22865g-X6. Processors and memory are not included."]);
  }
  if (step.millions === 0) {
    if (material === "tb") {
      priceRows.push(["Ceph shelf", 257433, "Colfax CX31612s-E1-JBOD, 16 bays, 3U. The configure tab lists a Seagate Exos hard drive for each bay, none selected, and publishes no drive price."]);
    } else {
      priceRows.push(["Ceph shelf", 938929, "Colfax CX46012s-P12-JBOD, 60 bays, 4U. Base platform, drives not included. The shelf is empty until the bays have disks."]);
    }
  }
  const accelCents = gpus ? liqidCents(gpus) : null;
  if (accelCents != null) {
    priceRows.push(["Inference system", accelCents, `Priced from the Liqid size card at ${gpus} units. Tenstorrent lists at $160,000 and stays off this bill. TPU prices are not published. 3-year slot license, warranty, and install are included in the Liqid figure.`]);
  }
  const publishedCents = priceRows.reduce((sum, row) => sum + (row[1] || 0), 0);

  const budgetCents = step.millions * 100000000;
  const softwareRows = step.millions === 0
    ? [["Self-support", "$0", "Weathership. Open source, no Cloudera subscription."]]
    : [["Street value", money(budgetCents), "Planning estimate for this build. On-premises list rates are not published."]];
  if (here.weathership && step.millions > 0) {
    softwareRows.push(["Weathership", "in the ask", "Support for this deployment. Not a Cloudera subscription."]);
  }
  const clouderaPicked = CLOUDERA.filter(([slug]) => slug !== "weathership" && here[slug]);
  if (clouderaPicked.length) {
    softwareRows.push(["Cloudera", clouderaPicked.map((row) => row[1]).join(", "), "Selected for this stop. On-premises rates are not published."]);
  }
  const ciqPicked = CIQ.filter(([slug]) => here[slug]);
  for (const [slug, label] of ciqPicked) {
    const product = (software.products && software.products[slug]) || {};
    const provides = product.value || label;
    const priced = slug === "stratum";
    softwareRows.push([
      label,
      priced ? "Not on this bill" : "Not published",
      `${provides} The design keeps it so agent-mediated reasoning can co-design the cluster and project that into the application. ${priced ? "The published list price stays off this estimate." : "The price is not published."}`,
    ]);
  }
  if (here.dataScience) {
    softwareRows.push(["Data science", "in the ask", "Platform, operational tables, analytic warehouse, open tables, and machine learning."]);
  }
  if (here.graphAnalysis) {
    softwareRows.push(["Graph analysis", "in the ask", "Platform, operational tables, and connected data."]);
  }
  if (billedFlow) {
    softwareRows.push(["Flow Management", "contact sales", "On-premises subscription. The public-cloud CCU rate is a different meter."]);
  }
  if (gpus) {
    softwareRows.push(["GPU acceleration", "not applied", "Published at $7,500 per CGU per year. This GPU is not on the CGU table."]);
  }

  const shelf = material === "tb"
    ? { cents: 257433, note: "Colfax CX31612s-E1-JBOD, 16 bays, 3U. The configure tab lists a Seagate Exos hard drive for each bay, none selected, and publishes no drive price." }
    : { cents: 938929, note: "Colfax CX46012s-P12-JBOD, 60 bays, 4U. Base platform, drives not included. The shelf is empty until the bays have disks." };
  const hbm = (units) => units * 144;
  const fits = (units) => hbm(units) >= 1061;
  const vastOn = here.vastAllowed && (material === "pb" || material === "2pb");
  const ozoneOn = here.base && step.millions >= 1 && !vastOn;
  const baseOzone = ((storeRequirements.includes_ozone || []).find((row) => row.product === "base") || {}).quote || "";
  const cephCheck = ((storeRequirements.includes_ceph || []).find((row) => row.product === "cloud-core") || {}).quote || "";
  const cover = vastOn
    ? "VAST. Ozone is not the selected store"
    : ozoneOn
      ? baseOzone
      : step.millions >= 1
        ? `no Base deployment. ${baseOzone} CDP Base is not selected`
        : "Ceph";
  const softwareDetail = step.millions === 0
    ? "The software estimate is $0. Self-support does not buy a Cloudera subscription."
    : `The software estimate for this ${Number(billedRacks)}-rack build is ${money(budgetCents)}. It covers ${cover.endsWith(".") ? cover : `${cover}.`} On-premises list rates are not published, so this is the planning figure, not a sum of list prices.`;
  const inferenceDetail = !gpus
    ? "This stop does not price a Liqid card."
    : fits(gpus)
      ? `${gpus} inference units hold ${hbm(gpus).toLocaleString("en-US")} GB. The checkpoint is about 1,061 GB, so this card holds Mistral Large 4. The Liqid list price is ${money(liqidCents(gpus))}.`
      : `${gpus} inference units hold ${hbm(gpus).toLocaleString("en-US")} GB. The checkpoint is about 1,061 GB, so this card does not hold Mistral Large 4. The list price of this card is ${money(liqidCents(gpus))}.`;
  const postTrainingDetail = here.postTraining
    ? (fits(gpus)
      ? "Adapter post-training reuses this inference system. Added capital is $0. Full post-training is 16,000 GB. Thirty units hold 4,320 GB, so that job does not fit a priced card."
      : `Post-training needs 8 units, 1,152 GB, to hold the 1,061 GB checkpoint. This stop prices ${gpus} units. That gap is hardware, not a Cloudera allocation.`)
    : "";
  const objectStoreDetail = [
    vastOn ? "VAST is the selected store." : "",
    baseOzone && (ozoneOn || !here.base) ? baseOzone : "",
    !here.base && step.millions >= 1 ? "CDP Base is not selected." : "",
    ozoneOn ? "Ceph is the store on the self-support levels. This stop uses Ozone, so the Ceph shelf is not on the bill." : "",
    here.awc && cephCheck ? `Cloud Core, within Anywhere Cloud, checks its storage cluster with ${cephCheck}.` : "",
    !vastOn && !ozoneOn && step.millions === 0 ? `Ceph uses one Colfax shelf: ${shelf.note} The base price is ${money(shelf.cents)}.` : "",
  ].filter(Boolean).join(" ");
  const objectFigure = vastOn ? "VAST" : ozoneOn ? "Ozone" : step.millions >= 1 ? "Rejected" : money(shelf.cents);
  const storeChoice = storageChoice(step, Number(billedRacks), material, here.dataScience, here.graphAnalysis, here.postTraining, vastOn, here.base);
  const dumText = dumDetail(step, storeChoice, here.vastAllowed && (material === "pb" || material === "2pb"));
  const vastDetail = "VAST is a step, not a slope. Its price is not in the schedule.";
  const ddnDetail = "DDN is selected. Its price is not in the schedule.";
  const lineCards = priceRows.filter((row) => row[0] !== "Ceph shelf" && row[0] !== "Inference system");
  const extensionCards = [
    enterprise && here.cerebrasAllowed ? { heuristic: "cerebras_step", title: "Cerebras allowance", detail: cerebrasDetail(true) } : null,
    enterprise && here.galaxyAllowed ? { heuristic: "galaxy_step", title: "Galaxy allowance", detail: galaxyDetail(true, true) } : null,
  ].filter(Boolean);
  if (answer.summary) return summaryDocument(step, here);
  if (answer.lineup) return lineupDocument(step, { ...here, lineup: true, lineupTrail: answer.lineupTrail || [] }, fit);
  if (answer.ccu) return ccuDocument(step, here, billedRacks, billedFlow);
  const dark = darkStops(step);
  const shares = footprintOptions(here, step, material);
  const selectedShares = shares.reduce((sum, row) => sum + row.weight, 0);
  const extraFill = extraRackFill(selectedShares, shares.length, dark.length);
  const power = envelopePower(here, step, fit);
  const coverage = lineupCoverage(here);
  const projection = selectionProjection(step, here, answer);
  return shell(step.title, <>
    <ConfigurationCrumbs here={here} step={step} />
    <Brand />
    <Text variant="heading" size="lg" as="h1">{step.title}</Text>
    <div className="mt-4 grid gap-3 md:gap-4">
      <Grid variant="2-1" gap="base">
      <LayerCard className="p-4">
        <Text as="h2" bold>Software budget</Text>
        <div className="grid grid-cols-7 gap-1" aria-label="Fibonacci software budget">
          {budgetChoices.map((choice) => <ChoiceLink key={choice.href} href={choice.href} on={choice.on} title={choice.title} fill>{choice.label}</ChoiceLink>)}
        </div>
        <Text>{step.story}</Text>
        <div className="flex flex-nowrap gap-2 overflow-x-auto">
          <ChoiceLink href={pathFor({ ...here, weathership: !here.weathership })} on={here.weathership}>Weathership</ChoiceLink>
        </div>
        <Text as="h2" bold>Cloudera</Text>
        <div className="flex flex-nowrap gap-2 overflow-x-auto">
          {["awc", "base", "cai", "efm"].map((slug) => {
            const label = CLOUDERA.find((row) => row[0] === slug)[1];
            const enabled = clouderaEnabled(slug, step, here.base);
            return <ChoiceLink key={slug} href={pathFor({ ...here, [slug]: !here[slug] })} on={here[slug]} disabled={!enabled} title={enabled ? undefined : clouderaTitle(slug, step)}>{label}</ChoiceLink>;
          })}
        </div>
        <Text as="h2" bold>Operators</Text>
        <div className="flex flex-nowrap gap-2 overflow-x-auto" aria-label="Operators">
          {["cfm", "csa", "csm"].map((slug) => {
            const label = CLOUDERA.find((row) => row[0] === slug)[1];
            const enabled = clouderaEnabled(slug, step, here.base);
            return <ChoiceLink key={slug} href={pathFor({ ...here, [slug]: !here[slug] })} on={here[slug]} disabled={!enabled} title={enabled ? undefined : clouderaTitle(slug, step)}>{label}</ChoiceLink>;
          })}
        </div>
        <Text as="h2" bold>CoGuard ISPM</Text>
        <div className="flex flex-wrap gap-2" aria-label="CoGuard ISPM">
          <ChoiceLink href={pathFor({ ...here, coguardCli: !here.coguardCli })} on={here.coguardCli}>CLI</ChoiceLink>
          <ChoiceLink href={pathFor({ ...here, coguardGithub: !here.coguardGithub })} on={here.coguardGithub}>GitHub</ChoiceLink>
          <ChoiceLink href={pathFor({ ...here, coguardCloudera: !here.coguardCloudera })} on={here.coguardCloudera} disabled={!["awc", "base", "cai", "efm", "cfm", "csa", "csm"].some((slug) => here[slug])} title={["awc", "base", "cai", "efm", "cfm", "csa", "csm"].some((slug) => here[slug]) ? undefined : "Select a Cloudera product to enable CoGuard for Cloudera."}>Cloudera</ChoiceLink>
        </div>
        <Text as="h2" bold>CIQ</Text>
        <div className="flex flex-wrap gap-2">
          {RLC.map(([slug, label]) => <ChoiceLink key={slug} href={pathFor({ ...here, rlc: here.rlc === slug ? "" : slug })} on={here.rlc === slug} disabled={!rlcEnabled(slug, step)} title={rlcEnabled(slug, step) ? undefined : rlcTitle(slug)}>{label}</ChoiceLink>)}
        </div>
        <Text as="h2" bold>Orchestration</Text>
        <div className="flex flex-nowrap gap-2 overflow-x-auto" aria-label="Orchestration">
          {CIQ_ORCHESTRATION.map(([slug, label]) => <ChoiceLink key={slug} href={pathFor({ ...here, [slug]: !here[slug] })} on={here[slug]}>{label}</ChoiceLink>)}
        </div>
        <Text as="h2" bold>Automation</Text>
        <div className="flex flex-nowrap gap-2 overflow-x-auto" aria-label="Automation">
          {CIQ_AUTOMATION.map(([slug, label]) => <ChoiceLink key={slug} href={pathFor({ ...here, [slug]: !here[slug] })} on={here[slug]}>{label}</ChoiceLink>)}
        </div>
        <Text>RLC+ is free. RLC Pro lists at $350, $600, or $825 per node per year. RLC Pro AI and RLC Pro Hardened list at $775 or $1,000. The support tier and the node count are not on this bill.</Text>
        <Text>Fuzzball, Stratum Pro, and Apptainer Pro orchestrate the stack. Warewulf Pro and Ascender Pro provision and automate it.</Text>
        <Text>Weathership is available at every stop. AWC and CDP Base open at one million supported. AWC does not require CDP Base, and Base stays the user's choice. CAI can toggle once inference is selected and Base is on. <Link href="https://www.cloudera.com/products/data-in-motion/edge-management.html" target="_blank" rel="noopener noreferrer">EFM <Link.ExternalIcon /></Link> opens above two million. Operators are Flow Management at three million, Streaming Analytics at five million, and Streams Messaging at eight million. CAI and Edge Management require CDP Base. The operators do not. On-premises rates are not published.</Text>
        <div data-selection={projection} className="mt-3 w-full min-w-0 max-w-full">
          <ClipboardText text={projection} className="w-full max-w-full" labels={{ copyAction: "Copy to clipboard" }} />
        </div>
      </LayerCard>
      <LayerCard className="p-4">
        <Text as="h2" bold>Budgeted racks</Text>
        <div className="grid grid-cols-3 gap-1" aria-label="Budgeted racks">
          {rackChoices.map((choice) => <ChoiceLink key={choice.href} href={choice.href} on={choice.on} fill>{choice.label}</ChoiceLink>)}
        </div>
        <Text as="h2" bold>Storage</Text>
        <div className="flex flex-wrap gap-2" aria-label="Store size">
          {storeChoices.map((choice) => <ChoiceLink key={choice.href} href={choice.href} on={choice.on}>{choice.label}</ChoiceLink>)}
        </div>
        <Text as="h2" bold>Appliance</Text>
        <div className="flex flex-wrap gap-2" aria-label="Appliance">
          <ChoiceLink href={vastHref} on={here.vastAllowed} disabled={material === "tb"} title={material === "tb" ? "VAST fits at Petabytes." : undefined}>VAST</ChoiceLink>
          <ChoiceLink href={ddnHref} on={here.ddn} disabled={material !== "2pb"} title={material !== "2pb" ? "DDN fits at Exabytes." : undefined}>DDN</ChoiceLink>
        </div>
        <Text as="h2" bold>RSL</Text>
        <div className="flex flex-wrap gap-2" aria-label="RSL">
          <ChoiceLink href={rslChoice("hosted").href} on={rslChoice("hosted").on}>Hosted</ChoiceLink>
          <ChoiceLink href={rslChoice("onsite").href} on={rslChoice("onsite").on}>Onsite</ChoiceLink>
        </div>
        <Text as="h2" bold>Composable</Text>
        <div className="flex flex-wrap gap-2" aria-label="Liqid">
          <ChoiceLink href={liqidChoice.href} on={liqidChoice.on}>{liqidChoice.label}</ChoiceLink>
        </div>
        <Text as="h2" bold>GPUs</Text>
        <div className="flex flex-wrap gap-2" aria-label="GPU stops">
          {gpuChoices.map((choice) => <ChoiceLink key={choice.label} href={choice.href} on={choice.on} disabled={!here.liqid} title={here.liqid ? undefined : "Turn on Liqid to size GPUs and CXL."}>{choice.label}</ChoiceLink>)}
        </div>
        <Text as="h2" bold>CXL</Text>
        <div className="flex flex-wrap gap-2" aria-label="CXL stops">
          {cxlChoices.map((choice) => <ChoiceLink key={choice.label} href={choice.href} on={choice.on} disabled={!here.liqid} title={here.liqid ? undefined : "Turn on Liqid to size GPUs and CXL."}>{choice.label}</ChoiceLink>)}
        </div>
        <Text as="h2" bold>Tenstorrent</Text>
        <div className="flex flex-wrap gap-2" aria-label="Tenstorrent">
          <ChoiceLink href={tenstorrentChoice("servers").href} on={tenstorrentChoice("servers").on}>Servers</ChoiceLink>
          <ChoiceLink href={tenstorrentChoice("workstations").href} on={tenstorrentChoice("workstations").on}>Workstations</ChoiceLink>
          <ChoiceLink href={tenstorrentChoice("cards").href} on={tenstorrentChoice("cards").on}>Cards</ChoiceLink>
        </div>
      </LayerCard>
      </Grid>
      <LayerCard className="p-4">
        <svg className="mx-auto block h-auto w-full max-w-lg" viewBox="0 0 320 96" role="img" aria-label={`Container for the selected racks${dark.length ? `, plus ${dark.length} dark ${dark.length === 1 ? "rack" : "racks"} for capacity not yet configured` : ""}`}>
          <rect x="8" y="18" width="304" height="64" rx="6" fill="#2a3140" stroke="#e5e8ec" strokeWidth="3" />
          {[1, 2, 3].map((count) => <rect key={count} x={20 + (count - 1) * 36} y="28" width="24" height="44" rx="2" fill={count <= Number(billedRacks) ? "#96a2fc" : "#1b212b"} />)}
          {dark.map((millions, index) => {
            const fraction = Math.min(1, Math.max(0, extraFill - index));
            const height = 44 * fraction;
            return <g key={millions}>
              <rect x={140 + index * 36} y="28" width="24" height="44" rx="2" fill="#090b0e" stroke="#3d4658"><title>{millions} million not yet configured</title></rect>
              {height > 0 ? <rect x={140 + index * 36} y={28 + 44 - height} width="24" height={height} fill="#7c8cff" /> : null}
            </g>;
          })}
          <text x="168" y="14" fill="#e5e8ec" fontSize="12">Rack Unit</text>
        </svg>
        <Text id="rack-power-total" as="h2" bold>{power.watts ? `Racks ${formatWatts(power.watts)}${power.estimated ? " estimated" : ""}` : "Racks"}</Text>
        {power.graph.map((row) => {
          const shown = row.estimated && row.estimated_w ? row.estimated_w : (row.published ? row.watts : (row.estimated ? row.watts : 0));
          return <Meter key={row.label} data-rack-meter={row.label} label={row.label} value={power.chartTotal ? Math.round((100 * shown) / power.chartTotal) : 0} customValue={shown ? (row.estimated && !row.published ? `estimated ${formatWatts(shown)}` : formatWatts(shown)) : "not published"} showValue={false} />;
        })}
        <Text>CPU and memory follow the median processor and DIMM in the discovered inventory. A new part moves the estimate. The chassis supply is not split into those watts.</Text>
        {fit.note ? <Text>{fit.note}</Text> : null}
        {dark.length ? <Text>One dark rack for each stop from 2 million through this one. That capacity is not configured yet. {shares.length ? `${Number.isInteger(selectedShares) ? selectedShares : selectedShares.toFixed(1)} of ${shares.length} unbudgeted options fill ${Number.isInteger(extraFill) ? extraFill : extraFill.toFixed(1)} of ${dark.length} extra racks. Liqid at ${GPU_STOPS[GPU_STOPS.length - 1]} GPUs and CXL at ${CXL_STOPS[CXL_STOPS.length - 1]}, with every other available option on, fills them. A share can be part of a rack. This does not change the power.` : ""}</Text> : null}
      </LayerCard>
      <Grid variant="2up" gap="base">
        <LayerCard className="p-4">
          <Text as="h2" bold>Capabilities</Text>
          <div className="flex flex-wrap gap-2">
            {capabilityChoices.map((choice) => <ChoiceLink key={choice.href} href={choice.href} on={choice.on}>{choice.label}</ChoiceLink>)}
          </div>
          {flowNote ? <Text>{flowNote}</Text> : null}
        </LayerCard>
        <LayerCard className="p-4">
          <Text as="h2" bold>Models</Text>
          <Text>Vendor collections from the Hugging Face Hub. A selected collection stays off the bill.</Text>
          <Text as="h3" bold>Nvidia</Text>
          <div className="flex flex-wrap gap-2" aria-label="Nvidia">
            {((openWeights.providers.find((row) => row.slug === "nvidia") || {}).models || []).map((model) => <ChoiceLink key={model.token} href={modelChoice("nvidia", model.token).href} on={modelChoice("nvidia", model.token).on}>{model.label}</ChoiceLink>)}
          </div>
          <Text as="h3" bold>Mistral</Text>
          <div className="flex flex-wrap gap-2" aria-label="Mistral">
            {((openWeights.providers.find((row) => row.slug === "mistral") || {}).models || []).map((model) => <ChoiceLink key={model.token} href={modelChoice("mistral", model.token).href} on={modelChoice("mistral", model.token).on}>{model.label}</ChoiceLink>)}
          </div>
          <Text as="h3" bold>Thinking Machines</Text>
          <div className="flex flex-wrap gap-2" aria-label="Thinking Machines">
            {((openWeights.providers.find((row) => row.slug === "thinking-machines") || {}).models || []).map((model) => <ChoiceLink key={model.token} href={modelChoice("thinking-machines", model.token).href} on={modelChoice("thinking-machines", model.token).on}>{model.label}</ChoiceLink>)}
          </div>
          <Text as="h3" bold>Prime Intellect</Text>
          <div className="flex flex-wrap gap-2" aria-label="Prime Intellect">
            {((openWeights.providers.find((row) => row.slug === "prime-intellect") || {}).models || []).map((model) => <ChoiceLink key={model.token} href={modelChoice("prime-intellect", model.token).href} on={modelChoice("prime-intellect", model.token).on}>{model.label}</ChoiceLink>)}
          </div>
        </LayerCard>
      </Grid>
      <Text as="h2" bold>Decision support</Text>
      <Grid variant="2-1" gap="base">
        <DecisionCard title="Software estimate" figure={step.millions === 0 ? "$0" : money(budgetCents)} heuristic="software_estimate">
          <Text>{softwareDetail}</Text>
          <Text>Separate from the hardware. Annual subscription.</Text>
          <div className="mt-3">
            <LinkButton href={pathFor({ ...here, ccu: true })} variant="secondary" className="shrink-0">Software rates</LinkButton>
          </div>
        </DecisionCard>
        <DecisionCard title="Published hardware" figure={money(publishedCents)}>
          <Text>CPU cluster, {billedRacks} {billedRacks === "1" ? "rack" : "racks"}.{gpus ? " Inference system." : " The Liqid card is not on this stop."} Unpublished prices stay off this figure.</Text>
        </DecisionCard>
      </Grid>
      <Grid variant="1-2" gap="base">
        <DecisionCard title="Inference fit" figure={gpus ? `${hbm(gpus).toLocaleString("en-US")} GB` : "Not priced"} heuristic="inference_card">
          <Text>{inferenceDetail}</Text>
        </DecisionCard>
        <DecisionCard title="Storage layout" figure={storeChoice.sku} heuristic="storage_class">
          <Text>{storeChoice.detail}</Text>
        </DecisionCard>
      </Grid>
      <Grid variant="1-2-4up" gap="base" aria-label="Decision support">
        <DecisionCard title="Object store" figure={objectFigure} heuristic="ceph_shelf">
          <Text>{objectStoreDetail}</Text>
        </DecisionCard>
        <DecisionCard title="Data under management" figure={step.millions === 0 ? "$0" : "Not published"} heuristic="data_under_management">
          <Text>{dumText}</Text>
        </DecisionCard>
        {vastOn ? <DecisionCard title="VAST" figure="Not in the schedule" heuristic="vast_step">
          <Text>{vastDetail}</Text>
        </DecisionCard> : null}
        {here.ddn ? <DecisionCard title="DDN" figure="Not in the schedule" heuristic="ddn_step">
          <Text>{ddnDetail}</Text>
        </DecisionCard> : null}
        {postTrainingDetail ? <DecisionCard title="Post-training" figure={fits(gpus) ? "$0 added" : `${gpus} units`} heuristic="post_training">
          <Text>{postTrainingDetail}</Text>
        </DecisionCard> : null}
        {extensionCards.map((row) => <DecisionCard key={row.heuristic} title={row.title} figure="Off the bill" heuristic={row.heuristic}>
          <Text>{row.detail}</Text>
        </DecisionCard>)}
        {massedOffer ? <DecisionCard title="Massed part" figure={massedHourly(massedOffer.cents_per_hour)}>
          <Text>The optimizer selects {massedOffer.label} for {massedOffer.architecture}. The monthly total does not include it yet.</Text>
        </DecisionCard> : null}
        {lineCards.map((row) => <DecisionCard key={row[0]} title={row[0]} figure={row[1] == null ? "Not published" : money(row[1])}>
          <Text>{row[2]}</Text>
        </DecisionCard>)}
        {softwareRows.slice(1).map((row) => <DecisionCard key={row[0]} title={row[0]} figure={row[1]}>
          <Text>{row[2]}</Text>
        </DecisionCard>)}
      </Grid>
      <LayerCard className="p-4">
        <Text as="h2" bold>Massed Compute</Text>
        <Text>Architectures with a part in the last inventory read. Newest first. The optimizer selects the part. The monthly total does not include it yet.</Text>
        <div className="flex flex-wrap gap-2" aria-label="Massed Compute">
          {MASSED.some((row) => row.architecture === "Blackwell") ? <ChoiceLink href={massedChoice("Blackwell").href} on={massedChoice("Blackwell").on}>Blackwell</ChoiceLink> : null}
          {MASSED.some((row) => row.architecture === "Hopper") ? <ChoiceLink href={massedChoice("Hopper").href} on={massedChoice("Hopper").on}>Hopper</ChoiceLink> : null}
          {MASSED.some((row) => row.architecture === "Ada") ? <ChoiceLink href={massedChoice("Ada").href} on={massedChoice("Ada").on}>Ada</ChoiceLink> : null}
          {MASSED.some((row) => row.architecture === "Ampere") ? <ChoiceLink href={massedChoice("Ampere").href} on={massedChoice("Ampere").on}>Ampere</ChoiceLink> : null}
        </div>
        <Text as="h2" bold>Cerebras</Text>
        <Text>Shared inference models. A selected model stays off the bill.</Text>
        <div className="flex flex-wrap gap-2" aria-label="Cerebras">
          {(cerebrasCatalog.models || []).map((model) => <ChoiceLink key={model.id} href={cerebrasChoice(model.id).href} on={cerebrasChoice(model.id).on}>{model.preview ? `${model.name} Preview` : model.name}</ChoiceLink>)}
        </div>
        <Text bold>By request</Text>
        <div className="flex flex-wrap gap-2" aria-label="Cerebras clusters">
          <ChoiceLink href={cerebrasChoice("clusters").href} on={cerebrasChoice("clusters").on}>Clusters by request</ChoiceLink>
        </div>
      </LayerCard>
      <div>
        <Text>HVAC is {Math.round((power.watts / 1000 + rslKw) * 100) / 100} kW. Equipment power is the published supplies on this configuration. The <Link href="https://rsl-website-dev.b-cdn.net/products/rsru/" target="_blank" rel="noopener noreferrer">Rack Unit</Link> {here.rsl === "hosted" ? `adds ${rslKw} kW` : "is not on this configuration"}. The VAST enclosure maximum is 850 W. A shelf with no published supply does not add watts.</Text>
        <Text>{rack.certified ? `The ontology lists ${rack.units.length} rack units. A Rolling Stock yard fills ${rack.yard.join(" and ")}. ${rack.free.length} units remain. HermiT certified that reservation. ${here.rsl === "hosted" ? "Hosted selects that yard." : here.rsl === "onsite" ? "Onsite is outside the Rack Unit offering, so these racks do not reserve the yard." : "This configuration does not select a Rolling Stock deployment."}` : "The rack region was not certified."}</Text>
        <Text>A regular inspection still finds the 3000 W four-node chassis and the 860 W 1U page. That 1U page is not the HA master. Solid-state or flash for operational tables stays on the servers: the log prefers one dedicated NVMe or SSD, and it cannot sit inside the data directory. {step.millions === 0 ? "Standard storage is Ceph or Ozone." : vastOn ? "The selected store is VAST." : ozoneOn ? baseOzone : `${baseOzone} CDP Base is not selected.`}</Text>
        <LayerCard className="mt-4 p-4" aria-label="Coverage">
          <Text as="h2" bold>Coverage</Text>
          <Text>Recorded baseline for the extensions. A lower rate after a change is quality drift.</Text>
          <Grid variant="2up" gap="sm">
            <LayerCard>
              <LayerCard.Secondary>
                <Text bold>Hardware ontology</Text>
              </LayerCard.Secondary>
              <LayerCard.Primary>
                <div className="flex flex-wrap gap-2">
                  <Badge>{Math.round(quality.hardware.definitional_completeness * 100)}% defined</Badge>
                  <Badge>{Math.round(quality.hardware.bfo_grounded * 100)}% grounded</Badge>
                  <Badge>{quality.hardware.consistent ? "Consistent" : "Unchecked"}</Badge>
                </div>
                <Text>{quality.hardware.n_domain_classes} classes. Annotations {Math.round(quality.hardware.def_annotation_coverage * 100)}%. Realizable uses {quality.hardware.realizable_machinery}.</Text>
              </LayerCard.Primary>
            </LayerCard>
            <LayerCard>
              <LayerCard.Secondary>
                <Text bold>Software ontology</Text>
              </LayerCard.Secondary>
              <LayerCard.Primary>
                <div className="flex flex-wrap gap-2">
                  <Badge>{Math.round(quality.software.definitional_completeness * 100)}% defined</Badge>
                  <Badge>{Math.round(quality.software.bfo_grounded * 100)}% grounded</Badge>
                  <Badge>{quality.software.consistent ? "Consistent" : "No certificate"}</Badge>
                </div>
                <Text>{quality.software.n_domain_classes} classes. Annotations {Math.round(quality.software.def_annotation_coverage * 100)}%. Realizable uses {quality.software.realizable_machinery}.</Text>
              </LayerCard.Primary>
            </LayerCard>
          </Grid>
          <LayerCard className="mt-3">
            <LayerCard.Secondary>
              <Text bold>This lineup</Text>
              <div className="flex flex-wrap gap-2" aria-label="Lineup coverage">
                <Badge>Vendor {coverage.vendor}</Badge>
                <Badge>Inferred {coverage.inference}</Badge>
                <Badge>Relationship {coverage.relationship}</Badge>
                <Badge>Unspecified {coverage.agent}</Badge>
              </div>
            </LayerCard.Secondary>
            <LayerCard.Primary>
              <Text>No value on this lineup is copied from the same label at another vendor. An inferred value is a class entailment, not an installed part. Unspecified values are still open.</Text>
              <div className="mt-3">
                <LinkButton href={pathFor({ ...here, lineup: true })} variant="primary">Inventory lineup</LinkButton>
              </div>
            </LayerCard.Primary>
          </LayerCard>
        </LayerCard>
        <form id="synopsis-form" className="mt-4" action="/synopsis" method="post">
          <Text as="h2" bold>Quantitative synopsis</Text>
          <Text>Email a PDF of the math for this configuration. It includes the allocation objective, the ontology inference for each role, and the certified rack region.</Text>
          <input type="hidden" name="pathname" value={pathFor(here)} />
          <div className="mt-2 flex flex-col gap-2 sm:flex-row">
            <input type="email" name="email" required autoComplete="email" placeholder="Email" aria-label="Email" className="min-h-11 w-full rounded-md border border-kumo-line bg-transparent px-3" />
            <button type="submit" className="min-h-11 shrink-0 rounded-md bg-kumo-brand px-4 text-kumo-on-brand">Email the PDF</button>
          </div>
          <Text id="synopsis-status"></Text>
        </form>
      </div>
    </div>
  </>);
}
