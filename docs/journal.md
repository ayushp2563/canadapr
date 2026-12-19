# Learning journal

One short entry per slice. Template:

- **What I built:** one sentence.
- **Why this design:** what I chose and what I rejected.
- **What the agent got wrong or I had to correct:** be specific.
- **How I tested it:** and one way it could still fail.
- **One thing I don't fully understand yet:** resolve within a day or two.

---

## 2026-12-07 — Phase 0 docs + instruction file

- **What I built:** `AGENTS.md` and `docs/{architecture,journal,decisions}.md` as the Phase 0 skeleton (no behaviour change yet).
- **Why this design:** upgrade canadapr in place (keep TS agent) and add a Python gateway/eval beside it, instead of a greenfield rewrite — product surface already exists; the missing piece is trust + measurement.
- **What the agent got wrong or I had to correct:** _(fill after you review the files)_
- **How I tested it:** read-through only; nothing runs yet. Could still fail if commands in `AGENTS.md` drift from `package.json`.
- **One thing I don't fully understand yet:** _(your item — e.g. exact SSE event contract for a future eval client)_

### Gap confirmation (you own this — ~1 hour)

Confirm each yourself in the code, then tick and note the file:line you found:

| Gap | Confirm by finding… | Found? (path:line) |
| --- | --- | --- |
| `minRelevanceScore` unused | Defined in config; never read in retriever | |
| Webhook key plain compare | `requireApiKey` equality check | |
| Injection rules duplicated | Same patterns in sanitize middleware and router | |
| Providers called in-process | `groqClient` / `mistralClient` used from router, not via HTTP gateway | |
| Soft citations | Sources are URL/title/date; no passage-tied claim check | |
| Tools without approval | CRS / eligibility / profile run in chat path with no approval record | |

---

## 2026-12-08 — Phase 0c Redis + gateway health stub

- **What I built:** Redis in Compose; FastAPI gateway with `GET /health` only; pytest for redis up/down both returning 200.
- **Why this design:** Option A — always-200 health so Compose debugging works; defer strict readiness to `/ready` when Redis is required for controls.
- **What the agent got wrong or I had to correct:** _(fill after you review the diff)_
- **How I tested it:** `cd gateway && pytest`; `docker compose up -d --build redis gateway` then `curl localhost:8080/health`. Could still fail if `REDIS_URL` hostname is wrong outside Compose.
- **One thing I don't fully understand yet:** _(your item)_

---

## 2026-12-09 — Phase 0d CI (GitHub Actions)

- **What I built:** `.github/workflows/ci.yml` with two jobs: agent (`npm ci`, Prisma generate, typecheck, Vitest) and gateway (ruff, pytest). Also `gateway/ruff.toml`, a pinned ruff, and an `.npmrc` so `npm ci` works.
- **Why this design:** Both stacks run on every push and PR. The lockfile fix was the smallest change that keeps the installed runtime versions the same. Rejected options are in `decisions.md`.
- **What the agent got wrong or I had to correct:**
  - My 0c `except Exception` hid every error, and my "redis down" test raised a built-in `ConnectionError`, so the blind except passed it. Ruff (BLE001) caught the blind except. I changed the test to raise the real `redis.ConnectionError` and added one that a bad `REDIS_URL` must not be reported as "down".
  - I had said 0c was verified, but only pytest had run. The agent job looked fine locally because `node_modules` was installed before upstream changed `package.json`. A fresh clone exposed the `cors` typo and lockfile drift.
  - My first lockfile regeneration would have silently downgraded `openai` 5→4. I caught it by diffing the resolved versions before accepting the change.
- **How I tested it:** Fresh clone with the working-tree changes: `npm ci` (install scripts on), `db:generate`, typecheck, 11/11 Vitest. Fresh venv: `ruff check .` and 3/3 pytest. Could still fail: I ran Node 24.5 locally, but CI uses Node 22; the workflow has never run on GitHub; and `actionlint` isn't installed, so I only checked that the YAML parses.
- **One thing I don't fully understand yet:** Why npm 7+ auto-installs peer dependencies, and why `chromadb` pulls in `@langchain/community`. To resolve: run `npm explain @langchain/community` and read the output.

---

## 2026-12-13 — Phase 0e/0f/0g fake provider + eval harness

- **What I built:** Fake OpenAI provider (Compose `:8090` + pytest modes); `/eval` with 20 baseline questions, SSE client, `run_baseline.py`, CI eval unit job.
- **Why this design:** Fake provider in the gateway image keeps one Python stack; eval records raw answers for before/after without inventing scores yet.
- **What the agent got wrong or I had to correct:** _(fill after review)_ — note: Docker was still down locally, so Compose health and a live baseline run may be skipped.
- **How I tested it:** `gateway` pytest (8); `eval` pytest (SSE unit). Live baseline: run `python run_baseline.py` when the agent is up. Could still fail if SSE event names change.
- **One thing I don't fully understand yet:** _(your item — e.g. whether extractProfileInfo always burns a live LLM call during baseline)_

---

## 2026-12-13 — Phase 1.1 gateway POST /v1/chat proxy

- **What I built:** `POST /v1/chat` forwards to an OpenAI-compatible upstream (fake provider in Compose); 4 unit tests (happy path, validation, 502 on connect error, 429 pass-through).
- **Why this design:** Thin forwarder first; keys/cost/retries as separate slices so each is explainable.
- **What the agent got wrong or I had to correct:** _(fill after review)_
- **How I tested it:** `cd gateway && pytest` (12 passed). Live Compose still blocked while Docker is down.
- **One thing I don't fully understand yet:** _(your item — e.g. whether streaming should share this path or a separate endpoint)_

---

