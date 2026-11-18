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
    const clusterId = url.searchParams.get("cluster") || "colfax-5";
    const liqidId = url.searchParams.get("liqid") || "";
    const cluster = systems.find((row) => row.id === clusterId) || systems[0];
    const liqid = systems.find((row) => row.id === liqidId);
    return new Response(page(cluster, liqid || null), {
      headers: { "content-type": "text/html; charset=utf-8" },
    });
  },
};

function page(cluster, liqid) {
  const servers = systems.filter((row) => row.kind !== "liqid");
  const gpus = systems.filter((row) => row.kind === "liqid");
  const serverLinks = servers
    .map((row) => {
      const who = row.integrator || row.builder;
      return `<a href="/?cluster=${row.id}&liqid=${liqid ? liqid.id : ""}">${who} · ${row.nodes} servers</a>`;
    })
    .join(" ");
  const gpuLinks = [`<a href="/?cluster=${cluster.id}">No Liqid system</a>`]
    .concat(
      gpus.map(
        (row) =>
          `<a href="/?cluster=${cluster.id}&liqid=${row.id}">${row.gpus} GPUs · ${row.chassis} chassis</a>`,
      ),
    )
    .join(" ");
  const who = cluster.integrator || cluster.builder;
  const integrated = cluster.integrator ? `<p>Integrated by ${cluster.integrator}.</p>` : "";
  const liqidCard = liqid
    ? `<article>
        <h2>Liqid · ${liqid.gpus} × MI350P · ${liqid.chassis} Gen5 chassis</h2>
        <p>One Supermicro EPYC 9005 server. ${liqid.gpus} AMD Instinct MI350P. ${liqid.chassis} LIQID EX-Series chassis.</p>
        <p>${liqid.power_published ? `<strong>${liqid.power_kw} kW</strong> estimated system power.` : "System power for this GPU count is not published."}</p>
        <p>Hardware bill is MFG_STRUCTURE, notation 10.1. The server, the HBA cards, the chassis, and the GPUs are the published parts.</p>
      </article>`
    : "";
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Build a system</title>
<style>
  body { background:#090b0e; color:#e5e8ec; font:16px/1.45 sans-serif; margin:2rem auto; max-width:40rem; }
  a { color:#96a2fc; margin-right:0.8rem; }
  article { background:#191d22; padding:1rem 1.2rem; border-radius:12px; margin-top:1rem; }
</style></head><body>
<h1>Build a system</h1>
<p>Pick the hardware. It runs ${PLATFORM}.</p>
<p>${serverLinks}</p>
<p>${gpuLinks}</p>
<article>
  <h2>${who} · ${cluster.nodes} × ${cluster.model}</h2>
  <p>${cluster.base_nodes} servers for Cloudera Base · ${cluster.awc_nodes} servers for AWC</p>
  <p><strong>${cluster.power_kw} kW</strong> planning power. Not a quote.</p>
  ${integrated}
</article>
${liqidCard}
</body></html>`;
}
