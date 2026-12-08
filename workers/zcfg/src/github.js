// GitHub sign-in for the configurator. The session cookie holds a login and
// an expiry, signed with SESSION_SECRET. It does not hold a GitHub token.

const AUTHORIZE = "https://github.com/login/oauth/authorize";
const TOKEN = "https://github.com/login/oauth/access_token";
const USER = "https://api.github.com/user";
const SESSION = "zcfg_session";
const STATE = "zcfg_oauth_state";
const WEEK = 7 * 24 * 60 * 60;

export async function gate(request, env) {
  const url = new URL(request.url);
  if (url.pathname === "/login") return begin(request, env);
  if (url.pathname === "/auth/github") return finish(request, env);
  if (url.pathname === "/logout") return end();
  const login = await sessionLogin(request, env);
  if (!login) return loginRequired(url);
  return null;
}

function configured(env) {
  return Boolean(env && env.GITHUB_CLIENT_ID && env.GITHUB_CLIENT_SECRET && env.SESSION_SECRET);
}

function loginRequired(url) {
  const next = safeNext(url.pathname);
  const html = `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Sign in · zcfg</title></head>
<body><main><h1>zcfg</h1><p>Sign in with GitHub to open a configuration.</p><p><a href="/login?next=${encodeURIComponent(next)}">Sign in with GitHub</a></p></main></body></html>`;
  return new Response(html, {
    status: 401,
    headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" },
  });
}

async function begin(request, env) {
  if (!configured(env)) {
    return new Response("GitHub sign-in is not configured.\n", {
      status: 503,
      headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" },
    });
  }
  const url = new URL(request.url);
  const next = safeNext(url.searchParams.get("next") || "/");
  const state = random();
  const redirect = new URL(AUTHORIZE);
  redirect.searchParams.set("client_id", env.GITHUB_CLIENT_ID);
  redirect.searchParams.set("redirect_uri", callback(url));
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

async function finish(request, env) {
  if (!configured(env)) {
    return new Response("GitHub sign-in is not configured.\n", {
      status: 503,
      headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" },
    });
  }
  const url = new URL(request.url);
  const code = url.searchParams.get("code") || "";
  const state = url.searchParams.get("state") || "";
  const saved = readCookie(request, STATE);
  const [expected, encodedNext] = saved.split(".");
  if (!code || !state || !expected || state !== expected) {
    return new Response("Sign-in did not match.\n", { status: 400, headers: { "content-type": "text/plain; charset=utf-8" } });
  }
  const token = await exchange(env, code, callback(url));
  if (!token) {
    return new Response("GitHub did not return a sign-in.\n", { status: 401, headers: { "content-type": "text/plain; charset=utf-8" } });
  }
  const login = await githubLogin(token);
  if (!login) {
    return new Response("GitHub did not name an account.\n", { status: 401, headers: { "content-type": "text/plain; charset=utf-8" } });
  }
  const exp = Math.floor(Date.now() / 1000) + WEEK;
  const mac = await sign(`${exp}.${login}`, env.SESSION_SECRET);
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

async function sessionLogin(request, env) {
  if (!configured(env)) return "";
  const raw = readCookie(request, SESSION);
  const parts = raw.split(".");
  if (parts.length !== 3) return "";
  const [exp, login, mac] = parts;
  if (!/^[A-Za-z0-9-]{1,39}$/.test(login)) return "";
  const expiry = Number(exp);
  if (!Number.isFinite(expiry) || expiry * 1000 < Date.now()) return "";
  const expected = await sign(`${exp}.${login}`, env.SESSION_SECRET);
  if (!same(mac, expected)) return "";
  return login;
}

async function exchange(env, code, redirectUri) {
  const body = new URLSearchParams({
    client_id: env.GITHUB_CLIENT_ID,
    client_secret: env.GITHUB_CLIENT_SECRET,
    code,
    redirect_uri: redirectUri,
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

function callback(url) {
  return `${url.origin}/auth/github`;
}

function safeNext(value) {
  if (typeof value !== "string" || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return "/";
  if (value.startsWith("/login") || value.startsWith("/auth/") || value.startsWith("/logout")) return "/";
  return value;
}

function random() {
  const bytes = new Uint8Array(16);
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
  const secure = "HttpOnly; Secure; SameSite=Lax; Path=/";
  return `${name}=${encodeURIComponent(value)}; Max-Age=${maxAge}; ${secure}`;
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
