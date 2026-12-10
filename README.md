# Canada PR Chatbot

**CanadaPathways AI**

Ayush Prajapati

Personal project; runs locally with Docker Compose.

A TypeScript Node.js/Express API and a React (Vite) chat UI for Canadian permanent-residency questions. Draw history and IRCC announcements are stored in PostgreSQL through Prisma. The chat path calls Groq-hosted Llama models and, if that call fails, streams from Mistral. Retrieved passages come from a ChromaDB collection of ingested announcement text.

## Features

- **Express API and React (Vite) chat UI** on PostgreSQL (Prisma), with Zod validation that returns 400 and field errors, a health endpoint, and an API key on the draw-ingest webhook
- **Groq models by query class** — short questions use `llama-3.1-8b-instant`; other questions use `llama-3.3-70b-versatile`
- **Mistral fallback is implemented** in `src/llm/router.ts`. Chat streaming calls Groq first and switches on the first thrown error: `mistral-medium-latest` when the query is classified as analysis, otherwise `mistral-large-latest`. Non-streaming Groq calls retry HTTP 429, 502, 503, and 504 with exponential backoff, then `routeAndComplete` calls Mistral
- **Scheduled Express Entry draw tracking** every 2 hours (`0 */2 * * *` in `src/scheduler/jobs.ts`). The check prefers IRCC’s open-data JSON and, if that fails or returns no draws, scrapes the IRCC HTML table with Playwright and Cheerio. Rows are upserted on the unique draw number, and each run is logged in PostgreSQL as success or failed
- **ChromaDB retrieval** — announcement text is split with LangChain’s `RecursiveCharacterTextSplitter` (1,000 characters, 200 overlap), embedded, and stored in the `ircc_documents` collection (cosine). Chat embeds the question and returns the top 5 chunks. `minRelevanceScore` is configured in `RAG_CONFIG` and the retriever leaves it unused. If Chroma is unavailable, chat continues with an empty retrieval result
- **IRCC Atom feed check** every 30 minutes. New items are upserted into `ircc_announcements`
- **Streaming chat** over Server-Sent Events
- **React chat UI** — Canadian red/white dark theme, draw sidebar, and quick actions
- **Draw history** with type and CRS filters, plus CRS stats on the filtered set

Profile extraction and per-draw enrichment call Mistral (`mistral-large-latest`) on their own, separate from the Groq fallback in the router.

## Architecture

```
React UI (Vite) → Express API → LLM router → Groq stream
                                          ↘ on stream error → Mistral stream
                     ↓
              RAG retriever → ChromaDB (announcement chunks)
                     ↓
              PostgreSQL (draws, announcements, scraper runs)
                     ↑
     node-cron → draw check (JSON, then Playwright table)
              → IRCC Atom feed
              → pathway-page scrape (logged; returned text is discarded)
              → embed unembedded announcements into ChromaDB
```

## Prerequisites

- Node.js ≥ 22 (the `engines` field in `package.json`)
- npm (this repo includes `package-lock.json`) or pnpm
- Docker and Docker Compose
- A Groq API key (required)
- A Mistral API key (required: chat fallback, default embeddings, profile extraction, and draw enrichment)

## Quick start

### 1. Clone and install

```bash
git clone https://github.com/ayushp2563/canadapr.git
cd canadapr

npm install

cd ui && npm install && cd ..
```

### 2. Configure environment

```bash
cp .env.example .env
```

Fill in the API keys in `.env`. The app expects:

```env
GROQ_API_KEY=your_groq_api_key_here
MISTRAL_API_KEY=your_mistral_api_key_here
DATABASE_URL=postgresql://canadapr:canadapr_pass@localhost:5432/canada_immigration
CHROMA_URL=http://localhost:8000
WEBHOOK_API_KEY=your-secret-webhook-key-here
```

With the keys listed above, embeddings use Mistral `mistral-embed`. `src/rag/embeddings.ts` switches to OpenAI `text-embedding-3-small` only when `OPENAI_API_KEY` is set to a non-placeholder value.

Draw timing is the cron expression in `src/scheduler/jobs.ts`. `SCRAPER_INTERVAL_HOURS` is validated in `src/config/env.ts` and the scheduler never reads it.

### 3. Start Docker services

```bash
docker compose up -d
```

This starts local containers only:

- **PostgreSQL 16** on port 5432
- **ChromaDB** on port 8000

### 4. Set up the database

```bash
npm run db:generate
npm run db:push
```

### 5. Initial data load

```bash
./node_modules/playwright/cli.js install chromium

npm run scrape:once
npm run draws:check

npm run embed:all
```

`scrape:once` scrapes a fixed list of IRCC pathway pages, logs each URL, and upserts news-listing items into `ircc_announcements`. The pathway-page bodies stay in memory for that run. `draws:check` loads Express Entry draws. `embed:all` embeds announcements whose `embedded` flag is still false.

### 6. Start the API

```bash
npm run dev
```

