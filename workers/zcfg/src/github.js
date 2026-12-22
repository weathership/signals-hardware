// Sign-in for the configurator. The local admin publishes either a GitHub App
// or FusionAuth into KV. This worker does not register an app and has no setup URL.
// A GitHub App identifies the user. It is not installed and it is not sent an
// OAuth scope. The session cookie holds a login and an expiry. It does not hold a token.
// Each signed-in hit is sealed with this peer's public key and stored under hit/{id}.
// The login is not the key. The private key stays on the peer, so this worker cannot open a session.

import { clientKind, pagePath } from "./presence.js";

const AUTHORIZE = "https://github.com/login/oauth/authorize";
const TOKEN = "https://github.com/login/oauth/access_token";
const USER = "https://api.github.com/user";
const CALLBACK = "https://zcfg.zndx.org/auth/callback";
const RECORD = "github-app";
const SESSION = "zcfg_session";
const STATE = "zcfg_oauth_state";
const WEEK = 7 * 24 * 60 * 60;
const HIT = "hit/";
const HIT_KEY = "hit-key";
const VID = "zcfg_vid";
const VISIT = "zcfg_visit";
const VISIT_GAP = 30 * 60;
const VISITOR_AGE = 2 * 365 * 24 * 60 * 60;
const stamps = new WeakMap();

export async function gate(request, env) {
  const url = new URL(request.url);
  const app = await loadApp(env);
  if (app && app.enabled === false) return null;
  if (url.pathname === "/kumo.css") return null;
  if (url.pathname === "/login") return begin(request, app);
  if (url.pathname === "/auth/callback" || url.pathname === "/auth/github") return finish(request, app, env);
  if (url.pathname === "/logout") return end();
  const login = app ? await sessionLogin(request, app.session_secret) : "";
  if (!login) return loginRequired(Boolean(app));
  // The form records one hit after it knows the outcome. Counting it here
  // would split that hit from the visit it belongs to.
  if (url.pathname !== "/synopsis") stamps.set(request, await remember(env, app, login, url.pathname, request, false));
  return null;
}

export function takeStamp(request) {
  const cookies = stamps.get(request) || [];
  stamps.delete(request);
  return cookies;
}

export async function recordSynopsis(request, env, path, outcome) {
  const app = await loadApp(env);
  const login = app ? await sessionLogin(request, app.session_secret) : "";
  if (!login) return [];
  return remember(env, app, login, path, request, false, { ev: "synopsis", oc: outcome });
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
  return new Response(landing(ready), {
    status: ready ? 401 : 503,
    headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" },
  });
}

