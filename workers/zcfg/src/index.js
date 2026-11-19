// Warp Access sits in front of this worker. The page asks what the work is.
// Storage is named because the two paths reject different heat. Compute vendors stay off the summary card.

const BUDGETS = [
  { millions: 0, inference: false, title: "Self-support", story: "Open source still needs hardware. Weathership supports it. No inference hardware." },
  { millions: 1, inference: false, title: "Supported", story: "One million USD in software. The same hardware." },
  { millions: 1, inference: true, title: "Inference", story: "One million USD in software, plus inference hardware." },
  { millions: 2, inference: true, title: "Two million", story: "Two million USD in software, along with inference hardware." },
  { millions: 3, inference: true, title: "Three million", story: "Three million USD in software, along with inference hardware." },
  { millions: 5, inference: true, title: "Five million", story: "Five million USD in software, along with inference hardware." },
  { millions: 8, inference: true, title: "Eight million", story: "Eight million USD in software, along with inference hardware." },
];

function budgetOf(index) {
  const at = Math.max(0, Math.min(BUDGETS.length - 1, Number(index) || 0));
  return { index: at, ...BUDGETS[at] };
}

function gpuCeiling(step) {
  if (!step.inference) return 0;
  return { 1: 4, 2: 10, 3: 30, 5: 30, 8: 30 }[step.millions];
}

const ML4_UNITS = 8;

function gpuCount(step) {
  const cap = gpuCeiling(step);
  if (!cap) return 0;
  if (cap < ML4_UNITS) return cap;
  return ML4_UNITS;
}

function pathFor(state) {
  const step = budgetOf(state.budget);
  let parts = [];
  if (step.index === 1) parts = ["1m"];
  else if (step.index === 2) parts = ["1m", "inf"];
  else if (step.index > 2) parts = [`${step.millions}m`];
  const racks = Number(state.racks) || 1;
  if (racks !== 1) parts.push("racks", String(Math.min(3, Math.max(2, racks))));
  const perspective = state.perspective || "data-science";
  const material = state.material || "tb";
  const concurrency = Math.max(1, Number(state.concurrency) || 4);
  const pace = state.pace === "overnight" ? "overnight" : "keyboard";
  const resource = ["memory", "throughput", "gpu"].includes(state.resource) ? state.resource : "memory";
  if (state.vastAllowed && material === "2pb") parts.push("vast");
  if (state.flow) parts.push("flow");
  if (state.dataScience) parts.push("data-science");
  if (state.graphAnalysis) parts.push("graph-analysis");
  if (state.postTraining) parts.push("post-training");
  if (perspective !== "data-science" || material !== "tb" || concurrency !== 4 || pace !== "keyboard" || resource !== "memory") {
    parts.push("work", perspective, material, String(concurrency), pace, resource);
  }
  if (step.index === 0) parts = ["self-support", ...parts];
  return `/${parts.join("/")}`;
}

