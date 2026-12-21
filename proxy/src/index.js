// AEOI demo: Cloudflare Worker proxy that lets first-time visitors of https://yuanqingfei.me/aeoi/
// call Gemini without their own API key. The owner's key lives only in the Worker secret
// GEMINI_API_KEY; it is never returned, logged or put in a URL.
//
// Only POST /v1beta/models/<allowed model>:generateContent is forwarded (the Pages build uses
// non-streaming generateContent only). Everything else is rejected.

const UPSTREAM = "https://generativelanguage.googleapis.com";
const PATH_RE = /^\/v1beta\/models\/([A-Za-z0-9.\-]{1,80}):generateContent$/;

const DEFAULTS = {
  ALLOWED_ORIGINS: "https://yuanqingfei.me",
  ALLOWED_MODELS: "gemini-3.1-flash-lite,gemini-2.5-flash,gemini-3.5-flash",
  DAILY_LIMIT_PER_IP: "60",
  BURST_LIMIT_PER_IP_PER_MIN: "12",
  GLOBAL_DAILY_LIMIT: "1000",
  MAX_BODY_BYTES: "262144",
  MAX_OUTPUT_TOKENS: "8192",
};

const cfg = (env, k) => {
  const v = env[k];
  return v === undefined || v === null || v === "" ? DEFAULTS[k] : String(v);
};
const num = (env, k) => {
  const n = Number(cfg(env, k));
  return Number.isFinite(n) && n >= 0 ? n : Number(DEFAULTS[k]);
};
const list = (env, k) => cfg(env, k).split(",").map((s) => s.trim()).filter(Boolean);

export function originAllowed(origin, env) {
  if (!origin) return false;
  if (list(env, "ALLOWED_ORIGINS").includes(origin)) return true;
  // local development: any port on localhost / 127.0.0.1 (disable with ALLOW_LOCALHOST = "false")
  if (String(env.ALLOW_LOCALHOST ?? "true") !== "false" && /^http:\/\/(localhost|127\.0\.0\.1)(:\d{1,5})?$/.test(origin)) return true;
  return false;
}

function corsHeaders(origin, env) {
  const h = { Vary: "Origin" };
  if (originAllowed(origin, env)) {
    h["Access-Control-Allow-Origin"] = origin;
    h["Access-Control-Allow-Methods"] = "POST, OPTIONS";
    h["Access-Control-Allow-Headers"] = "Content-Type";
    h["Access-Control-Max-Age"] = "86400";
  }
  return h;
}

function json(status, obj, origin, env, extra = {}) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", ...corsHeaders(origin, env), ...extra },
  });
}

// Error shape mirrors Gemini's ({error:{code,message,status}}) so the page can display it,
// plus error.aeoi_proxy so the page can tell proxy refusals from Google's own errors.
const err = (status, code, message, origin, env, gstatus, extra) =>
  json(status, { error: { code: status, message, status: gstatus, aeoi_proxy: code } }, origin, env, extra);

const QUOTA_MSG =
  "演示共享额度已用完（Demo quota reached）。请点右上角“API key”填写你自己的 Gemini key 后继续使用。 / Please add your own Gemini API key to continue.";

async function sha256hex(s) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 32);
}

// Count in KV. KV is eventually consistent, so limits are approximate (fine for a demo quota).
async function bump(kv, key, ttl) {
  const cur = Number((await kv.get(key)) || 0);
  if (!Number.isFinite(cur)) return 1;
  await kv.put(key, String(cur + 1), { expirationTtl: ttl });
  return cur + 1;
}

