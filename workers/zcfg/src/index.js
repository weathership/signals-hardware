// The page is public. It shows published hardware figures and says when a Cloudera rate is not published.
// The page is the software stops, the racks, the store, and the capabilities.
// Tradeoff sentences come from the same heuristics as the catalog. The page does not interview a second time.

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

const BRAND = `<a class="brand" href="/">zcfg</a>`;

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

function gpuCeiling(step) {
  if (!step.inference) return 0;
  return { 1: 4, 2: 10, 3: 30, 5: 30, 8: 30 }[step.millions];
}

const ML4_UNITS = 8;

function galaxyDetail(allowed, unlocked) {
  if (!unlocked) return "Galaxy is rarer than VAST. It is an extension past the inference card, so this stop does not offer it.";
  if (!allowed) return "Allow Galaxy for Mistral Large 4. Five 6U systems are the calculated size. A Galaxy lists at $160,000, and that price stays off the bill.";
  return "Five Tenstorrent Galaxy systems size Mistral Large 4. The model card lists 1.05 trillion parameters and 52 billion active, with a 1 million token context. The FP8 checkpoint is about 1,061 GB. One Galaxy has 1,024 GB of GDDR6, so one system does not hold the checkpoint and two systems hold the weights. The active parameters at 4 bits are 26 GB. One Galaxy has 6.2 GB of SRAM, so five systems hold that working set. Each system is 6U, so five systems are 30U. Tenstorrent's large-model configurations start at four systems. The published eight-Galaxy gpt-oss-120b result is a smaller model and is not this size. A Galaxy lists at $160,000. That price stays off the bill, and the 12 kW maximum stays off the HVAC figure.";
}

function cerebrasDetail(allowed, unlocked) {
  if (!unlocked) return "Cerebras is rarer than VAST. It is an extension past the inference card, so this stop does not offer it.";
  if (!allowed) return "Allow Cerebras to pair a CS-3 for decode with AMD Instinct GPUs from Colfax for prefill. The published result is GPT-OSS-120B, which is not the sizing model. The CS-3 count for Mistral Large 4 is not published, and the allowance stays off the bill.";
  return "Cerebras disaggregated inference is allowed. A CS-3 decodes and AMD Instinct GPUs from Colfax run prefill. The KV cache moves over RDMA. The published 5× tokens per megawatt result is for GPT-OSS-120B, not Mistral Large 4. The CS-3 count for the 1,061 GB checkpoint is not published. No Colfax Instinct price is in this schedule, and the allowance stays off the bill.";
}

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
  const material = state.material || "tb";
  if (material === "pb" || material === "2pb") parts.push("store", material);
  if (state.vastAllowed && material === "2pb") parts.push("vast");
  if (step.inference && step.millions >= 1) {
    if (state.cerebrasAllowed) parts.push("cerebras");
    if (state.galaxyAllowed) parts.push("galaxy");
  }
  if (state.workstationAllowed) parts.push("workstation");
  if (state.flow) parts.push("flow");
  if (state.dataScience) parts.push("data-science");
  if (state.graphAnalysis) parts.push("graph-analysis");
  if (state.postTraining) parts.push("post-training");
  if (state.summary) parts.push("summary");
  else if (state.ccu) parts.push("ccu");
  if (step.index === 0) parts = ["self-support", ...parts];
  return `/${parts.join("/")}`;
}

