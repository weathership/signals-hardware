// Share page for zcfg.zndx.org. Warp Access must run in front of this route.
// This worker does not dial the lab.

export default {
  async fetch(request, env) {
    const header = request.headers.get("Cf-Access-Jwt-Assertion");
    if (!header) {
      return new Response("Warp Access is required.\n", { status: 401 });
    }
    const url = new URL(request.url);
    const match = url.pathname.match(/^\/s\/([a-f0-9]+)$/);
    if (!match) {
      return new Response(home(), { headers: { "content-type": "text/html; charset=utf-8" } });
    }
    const code = url.searchParams.get("code") || "";
    if (!code) {
      return new Response("a share code is required\n", { status: 401 });
    }
    const stored = await env.ZCFG_PROFILES.get(match[1]);
    if (!stored) {
      return new Response("unknown share\n", { status: 404 });
    }
    const record = JSON.parse(stored);
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(code));
    const hex = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
    if (hex !== record.code_sha256) {
      return new Response("the share code does not match\n", { status: 401 });
    }
    return Response.json(record.snapshot);
  },
};

function home() {
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>zcfg</title>
<style>
  body { background:#090b0e; color:#e5e8ec; font:16px/1.45 sans-serif; margin:2rem; }
  a { color:#96a2fc; }
</style></head><body>
<h1>zcfg</h1>
<p>Open a share as <code>/s/&lt;id&gt;?code=...</code>. The code comes from the person who configured the site.</p>
</body></html>`;
}
