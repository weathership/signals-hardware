// Warp Access sits in front of this worker. The page asks what the work is.
// It does not name storage engines or hardware vendors.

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
    const q = url.searchParams;
    const answer = {
      perspective: PERSPECTIVES[q.get("perspective")] ? q.get("perspective") : "data-science",
      material: ["gb", "tb", "10tb"].includes(q.get("material")) ? q.get("material") : "gb",
      concurrency: Math.max(1, Number(q.get("concurrency") || 4)),
      pace: q.get("pace") === "overnight" ? "overnight" : "keyboard",
      resource: ["memory", "throughput", "gpu"].includes(q.get("resource")) ? q.get("resource") : "memory",
      portion: ["eighth", "quarter", "third"].includes(q.get("portion")) ? q.get("portion") : "quarter",
    };
    return new Response(page(answer, design(answer)), {
      headers: { "content-type": "text/html; charset=utf-8" },
    });
  },
};

function design(answer) {
  const modest = answer.material === "gb";
  const notebooks = answer.pace === "keyboard" && modest;
  const storageTb = { gb: 0.1, tb: 1, "10tb": 10 }[answer.material];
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
    tablet = { gb: 3, tb: 6, "10tb": 12 }[answer.material];
    executors = Math.max(2, Math.floor(answer.concurrency / 2));
  }
  let gpus = 0;
  let chassis = 0;
  let accelKw = 0;
  if (answer.resource === "gpu") {
    if (answer.material === "10tb" || answer.concurrency >= 16) {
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
  return { notebooks, masters, tablet, executors, control, workers, gpus, chassis, power, storageTb };
}

function page(answer, shape) {
  const lens = PERSPECTIVES[answer.perspective];
  const options = Object.entries(PERSPECTIVES)
    .map(([id, row]) => `<option value="${id}"${id === answer.perspective ? " selected" : ""}>${row.label}</option>`)
    .join("");
  const paceText = answer.pace === "keyboard" ? "while they wait" : "by morning";
  const size = { gb: "a modest set of", tb: "a terabyte of", "10tb": "tens of terabytes of" }[answer.material];
  const body = shape.notebooks
    ? `${answer.concurrency} ${lens.runNoun} can work ${paceText} on ${size} ${lens.materialNoun}.`
    : `A shared store holds ${size} ${lens.materialNoun}, and ${answer.concurrency} ${lens.runNoun} finish ${paceText}.`;
  const accel = shape.gpus ? ` An accelerator of ${shape.gpus} GPUs is included.` : "";
  const roles = shape.notebooks
    ? `${shape.control} control node · ${shape.workers} notebook seats`
    : `${shape.masters} masters · ${shape.tablet} storage servers · ${shape.executors} compute seats`;
  const portions = {
    eighth: { label: "One rack", detail: "Accelerator only. About 8 m³.", width: 12.5 },
    quarter: { label: "Two racks", detail: "Accelerator and a Base cluster. About 17 m³.", width: 25 },
    third: { label: "Three racks", detail: "A larger Base cluster and the accelerator. About 25 m³.", width: 33 },
  };
  const portion = portions[answer.portion];
  const keep = `perspective=${answer.perspective}&material=${answer.material}&concurrency=${answer.concurrency}&pace=${answer.pace}&resource=${answer.resource}`;
  const portionLinks = Object.entries(portions)
    .map(([id, row]) => `<a class="${id === answer.portion ? "on" : ""}" href="/?portion=${id}&${keep}">${row.label}</a>`)
    .join("");
  return `<!DOCTYPE html><html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${lens.label}</title>
<style>
  body { margin: 0; background: #090b0e; color: #e5e8ec; font: 1.25rem/1.4 sans-serif; }
  main { max-width: 40rem; margin: 0 auto; padding: 1rem 1rem 3rem; }
  h1 { font-size: 1.7rem; line-height: 1.2; margin: 0.4rem 0; }
  form, aside, .box { background: #191d22; padding: 1rem; border-radius: 16px; }
  aside { margin: 1rem 0; }
  label { display: block; margin: 1rem 0; }
  select, input { display: block; width: 100%; box-sizing: border-box; margin-top: 0.4rem; font: inherit; padding: 0.8rem; border-radius: 12px; }
  a, button { display: block; min-height: 3.4rem; margin: 0.6rem 0; padding: 0.8rem 1rem; border-radius: 14px; background: #2a3140; color: #e5e8ec; text-decoration: none; font: inherit; }
  a.on, button { background: #96a2fc; color: #090b0e; border: 0; }
  svg { width: 100%; height: auto; display: block; }
</style></head><body><main>
<h1>How much of the container is for compute?</h1>
<svg viewBox="0 0 320 120" role="img" aria-label="A shipping container with the compute share highlighted">
  <rect x="8" y="28" width="304" height="72" rx="6" fill="#2a3140" stroke="#e5e8ec" stroke-width="3"/>
  <rect x="8" y="28" width="${Math.round(3.04 * portion.width)}" height="72" rx="6" fill="#96a2fc"/>
  <rect x="20" y="16" width="36" height="14" fill="#e5e8ec"/>
  <rect x="264" y="16" width="36" height="14" fill="#e5e8ec"/>
</svg>
<p>${portion.detail} A 40-foot container is about 67 m³ inside.</p>
${portionLinks}
<aside>
  <p>${lens.label}</p>
  <h1>${body}${accel}</h1>
  <p>${roles}</p>
  <p><strong>${shape.power} kW</strong> planning power. ${shape.storageTb} TB in on-prem object storage.</p>
</aside>
<form method="get">
  <input type="hidden" name="portion" value="${answer.portion}">
  <label>The work <select name="perspective">${options}</select></label>
  <label>${lens.material}
    <select name="material">
      <option value="gb"${answer.material === "gb" ? " selected" : ""}>Gigabytes</option>
      <option value="tb"${answer.material === "tb" ? " selected" : ""}>About a terabyte</option>
      <option value="10tb"${answer.material === "10tb" ? " selected" : ""}>Tens of terabytes</option>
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
</main></body></html>`;
}
