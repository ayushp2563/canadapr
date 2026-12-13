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

## _(next entry)_
