// Sign-in for the configurator. The local admin publishes either a GitHub App
// or FusionAuth into KV. This worker does not register an app and has no setup URL.
// A GitHub App identifies the user. It is not installed and it is not sent an
// OAuth scope. The session cookie holds a login and an expiry. It does not hold a token.

const AUTHORIZE = "https://github.com/login/oauth/authorize";
const TOKEN = "https://github.com/login/oauth/access_token";
const USER = "https://api.github.com/user";
const CALLBACK = "https://zcfg.zndx.org/auth/callback";
const RECORD = "github-app";
const SESSION = "zcfg_session";
const STATE = "zcfg_oauth_state";
const WEEK = 7 * 24 * 60 * 60;

export async function gate(request, env) {
  const url = new URL(request.url);
  const app = await loadApp(env);
  if (app && app.enabled === false) return null;
  if (url.pathname === "/login") return begin(request, app);
  if (url.pathname === "/auth/callback" || url.pathname === "/auth/github") return finish(request, app);
  if (url.pathname === "/logout") return end();
  const login = app ? await sessionLogin(request, app.session_secret) : "";
  if (!login) return loginRequired(Boolean(app));
  return null;
}

async function loadApp(env) {
  let parsed = null;
  if (env && env.GITHUB) {
    try {
      const raw = await env.GITHUB.get(RECORD, { cacheTtl: 60 });
      if (raw) parsed = JSON.parse(raw);
    } catch {
      parsed = null;
    }
  }
  if (parsed && parsed.enabled === false) return { enabled: false };
  if (parsed && parsed.provider === "fusionauth") {
    if (!parsed.client_id || !parsed.client_secret || !parsed.session_secret || !parsed.issuer) return null;
    return parsed;
  }
  const clientId = (env && env.GITHUB_CLIENT_ID) || (parsed && parsed.client_id) || "";
  const clientSecret = (env && env.GITHUB_CLIENT_SECRET) || (parsed && parsed.client_secret) || "";
  const sessionSecret = (env && env.SESSION_SECRET) || (parsed && parsed.session_secret) || "";
  if (!clientId || !clientSecret || !sessionSecret) return null;
  return {
    provider: "github",
    client_id: clientId,
    client_secret: clientSecret,
    session_secret: sessionSecret,
    issuer: "",
    enabled: true,
  };
}

function loginRequired(ready) {
  const body = ready
    ? "<p>A sign-in is required.</p><p><a href=\"/login\">Sign in</a></p>"
    : "<p>Sign-in is not configured.</p>";
  const html = `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Sign in · zcfg</title></head>
<body><main><h1>zcfg</h1>${body}</main></body></html>`;
  return new Response(html, {
    status: ready ? 401 : 503,
    headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" },
  });
}

async function begin(request, app) {
  if (!app) return loginRequired(false);
  const url = new URL(request.url);
  const next = safeNext(url.searchParams.get("next") || "/");
  const state = random();
  const redirect = new URL(authorizeUrl(app));
  redirect.searchParams.set("client_id", app.client_id);
  redirect.searchParams.set("redirect_uri", CALLBACK);
  redirect.searchParams.set("state", state);
  if (app.provider === "fusionauth") {
    redirect.searchParams.set("response_type", "code");
    redirect.searchParams.set("scope", "openid");
  }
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
  if (!app) return loginRequired(false);
  const url = new URL(request.url);
  const code = url.searchParams.get("code") || "";
  const state = url.searchParams.get("state") || "";
  const saved = readCookie(request, STATE);
  const [expected, encodedNext] = saved.split(".");
  if (!code || !state || !expected || state !== expected) {
    return new Response("Sign-in did not match.\n", { status: 400, headers: { "content-type": "text/plain; charset=utf-8" } });
  }
  const token = await exchange(app, code);
  if (!token) return new Response("The provider did not return a sign-in.\n", { status: 401, headers: { "content-type": "text/plain; charset=utf-8" } });
  const login = await accountName(app, token);
  if (!login) return new Response("The provider did not name an account.\n", { status: 401, headers: { "content-type": "text/plain; charset=utf-8" } });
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

function authorizeUrl(app) {
  if (app.provider === "fusionauth") return `${app.issuer.replace(/\/$/, "")}/oauth2/authorize`;
  return AUTHORIZE;
}

function tokenUrl(app) {
  if (app.provider === "fusionauth") return `${app.issuer.replace(/\/$/, "")}/oauth2/token`;
  return TOKEN;
}

async function sessionLogin(request, secret) {
  const raw = readCookie(request, SESSION);
  const parts = raw.split(".");
  if (parts.length !== 3) return "";
  const [exp, login, mac] = parts;
  if (!/^[A-Za-z0-9@._+-]{1,64}$/.test(login)) return "";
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
    redirect_uri: CALLBACK,
  });
  if (app.provider === "fusionauth") body.set("grant_type", "authorization_code");
  const response = await fetch(tokenUrl(app), {
    method: "POST",
    headers: { accept: "application/json", "content-type": "application/x-www-form-urlencoded" },
    body,
  });
  if (!response.ok) return "";
  const payload = await response.json();
  return typeof payload.access_token === "string" ? payload.access_token : "";
}

async function accountName(app, token) {
  if (app.provider === "fusionauth") return fusionName(app, token);
  const response = await fetch(USER, {
    headers: {
      accept: "application/vnd.github+json",
      authorization: `Bearer ${token}`,
      "user-agent": "zcfg",
    },
  });
  if (!response.ok) return "";
  const payload = await response.json();
  return cleanLogin(payload.login);
}

async function fusionName(app, token) {
  const response = await fetch(`${app.issuer.replace(/\/$/, "")}/oauth2/userinfo`, {
    headers: { authorization: `Bearer ${token}`, accept: "application/json" },
  });
  if (!response.ok) return "";
  const payload = await response.json();
  return cleanLogin(payload.preferred_username || payload.email || payload.sub);
}

function cleanLogin(value) {
  if (typeof value !== "string") return "";
  const login = value.trim();
  return /^[A-Za-z0-9@._+-]{1,64}$/.test(login) ? login : "";
}

function safeNext(value) {
  if (typeof value !== "string" || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return "/";
  if (value.startsWith("/login") || value.startsWith("/auth/") || value.startsWith("/logout")) return "/";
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
