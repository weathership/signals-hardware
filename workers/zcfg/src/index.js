// Warp Access sits in front of this worker. A signed-in user picks one system.
// The page does not dial the lab.

import offers from "./offers.json";

export default {
  async fetch(request) {
    const header = request.headers.get("Cf-Access-Jwt-Assertion");
    if (!header) {
      return new Response("Warp Access is required.\n", { status: 401 });
    }
    const url = new URL(request.url);
    const ai = url.searchParams.get("ai") === "1";
    const tradeoff = url.searchParams.get("tradeoff") === "higher" ? "higher" : "standard";
    const offer = offers.find((row) => row.id === (ai ? `${tradeoff}-ai` : tradeoff)) || offers[0];
    return new Response(page(offer, ai, tradeoff), {
      headers: { "content-type": "text/html; charset=utf-8" },
    });
  },
};

function page(offer, ai, tradeoff) {
  const other = tradeoff === "higher" ? "standard" : "higher";
  const accel = offer.accelerator
    ? `<p>Accelerator: ${offer.accelerator.gpus} GPUs, ${offer.accelerator.chassis} chassis, ${offer.accelerator.power_kw} kW.</p>`
    : "<p>No accelerator. Add AI if the workload needs one.</p>";
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Workload</title>
<style>
  body { background:#090b0e; color:#e5e8ec; font:16px/1.45 sans-serif; margin:2rem auto; max-width:40rem; }
  a { color:#96a2fc; margin-right:0.8rem; }
  article { background:#191d22; padding:1rem 1.2rem; border-radius:12px; }
</style></head><body>
<h1>Cloudera Base + AWC</h1>
<p>Choose the workload and the price and performance point.</p>
<p>
  <a href="/?tradeoff=${tradeoff}&ai=${ai ? "0" : "1"}">${ai ? "AI included" : "Add AI"}</a>
  <a href="/?tradeoff=${other}&ai=${ai ? "1" : "0"}">${other === "higher" ? "Higher performance" : "Standard"}</a>
</p>
<article>
  <h2>${offer.label}</h2>
  <p>${offer.price}. ${offer.performance}</p>
  <p>${offer.base_nodes} servers for Cloudera Base · ${offer.awc_nodes} servers for AWC</p>
  ${accel}
  <p><strong>${offer.planning_power_kw} kW</strong> planning power.</p>
</article>
</body></html>`;
}
