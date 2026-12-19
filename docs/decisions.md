# Design decisions

Short log. One or two sentences of reasoning each. Newest first.

---

## 2026-12-19 — Token bucket and daily budget are checked after auth

**Choice:** Each authenticated `/v1/chat` or `/v1/embeddings` call consumes one token from a per-app bucket. Redis uses a Lua `EVAL` so refill and consume are atomic. Empty bucket returns 429 `rate_limit_exceeded` with `Retry-After`. Daily spend is tracked in UTC with `INCRBYFLOAT`; a request is refused with 429 `budget_exceeded` when spend already meets `DAILY_BUDGET_USD`. Cache hits still cost a token and add `$0`. Redis errors fail open.

**Rejected:** A naive GET-then-SET window (two requests can both pass). Counting cache hits as free requests. Failing closed when Redis is down, which would take chat offline with `/health`.

**Consequence:** Concurrent calls can slightly overshoot the daily cap because the cost is added after the provider returns. Local Compose allows 60 tokens (refill 1/s) and a `$10` UTC-day cap. Tests default both limits off so earlier cases stay single-call.

---

## 2026-12-19 — Exact-match chat cache includes app, model, and params

**Choice:** Cache successful JSON chat completions in Redis under `llm:chat:` + SHA-256 of app, model, temperature, max_tokens, response_format, and stripped messages. TTL from `CACHE_TTL_S` (default 300). `X-Cache-Bypass: true` skips the read. Hits log `cache_status=hit` and cost `0`. Redis errors count as misses so chat still works.

**Rejected:** Keying only on the user message (wrong answers when model or system prompt changes). Failing the request when Redis is down.

**Consequence:** Identical prompts from different apps do not share entries. Cached replies can be stale until TTL expires. Tests default `CACHE_ENABLED=false` so older cases stay single-call.

---

## 2026-12-19 — Embeddings use OpenAI-shaped `/v1/embeddings` on the gateway

**Choice:** Fake provider returns deterministic 8-dim vectors. Gateway `POST /v1/embeddings` requires the app key, forwards to `EMBEDDING_PROVIDER_BASE_URL` (default: chat provider URL), and logs token counts without the input text. Agent `gatewayEmbed` runs only when `USE_GATEWAY=true`.

**Rejected:** Teaching the gateway Mistral’s `inputs` field in this slice. Using fake-embed against an existing Chroma index (dimension mismatch).

**Consequence:** Local fake embeddings are for wiring tests only. Real retrieval still needs the same embedding model that built the index (`GATEWAY_EMBED_MODEL`, default `mistral-embed`).

---

## 2026-12-19 — Agent calls the gateway only when USE_GATEWAY=true

**Choice:** Add `src/llm/gatewayClient.ts`. Chat routing, profile extraction, and draw analysis use the gateway when `USE_GATEWAY=true`; otherwise the old Groq/Mistral SDKs stay. Gateway responses are non-streaming, so the agent emits one SSE chunk. Default remains off until answers are compared.

**Rejected:** Deleting the direct provider clients in the same change. Streaming through the gateway before `/v1/chat` supports SSE.

**Consequence:** Embeddings still call OpenAI/Mistral directly. Turning the flag on requires `GATEWAY_API_KEY` and a running gateway. UI badge shows “Gateway”.

---

## 2026-12-19 — Gateway sends provider keys as Bearer tokens

**Choice:** If `PROVIDER_API_KEY` / `FALLBACK_PROVIDER_API_KEY` are set, attach `Authorization: Bearer …` on the upstream call. Fake providers leave them empty. Keys are never written to `llm_calls` or response bodies.

**Rejected:** Putting provider keys in the agent after the gateway exists. Logging Authorization headers.

**Consequence:** Pointing Compose at Groq/Mistral requires setting those env vars and the matching base URLs (`https://api.groq.com/openai`, `https://api.mistral.ai`).

---

## 2026-12-19 — Fallback after primary retries; skip fallback on client 4xx

**Choice:** If the primary provider still fails with 429 or any 5xx (including connection → 502), call `FALLBACK_PROVIDER_BASE_URL`. Optional `FALLBACK_MODEL` overrides the request model. Do not fall back on 400/401/404. Log `provider` as `primary` or `fallback`. Compose runs a second fake-provider on host port 8091.

**Rejected:** Falling back on every error, including bad client requests. Reusing the old in-process Groq→Mistral router.

**Consequence:** Agent traffic still goes direct to providers until the gateway flag lands.

---

## 2026-12-19 — Retry transient provider failures; do not retry HTTP 500

**Choice:** Retry 429, 502, 503, 504 and connection errors up to `PROVIDER_MAX_RETRIES` (default 3). Wait with exponential backoff, full jitter, and `Retry-After` when larger. Log every attempt. Do not retry 400 or 500.

**Rejected:** Retrying 500 (the provider may already have completed and billed). Immediate retries with no jitter (thundering herd). Fallback to a second provider in this slice — that is next.

**Consequence:** A retried call can appear more than once in `llm_calls` and can still double-charge if a timeout hid a successful upstream completion. Fallback remains a separate change.

---

## 2026-12-19 — `llm_calls` stores metadata only; cost comes from a pricing file

**Choice:** After an authenticated `/v1/chat` attempt, record app, model, token counts, latency, estimated USD cost, cache status (`miss` until Phase 2), and status code. Cost uses `gateway/app/pricing.json`. Unknown models store a null cost instead of guessing. Tests use an in-memory store; Compose writes to Postgres.

**Rejected:** Logging prompts or keys. Failing the chat response if the log insert fails — the provider call already happened. Putting unverified prices in the table (`mistral-medium-latest` is omitted until an official rate is confirmed).

