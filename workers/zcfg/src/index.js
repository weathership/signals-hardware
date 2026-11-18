// Warp Access sits in front of this worker. A signed-in user picks one system.
// The page does not dial the lab.

import systems from "./systems.json";

const PLATFORM = "Cloudera Base + AWC";

export default {
  async fetch(request) {
    const header = request.headers.get("Cf-Access-Jwt-Assertion");
    if (!header) {
      return new Response("Warp Access is required.\n", { status: 401 });
    }
    const url = new URL(request.url);
    const selected = url.searchParams.get("system") || "colfax-5";
    const system = systems.find((row) => row.id === selected) || systems[0];
    return new Response(page(system), {
      headers: { "content-type": "text/html; charset=utf-8" },
    });
  },
};

function page(system) {
  const who = system.integrator || system.builder;
  const choices = systems
    .map((row) => {
      const label = `${row.integrator || row.builder} · ${row.nodes} servers`;
      return `<a href="/?system=${row.id}">${label}</a>`;
    })
    .join(" ");
  const integrated = system.integrator ? `<p>Integrated by ${system.integrator}.</p>` : "";
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Build a system</title>
<style>
  body { background:#090b0e; color:#e5e8ec; font:16px/1.45 sans-serif; margin:2rem auto; max-width:40rem; }
  a { color:#96a2fc; margin-right:0.8rem; }
  article { background:#191d22; padding:1rem 1.2rem; border-radius:12px; }
</style></head><body>
<h1>Build a system</h1>
<p>Pick the hardware. It runs ${PLATFORM}.</p>
<p>${choices}</p>
<article>
  <h2>${who} · ${system.nodes} × ${system.model}</h2>
  <p>${system.base_nodes} servers for Cloudera Base · ${system.awc_nodes} servers for AWC</p>
  <p><strong>${system.power_kw} kW</strong> planning power. Not a quote.</p>
  <p>Runs ${PLATFORM}.</p>
  ${integrated}
  <p><a href="${system.source}">${system.source}</a></p>
</article>
</body></html>`;
}
