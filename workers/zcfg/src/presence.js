// A signed-in account and the pages it opens. The access token is never written.
// The same page inside one minute does not produce another write.

export const REPEAT_MS = 60 * 1000;
export const KEEP_PAGES = 40;

export function clientKind(agent) {
  const text = typeof agent === "string" ? agent : "";
  if (!text) return "unknown";
  if (/bot|spider|crawler|curl|wget|python-requests|httpie|Go-http-client|node-fetch|undici|axios|Headless|scrapy/i.test(text)) {
    return "script";
  }
  if (/Mozilla\/5\.0/.test(text)) return "browser";
  return "script";
}

export function pagePath(pathname) {
  if (typeof pathname !== "string") return "";
  if (!pathname.startsWith("/") || pathname.length > 120 || pathname.includes("\\") || pathname.includes("?")) return "";
  return /^\/[A-Za-z0-9._~/-]*$/.test(pathname) ? pathname : "";
}

export function foldVisit(prior, event) {
  const at = typeof event.at === "string" ? event.at : "";
  const path = pagePath(event.path);
  const pages = Array.isArray(prior && prior.pages) ? prior.pages.slice() : [];
  const last = pages.length ? pages[pages.length - 1] : null;
  const previous = prior && prior.last_seen ? Date.parse(prior.last_seen) : NaN;
  const current = Date.parse(at);
  const samePage = Boolean(last && path && last.path === path);
  const insideMinute = Number.isFinite(previous) && Number.isFinite(current) && current - previous < REPEAT_MS && current >= previous;
  if (samePage && insideMinute && !event.signIn) return null;
  if (path && !samePage) pages.push({ path, at, client: event.client });
  else if (path && last) pages[pages.length - 1] = { path, at, client: event.client };
  while (pages.length > KEEP_PAGES) pages.shift();
  const provider = event.provider === "fusionauth" ? "fusionauth" : "github";
  return {
    login: event.login,
    provider,
    client: event.client || "unknown",
    agent: typeof event.agent === "string" ? event.agent.slice(0, 180) : "",
    signed_in: (prior && prior.signed_in) || at,
    last_seen: at,
    sign_ins: (Number(prior && prior.sign_ins) || 0) + (event.signIn ? 1 : 0),
    views: (Number(prior && prior.views) || 0) + 1,
    pages,
  };
}
