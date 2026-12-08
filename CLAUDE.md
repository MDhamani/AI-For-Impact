# Courtside Assist — handoff for Claude Code

Team 12 class project (AI impact course, Northeastern). `main` (on GitHub) and `court-side_rishi` hold Courtside Assist, the accountability-study direction. The earlier Filing Field Helper (a browser widget that explains Allen County's divorce petition form) lives in older history; a stale local `main` may still point at it.

Rishi Srikaanth (project owner) makes design decisions. Problem statement document was due 2026-11-13. The demo is built and hosted at https://ai-for-impact.streamlit.app from `main` (deployed by co-dev Manav Dhamani).

## What we're building
A reusable kit an Indiana court could use to name decree-packet defects consistently and to measure what an AI filing-triage tool misses:
1. A reason-code taxonomy (27 codes in 5 tiers, plus 1 advisory) for agreed-divorce-with-children decree packets.
2. An evaluation protocol: review first, then reveal, on a random sample of packets in the frame, with blind adjudication of disagreements (ADR 0007); per-code recall from the synthetic benchmark; exact confidence intervals.
3. A synthetic planted-defect benchmark of decree packets.
4. An AI pre-scan as the system under test (rules first, LLM only for fuzzy checks).
5. A web dashboard: Streamlit, admin metrics view + review-first screen (ADR 0006, DEC-10).

## Read these first
- `docs/architecture/prd.md` — requirements v0.2: glossary, problem, as-is court process, decisions log, taxonomy, protocol, decision map.
- `decisions/` — ADRs for this branch, in MADR (Markdown Architectural Decision Records) format.

## Hard rules (a change that breaks one doesn't ship)
- **Synthetic data only.** Never request, store or process real court filings or case data. Fictional parties only. Phase B (shadow pilot) is run by the court on court systems; the team never sees real data.
- **Flags never reject.** The pre-scan never rejects and never recommends rejection; a person decides every outcome. It never raises tier A codes. Tier A exists so staff code rejections consistently (PRD DEC-6).
- **Completeness, not substance.** Checks are present / absent / consistent across documents. Fairness of terms and best interests are never coded.
- **Every check cites its source.** Each code maps to a rule, guideline, statute or packet instruction. No source, no code.
- **Rules first, LLM for fuzzy checks only.** Each check is tagged with its method.
- **Court-hosted model by design.** Packet content never goes to a public LLM API. The demo uses a local open-weight model as the stand-in (Gemma on vLLM-Metal, ADR 0010).
- **Platform-neutral taxonomy.** Codes are tied to rules, not to the screens of any e-filing product (e.g. Tyler's Odyssey File & Serve), case management system (e.g. Tyler's Odyssey) or INfile (the state's replacement e-filing system). See the PRD glossary.
- **Log accountability.** Every reviewed packet records model version, codes flagged, reviewer decision and reviewer identity.

## Where we are (SDLC)
- Phase 1 Requirements: PRD v0.2 drafted 2026-11-06, updated 2026-11-10. DEC-1–DEC-12 decided (DEC-9: Bernoulli sample of e-filed, self-represented, agreed packets pooled over months, sized on defective cells; DEC-10: Streamlit; DEC-12: MVP scope).
- ADRs 0001–0003, 0005, 0006 (dashboard: Streamlit) and 0007 (review first, then reveal audit, with adjudication) accepted; 0004 superseded by 0007; 0011 (admin taxonomy editing during the pilot: wording continues, definitions/new codes recount; per-review comment box) accepted; 0008 (taxonomy schema: Pydantic models validate JSON, schema generated) accepted; 0009 (benchmark generator: co-dev owns it on `benchmark-gen`; Rishi writes rules; hash-only manifest; 260 packets) accepted 2026-12-08; 0012 (rule engine: one function per code, preconditions + precedence, add-only LLM, RULES_VERSION + commit SHA) accepted 2026-11-12; 0013 (dashboard: one SQLite store, loader-level blindness, demo login, one Streamlit app) accepted 2026-12-08. 0010 (local model: Gemma on vLLM-Metal, D7 explain-only) accepted 2026-11-16.
- MVP scope (DEC-12, decided 2026-11-10; 2 developers, about 8 build days): taxonomy JSON (all codes); benchmark (≥30 per critical code, plus clean packets) and rules for D1, D2, D4, D5, D7 (caption only), D13 (D13 rules-only), LLM for D7 only; D11 out (TR 82: the CCA-approved ILH form must be accepted); structured JSON packets first, PDF rendering last; Streamlit dashboard (admin metrics, review-first screen, minimal blind adjudication view, accountability log); protocol write-up; Phase B designed, not run; filer checklist dropped.
- Next, in order:
  1. ~~Taxonomy as a data file~~ done 2026-11-10: `taxonomy/reason-codes-v0.1.json` + generated schema (now v0.1.1, a wording fix), validated by `courtside.taxonomy` (ADR 0008). Comment templates not yet reviewed.
  2. ~~Evaluation protocol write-up~~ done 2026-11-10: `docs/architecture/protocol.md` v0.1
  3. ~~Benchmark generator~~ done: co-dev's generator (`courtside.benchgen`, `24b7d86`) merged 2026-11-24 after the freeze; writer moved to the contract format (planting unchanged, same packets). `benchmark/` v0.1: 260 packets, seed 20261113, manifest committed before packets and labels
  4. Pre-scan: extractor → rule engine → LLM checks. Rule engine + MVP rules done 2026-11-12 (`courtside.prescan`, `courtside.rules`: D1, D2, D4, D5, D7 caption, D13; ADR 0012). `rules-v0.1` tagged 2026-11-16; D7 LLM done (ADR 0010). Pending: PDF extractor (last)
  5. ~~Dashboard~~ done: Streamlit app (ADR 0006, 0013) built 2026-11-15, UI and copy passes through 2026-12-05, deployed from `main`
  6. Eval run and report: Phase A run 2026-12-01 on `rules-v0.1` rules (`results/phase-a-*.json` is tracked, the rest of `results/` is ignored; rerun with `uv run python -m courtside.eval benchmark`). Recall and precision 1.0 on every code. Report pending

## Open questions that change the build
See PRD §9. Most urgent: who reviews decree packets between clerk and judge (Q1), whether Allen clerks reject proposed orders for local-rule violations (Q14), and whether the course accepts the protocol + taxonomy + benchmark as the build (Q10).

## Working agreements
- Rishi makes design decisions: for anything non-trivial, show how to research it, lay out options with trade-offs and what he might be missing, then wait for his call.
- Be to the point. Code in reusable chunks. Comments read like a young professional wrote them.
- Never without asking: install packages, rewrite git history, delete files, send anything off-machine (including pushing).
- Use only verified, official sources (in.gov/courts, rules.incourts.gov, iga.in.gov, indianalegalhelp.org, allencounty.in.gov, allencountyclerk.in.gov).
- Mac (Apple Silicon), zsh, Python via uv.
- On this branch, project docs (this file, `docs/`, `decisions/`) are tracked so the team can read them. Local `.claude/` state and logs stay git-ignored.
