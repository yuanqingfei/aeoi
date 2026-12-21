import { test, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.js";

const FAKE_KEY = "test-secret-not-a-real-key";
const ORIGIN = "https://yuanqingfei.me";

class MemKV {
  constructor() { this.m = new Map(); }
  async get(k) { return this.m.has(k) ? this.m.get(k) : null; }
  async put(k, v) { this.m.set(k, v); }
}

let env, calls, realFetch;
beforeEach(() => {
  env = { GEMINI_API_KEY: FAKE_KEY, QUOTA: new MemKV() };
  calls = [];
  realFetch = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    calls.push({ url: String(url), init });
    return new Response(JSON.stringify({ candidates: [{ content: { parts: [{ text: "ok" }] } }] }), { status: 200, headers: { "content-type": "application/json" } });
  };
});
afterEach(() => { globalThis.fetch = realFetch; });

const req = (path, { method = "POST", origin = ORIGIN, body = { contents: [] }, headers = {}, ip = "203.0.113.1" } = {}) =>
  new Request("https://proxy.example" + path, {
    method,
    headers: { ...(origin ? { Origin: origin } : {}), "Content-Type": "application/json", "CF-Connecting-IP": ip, ...headers },
    body: method === "POST" ? (typeof body === "string" ? body : JSON.stringify(body)) : undefined,
  });
const P = "/v1beta/models/gemini-2.5-flash:generateContent";

test("forwards an allowed request with the secret key, CORS for the site", async () => {
  const r = await worker.fetch(req(P, { headers: { "x-goog-api-key": "visitor-key", Cookie: "a=b" } }), env);
  assert.equal(r.status, 200);
  assert.equal(r.headers.get("access-control-allow-origin"), ORIGIN);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "https://generativelanguage.googleapis.com" + P);
  assert.equal(calls[0].init.headers["x-goog-api-key"], FAKE_KEY);
  assert.equal(calls[0].init.headers.Cookie, undefined);
  const sent = JSON.parse(calls[0].init.body);
  assert.equal(sent.generationConfig.maxOutputTokens, 8192);
  assert.ok(!(await r.text()).includes(FAKE_KEY));
});

test("caps maxOutputTokens and candidateCount, keeps other generationConfig", async () => {
  await worker.fetch(req(P, { body: { contents: [], generationConfig: { temperature: 0, maxOutputTokens: 65536, candidateCount: 4 } } }), env);
  const g = JSON.parse(calls[0].init.body).generationConfig;
  assert.deepEqual(g, { temperature: 0, maxOutputTokens: 8192, candidateCount: 1 });
  await worker.fetch(req(P, { body: { contents: [], generationConfig: { maxOutputTokens: 100 } } }), env);
  assert.equal(JSON.parse(calls[1].init.body).generationConfig.maxOutputTokens, 100);
});

test("preflight", async () => {
  const ok = await worker.fetch(req(P, { method: "OPTIONS" }), env);
  assert.equal(ok.status, 204);
  assert.equal(ok.headers.get("access-control-allow-origin"), ORIGIN);
  const bad = await worker.fetch(req(P, { method: "OPTIONS", origin: "https://evil.example" }), env);
  assert.equal(bad.status, 403);
  assert.equal(bad.headers.get("access-control-allow-origin"), null);
});

test("rejects other origins and missing Origin", async () => {
  for (const origin of ["https://evil.example", "https://yuanqingfei.me.evil.example", null]) {
    const r = await worker.fetch(req(P, { origin }), env);
    assert.equal(r.status, 403);
  }
  assert.equal(calls.length, 0);
});

test("localhost allowed for dev, can be disabled", async () => {
  assert.equal((await worker.fetch(req(P, { origin: "http://localhost:8000" }), env)).status, 200);
  assert.equal((await worker.fetch(req(P, { origin: "http://localhost:8000" }), { ...env, ALLOW_LOCALHOST: "false" })).status, 403);
});

test("allowlists path, method, model, query", async () => {
  const cases = [
    ["/v1beta/models/gemini-2.5-flash:streamGenerateContent", {}, 404],
    ["/v1beta/models", { method: "GET" }, 404],
    ["/v1beta/models/gemini-2.5-flash:generateContent/../x", {}, 404],
    ["/v1beta/models/gemini-2.5-pro:generateContent", {}, 403],
    ["/v1beta/models/gemini-2.5-flash:generateContent?key=abc", {}, 400],
    [P, { method: "GET" }, 405],
  ];
  for (const [p, o, s] of cases) assert.equal((await worker.fetch(req(p, o), env)).status, s, p);
  assert.equal(calls.length, 0);
});

test("body limits and validation", async () => {
  assert.equal((await worker.fetch(req(P, { body: "x".repeat(300000) }), env)).status, 413);
  assert.equal((await worker.fetch(req(P, { body: "{bad" }), env)).status, 400);
  assert.equal((await worker.fetch(req(P, { body: "[1]" }), env)).status, 400);
  assert.equal((await worker.fetch(req(P, { headers: { "Content-Type": "text/plain" } }), env)).status, 415);
  assert.equal(calls.length, 0);
});

test("per-minute burst limit", async () => {
  env.BURST_LIMIT_PER_IP_PER_MIN = "3";
  for (let i = 0; i < 3; i++) assert.equal((await worker.fetch(req(P), env)).status, 200);
  const r = await worker.fetch(req(P), env);
  assert.equal(r.status, 429);
  assert.equal(r.headers.get("retry-after"), "60");
  const j = await r.json();
  assert.equal(j.error.aeoi_proxy, "burst_limit");
  assert.equal((await worker.fetch(req(P, { ip: "203.0.113.2" }), env)).status, 200);
});

test("per-IP daily limit returns the add-your-own-key message", async () => {
  env.DAILY_LIMIT_PER_IP = "2";
  env.BURST_LIMIT_PER_IP_PER_MIN = "100";
  for (let i = 0; i < 2; i++) assert.equal((await worker.fetch(req(P), env)).status, 200);
  const r = await worker.fetch(req(P), env);
  assert.equal(r.status, 429);
  const j = await r.json();
  assert.equal(j.error.aeoi_proxy, "daily_limit");
  assert.match(j.error.message, /Demo quota reached/);
  assert.equal(r.headers.get("access-control-allow-origin"), ORIGIN);
});

test("global daily limit", async () => {
  env.GLOBAL_DAILY_LIMIT = "2";
  assert.equal((await worker.fetch(req(P, { ip: "1.1.1.1" }), env)).status, 200);
  assert.equal((await worker.fetch(req(P, { ip: "2.2.2.2" }), env)).status, 200);
  const r = await worker.fetch(req(P, { ip: "3.3.3.3" }), env);
  assert.equal(r.status, 429);
  assert.equal((await r.json()).error.aeoi_proxy, "global_limit");
});

test("upstream status and body pass through; key redacted if echoed", async () => {
  globalThis.fetch = async () => new Response(JSON.stringify({ error: { code: 400, message: "bad key " + FAKE_KEY } }), { status: 400, headers: { "content-type": "application/json" } });
  const r = await worker.fetch(req(P), env);
  assert.equal(r.status, 400);
  const t = await r.text();
  assert.ok(!t.includes(FAKE_KEY));
  assert.match(t, /redacted/);
});

test("missing secret or KV -> 503", async () => {
  assert.equal((await worker.fetch(req(P), { QUOTA: env.QUOTA })).status, 503);
  assert.equal((await worker.fetch(req(P), { GEMINI_API_KEY: FAKE_KEY })).status, 503);
});
