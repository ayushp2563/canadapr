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

## _(next entry)_
