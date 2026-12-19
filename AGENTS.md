# AGENTS.md — canadapr

**Project:** canadapr is an existing Canadian immigration assistant (TypeScript, Express, React, Chroma). We are adding a Python FastAPI gateway that every LLM call goes through, an evaluation harness, and safety layers in the agent: an enforced retrieval threshold, passage-tied citations, an approval gate and an audit log.

**Layout:** existing app code stays where it is (`src/`, `ui/`, `prisma/`, `tests/`). New code goes in `/gateway`, `/eval`, `/infra` and `/docs`.

**Stacks:** the agent is TypeScript (Vitest for tests). The gateway and eval are Python 3.12 (pytest, ruff).

## Commands

| What | Command |
| --- | --- |
| Start infra (Postgres, Chroma, Redis, gateway, fake-provider) | `docker compose up -d` |
| Gateway health | `curl -s http://localhost:8080/health` |
| Gateway chat (via fake provider) | `curl -sD - http://localhost:8080/v1/chat -H 'Content-Type: application/json' -H 'X-API-Key: dev-agent-key-not-for-prod' -d '{"model":"fake-model","messages":[{"role":"user","content":"hi"}]}'` |
| Bypass chat cache | add header `X-Cache-Bypass: true` |
| Fake provider health | `curl -s http://localhost:8090/health` |
| Fallback fake provider health | `curl -s http://localhost:8091/health` |
| Install gateway dev deps | `cd gateway && pip install -r requirements-dev.txt` |
| Install eval deps | `cd eval && pip install -r requirements.txt` |
| Eval unit tests | `cd eval && pytest` |
| Eval baseline vs live agent | `cd eval && python run_baseline.py` |
| Install agent deps | `npm install` then `cd ui && npm install` |
| DB generate / push | `npm run db:generate` · `npm run db:push` |
| Agent API (dev) | `npm run dev` → http://localhost:3001 |
| Agent via gateway | set `USE_GATEWAY=true`, `GATEWAY_URL=http://localhost:8080`, `GATEWAY_API_KEY=dev-agent-key-not-for-prod` |
| Gateway embeddings | `curl -s http://localhost:8080/v1/embeddings -H 'Content-Type: application/json' -H 'X-API-Key: dev-agent-key-not-for-prod' -d '{"model":"fake-embed","input":["hi"]}'` |
| React UI (dev) | `cd ui && npm run dev` → http://localhost:5173 |
| Agent unit tests | `npm test` |
| Agent typecheck | `npm run typecheck` |
| Gateway tests | `cd gateway && pytest` |
| Inspect llm_calls (Compose Postgres) | `docker exec canadapr_postgres psql -U canadapr -d canada_immigration -c 'SELECT app, model, input_tokens, output_tokens, estimated_cost_usd, status_code FROM llm_calls ORDER BY id DESC LIMIT 5;'` |
| Gateway lint | `cd gateway && ruff check .` |
| Eval harness (after scaffold) | `cd eval && pytest` or the documented run script |
| One-shot scrape / embed | `npm run scrape:once` · `npm run embed:all` |

## Hard rules

1. Before changing existing behaviour, write a test that captures how it works now, then change it.
2. Don't rewrite or reformat working code outside the task.
3. Write or update tests before implementing new behaviour.
4. Never modify files in `/eval` or weaken an existing test to make it pass. If you think a test is wrong, say so and stop.
5. After Phase 1, no agent code may call a model provider directly. All calls go through the gateway.
6. Never log API keys, full prompts containing user data, or personal details. Log hashes or redacted versions.
7. Never invent library functions. If unsure about an API, check the installed version's docs or source and say what you checked.
8. The agent must never run a tool without recorded user approval.
9. Every answer must cite a retrieved passage or refuse.
10. Propose a plan and wait for approval before changing more than three files.
11. Keep changes small. Explain what you changed and why in plain language when you finish.
12. No real personal immigration details and no secrets in prompts, fixtures or logs. Use made-up profiles.

## Style

- Type hints in Python; strict types in TypeScript.
- Small functions. Clear names.
- Comments explain why, not what.

## Context docs

Read and update when design moves:

- `docs/architecture.md` — current vs target system
- `docs/decisions.md` — short design choice log
- `docs/journal.md` — learning entries per slice
