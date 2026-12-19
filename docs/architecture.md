# Architecture

Last updated: Phase 2.2 — per-key rate limits and daily budget caps (December 2026).

## Today (`v0-prototype`)

Single Node process talks to providers directly. Citations are soft (prompt + source metadata). No gateway, Redis controls, approval gate, or evaluation harness.

```mermaid
flowchart LR
  UI[React UI :5173] -->|POST /api/chat SSE| API[Express API :3001]
  API --> Sanitize[Zod + jailbreak regex]
  Sanitize --> Profile[Profile extract / CRS / pathways]
  Sanitize --> RAG[Retriever]
  RAG --> Chroma[(ChromaDB :8000)]
  Sanitize --> Router[LLM router]
  Router -->|primary| Groq[Groq]
  Router -->|fallback on error| Mistral[Mistral]
  API --> PG[(Postgres :5432)]
  Cron[node-cron] --> Scrape[IRCC scraper / draws / RSS]
  Scrape --> PG
  Scrape --> Embed[Embedder]
  Embed --> Chroma
```

### Request path (chat)

1. UI sends `message` (+ optional `sessionId`, `language`) to `POST /api/chat`.
2. `sanitizeChatRequest` validates with Zod and applies jailbreak / off-topic regex (duplicated logic also lives in `src/llm/router.ts`).
3. Profile is merged; draw context and conversation history load from Postgres.
4. `retrieve()` embeds the query and similarity-searches Chroma (`minRelevanceScore` is configured but not applied).
5. System prompt is built with RAG context + profile + draw data.
6. `routeAndStream` calls Groq; on failure, streams from Mistral.
7. Sources (URL, title, date) are sent in SSE `start` / `done`; the model is only *asked* to cite.

### Gaps this design does not close

See the Phase 0 gap table in the playbook / `docs/journal.md`. Short list: no gateway, no cost table, soft citations, unused retrieval threshold, no approval gate, no audit log, no eval, no CI.

## Target (after Phases 1–5)

Agent keeps scraping, retrieval, CRS and UI. Every model call goes through the Python gateway. Safety behaviours are enforced in code and measured by `/eval`.

```mermaid
flowchart LR
  UI[React UI] -->|SSE chat| Agent[Express agent]
  Agent -->|tools with approval| Tools[CRS / eligibility / profile]
  Agent -->|retrieve| Chroma[(Chroma)]
  Agent -->|POST /v1/chat| GW[Python gateway]
  GW --> Filter[Injection filter]
  GW --> Cache[(Redis cache / limits / budget)]
  GW --> Log[(llm_calls + pricing)]
  GW -->|primary| P1[Provider A]
  GW -->|fallback| P2[Provider B]
  Fake[Fake provider] -.->|tests| GW
  Eval[eval harness] -->|HTTP| Agent
  Agent --> Audit[(audit_log)]
  Agent --> PG[(Postgres)]
```

### Target contracts (to lock in Phase 1)

- **Agent → gateway:** OpenAI-style chat completions request/response (document exact fields in Phase 1).
- **Agent answers:** structured `{ answer, citations[{ url, passage }], confidence }` or a refusal.
- **Tools:** no execution without a recorded approval id in the audit log.
- **Eval:** calls the agent HTTP API; scores citation accuracy, groundedness, refusals; never edits fixtures to pass.

## Infra now vs next

| Piece | Now | Next |
| --- | --- | --- |
| Postgres | draws, announcements, chat, profiles, gateway `llm_calls` (no prompts) | + `audit_log`, hashed `app_keys` |
| Chroma | IRCC chunks | keep until optional pgvector migration |
| Redis | Exact-match chat cache (`llm:chat:…`, TTL default 300s). Token buckets (`ratelimit:{app}`) and daily spend (`budget:{app}:{UTC date}`). | injection filter still next |
| Gateway | `:8080` — hashed app key; chat/embeddings; retries/fallback; exact-match cache; per-app token bucket and daily USD cap. 429 + `Retry-After` when a limit trips. | injection filter; remove direct SDKs after comparison |
| Fake provider | Primary `:8090` and fallback `:8091` — same stub image, modes `ok` / `slow` / `error` / `rate_limit` | real Groq/Mistral URLs later |
| Eval | `/eval` harness + 20-question `v0_baseline.json`; unit tests in CI; live baseline via `run_baseline.py` | scoring + CI regression in Phase 5 |
| CI | GitHub Actions: agent, gateway, eval unit jobs | live eval job later |

### Compose services (Phase 0c)

```mermaid
flowchart LR
  GW[gateway :8080] -->|PING| Redis[(redis :6379)]
  GW -->|primary| Fake[fake-provider :8090]
  GW -->|fallback| Fake2[fake-provider-fallback :8091]
  GW -->|llm_calls rows| PG[(postgres)]
  Agent[Express agent host] -->|USE_GATEWAY=true| GW
  Eval[eval run_baseline] -->|POST /api/chat| Agent
  Agent --> PG
  Agent --> Chroma[(chromadb)]
```
