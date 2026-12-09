// GitHub sign-in for the configurator.
//
// The first signed-in GitHub user opens /setup. That page posts a GitHub App
// manifest, GitHub creates the app, and the callback stores the client id and
// secret in Workers KV. Later visitors use that app. The session cookie holds
// a login and an expiry. It does not hold a GitHub token.

const AUTHORIZE = "https://github.com/login/oauth/authorize";
const TOKEN = "https://github.com/login/oauth/access_token";
const USER = "https://api.github.com/user";
const MANIFEST = "https://github.com/settings/apps/new";
const CONVERT = "https://api.github.com/app-manifests";
const RECORD = "github-app";
const SESSION = "zcfg_session";
const STATE = "zcfg_oauth_state";
const WEEK = 7 * 24 * 60 * 60;
const ORIGIN = "https://zcfg.zndx.org";

export async function gate(request, env) {
  const url = new URL(request.url);
  if (url.pathname === "/auth/github/hook") return new Response(null, { status: 204 });
  const app = await loadApp(env);
  if (url.pathname === "/setup") return setup(app);
  if (url.pathname === "/auth/github/setup") return convert(request, env, app);
  if (url.pathname === "/login") return begin(request, app);
  if (url.pathname === "/auth/github") return finish(request, app);
  if (url.pathname === "/logout") return end();
  const login = app ? await sessionLogin(request, app.session_secret) : "";
  if (!login) return loginRequired(url, Boolean(app));
  return null;
}

async function loadApp(env) {
  if (env && env.GITHUB_CLIENT_ID && env.GITHUB_CLIENT_SECRET && env.SESSION_SECRET) {
    return {
      client_id: env.GITHUB_CLIENT_ID,
      client_secret: env.GITHUB_CLIENT_SECRET,
      session_secret: env.SESSION_SECRET,
    };
  }
  if (!env || !env.GITHUB) return null;
  const raw = await env.GITHUB.get(RECORD);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    if (!parsed.client_id || !parsed.client_secret || !parsed.session_secret) return null;
    return parsed;
  } catch {
    return null;
  }
}

function loginRequired(url, ready) {
  const next = safeNext(url.pathname);
  const href = ready ? `/login?next=${encodeURIComponent(next)}` : "/setup";
  const label = ready ? "Sign in with GitHub" : "Create the GitHub sign-in";
  const html = `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Sign in · zcfg</title></head>
<body><main><h1>zcfg</h1><p>A GitHub account is required.</p><p><a href="${href}">${label}</a></p></main></body></html>`;
  return new Response(html, {
    status: 401,
    headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" },
  });
}

function setup(app) {
  if (app) return new Response("Not found\n", { status: 404, headers: { "content-type": "text/plain; charset=utf-8" } });
  const manifest = {
    name: "zcfg",
    url: ORIGIN,
    redirect_url: `${ORIGIN}/auth/github/setup`,
    callback_urls: [`${ORIGIN}/auth/github`],
    hook_attributes: { url: `${ORIGIN}/auth/github/hook`, active: false },
    public: true,
    default_permissions: { metadata: "read" },
  };
  const value = JSON.stringify(manifest).replaceAll("&", "&amp;").replaceAll('"', "&quot;");
  const html = `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Create sign-in · zcfg</title></head>
<body><main><h1>zcfg</h1><p>GitHub will ask you to confirm an app named zcfg. zcfg keeps the client id and secret. You do not copy them.</p>
<form action="${MANIFEST}" method="post"><input type="hidden" name="manifest" value="${value}"><button type="submit">Continue on GitHub</button></form>
</main></body></html>`;
  return new Response(html, {
    headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" },
  });
}

async function convert(request, env, existing) {
  if (existing) return new Response("Not found\n", { status: 404, headers: { "content-type": "text/plain; charset=utf-8" } });
  if (!env || !env.GITHUB) {
    return new Response("Sign-in storage is not available.\n", { status: 503, headers: { "content-type": "text/plain; charset=utf-8" } });
  }
  const code = new URL(request.url).searchParams.get("code") || "";
  if (!code) return new Response("GitHub did not return a setup code.\n", { status: 400, headers: { "content-type": "text/plain; charset=utf-8" } });
  const response = await fetch(`${CONVERT}/${encodeURIComponent(code)}/conversions`, {
    method: "POST",
    headers: { accept: "application/vnd.github+json", "user-agent": "zcfg" },
  });
  if (!response.ok) return new Response("GitHub did not create the sign-in.\n", { status: 502, headers: { "content-type": "text/plain; charset=utf-8" } });
  const created = await response.json();
  if (!created.client_id || !created.client_secret) {
    return new Response("GitHub did not name the sign-in.\n", { status: 502, headers: { "content-type": "text/plain; charset=utf-8" } });
  }
  await env.GITHUB.put(RECORD, JSON.stringify({
    client_id: created.client_id,
    client_secret: created.client_secret,
    session_secret: random(),
  }));
  return new Response(null, { status: 302, headers: { location: "/login", "cache-control": "no-store" } });
}

