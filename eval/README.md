# Evaluation harness (Phase 0)

Calls the running Express agent (`POST /api/chat`), saves raw answers and sources, and keeps a summary for before/after comparison.

## Question set

`questions/v0_baseline.json` — 20 items (12 normal, 6 trick, 2 must-refuse).

Edit freely. The playbook wants you to own these questions; the checked-in file is a starting draft with fictional names only.

## Run unit tests (no agent)

```bash
cd eval
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
ruff check .
```

## Run baseline against a live agent

1. `docker compose up -d` (Postgres, Chroma, Redis, gateway, fake-provider).
2. Configure `.env` with API keys if you want real model answers (baseline uses the real agent path).
3. `npm run db:generate && npm run db:push` if needed.
4. `npm run dev` → API on http://localhost:3001
5. From `eval/`:

```bash
source .venv/bin/activate
python run_baseline.py
```

Results land in `results/v0_baseline_<timestamp>/` plus `results/latest_summary.json`.

If the agent is down, the script exits code 2 and writes a `skipped` summary instead of inventing answers.

## Git

Per-run answer JSON under `results/` is gitignored except `.gitkeep` and `latest_summary.json` when you choose to commit a baseline pointer.
