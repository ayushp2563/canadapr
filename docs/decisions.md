# Design decisions

Short log. One or two sentences of reasoning each. Newest first.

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