async function readBodyLimited(request, max) {
  const len = Number(request.headers.get("content-length") || 0);
  if (len > max) return null;
  if (!request.body) return new Uint8Array(0);
  const reader = request.body.getReader();
  const chunks = [];
  let total = 0;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    total += value.byteLength;
    if (total > max) { try { await reader.cancel(); } catch { /* ignore */ } return null; }
    chunks.push(value);
  }
  const out = new Uint8Array(total);
  let off = 0;
  for (const c of chunks) { out.set(c, off); off += c.byteLength; }
  return out;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const origin = request.headers.get("Origin");

    if (request.method === "OPTIONS") {
      if (!originAllowed(origin, env)) return new Response(null, { status: 403, headers: { Vary: "Origin" } });
      return new Response(null, { status: 204, headers: corsHeaders(origin, env) });
    }
    if (url.pathname === "/health" && request.method === "GET") {
      return json(200, { ok: true, configured: !!env.GEMINI_API_KEY }, origin, env);
    }
    if (!originAllowed(origin, env)) return err(403, "origin_not_allowed", "Origin not allowed", origin, env, "PERMISSION_DENIED");

    const m = PATH_RE.exec(url.pathname);
    if (!m) return err(404, "not_found", "Only POST /v1beta/models/<model>:generateContent is proxied", origin, env, "NOT_FOUND");
    if (request.method !== "POST") return err(405, "method_not_allowed", "POST only", origin, env, "INVALID_ARGUMENT");
    if (url.search) return err(400, "query_not_allowed", "Query parameters are not accepted", origin, env, "INVALID_ARGUMENT");
    const model = m[1];
    if (!list(env, "ALLOWED_MODELS").includes(model)) return err(403, "model_not_allowed", `Model ${model} is not available through the demo proxy; add your own key to use it`, origin, env, "PERMISSION_DENIED");
    const ct = (request.headers.get("content-type") || "").toLowerCase();
    if (!ct.startsWith("application/json")) return err(415, "unsupported_media_type", "Content-Type must be application/json", origin, env, "INVALID_ARGUMENT");
    if (!env.GEMINI_API_KEY) return err(503, "not_configured", "Demo proxy is not configured", origin, env, "UNAVAILABLE");
    if (!env.QUOTA) return err(503, "not_configured", "Demo proxy quota store is not configured", origin, env, "UNAVAILABLE");

    // ---- rate limits (per IP, plus a global daily cap that bounds the owner's free quota)
    const ip = request.headers.get("CF-Connecting-IP") || "unknown";
    const ipHash = await sha256hex(ip);
    const now = new Date();
    const day = now.toISOString().slice(0, 10);
    const minute = now.toISOString().slice(0, 16);
    const retryAfterMidnight = String(Math.max(60, Math.ceil((Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + 1) - now.getTime()) / 1000)));
    try {
      const burst = await bump(env.QUOTA, `b:${ipHash}:${minute}`, 120);
      if (burst > num(env, "BURST_LIMIT_PER_IP_PER_MIN"))
        return err(429, "burst_limit", "请求太频繁，请稍等一分钟再试。 / Too many requests, please wait a minute.", origin, env, "RESOURCE_EXHAUSTED", { "Retry-After": "60" });
      const daily = await bump(env.QUOTA, `d:${ipHash}:${day}`, 172800);
      if (daily > num(env, "DAILY_LIMIT_PER_IP"))
        return err(429, "daily_limit", QUOTA_MSG, origin, env, "RESOURCE_EXHAUSTED", { "Retry-After": retryAfterMidnight });
      const global = await bump(env.QUOTA, `g:${day}`, 172800);
      if (global > num(env, "GLOBAL_DAILY_LIMIT"))
        return err(429, "global_limit", QUOTA_MSG, origin, env, "RESOURCE_EXHAUSTED", { "Retry-After": retryAfterMidnight });
    } catch {
      return err(503, "quota_store_error", "Demo proxy temporarily unavailable; add your own key to continue", origin, env, "UNAVAILABLE");
    }

    // ---- body: size cap, JSON object, output-token cap
    const raw = await readBodyLimited(request, num(env, "MAX_BODY_BYTES"));
    if (raw === null) return err(413, "body_too_large", "Request body too large", origin, env, "INVALID_ARGUMENT");
    let body;
    try { body = JSON.parse(new TextDecoder().decode(raw)); } catch { return err(400, "invalid_json", "Body must be JSON", origin, env, "INVALID_ARGUMENT"); }
    if (!body || typeof body !== "object" || Array.isArray(body)) return err(400, "invalid_json", "Body must be a JSON object", origin, env, "INVALID_ARGUMENT");
    const cap = num(env, "MAX_OUTPUT_TOKENS");
    const gc = body.generationConfig && typeof body.generationConfig === "object" && !Array.isArray(body.generationConfig) ? body.generationConfig : {};
    const want = Number(gc.maxOutputTokens);
    gc.maxOutputTokens = Number.isFinite(want) && want > 0 ? Math.min(Math.floor(want), cap) : cap;
    body.generationConfig = gc;
    if (gc.candidateCount !== undefined && Number(gc.candidateCount) !== 1) gc.candidateCount = 1;

    // ---- forward; never forward client credentials or cookies
    let up;
    try {
      up = await fetch(`${UPSTREAM}/v1beta/models/${model}:generateContent`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "x-goog-api-key": env.GEMINI_API_KEY },
        body: JSON.stringify(body),
      });
    } catch {
      return err(502, "upstream_unreachable", "Could not reach Gemini", origin, env, "UNAVAILABLE");
    }
    const text = await up.text();
    const headers = { "Content-Type": up.headers.get("content-type") || "application/json; charset=utf-8", "Cache-Control": "no-store", ...corsHeaders(origin, env) };
    const ra = up.headers.get("retry-after");
    if (ra) headers["Retry-After"] = ra;
    // belt and braces: the key must never appear in what we send back
    const safe = text.includes(env.GEMINI_API_KEY) ? text.split(env.GEMINI_API_KEY).join("[redacted]") : text;
    return new Response(safe, { status: up.status, headers });
  },
};