**Consequence:** A logging outage does not hide the model reply, but the call may be missing from `llm_calls`. Rotate prices by editing the JSON, not by changing code.

---

## 2026-12-13 — API keys stored as SHA-256 hashes; compare in constant time

**Choice:** Gateway loads `GATEWAY_KEY_HASHES=app:hex,...`, hashes the presented key with SHA-256, and matches with `hmac.compare_digest`. Agent webhook uses the same digest + `timingSafeEqual` pattern (`apiKeyMatches`), with optional `WEBHOOK_API_KEY_HASH`.

**Rejected:** Plain `!==` / `==` on secrets (timing leak). bcrypt for these keys — overkill for high-entropy API tokens and slower to test; SHA-256 + compare_digest is enough when keys are random. Postgres `app_keys` table deferred until `llm_calls` lands so one migration covers both.

**Consequence:** Compose ships only the hash of `dev-agent-key-not-for-prod`. Chat without a valid key returns 401. Rotate by replacing the hash in env, not by checking plaintext into git.

---

## 2026-12-13 — Gateway `/v1/chat` is a thin forwarder first

**Choice:** `POST /v1/chat` validates `messages`, forwards to `{PROVIDER_BASE_URL}/v1/chat/completions`, returns the upstream JSON and status. Connection failures become 502; 429 `Retry-After` is passed through. No API keys, retries, or `llm_calls` in this slice.

**Rejected:** Implementing keys/logging/retries in the same change — harder to review and to explain. Also rejected inventing a custom request shape; OpenAI-compatible keeps the fake provider and future Groq/OpenAI URLs interchangeable.

**Consequence:** Agent still talks to Groq/Mistral directly until a later flag flips traffic to the gateway. Compose sets `PROVIDER_BASE_URL=http://fake-provider:8090`.

---

## 2026-12-13 — Fake provider as a Compose service in the gateway image

**Choice:** Ship an OpenAI-shaped `/v1/chat/completions` stub under `gateway/fake_provider`, run it as a second Compose service (`:8090`) from the same image with a different uvicorn command. Modes via `FAKE_MODE` / `X-Fake-Mode`: `ok`, `slow`, `error`, `rate_limit`.

**Rejected:** Putting the stub only inside pytest fixtures (harder to hit with curl/k6 later) or a third language/stack.

**Consequence:** Gateway chat proxy (Phase 1) can point at `http://fake-provider:8090` in tests without spending API money.

---

## 2026-12-13 — Eval harness records raw answers; scoring comes later

**Choice:** Phase 0 eval only calls the live agent, parses SSE, and writes JSON under `eval/results/`. No automatic pass/fail scoring yet. Question file is a draft the human owns.

**Rejected:** Scoring with the same model that answered, or failing CI when the agent is not running.

**Consequence:** `run_baseline.py` exits 2 with a `skipped` summary if `/api/health` is down. CI runs only SSE unit tests.

---

## 2026-12-09 — npm uses `legacy-peer-deps`; `openai` declared directly

**Choice:** Add `.npmrc` with `legacy-peer-deps=true` and declare `openai@^5.12.2` in `package.json`. Regenerate `package-lock.json`, which changes only the root `openai` entry and the engines field.

**Rejected:** Regenerating the lock as-is, which silently moves `openai` 5.12.2 to 4.104.0 and Playwright 1.59.1 to 1.65.2. Also rejected: removing `@langchain/community` directly, because `chromadb`/`langchain` still pull it in transitively and the same conflict returns.

**Consequence:** npm no longer auto-installs peer dependencies for this repo. If the app starts importing a package that is only a peer today, it must be declared explicitly. `cors` was also corrected from `^8.0.0` (no such version on npm) to `^2.8.5`, matching the lock.

---

## 2026-12-09 — Gateway lint uses an explicit ruff config; catch only Redis errors

**Choice:** Pin `ruff>=0.17.6,<0.18` and commit `gateway/ruff.toml` with an explicit rule list (E, F, I, B, BLE). `redis_status()` catches `redis.RedisError` only.

**Rejected:** Relying on ruff's defaults (0.17 enables a much larger set, and defaults change between versions), and a blind `except Exception`, which reported a bad `REDIS_URL` as "redis down".

**Consequence:** A misconfigured `REDIS_URL` now fails loudly with a 500 instead of looking like an outage. Health checks can still return 200 with `redis: down` for real connection failures.

---

## 2026-12-08 — `/health` stays 200 when Redis is down

**Choice:** Gateway `GET /health` always returns HTTP 200 and reports `"redis": "up"|"down"` in the body.

**Rejected:** Returning 503 when Redis is down — makes early Compose debugging harder before rate limits/cache depend on Redis.

**Consequence:** Add a stricter `/ready` later (Phase 2) when controls require Redis. Do not treat `/health` alone as proof that cache/limits work.

---

## 2026-12-07 — Upgrade canadapr in place; add Python gateway + eval

**Choice:** Keep the TypeScript Express/React agent (scrape, Chroma RAG, CRS, UI). Add `/gateway` and `/eval` in Python 3.12 rather than rewriting the agent.

**Rejected:** Greenfield Python monorepo for both services — would throw away working scrape/UI/CRS and delay measurable before/after scores.

**Consequence:** Two stacks in one repo; request/response shapes between agent and gateway need one documented contract with tests on both sides. Characterization tests before changing existing TS behaviour.

---

## 2026-12-07 — Docs and AGENTS.md before infra code

**Choice:** Land instruction file + architecture/journal/decisions before Compose/CI/fake-provider work.

**Rejected:** Scaffolding Docker/CI first without a written target picture — easier to over-build and harder to explain in review.

**Consequence:** Next slices (tag `v0-prototype`, Redis stub, CI, fake provider, baseline eval) must update `architecture.md` when Compose and service boundaries change.