function landing(ready) {
  const action = ready
    ? `<a class="landing-sign-in" href="/login">Sign in</a><p class="landing-note">A sign-in is required.</p>`
    : `<p class="landing-note">Sign-in is not configured.</p>`;
  return `<!DOCTYPE html>
<html lang="en" data-theme="kumo" data-mode="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>zcfg</title>
<link rel="stylesheet" href="/kumo.css">
<style>
  .landing { margin: 0 auto; width: 100%; max-width: 72rem; padding: 1.25rem 1rem 4rem; }
  .landing-top { display: flex; align-items: center; justify-content: space-between; }
  .landing-mark { margin: 0; font-size: 1.125rem; font-weight: 600; letter-spacing: 0.01em; }
  .landing-hero { display: grid; gap: 1.5rem; margin-top: 4.5rem; }
  .landing h1 { margin: 0; max-width: 18ch; font-size: 2.5rem; line-height: 1.05; font-weight: 600; letter-spacing: -0.03em; }
  .landing-lead { margin: 1rem 0 0; max-width: 38rem; color: var(--text-color-kumo-subtle); font-size: 1.05rem; line-height: 1.5; }
  .landing-note { margin: 0.75rem 0 0; color: var(--text-color-kumo-subtle); font-size: 0.9rem; }
  .landing-sign-in {
    display: inline-flex; align-items: center; margin-top: 1.5rem; height: 2.25rem; padding: 0 0.9rem;
    border-radius: 0.5rem; text-decoration: none; font-weight: 500;
    background: var(--kumo-button-emphasis-bg); color: white;
    box-shadow: 0 0 0 1px var(--kumo-button-emphasis-ring);
  }
  .landing-grid { display: grid; gap: 1rem; margin-top: 3rem; }
  .landing-card {
    border-radius: 0.5rem; background: var(--color-kumo-elevated);
    box-shadow: 0 0 0 1px var(--color-kumo-hairline); overflow: hidden;
  }
  .landing-card div {
    margin: 0.35rem; border-radius: 0.5rem; background: var(--color-kumo-base);
    box-shadow: 0 0 0 1px var(--color-kumo-fill); padding: 1rem 1rem 1.1rem;
  }
  .landing-card h2 { margin: 0; font-size: 1rem; font-weight: 600; }
  .landing-card p { margin: 0.45rem 0 0; color: var(--text-color-kumo-subtle); line-height: 1.45; }
  @media (min-width: 768px) {
    .landing { padding-left: 1.5rem; padding-right: 1.5rem; }
    .landing-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  }
  @media (min-width: 1024px) {
    .landing h1 { font-size: 3.25rem; }
    .landing-hero { grid-template-columns: minmax(0, 1.4fr) minmax(16rem, 0.6fr); align-items: end; }
  }
</style>
</head>
<body class="isolate bg-kumo-canvas text-kumo-default">
<main class="landing">
  <header class="landing-top"><p class="landing-mark">zcfg</p></header>
  <section class="landing-hero">
    <div>
      <h1>Configure the deployment before anything is ordered.</h1>
      <p class="landing-lead">Choose a software stop, then racks, storage, and capabilities. Published hardware prices stay on one ledger. Software rates that are not published stay off the bill.</p>
      ${action}
    </div>
  </section>
  <section class="landing-grid">
    <article class="landing-card"><div><h2>Software stops</h2><p>Self-support through Enterprise, in steps of one, two, three, five, and eight million dollars. The stop is a budget, not a quote.</p></div></article>
    <article class="landing-card"><div><h2>Racks and the store</h2><p>Hosts share a failure domain. The object store is sized in terabytes, petabytes, or exabytes.</p></div></article>
    <article class="landing-card"><div><h2>Two ledgers</h2><p>Colfax and Liqid list prices are the published total. Cloudera and CIQ rates that are not published are not added to it.</p></div></article>
  </section>
</main>
</body>
</html>`;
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

async function finish(request, app, env) {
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
  const stamped = await remember(env, app, login, next, request, true);
  const headers = new Headers({ location: next, "cache-control": "no-store" });
  headers.append("set-cookie", cookie(SESSION, `${exp}.${login}.${mac}`, WEEK));
  headers.append("set-cookie", cookie(STATE, "", 0));
  for (const item of stamped || []) headers.append("set-cookie", item);
  return new Response(null, { status: 302, headers });
}

function end() {
  return new Response(null, {
    status: 302,
    headers: { location: "/login", "set-cookie": cookie(SESSION, "", 0), "cache-control": "no-store" },
  });
}

function clickIdentity(request) {
  // Adobe Analytics data-feed columns, without an Adobe collection endpoint.
  // visid_high and visid_low are the visitor. visit_num, visit_page_num, and
  // visit_start_time_gmt are the visit. A quiet 30 minutes starts the next one.
  const now = Math.floor(Date.now() / 1000);
  let [vh, vl] = readCookie(request, VID).split(".").map((part) => Number(part));
  if (!Number.isInteger(vh) || vh < 0 || vh > 0xffffffff || !Number.isInteger(vl) || vl < 0 || vl > 0xffffffff) {
    const buf = new Uint32Array(2);
    crypto.getRandomValues(buf);
    vh = buf[0];
    vl = buf[1];
  }
  let [vn, vs, pn] = readCookie(request, VISIT).split(".").map((part) => Number(part));
  const continued = Number.isInteger(vn) && vn >= 1 && Number.isInteger(vs) && Number.isInteger(pn) && now - vs < VISIT_GAP;
  if (!continued) {
    vn = Number.isInteger(vn) && vn >= 1 ? vn + 1 : 1;
    pn = 1;
  } else {
    pn += 1;
  }
  return {
    vh, vl, vn, pn, vs: now,
    cookies: [
      cookie(VID, `${vh}.${vl}`, VISITOR_AGE),
      cookie(VISIT, `${vn}.${now}.${pn}`, VISIT_GAP),
    ],
  };
}

async function remember(env, app, login, path, request, signIn, extra) {
  const ids = clickIdentity(request);
  if (!env || !env.GITHUB || !login) return ids.cookies;
  const page = pagePath(path);
  if (!page) return ids.cookies;
  const agent = cleanAgent(request.headers.get("user-agent") || "").slice(0, 80);
  const hit = {
    login,
    provider: app && app.provider === "fusionauth" ? "fusionauth" : "github",
    path: page,
    client: clientKind(agent),
    agent,
    at: new Date().toISOString(),
    sign_in: Boolean(signIn),
    vh: ids.vh,
    vl: ids.vl,
    vn: ids.vn,
    pn: ids.pn,
    vs: ids.vs,
  };
  if (extra && extra.ev === "synopsis" && /^[a-z_]{1,32}$/.test(extra.oc || "")) {
    hit.ev = "synopsis";
    hit.oc = extra.oc;
  }
  try {
    const key = await hitPublicKey(env);
    if (!key) return ids.cookies;
    let plain = new TextEncoder().encode(JSON.stringify(hit));
    if (plain.length > 400) {
      hit.agent = "";
      plain = new TextEncoder().encode(JSON.stringify(hit));
    }
    if (plain.length > 400) return ids.cookies;
    const sealed = new Uint8Array(await crypto.subtle.encrypt({ name: "RSA-OAEP" }, key, plain));
    await env.GITHUB.put(`${HIT}${crypto.randomUUID()}`, JSON.stringify({ v: 1, ct: bytesToBase64(sealed) }));
  } catch {
    // The page still opens when the hit cannot be sealed.
  }
  return ids.cookies;
}

async function hitPublicKey(env) {
  const raw = await env.GITHUB.get(HIT_KEY, { cacheTtl: 60 });
  if (!raw) return null;
  const parsed = JSON.parse(raw);
  if (!parsed || parsed.v !== 1 || typeof parsed.spki !== "string") return null;
  const bytes = Uint8Array.from(atob(parsed.spki), (char) => char.charCodeAt(0));
  return crypto.subtle.importKey("spki", bytes, { name: "RSA-OAEP", hash: "SHA-256" }, false, ["encrypt"]);
}

function bytesToBase64(bytes) {
  let text = "";
  for (const byte of bytes) text += String.fromCharCode(byte);
  return btoa(text);
}

function cleanAgent(value) {
  return String(value).replace(/[^\u0020-\u007e]/g, " ").replace(/\s+/g, " ").trim().slice(0, 180);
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
