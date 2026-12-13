# Design decisions

Short log. One or two sentences of reasoning each. Newest first.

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