The API listens on http://localhost:3001. With `NODE_ENV` at its default (`development`), the process also starts the cron jobs. `NODE_ENV=test` skips them.

### 7. Start the React UI

```bash
cd ui
npm run dev
```

The UI is at http://localhost:5173.

## API endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/chat` | Chat with a streaming SSE response |
| `GET` | `/api/draws/latest` | Latest 10 Express Entry draws |
| `GET` | `/api/draws/history` | Draw history. Query: `limit`, `type`, `minCrs`, `maxCrs`. Invalid params return 400 |
| `GET` | `/api/draws/:drawNumber` | One draw. If category or analysis is missing, the handler calls Mistral to fill them |
| `GET` | `/api/announcements/latest` | Latest IRCC announcements |
| `GET` | `/api/health` | Groq, Mistral, Chroma heartbeat, and PostgreSQL |
| `POST` | `/api/draws/webhook/new-draw` | Run a draw check. Requires `Authorization: Bearer <key>` or `X-API-Key` matching `WEBHOOK_API_KEY` |

### Chat request

```bash
curl -N -X POST http://localhost:3001/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What was the latest Express Entry draw?",
    "language": "en"
  }'
```

The response is SSE. `start` includes `sessionId`, `sources`, `draw_data`, and the session profile fields the handler sends. `chunk` is `{ "text": "..." }`. `done` includes `model_used`, `provider` (`groq` or `mistral`), `fallback_used`, and `sources`.

Invalid chat bodies, jailbreak patterns, and off-topic messages return 400 before streaming starts.

## Model routing

`selectModel` always starts on Groq. Mistral runs after that Groq call throws.

| Query class | Groq model | Mistral model if Groq fails |
|-------------|------------|-----------------------------|
| Simple (15 words or fewer, and no complex or analysis keyword) | `llama-3.1-8b-instant` | `mistral-large-latest` |
| Complex (eligibility, CRS, PNP, and the other keywords in `COMPLEXITY_THRESHOLDS`) | `llama-3.3-70b-versatile` | `mistral-large-latest` |
| Analysis (`policy change`, `compare pathways`, and the other analysis keywords) | `llama-3.3-70b-versatile` | `mistral-medium-latest` |

`POST /api/chat` uses the streaming router. Any thrown Groq stream error switches straight to the Mistral stream. Retries with backoff apply to `groqComplete`, the non-streaming client.

`groqComplete` (non-streaming) retries 429, 502, 503, and 504 up to 3 times, starting at 1 second and doubling up to 30 seconds, plus jitter. After that error, `routeAndComplete` calls Mistral.

## Scheduled jobs

Cron expressions are registered in `src/scheduler/jobs.ts` with no timezone option, so node-cron uses the machine’s local time. The comments in that file call the daily hours UTC; the `schedule` calls do not set `timezone`.

| Job | Cron | What it does |
|-----|------|----------------|
| Draw check | `0 */2 * * *` | Prefer IRCC open-data JSON (`ee_rounds_123_en.json`). If that fails or returns no rows, scrape the IRCC draws HTML table. Upsert on `drawNumber`. Log the run |
| Pathway pages | `0 6 * * *` | Scrape the fixed IRCC page list and log each URL on `scraper_runs`. The returned page text is discarded |
| Atom feed | `*/30 * * * *` | Fetch the IRCC Atom feed, upsert announcements, log the run |
| Embed announcements | `0 2 * * *` | Embed up to 100 announcements with `embedded: false`, then mark them embedded |

About 5 seconds after startup the process runs the Atom check, and about 15 seconds after startup it runs a draw check.

## Tests

```bash
npm test
npm run test:watch
```

Vitest covers:

- CRS score extraction (7 cases) in `tests/crsExtractor.test.ts`
- Express Entry draw-row HTML parsing (4 cases) in `tests/drawParser.test.ts`

## Project structure

```
├── src/
│   ├── config/          # Model names, retry settings, env validation
│   ├── llm/             # Groq client, Mistral client, router
│   ├── scraper/         # IRCC pages, draw tracker, Atom feed
│   ├── rag/             # Embeddings, ChromaDB client, retriever
│   ├── api/             # Express server, routes, Zod and API-key middleware
│   └── scheduler/       # node-cron jobs
├── ui/                  # React + Vite + Tailwind chat UI
├── prisma/              # PostgreSQL schema
├── tests/               # Vitest unit tests
└── docker-compose.yml   # Local PostgreSQL and ChromaDB
```

## Security

- Chat and draw-history inputs are validated with Zod. Bad input returns 400
- Jailbreak and off-topic checks on chat messages return 400
- `POST /api/draws/webhook/new-draw` requires the webhook API key and returns 401 when it is missing or wrong
- Helmet sets response headers

## Disclaimer

This tool provides general immigration information only and **does not constitute legal advice**. For your specific situation, consult a licensed [RCIC (Regulated Canadian Immigration Consultant)](https://www.canada.ca/en/immigration-refugees-citizenship/services/immigration-citizenship-representative/choose.html) or immigration lawyer.