function stateFromPath(pathname) {
  const parts = pathname.split("/").filter(Boolean);
  const state = {
    budget: 0, racks: "1", vastAllowed: false, workstationAllowed: false, cerebrasAllowed: false, galaxyAllowed: false, dataScience: false, graphAnalysis: false, postTraining: false, flow: false, summary: false, ccu: false,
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
  }
  if (parts[0] === "cerebras") {
    state.cerebrasAllowed = true;
    parts.shift();
  }
  if (parts[0] === "galaxy") {
    state.galaxyAllowed = true;
    parts.shift();
  }
  if (parts[0] === "workstation") {
    state.workstationAllowed = true;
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
  if (parts[0] === "summary") {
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

export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (url.search) {
      return new Response("Not found\n", { status: 404, headers: { "content-type": "text/plain; charset=utf-8" } });
    }
    const answer = url.pathname === "/" ? stateFromPath("/self-support") : stateFromPath(url.pathname);
    if (url.pathname !== "/" && pathFor(answer) !== url.pathname) {
      return new Response("Not found\n", { status: 404, headers: { "content-type": "text/plain; charset=utf-8" } });
    }
    return new Response(page(answer), {
      headers: { "content-type": "text/html; charset=utf-8" },
    });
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
  if (here.material === "2pb" && here.vastAllowed) {
    rows.push(["Cluster", "VAST enclosure", "https://docs.vastdata.com/reference/docs/dbox-df-3015v2df-3060v2-ceres-datasheet.md", "Allowance. The price is not in the schedule."]);
  }
  if (enterprise) {
    rows.push(["Inference", "Inference system", "https://www.liqid.com/products/ultrastack-amd-mi350p", "Published card for this stop. Galaxy and Cerebras are separate allowances. TPUs are the same class and are not listed here."]);
  }
  if (enterprise && here.cerebrasAllowed) {
    rows.push(["Extensions", "Cerebras CS-3", "https://www.cerebras.ai/blog/cerebras-launches-disaggregated-inference", "Allowance. A CS-3 decodes and Colfax AMD Instinct GPUs run prefill. The count for Mistral Large 4 is not published."]);
  }
  if (enterprise && here.galaxyAllowed) {
    rows.push(["Extensions", "Tenstorrent Galaxy", "https://tenstorrent.com/hardware/galaxy", "Allowance. Five 6U systems size Mistral Large 4. The $160,000 list stays off the bill."]);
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
  let body = "";
  let group = "";
  for (const [name, label, url, note] of rows) {
    if (name !== group) {
      body += `<p class="choice">${name}</p>`;
      group = name;
    }
    body += url ? `<a href="${url}">${label}</a><p>${note}</p>` : `<p><strong>${label}</strong>. ${note}</p>`;
  }
  return `<!DOCTYPE html><html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${step.title} summary</title>
<style>
  body { margin: 0; background: #090b0e; color: #e5e8ec; font: 1.25rem/1.4 sans-serif; }
  main { max-width: 40rem; margin: 0 auto; padding: 1rem 1rem 3rem; }
  h1 { font-size: 1.7rem; line-height: 1.2; margin: 0.4rem 0; }
  p.choice { margin: 1.2rem 0 0.2rem; font-weight: 650; }
  a { display: block; min-height: 3.4rem; margin: 0.6rem 0; padding: 0.8rem 1rem; border-radius: 14px; background: #2a3140; color: #e5e8ec; text-decoration: none; font: inherit; box-sizing: border-box; }
  a.brand { display: inline; min-height: 0; margin: 0 0 0.4rem; padding: 0; border-radius: 0; background: transparent; color: #96a2fc; text-decoration: underline; font-size: 1rem; }
</style></head><body><main>
${BRAND}
<h1>${step.title}</h1>
<p>${step.story}</p>
<a href="${back}">Design</a>
<p>These pages are the closest published targets. They are not a priced cart.</p>
${body}
</main></body></html>`;
}

function storageChoice(step, racks, material, dataScience, graphAnalysis, postTraining, vast) {
  const flash = dataScience || postTraining;
  const operational = dataScience || graphAnalysis;
  const installed = step.millions > 0;
  let detail = "";
  let sku = "";
  let prefer = "";
  if (step.millions >= 1) {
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
  const vast = here.material === "2pb" && here.vastAllowed;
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
  const ozone = step.millions >= 1;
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
  const body = rows.map((row) => `<p><strong>${row[0]}</strong>, ${row[1]}. ${row[2]}. ${row[3]}</p>`).join("");
  const back = pathFor({ ...here, ccu: false });
  return `<!DOCTYPE html><html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${step.title} software rates</title>
<style>
  body { margin: 0; background: #090b0e; color: #e5e8ec; font: 1.25rem/1.4 sans-serif; }
  main { max-width: 40rem; margin: 0 auto; padding: 1rem 1rem 3rem; }
  h1 { font-size: 1.7rem; line-height: 1.2; margin: 0.4rem 0; }
  p.choice { margin: 1.2rem 0 0.2rem; font-weight: 650; }
  a { display: block; min-height: 3.4rem; margin: 0.6rem 0; padding: 0.8rem 1rem; border-radius: 14px; background: #2a3140; color: #e5e8ec; text-decoration: none; font: inherit; box-sizing: border-box; }
  a.brand { display: inline; min-height: 0; margin: 0 0 0.4rem; padding: 0; border-radius: 0; background: transparent; color: #96a2fc; text-decoration: underline; font-size: 1rem; }
</style></head><body><main>
${BRAND}
<h1>Software rates</h1>
<p>${step.story}</p>
<a href="${back}">Design</a>
<p>${lead}</p>
<p>${dumDetail(step, storageChoice(step, Number(billedRacks), here.material, here.dataScience, here.graphAnalysis, here.postTraining, vast), vast)}</p>
<p class="choice">Use cases</p>
<p>${installed ? "Data engineering is active. " : ""}${here.dataScience ? "Data science is active. " : "Data science uses the worker bin when it is selected. "}${flowOn ? "Flow management is active." : "Flow management uses the edge bin when it is selected."}</p>
<p class="choice">Worker bin</p>
<p>CX22865g-X6 and CX22865g-NVMe4-X9. 4 nodes, 2 sockets, 16 DIMMs per node, cores unpublished, PCIe 5.</p>
<p>ICC-2U-4N-LGA4710. 4 nodes, 1 socket, 16 DIMMs per node, cores unpublished, PCIe unpublished. A different physical bin, and it is not added on top of the Colfax chassis.</p>
<p class="choice">Edge bin</p>
<p>CX1150s-S4-X6. 1 node, 1 socket, 8 DIMMs per node, cores unpublished, PCIe 5. Not an HA master.</p>
<p>For a published server, 24 cores and 48 GB is 24/6 + 48/12 = 8 CCU. No Colfax or ICC base platform on this bill publishes that configuration.</p>
<p>Public-cloud rates, such as $0.07 and $0.20 per CCU, are a different meter and are not applied.</p>
<p><a href="https://www.cloudera.com/legal/commercial-terms-and-conditions/cloudera-licensed-metrics.html">Cloudera Compute Unit</a></p>
${vast ? `<p><a href="https://www.cloudera.com/about/news-and-blogs/press-releases/2026-07-14-cloudera-and-vast-data-announce-strategic-partnership-to-deliver-ai-data-platform-anywhere.html">Cloudera and VAST partnership</a></p>` : ""}
${body}
</main></body></html>`;
}

function page(answer) {
  const step = budgetOf(answer.budget);
  const askedRacks = String(Math.min(3, Math.max(1, Number(answer.racks) || 1)));
  const fit = racksFor(step, askedRacks);
  const askedFlow = Boolean(answer.flow);
  const billedFlow = step.millions > 0 && askedFlow;
  const billedRacks = String(fit.racks);
  const gpus = gpuCount(step);
  const material = answer.material || "tb";
  const flowNote = askedFlow && !billedFlow ? "Flow management is a Cloudera subscription. Self-support leaves it off." : "";
  const here = {
    budget: step.index,
    racks: askedRacks,
    vastAllowed: Boolean(answer.vastAllowed),
    workstationAllowed: Boolean(answer.workstationAllowed),
    cerebrasAllowed: Boolean(answer.cerebrasAllowed),
    galaxyAllowed: Boolean(answer.galaxyAllowed),
    summary: false,
    dataScience: Boolean(answer.dataScience),
    graphAnalysis: Boolean(answer.graphAnalysis),
    postTraining: Boolean(answer.postTraining),
    flow: askedFlow,
    material,
  };
  const racks = {
    1: { hbom: 2.4, lines: "3 × 1U master, 800 W redundant supply" },
    2: { hbom: 5.4, lines: "Those masters, plus one 2U four-node chassis, 3000 W redundant supply" },
    3: { hbom: 10.35, lines: "That cluster, plus a 4-GPU accelerator at 4.95 kW" },
  };
  const rack = Number(billedRacks) >= 2 ? racks[2] : racks[1];
  const rsl = 0.5 * Number(billedRacks);
  const hvac = Math.round((rack.hbom + rsl) * 100) / 100;
  const rackLinks = [1, 2, 3]
    .map((count) => `<a class="${String(count) === askedRacks ? "on" : ""}" href="${pathFor({ ...here, racks: String(count) })}">${count} ${count === 1 ? "rack" : "racks"}</a>`)
    .join("");
  const storeLinks = STORE
    .map(([id, label]) => `<a class="${material === id ? "on" : ""}" href="${pathFor({ ...here, material: id })}">${label}</a>`)
    .join("");
  const vastLink = `<a class="${here.vastAllowed ? "on" : ""}" href="${pathFor({ ...here, vastAllowed: !here.vastAllowed })}">${here.vastAllowed ? "VAST allowed" : "Allow VAST"}</a>`;
  const cerebrasLink = `<a class="${here.cerebrasAllowed ? "on" : ""}" href="${pathFor({ ...here, cerebrasAllowed: !here.cerebrasAllowed })}">${here.cerebrasAllowed ? "Cerebras allowed" : "Allow Cerebras"}</a>`;
  const galaxyLink = `<a class="${here.galaxyAllowed ? "on" : ""}" href="${pathFor({ ...here, galaxyAllowed: !here.galaxyAllowed })}">${here.galaxyAllowed ? "Galaxy allowed" : "Allow Galaxy"}</a>`;
  const enterprise = step.inference && step.millions >= 1;
  const workstationLabel = !enterprise
    ? (here.workstationAllowed ? "Workstation on" : "Workstation, recommended")
    : (here.workstationAllowed ? "Workstation allowed" : "Allow workstation");
  const workstationLink = `<a class="${here.workstationAllowed ? "on" : ""}" href="${pathFor({ ...here, workstationAllowed: !here.workstationAllowed })}">${workstationLabel}</a>`;
  const summaryLink = `<a href="${pathFor({ ...here, summary: true })}">Summary</a>`;
  const dataScienceLink = `<a class="${here.dataScience ? "on" : ""}" href="${pathFor({ ...here, dataScience: !here.dataScience })}">${here.dataScience ? "Data science on" : "Data science"}</a>`;
  const graphLink = `<a class="${here.graphAnalysis ? "on" : ""}" href="${pathFor({ ...here, graphAnalysis: !here.graphAnalysis })}">${here.graphAnalysis ? "Graph analysis on" : "Graph analysis"}</a>`;
  const postLink = `<a class="${here.postTraining ? "on" : ""}" href="${pathFor({ ...here, postTraining: !here.postTraining })}">${here.postTraining ? "Post-training on" : "Post-training"}</a>`;
  const flowLink = `<a class="${askedFlow ? "on" : ""}" href="${pathFor({ ...here, flow: !askedFlow })}">${askedFlow ? "Flow management on" : "Add flow management"}</a>`;
  const budgetLinks = BUDGETS.map((row, index) => `<a class="${index === step.index ? "on" : ""}" title="${row.title}" href="${pathFor({ ...here, budget: index })}">${row.millions}</a>`).join("");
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
    priceRows.push(["Inference system", accelCents, `Priced from the Liqid size card at ${gpus} units. A Galaxy lists at $160,000 and stays off this bill. TPU prices are not published. 3-year slot license, warranty, and install are included in the Liqid figure.`]);
  }
  const publishedCents = priceRows.reduce((sum, row) => sum + (row[1] || 0), 0);
  const priceLines = priceRows
    .map((row) => `<p>${row[0]} <strong>${row[1] == null ? "not published" : money(row[1])}</strong>. ${row[2]}</p>`)
    .join("");
  const budgetCents = step.millions * 100000000;
  const softwareRows = step.millions === 0
    ? [["Self-support", "$0", "Weathership. Open source, no Cloudera subscription."]]
    : [["Street value", money(budgetCents), "Planning estimate for this build. On-premises list rates are not published."]];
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
  const softwareLines = softwareRows
    .map((row) => `<p>${row[0]} <strong>${row[1]}</strong>. ${row[2]}</p>`)
    .join("");
  const shelf = material === "tb"
    ? { cents: 257433, note: "Colfax CX31612s-E1-JBOD, 16 bays, 3U. The configure tab lists a Seagate Exos hard drive for each bay, none selected, and publishes no drive price." }
    : { cents: 938929, note: "Colfax CX46012s-P12-JBOD, 60 bays, 4U. Base platform, drives not included. The shelf is empty until the bays have disks." };
  const hbm = (units) => units * 144;
  const fits = (units) => hbm(units) >= 1061;
  const tradeoffs = [];
  const softwareDetail = step.millions === 0
    ? "The software estimate is $0. Self-support does not buy a Cloudera subscription."
    : `The software estimate for this ${Number(billedRacks)}-rack build is ${money(budgetCents)}. It covers ${step.millions >= 1 ? "Ozone for ECS and Data Services" : "Ceph"}. On-premises list rates are not published, so this is the planning figure, not a sum of list prices.`;
  tradeoffs.push({ heuristic: "software_estimate", detail: softwareDetail });
  if (!gpus) {
    tradeoffs.push({ heuristic: "inference_card", detail: "This stop does not price a Liqid card." });
  } else if (fits(gpus)) {
    tradeoffs.push({
      heuristic: "inference_card",
      detail: `${gpus} inference units hold ${hbm(gpus).toLocaleString("en-US")} GB. The checkpoint is about 1,061 GB, so this card holds Mistral Large 4. The Liqid list price is ${money(liqidCents(gpus))}.`,
    });
  } else {
    tradeoffs.push({
      heuristic: "inference_card",
      detail: `${gpus} inference units hold ${hbm(gpus).toLocaleString("en-US")} GB. The checkpoint is about 1,061 GB, so this card does not hold Mistral Large 4. The list price of this card is ${money(liqidCents(gpus))}.`,
    });
  }
  if (here.postTraining) {
    tradeoffs.push({
      heuristic: "post_training",
      detail: fits(gpus)
        ? "Adapter post-training reuses this inference system. Added capital is $0. Full post-training is 16,000 GB. Thirty units hold 4,320 GB, so that job does not fit a priced card."
        : `Post-training needs 8 units, 1,152 GB, to hold the 1,061 GB checkpoint. This stop prices ${gpus} units. That gap is hardware, not a Cloudera allocation.`,
    });
  }
  tradeoffs.push({
    heuristic: "ceph_shelf",
    detail: step.millions >= 1
      ? "Ceph is the store on the self-support levels. This stop uses Ozone, so the Ceph shelf is not on the bill."
      : `Ceph uses one Colfax shelf: ${shelf.note} The base price is ${money(shelf.cents)}.`,
  });
  const storeChoice = storageChoice(step, Number(billedRacks), material, here.dataScience, here.graphAnalysis, here.postTraining, here.vastAllowed && material === "2pb");
  tradeoffs.push({ heuristic: "storage_class", detail: storeChoice.detail });
  tradeoffs.push({
    heuristic: "data_under_management",
    detail: dumDetail(step, storeChoice, here.vastAllowed && material === "2pb"),
  });
  tradeoffs.push({
    heuristic: "vast_step",
    detail: material !== "2pb"
      ? "VAST fits at Exabytes."
      : here.vastAllowed
        ? "VAST is a step, not a slope. Its price is not in the schedule."
        : "Allow VAST when the store is Exabytes. It will need to be priced in.",
  });
  const workstationDetail = enterprise && here.workstationAllowed
    ? "Enterprise inference is unlocked. The Liqid card is that system. Workstation inference is an additional step, not part of the published total. A Mac Studio starts at $2,499 for M5 Max, up to 128 GB, or $5,499 for M5 Ultra, up to 512 GB. A Tinybox is made to order from its configurator, so its price stays out of this schedule. Neither is added to the published total, and neither changes the software stop."
    : enterprise
      ? "Enterprise inference is unlocked on this stop. Workstation inference remains an allowance and stays off the published total."
      : here.workstationAllowed
        ? "Workstation inference is the recommended path until enterprise inference is unlocked. A Mac Studio starts at $2,499 for M5 Max, up to 128 GB, or $5,499 for M5 Ultra, up to 512 GB. A Tinybox is made to order from its configurator, so its price stays out of this schedule. Neither is added to the published total, and neither changes the software stop."
        : "Workstation inference is the recommended path on this stop. It stays off the published total until you allow it.";
  tradeoffs.push({ heuristic: "workstation_step", detail: workstationDetail });
  if (enterprise) {
    tradeoffs.push({ heuristic: "cerebras_step", detail: cerebrasDetail(here.cerebrasAllowed, true) });
    tradeoffs.push({ heuristic: "galaxy_step", detail: galaxyDetail(here.galaxyAllowed, true) });
  }
  const tradeoffLines = tradeoffs.map((row) => `<p>${row.detail}</p>`).join("");
  if (answer.summary) return summaryDocument(step, here);
  if (answer.ccu) return ccuDocument(step, here, billedRacks, billedFlow);
  const dark = darkStops(step);
  const bars = (origin, kind) =>
    [1, 2, 3]
      .map((count) => {
        const extra = kind === "hvac" ? 0.5 * count : 0;
        const height = (racks[count].hbom + extra) * 3;
        return `<rect x="${origin + (count - 1) * 22}" y="${148 - height}" width="16" height="${height}" fill="${String(count) === billedRacks ? "#96a2fc" : "#3d4658"}"/>`;
      })
      .join("");
  return `<!DOCTYPE html><html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${step.title}</title>
<style>
  body { margin: 0; background: #090b0e; color: #e5e8ec; font: 1.25rem/1.4 sans-serif; }
  main { max-width: 40rem; margin: 0 auto; padding: 1rem 1rem 3rem; }
  h1 { font-size: 1.7rem; line-height: 1.2; margin: 0.4rem 0; }
  p.choice { margin: 1.2rem 0 0.2rem; font-weight: 650; }
  section { background: #191d22; padding: 1rem; border-radius: 16px; margin: 1rem 0; }
  nav { display: flex; gap: 0.4rem; }
  nav a { flex: 1; text-align: center; margin: 0.4rem 0; padding: 0.7rem 0.2rem; }
  a { display: block; min-height: 3.4rem; margin: 0.6rem 0; padding: 0.8rem 1rem; border-radius: 14px; background: #2a3140; color: #e5e8ec; text-decoration: none; font: inherit; box-sizing: border-box; }
  a.on { background: #96a2fc; color: #090b0e; }
  a.brand { display: inline; min-height: 0; margin: 0 0 0.4rem; padding: 0; border-radius: 0; background: transparent; color: #96a2fc; text-decoration: underline; font-size: 1rem; }
  svg { width: 100%; height: auto; display: block; }
</style></head><body><main>
${BRAND}
<h1>${step.title}</h1>
<p class="choice">Software budget</p>
<nav class="stops" aria-label="Fibonacci software budget">${budgetLinks}</nav>
<p>${step.story}</p>
<p class="choice">How many racks</p>
<nav aria-label="Racks">${rackLinks}</nav>
${fit.note ? `<p>${fit.note}</p>` : ""}
<svg viewBox="0 0 320 180" role="img" aria-label="Container, power, and HVAC for the selected racks${dark.length ? `, plus ${dark.length} dark ${dark.length === 1 ? "rack" : "racks"} for capacity not yet configured` : ""}">
  <rect x="8" y="18" width="304" height="64" rx="6" fill="#2a3140" stroke="#e5e8ec" stroke-width="3"/>
  ${[1, 2, 3].map((count) => `<rect x="${20 + (count - 1) * 36}" y="28" width="24" height="44" rx="2" fill="${count <= Number(billedRacks) ? "#96a2fc" : "#1b212b"}"/>`).join("")}
  ${dark.map((millions, index) => `<rect x="${140 + index * 36}" y="28" width="24" height="44" rx="2" fill="#090b0e" stroke="#3d4658"><title>${millions} million not yet configured</title></rect>`).join("")}
  <text x="168" y="14" fill="#e5e8ec" font-size="12">Rack Unit</text>
  ${bars(16, "bill")}
  <text x="16" y="166" fill="#e5e8ec" font-size="12">Bill ${rack.hbom} kW</text>
  ${bars(180, "hvac")}
  <text x="180" y="166" fill="#e5e8ec" font-size="12">HVAC ${hvac} kW</text>
</svg>
${dark.length ? `<p>One dark rack for each stop from 2 million through this one. That capacity is not configured yet.</p>` : ""}
<p class="choice">Storage</p>
<nav aria-label="Store size">${storeLinks}</nav>
${material === "2pb" ? vastLink : ""}
<p class="choice">Workstation</p>
${workstationLink}
<p class="choice">Capabilities</p>
${dataScienceLink}
${graphLink}
${postLink}
${flowLink}
${flowNote ? `<p>${flowNote}</p>` : ""}
${enterprise ? `<p class="choice">Extensions</p>${cerebrasLink}${galaxyLink}` : ""}
${summaryLink}
<p class="choice">Tradeoffs</p>
${tradeoffLines}
<section>
  <p class="choice">Hardware</p>
  <p><strong>${money(publishedCents)}</strong> published. CPU cluster, ${billedRacks} ${billedRacks === "1" ? "rack" : "racks"}.${gpus ? " Inference system." : " The Liqid card is not on this stop."}</p>
  ${priceLines}
</section>
<section>
  <p class="choice">Software</p>
  <p>Separate from the hardware. Annual subscription.</p>
  ${softwareLines}
  <a href="${pathFor({ ...here, ccu: true })}">Software rates</a>
</section>
<p>This selection's HVAC is ${hvac} kW. Ceph is the priced Colfax shelf. VAST heat is not in this figure.</p>
<p>${rack.lines}. Equipment is a Colfax or ICC bill. The <a href="https://rsl-website-dev.b-cdn.net/products/rsru/">Rack Unit</a> is 0.5 kW. This selection adds ${rsl} kW from that load. A regular inspection still finds the 3000 W four-node chassis and an 860 W 1U single-socket page. That 1U page is not the HA master. The 800 W line is the older list class.</p>
<p>HVAC is ${hvac} kW: the compute bill plus the Rack Unit load. Ceph or Ozone: Ceph is the shelf above, and Ozone stays on the workers. VAST is not in this schedule. When it is allowed, at Exabytes, it will need to be priced in. The published enclosure maximum is 850 W, and that heat stays off this figure until then.</p>
<p>A 30-GPU accelerator is 14U. The CPU bill is the same shape from Colfax or from ICC: 12U without flow management, 15U with it. Three 2U masters, two 1U utility hosts, and eight workers. Together with the accelerator that is 26U, or 29U if flow management is on. Standard storage adds no rack units. VAST adds 1U only if it is on the bill. Still one 42U rack. The Ceres enclosure prefers a 1200 mm rack.</p>
<p>Open tables sit on Ceph. The 16-bay configure tab selects CX31612s-E1-JBOD and lists a Seagate Exos hard drive for each bay, from 8 TB to 24 TB, SAS 12Gb/s or SATA 6Gb/s. None is selected, and no drive price is published, so the line stays the enclosure. No solid-state drive is on that list. Solid-state or flash for operational tables stays on the servers: the log prefers one dedicated NVMe or SSD, and it cannot sit inside the data directory. Polaris needs server-grade compute for the Iceberg REST catalog. That compute is not a disk and is not part of the Cloudera CCU total. Colfax or ICC builds the same CPU bill. The other is not added.</p>
<p>${billedFlow ? "Flow adds three 1U edge hosts, off the table-log disks. That is 15U of CPU hosts." : "Flow is off the CPU bill. Turn it on when data must be shaped before it lands."}</p>
</main></body></html>`;
}