async function begin(request, app) {
  if (!app) return loginRequired(new URL(request.url), false);
  const url = new URL(request.url);
  const next = safeNext(url.searchParams.get("next") || "/");
  const state = random();
  const redirect = new URL(AUTHORIZE);
  redirect.searchParams.set("client_id", app.client_id);
  redirect.searchParams.set("redirect_uri", `${ORIGIN}/auth/github`);
  redirect.searchParams.set("scope", "read:user");
  redirect.searchParams.set("state", state);
  return new Response(null, {
    status: 302,
    headers: {
      location: redirect.toString(),
      "set-cookie": cookie(STATE, `${state}.${encodeURIComponent(next)}`, 600),
      "cache-control": "no-store",
    },
  });
}

async function finish(request, app) {
  if (!app) return loginRequired(new URL(request.url), false);
  const url = new URL(request.url);
  const code = url.searchParams.get("code") || "";
  const state = url.searchParams.get("state") || "";
  const saved = readCookie(request, STATE);
  const [expected, encodedNext] = saved.split(".");
  if (!code || !state || !expected || state !== expected) {
    return new Response("Sign-in did not match.\n", { status: 400, headers: { "content-type": "text/plain; charset=utf-8" } });
  }
  const token = await exchange(app, code);
  if (!token) return new Response("GitHub did not return a sign-in.\n", { status: 401, headers: { "content-type": "text/plain; charset=utf-8" } });
  const login = await githubLogin(token);
  if (!login) return new Response("GitHub did not name an account.\n", { status: 401, headers: { "content-type": "text/plain; charset=utf-8" } });
  const exp = Math.floor(Date.now() / 1000) + WEEK;
  const mac = await sign(`${exp}.${login}`, app.session_secret);
  const next = safeNext(decodeURIComponent(encodedNext || "/"));
  return new Response(null, {
    status: 302,
    headers: [
      ["location", next],
      ["set-cookie", cookie(SESSION, `${exp}.${login}.${mac}`, WEEK)],
      ["set-cookie", cookie(STATE, "", 0)],
      ["cache-control", "no-store"],
    ],
  });
}

function end() {
  return new Response(null, {
    status: 302,
    headers: { location: "/login", "set-cookie": cookie(SESSION, "", 0), "cache-control": "no-store" },
  });
}

async function sessionLogin(request, secret) {
  const raw = readCookie(request, SESSION);
  const parts = raw.split(".");
  if (parts.length !== 3) return "";
  const [exp, login, mac] = parts;
  if (!/^[A-Za-z0-9-]{1,39}$/.test(login)) return "";
  const expiry = Number(exp);
  if (!Number.isFinite(expiry) || expiry * 1000 < Date.now()) return "";
  const expected = await sign(`${exp}.${login}`, secret);
  if (!same(mac, expected)) return "";
  return login;
}

async function exchange(app, code) {
  const body = new URLSearchParams({
    client_id: app.client_id,
    client_secret: app.client_secret,
    code,
    redirect_uri: `${ORIGIN}/auth/github`,
  });
  const response = await fetch(TOKEN, {
    method: "POST",
    headers: { accept: "application/json", "content-type": "application/x-www-form-urlencoded" },
    body,
  });
  if (!response.ok) return "";
  const payload = await response.json();
  return typeof payload.access_token === "string" ? payload.access_token : "";
}

async function githubLogin(token) {
  const response = await fetch(USER, {
    headers: {
      accept: "application/vnd.github+json",
      authorization: `Bearer ${token}`,
      "user-agent": "zcfg",
    },
  });
  if (!response.ok) return "";
  const payload = await response.json();
  return typeof payload.login === "string" && /^[A-Za-z0-9-]{1,39}$/.test(payload.login) ? payload.login : "";
}

function safeNext(value) {
  if (typeof value !== "string" || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return "/";
  if (value.startsWith("/login") || value.startsWith("/auth/") || value.startsWith("/logout") || value.startsWith("/setup")) return "/";
  return value;
}

function random() {
  const bytes = new Uint8Array(32);
  crypto.getRandomValues(bytes);
  return [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

function readCookie(request, name) {
  const header = request.headers.get("cookie") || "";
  for (const part of header.split(";")) {
    const [key, ...rest] = part.trim().split("=");
    if (key === name) return decodeURIComponent(rest.join("="));
  }
  return "";
}

function cookie(name, value, maxAge) {
  return `${name}=${encodeURIComponent(value)}; Max-Age=${maxAge}; HttpOnly; Secure; SameSite=Lax; Path=/`;
}

async function sign(payload, secret) {
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const mac = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(payload));
  return btoa(String.fromCharCode(...new Uint8Array(mac))).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
}

function same(left, right) {
  if (left.length !== right.length) return false;
  let diff = 0;
  for (let i = 0; i < left.length; i += 1) diff |= left.charCodeAt(i) ^ right.charCodeAt(i);
  return diff === 0;
}
