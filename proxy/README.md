# AEOI demo Gemini proxy (Cloudflare Worker)

Lets first-time visitors of <https://yuanqingfei.me/aeoi/> try the Gemini models without
entering their own API key. The owner's key is a Worker secret; the browser never sees it.
Visitors who enter their own key keep calling Google directly (the page never sends their
key here).

The page uses the proxy only when `PROXY_URL` in `pages/browser.js` is non-empty. It ships
empty, so deploying the site does not depend on this Worker.

## What it does

- Forwards only `POST /v1beta/models/<model>:generateContent` (the page does not stream) for
  the models in `ALLOWED_MODELS` (default: the three Gemini models in the page's model list).
  Query strings are rejected, so a client cannot smuggle `?key=`.
- Adds the secret `GEMINI_API_KEY` as `x-goog-api-key`. Client `x-goog-api-key`,
  `Authorization` and cookies are not forwarded. The key is never logged, and if an upstream
  body ever echoed it, it is redacted.
- CORS + Origin check: only `ALLOWED_ORIGINS` (default `https://yuanqingfei.me`) and, unless
  `ALLOW_LOCALHOST = "false"`, `http://localhost[:port]` / `http://127.0.0.1[:port]`.
  Requests without an allowed `Origin` get 403. (Origin can be forged outside a browser; the
  rate limits below are the real protection.)
- Rate limits in KV (approximate, KV is eventually consistent):
  `BURST_LIMIT_PER_IP_PER_MIN` (12), `DAILY_LIMIT_PER_IP` (60, UTC day) and
  `GLOBAL_DAILY_LIMIT` (1000) as a ceiling on the owner's free quota. IPs are stored hashed.
  One question takes several model calls (one per agent step, up to 20), hence 60/day per IP.
  Refusals are HTTP 429 with `{"error":{"code":429,...,"aeoi_proxy":"daily_limit"}}`
  (`burst_limit`, `global_limit`) and a bilingual message asking the visitor to add a key.
- Body capped at `MAX_BODY_BYTES` (256 KiB, 413 above). `generationConfig.maxOutputTokens`
  is set to `MAX_OUTPUT_TOKENS` (8192) when missing and clamped to it when larger;
  `candidateCount` is forced to 1.
- `GET /health` → `{"ok":true,"configured":<secret present>}`.

## Tests

    npm test            # unit tests (node --test), upstream mocked
    npx wrangler dev    # local runtime; put GEMINI_API_KEY=... in .dev.vars (git-ignored)

## Deploy (once, from this directory)

Cloudflare account: the owner's account (login email yuanqingfei@gmail.com).

1. `npx wrangler login` (or set `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID`).
   Token permissions: Account → Workers Scripts → Edit, Account → Workers KV Storage → Edit,
   Account → Account Settings → Read.
2. `npx wrangler kv namespace create QUOTA` and put the returned id into `wrangler.toml`
   (`id = "REPLACE_WITH_KV_NAMESPACE_ID"`).
3. Store the key without echoing it (reads stdin):
   `printf '%s' "$GEMINI_API_KEY" | npx wrangler secret put GEMINI_API_KEY`
4. `npx wrangler deploy` → prints `https://aeoi-gemini-proxy.<subdomain>.workers.dev`.
5. Check: `curl https://aeoi-gemini-proxy.<subdomain>.workers.dev/health`.
6. Set `PROXY_URL` in `pages/browser.js` to that URL (no trailing slash) and push to main;
   the Pages workflow redeploys the site.

Recommended: use a key from a Google Cloud project without billing enabled, so abuse can at
most exhaust the free quota.
