// Labels for a sealed hit. The hit itself is sealed in github.js.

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