## 2026-12-13 — Phase 1.2 hashed API keys

- **What I built:** Gateway `GATEWAY_KEY_HASHES` auth on `/v1/chat`; agent `apiKeyMatches` with SHA-256 + timing-safe compare; Vitest + pytest coverage.
- **Why this design:** Env-stored hashes now; Postgres `app_keys` with `llm_calls` next so migrations stay one slice.
- **What the agent got wrong or I had to correct:** _(fill after review)_ — auth helper had to live outside `auth.ts` so Vitest does not load `env.ts` and exit.
- **How I tested it:** `cd gateway && pytest`; `npm test`. Could still fail if someone sets a non-64-char `WEBHOOK_API_KEY_HASH`.
- **One thing I don't fully understand yet:** _(your item)_

---

## 2026-12-19 — Phase 1.3 llm_calls + pricing

- **What I built:** Gateway records each authenticated chat attempt in `llm_calls` and estimates cost from `pricing.json`.
- **Why this design:** Metadata-only rows; null cost for unknown models; memory store in tests, Postgres in Compose.
- **What the agent got wrong or I had to correct:** _(fill after review)_ — `groq.com/pricing` no longer lists token rates; used `home.cloud.groq.io/pricing` and Mistral docs instead. `mistral-medium-latest` left unpriced.
- **How I tested it:** `cd gateway && pytest` (30 passed). Live Postgres insert not verified — Docker was down.
- **One thing I don't fully understand yet:** _(your item — e.g. whether a failed log insert should page you)_

---

## 2026-12-19 — Phase 1.4 retries with backoff and jitter

- **What I built:** Gateway retries transient chat failures with exponential backoff and full jitter, and logs each attempt.
- **Why this design:** Same retryable statuses as the old Groq client, plus connection errors; 500 is not retried to limit double-charge risk. Fallback left for the next slice.
- **What the agent got wrong or I had to correct:** _(fill after review)_
- **How I tested it:** `cd gateway && pytest` (37 passed). Sleep is patched in retry tests so the suite stays fast.
- **One thing I don't fully understand yet:** _(your item — e.g. when a timeout should be treated as “maybe billed”)_

---

## 2026-12-19 — Phase 1.5 provider fallback

- **What I built:** After primary retries fail with 429/5xx, the gateway calls a second OpenAI-compatible provider and marks `X-Fallback-Used`.
- **Why this design:** Matches the old Groq→Mistral idea without keeping provider SDKs in the agent. Client 4xx stays on the primary so a bad request is not billed twice.
- **What the agent got wrong or I had to correct:** _(fill after review)_
- **How I tested it:** `cd gateway && pytest` (41 passed). Live Compose fallback not verified — Docker was down.
- **One thing I don't fully understand yet:** _(your item)_

---

## 2026-12-19 — Phase 1.6 gateway provider API keys

- **What I built:** Gateway forwards `PROVIDER_API_KEY` and `FALLBACK_PROVIDER_API_KEY` as Bearer tokens when set.
- **Why this design:** Fake providers need no key; real Groq/Mistral need one. Keys stay out of logs and call rows.
- **What the agent got wrong or I had to correct:** _(fill after review)_
- **How I tested it:** `cd gateway && pytest` (44 passed).
- **One thing I don't fully understand yet:** _(your item)_

---

## 2026-12-19 — Phase 1.7 agent USE_GATEWAY flag

- **What I built:** Optional agent path that sends chat, profile extraction, and draw analysis through the gateway.
- **Why this design:** Flag default off so current behaviour stays until we compare answers. Old clients remain for rollback.
- **What the agent got wrong or I had to correct:** _(fill after review)_ — typecheck caught chat route still typing provider as groq|mistral only.
- **How I tested it:** `npm test` (19), `npm run typecheck`, gateway pytest (45). Live end-to-end with Docker not run.
- **One thing I don't fully understand yet:** _(your item — e.g. embeddings still bypass the gateway)_

---

## 2026-12-19 — Phase 1.8 gateway embeddings

- **What I built:** Fake `/v1/embeddings`, gateway proxy + logging, and agent `gatewayEmbed` behind `USE_GATEWAY`.
- **Why this design:** Same auth and metadata-only logging as chat. Fake 8-dim vectors are deterministic for tests, not for production retrieval.
- **What the agent got wrong or I had to correct:** _(fill after review)_
- **How I tested it:** gateway pytest 48; agent Vitest 20; typecheck clean.
- **One thing I don't fully understand yet:** _(your item)_

---

## 2026-12-19 — Phase 2.1 exact-match chat cache

- **What I built:** Redis/memory exact-match cache for `/v1/chat` with TTL, bypass header, and hit logging at zero cost.
- **Why this design:** Cache key includes app + model + params + normalised messages so a weaker key cannot return the wrong completion.
- **What the agent got wrong or I had to correct:** _(fill after review)_
- **How I tested it:** gateway pytest 54. Live Redis not verified — Docker was down.
- **One thing I don't fully understand yet:** _(your item)_

---

## 2026-12-19 — Phase 2.2 rate limits and daily budgets

- **What I built:** Per-app token-bucket rate limits and a daily USD budget on gateway chat and embeddings, with 429 + `Retry-After` when a limit trips.
- **Why this design:** Redis Lua makes refill/consume atomic. Budget spend is added after the billed call. Cache hits still consume a token and add no spend.
- **What the agent got wrong or I had to correct:** _(fill after review)_
- **How I tested it:** gateway pytest 60, ruff clean. Live Redis token bucket not verified — Docker was down. Concurrent requests can still overshoot the daily cap.
- **One thing I don't fully understand yet:** _(your item)_

---

## _(next entry)_