function stateFromPath(pathname) {
  const parts = pathname.split("/").filter(Boolean);
  const state = {
    budget: 0, racks: "1", vastAllowed: false, dataScience: false, graphAnalysis: false, postTraining: false, flow: false,
    perspective: "data-science", material: "tb", concurrency: 4, pace: "keyboard", resource: "memory",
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
  if (parts[0] === "racks" && ["1", "2", "3"].includes(parts[1])) {
    state.racks = parts[1];
    parts.splice(0, 2);
  }
  if (parts[0] === "vast") {
    state.vastAllowed = true;
    parts.shift();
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
  if (parts[0] === "work" && parts.length >= 6) {
    state.perspective = parts[1];
    state.material = parts[2];
    state.concurrency = Math.max(1, Number(parts[3]) || 4);
    state.pace = parts[4] === "overnight" ? "overnight" : "keyboard";
    state.resource = parts[5];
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

const PERSPECTIVES = {
  "data-science": {
    label: "Data science",
    material: "How large are the tables and feature sets?",
    concurrency: "How many people or training jobs at once?",
    pace: "Do they wait at the keyboard, or come back tomorrow?",
    resource: "Is the tight limit memory for interactive work, or GPUs for training?",
    materialNoun: "tables",
    runNoun: "people",
  },
  mbse: {
    label: "Model-based systems engineering",
    material: "How large are the models, requirements, and simulation artifacts?",
    concurrency: "How many engineers are in the model at once?",
    pace: "Trace a requirement now, or batch a verification overnight?",
    resource: "Is the tight limit memory for the model?",
    materialNoun: "models",
    runNoun: "engineers",
  },
  quantitative: {
    label: "Quantitative science",
    material: "How large are the experiment and simulation outputs?",
    concurrency: "How many parameter sweeps are in flight?",
    pace: "An interactive plot, or a sweep that finishes by morning?",
    resource: "Is the tight limit throughput for the sweep?",
    materialNoun: "outputs",
    runNoun: "sweeps",
  },
  chemistry: {
    label: "Computational chemistry",
    material: "How large are the trajectories and checkpoints?",
    concurrency: "How many simulations are in flight?",
    pace: "One long run, or a campaign that finishes overnight?",
    resource: "Is the tight limit GPUs and checkpoint disk?",
    materialNoun: "trajectories",
    runNoun: "simulations",
  },
};

export default {
  async fetch(request) {
    const header = request.headers.get("Cf-Access-Jwt-Assertion");
    if (!header) {
      return new Response("Warp Access is required.\n", { status: 401 });
    }
    const url = new URL(request.url);
    if (url.search) {
      return new Response("Not found\n", { status: 404, headers: { "content-type": "text/plain; charset=utf-8" } });
    }
    const answer = url.pathname === "/" ? stateFromPath("/self-support") : stateFromPath(url.pathname);
    if (url.pathname !== "/" && pathFor(answer) !== url.pathname) {
      return new Response("Not found\n", { status: 404, headers: { "content-type": "text/plain; charset=utf-8" } });
    }
    return new Response(page(answer, design(answer)), {
      headers: { "content-type": "text/html; charset=utf-8" },
    });
  },
};

function design(answer) {
  const notebooks = false;
  const storageLabel = { tb: "Terabytes", pb: "Petabytes", "2pb": "2 PB and up" }[answer.material] || "Terabytes";
  let masters = 0;
  let tablet = 0;
  let executors = 0;
  let control = 0;
  let workers = 0;
  if (notebooks) {
    control = 1;
    workers = Math.max(1, Math.floor((answer.concurrency + 3) / 4));
  } else {
    control = 1;
    masters = 3;
    tablet = { tb: 6, pb: 12, "2pb": 12 }[answer.material] || 6;
    executors = Math.max(2, Math.floor(answer.concurrency / 2));
  }
  let gpus = 0;
  let chassis = 0;
  let accelKw = 0;
  if (answer.resource === "gpu") {
    if (answer.material === "pb" || answer.material === "2pb" || answer.concurrency >= 16) {
      gpus = 30;
      chassis = 3;
      accelKw = 24.15;
    } else {
      gpus = 4;
      chassis = 1;
      accelKw = 4.95;
    }
  }
  const hosts = notebooks ? control + workers : masters + tablet + executors;
  const power = Math.round((hosts * 2.5 + accelKw) * 100) / 100;
  return { notebooks, masters, tablet, executors, control, workers, gpus, chassis, power, storageLabel };
}

function page(answer, shape) {
  const step = budgetOf(answer.budget);
  const askedRacks = String(Math.min(3, Math.max(1, Number(answer.racks) || 1)));
  const fit = racksFor(step, askedRacks);
  const askedFlow = answer.flow;
  answer = { ...answer, racks: String(fit.racks), gpus: gpuCount(step), flow: step.millions > 0 && answer.flow };
  const flowNote = askedFlow && !answer.flow ? "Flow management is a Cloudera subscription. Self-support leaves it off." : "";
  const lens = PERSPECTIVES[answer.perspective];
  const options = Object.entries(PERSPECTIVES)
    .map(([id, row]) => `<option value="${id}"${id === answer.perspective ? " selected" : ""}>${row.label}</option>`)
    .join("");
  const paceText = answer.pace === "keyboard" ? "while they wait" : "by morning";
  const size = { tb: "terabytes of", pb: "petabytes of", "2pb": "2 PB and up of" }[answer.material] || "terabytes of";
  const body = shape.notebooks
    ? `${answer.concurrency} ${lens.runNoun} can work ${paceText} on ${size} ${lens.materialNoun}.`
    : `A shared store holds ${size} ${lens.materialNoun}, and ${answer.concurrency} ${lens.runNoun} finish ${paceText}.`;
  const accel = shape.gpus ? ` An accelerator of ${shape.gpus} GPUs is included.` : "";
  const roles = shape.notebooks
    ? `${shape.control} control node · ${shape.workers} notebook seats`
    : `${shape.masters} masters · ${shape.tablet} storage servers · ${shape.executors} compute seats`;
  const racks = {
    1: { hbom: 2.4, lines: "3 × 1U master, 800 W redundant supply" },
    2: { hbom: 5.4, lines: "Those masters, plus one 2U four-node chassis, 3000 W redundant supply" },
    3: { hbom: 10.35, lines: "That cluster, plus a 4-GPU accelerator at 4.95 kW" },
  };
  const rack = Number(answer.racks) >= 2 ? racks[2] : racks[1];
  const rsl = 0.5 * Number(answer.racks);
  const hvac = Math.round((rack.hbom + rsl) * 100) / 100;
  const here = { ...answer, budget: step.index, racks: askedRacks };
  const rackLinks = [1, 2, 3]
    .map((count) => `<a class="${String(count) === askedRacks ? "on" : ""}" href="${pathFor({ ...here, racks: String(count) })}">${count} ${count === 1 ? "rack" : "racks"}</a>`)
    .join("");
  const vastLink = `<a class="${answer.vastAllowed ? "on" : ""}" href="${pathFor({ ...here, vastAllowed: !answer.vastAllowed })}">${answer.vastAllowed ? "VAST allowed" : "Allow VAST"}</a>`;
  const dataScienceLink = `<a class="${answer.dataScience ? "on" : ""}" href="${pathFor({ ...here, dataScience: !answer.dataScience })}">${answer.dataScience ? "Data science on" : "Data science"}</a>`;
  const graphLink = `<a class="${answer.graphAnalysis ? "on" : ""}" href="${pathFor({ ...here, graphAnalysis: !answer.graphAnalysis })}">${answer.graphAnalysis ? "Graph analysis on" : "Graph analysis"}</a>`;
  const postLink = `<a class="${answer.postTraining ? "on" : ""}" href="${pathFor({ ...here, postTraining: !answer.postTraining })}">${answer.postTraining ? "Post-training on" : "Post-training"}</a>`;
  const flowLink = `<a class="${answer.flow ? "on" : ""}" href="${pathFor({ ...here, flow: !answer.flow })}">${answer.flow ? "Flow management on" : "Add flow management"}</a>`;
  const budgetLinks = BUDGETS.map((row, index) => `<a class="${index === step.index ? "on" : ""}" title="${row.title}" href="${pathFor({ ...here, budget: index })}">${row.millions}</a>`).join("");
  // Liqid size card, 14 Oct 2026: base + per GPU + per chassis + memory bundles.
  const liqid = { base: 7625000, perGpu: 3700000, perChassis: 5670000, perMem: 1993200 };
  const accelGpus = answer.gpus;
  const liqidCents = (gpus) => {
    if (gpus < 4 || gpus > 30 || (gpus - 4) % 2) return null;
    const chassis = Math.ceil(gpus / 10);
    const bundles = Math.max(0, Math.floor((gpus - 4) / 4));
    return liqid.base + gpus * liqid.perGpu + chassis * liqid.perChassis + bundles * liqid.perMem;
  };
  const money = (cents) => {
    const dollars = Math.floor(cents / 100);
    const rem = cents % 100;
    const body = dollars.toLocaleString("en-US");
    return rem ? `$${body}.${String(rem).padStart(2, "0")}` : `$${body}`;
  };
  const priceRows = [];
  if (Number(answer.racks) >= 2) {
    priceRows.push(["Four-node chassis, base platform", 925650, "Colfax CX22865g-X6. Processors and memory are not included."]);
  }
  if (answer.material === "tb") {
    priceRows.push(["Ceph shelf", 257433, "Colfax CX31612s-JBOD, 16 bays, 3U. Base platform, drives not included."]);
  } else {
    priceRows.push(["Ceph shelf", 938929, "Colfax CX46012s-P12-JBOD, 60 bays, 4U. Base platform, drives not included."]);
  }
  const accelCents = accelGpus ? liqidCents(accelGpus) : null;
  if (accelCents != null) {
    priceRows.push(["Inference system", accelCents, `Priced from the Liqid size card at ${accelGpus} units. Tenstorrent and TPU prices are not published. 3-year slot license, warranty, and install are included in the Liqid figure.`]);
  }
  const publishedCents = priceRows.reduce((sum, row) => sum + (row[1] || 0), 0);
  const priceLines = priceRows
    .map((row) => `<p>${row[0]} <strong>${row[1] == null ? "not published" : money(row[1])}</strong>. ${row[2]}</p>`)
    .join("");
  const budgetCents = step.millions * 100000000;
  const softwareRows = step.millions === 0
    ? [["Self-support", "$0", "Weathership. Open source, no Cloudera subscription."]]
    : [["Street value", money(budgetCents), "Starting point for the Cloudera ask. The subscription is negotiated."]];
  if (answer.dataScience) {
    softwareRows.push(["Data science", "in the ask", "Platform, operational tables, analytic warehouse, open tables, and machine learning."]);
  }
  if (answer.graphAnalysis) {
    softwareRows.push(["Graph analysis", "in the ask", "Platform, operational tables, and connected data."]);
  }
  if (answer.flow) {
    softwareRows.push(["Flow Management", "contact sales", "On-premises subscription. The public-cloud CCU rate is a different meter."]);
  }
  if (accelGpus) {
    softwareRows.push(["GPU acceleration", "not applied", "Published at $7,500 per CGU per year. This GPU is not on the CGU table."]);
  }
  const softwareLines = softwareRows
    .map((row) => `<p>${row[0]} <strong>${row[1]}</strong>. ${row[2]}</p>`)
    .join("");
  const shelf = answer.material === "tb"
    ? { cents: 257433, note: "Colfax CX31612s-JBOD, 16 bays, 3U. Base platform, drives not included." }
    : { cents: 938929, note: "Colfax CX46012s-P12-JBOD, 60 bays, 4U. Base platform, drives not included." };
  const hbm = (units) => units * 144;
  const fits = (units) => hbm(units) >= 1061;
  const tradeoffs = [];
  tradeoffs.push({
    heuristic: "software_unpriced",
    detail: "Published Cloudera rates for the selected capabilities sum to $0. Five million is only the stop labeled 5.",
  });
  if (!accelGpus) {
    tradeoffs.push({ heuristic: "inference_card", detail: "No inference hardware on this stop." });
  } else if (fits(accelGpus)) {
    tradeoffs.push({
      heuristic: "inference_card",
      detail: `${accelGpus} inference units hold ${hbm(accelGpus).toLocaleString("en-US")} GB. The checkpoint is about 1,061 GB, so this card holds Mistral Large 4. The Liqid list price is ${money(liqidCents(accelGpus))}.`,
    });
  } else {
    tradeoffs.push({
      heuristic: "inference_card",
      detail: `${accelGpus} inference units hold ${hbm(accelGpus).toLocaleString("en-US")} GB. The checkpoint is about 1,061 GB, so this card does not hold Mistral Large 4. The list price of this card is ${money(liqidCents(accelGpus))}.`,
    });
  }
  if (answer.postTraining) {
    tradeoffs.push({
      heuristic: "post_training",
      detail: fits(accelGpus)
        ? "Adapter post-training reuses this inference system. Added capital is $0. Full post-training is 16,000 GB. Thirty units hold 4,320 GB, so that job does not fit a priced card."
        : `Post-training needs 8 units, 1,152 GB, to hold the 1,061 GB checkpoint. This stop prices ${accelGpus} units. That gap is hardware, not a Cloudera allocation.`,
    });
  }
  tradeoffs.push({
    heuristic: "ceph_shelf",
    detail: `Ceph uses one Colfax shelf: ${shelf.note} The base price is ${money(shelf.cents)}.`,
  });
  tradeoffs.push({
    heuristic: "vast_step",
    detail: answer.material !== "2pb"
      ? "VAST fits at 2 PB and up."
      : answer.vastAllowed
        ? "VAST is a step, not a slope. Its price is not in the schedule."
        : "Allow VAST when the store is 2 PB and up. It will need to be priced in.",
  });
  const tradeoffLines = tradeoffs.map((row) => `<p>${row.detail}</p>`).join("");
  const bars = (origin, kind) =>
    [1, 2, 3]
      .map((count) => {
        const extra = kind === "hvac" ? 0.5 * count : 0;
        const height = (racks[count].hbom + extra) * 3;
        return `<rect x="${origin + (count - 1) * 22}" y="${148 - height}" width="16" height="${height}" fill="${String(count) === answer.racks ? "#96a2fc" : "#3d4658"}"/>`;
      })
      .join("");
  return `<!DOCTYPE html><html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${lens.label}</title>
<style>
  body { margin: 0; background: #090b0e; color: #e5e8ec; font: 1.25rem/1.4 sans-serif; }
  main { max-width: 40rem; margin: 0 auto; padding: 1rem 1rem 3rem; }
  h1 { font-size: 1.7rem; line-height: 1.2; margin: 0.4rem 0; }
  p.choice { margin: 1.2rem 0 0.2rem; font-weight: 650; }
  form, aside, .box { background: #191d22; padding: 1rem; border-radius: 16px; }
  aside { margin: 1rem 0; }
  label { display: block; margin: 1rem 0; }
  select, input { display: block; width: 100%; box-sizing: border-box; margin-top: 0.4rem; font: inherit; padding: 0.8rem; border-radius: 12px; }
  nav.stops { display: flex; gap: 0.4rem; }
  nav.stops a { flex: 1; text-align: center; margin: 0.4rem 0; padding: 0.7rem 0; }
  a, button { display: block; min-height: 3.4rem; margin: 0.6rem 0; padding: 0.8rem 1rem; border-radius: 14px; background: #2a3140; color: #e5e8ec; text-decoration: none; font: inherit; }
  a.on, button { background: #96a2fc; color: #090b0e; border: 0; }
  svg { width: 100%; height: auto; display: block; }
</style></head><body><main>
<p class="choice">Software budget</p>
<nav class="stops" aria-label="Fibonacci software budget">${budgetLinks}</nav>
<p>${step.story}</p>
<h1>${answer.racks} ${answer.racks === "1" ? "rack" : "racks"} of compute</h1>
<svg viewBox="0 0 320 180" role="img" aria-label="Container, power, and HVAC for the selected racks">
  <rect x="8" y="18" width="304" height="64" rx="6" fill="#2a3140" stroke="#e5e8ec" stroke-width="3"/>
  ${[1, 2, 3].map((count) => `<rect x="${20 + (count - 1) * 36}" y="28" width="24" height="44" rx="2" fill="${count <= Number(answer.racks) ? "#96a2fc" : "#1b212b"}"/>`).join("")}
  <text x="150" y="14" fill="#e5e8ec" font-size="12">Rack Unit</text>
  ${bars(16, "bill")}
  <text x="16" y="166" fill="#e5e8ec" font-size="12">Bill ${rack.hbom} kW</text>
  ${bars(180, "hvac")}
  <text x="180" y="166" fill="#e5e8ec" font-size="12">HVAC ${hvac} kW</text>
</svg>
<p class="choice">How many racks</p>
${rackLinks}
${fit.note ? `<p>${fit.note}</p>` : ""}
<p class="choice">Capabilities</p>
${dataScienceLink}
${graphLink}
${postLink}
<p class="choice">Storage</p>
${answer.material === "2pb" ? vastLink : ""}
<p class="choice">Tradeoffs</p>
${tradeoffLines}
<p>Required: CPU cluster, ${answer.racks} ${answer.racks === "1" ? "rack" : "racks"}.${answer.gpus ? " Inference system." : " No inference hardware."}</p>
${answer.material === "2pb" && answer.vastAllowed ? "<p>VAST is a step in the budget, not a slope. The published total stops before it.</p>" : ""}
<aside class="box">
  <p class="choice">Hardware</p>
  <p><strong>${money(publishedCents)}</strong> published</p>
  ${priceLines}
</aside>
<aside class="box">
  <p class="choice">Software</p>
  <p>Separate from the hardware. Annual subscription.</p>
  ${softwareLines}
</aside>
<p>This rack's HVAC is ${hvac} kW. Ceph is the priced Colfax shelf. VAST heat is not in this figure.</p>
<p>${rack.lines}. Equipment is a Colfax or ICC bill. Each <a href="https://rsl-website-dev.b-cdn.net/products/rsru/">Rack Unit</a> adds ${rsl} kW of its own. A regular inspection still finds the 3000 W four-node chassis and an 860 W 1U single-socket page. That 1U page is not the HA master. The 800 W line is the older list class.</p>
<p>HVAC is ${hvac} kW: the compute bill plus the Rack Unit load. Ceph or Ozone: Ceph is the shelf above, and Ozone stays on the workers. VAST is not in this schedule. When it is allowed, at 2 PB and up, it will need to be priced in. The published enclosure maximum is 850 W, and that heat stays off this figure until then.</p>
<p>A 30-GPU accelerator is 14U. The CPU bill is the same shape from Colfax or from ICC: 12U without flow management, 15U with it. Three 2U masters, two 1U utility hosts, and eight workers. Together with the accelerator that is 26U, or 29U if NiFi is on. Standard storage adds no rack units. VAST adds 1U only if it is on the bill. Still one 42U rack. The Ceres enclosure prefers a 1200 mm rack.</p>
${flowLink}
<p>Open tables sit on the Ceph shelf. Operational tables may share the worker disks. Their log prefers one dedicated NVMe or SSD, and it cannot sit inside the data directory. Control nodes keep table data and that log on two separate disks when latency matters. Colfax or ICC builds the same CPU bill. The other is not added.</p>
<p>${flowNote || (answer.flow ? "Flow adds three 1U edge hosts, off the table-log disks. That is 15U of CPU hosts." : "Flow is off. Turn it on when data must be shaped before it lands.")}</p>
<aside>
  <p>${lens.label}</p>
  <h1>${body}${accel}</h1>
  <p>${roles}</p>
  <p><strong>${shape.power} kW</strong> planning power. ${shape.storageLabel} in on-prem object storage.</p>
</aside>
<form id="design">
  <label>The work <select name="perspective">${options}</select></label>
  <label>${lens.material}
    <select name="material">
      <option value="tb"${answer.material === "tb" ? " selected" : ""}>Terabytes</option>
      <option value="pb"${answer.material === "pb" ? " selected" : ""}>Petabytes</option>
      <option value="2pb"${answer.material === "2pb" ? " selected" : ""}>2 PB and up</option>
    </select>
  </label>
  <label>${lens.concurrency} <input name="concurrency" type="number" min="1" value="${answer.concurrency}"></label>
  <label>${lens.pace}
    <select name="pace">
      <option value="keyboard"${answer.pace === "keyboard" ? " selected" : ""}>Wait at the keyboard</option>
      <option value="overnight"${answer.pace === "overnight" ? " selected" : ""}>Finish by morning</option>
    </select>
  </label>
  <label>${lens.resource}
    <select name="resource">
      <option value="memory"${answer.resource === "memory" ? " selected" : ""}>Memory</option>
      <option value="throughput"${answer.resource === "throughput" ? " selected" : ""}>Throughput</option>
      <option value="gpu"${answer.resource === "gpu" ? " selected" : ""}>GPUs</option>
    </select>
  </label>
  <button type="submit">Update the cluster</button>
</form>
<script>
const BUDGETS = ${JSON.stringify(BUDGETS)};
${budgetOf.toString()}
${pathFor.toString()}
document.getElementById("design").addEventListener("submit", (event) => {
  event.preventDefault();
  const data = new FormData(event.target);
  location.href = pathFor({
    budget: ${step.index},
    racks: "${answer.racks}",
    vastAllowed: ${answer.vastAllowed ? "true" : "false"},
    dataScience: ${answer.dataScience ? "true" : "false"},
    graphAnalysis: ${answer.graphAnalysis ? "true" : "false"},
    postTraining: ${answer.postTraining ? "true" : "false"},
    flow: ${answer.flow ? "true" : "false"},
    perspective: data.get("perspective"),
    material: data.get("material"),
    concurrency: data.get("concurrency"),
    pace: data.get("pace"),
    resource: data.get("resource"),
  });
});
</script>
</main></body></html>`;
}
