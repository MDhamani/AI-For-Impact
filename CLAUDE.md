# Courtside Assist — handoff for Claude Code

Team 12 class project (AI impact course, Northeastern). Branch `court-side`: the accountability-study direction. `main` holds the earlier Filing Field Helper, a browser widget that explains Allen County's divorce petition form in plain language.

Rishi Srikaanth (project owner) makes design decisions. Problem statement document (course deliverable) due 2026-11-13; build due late Nov 2026 (date unverified).

## What we're building
A reusable kit an Indiana court could use to name decree-packet defects consistently and to measure what an AI filing-triage tool misses:
1. A reason-code taxonomy (25 codes, 5 tiers) for agreed-divorce-with-children decree packets.
2. An evaluation protocol: flagged queue + blind random audit of unflagged packets, miss rate with exact confidence intervals.
3. A synthetic planted-defect benchmark of decree packets.
4. An AI pre-scan as the system under test (rules first, LLM only for fuzzy checks).
5. A web dashboard (audience and stack proposed in ADR 0006, DEC-10).

## Read these first
- `docs/architecture/prd.md` — requirements v0.2: glossary, problem, as-is court process, decisions log, taxonomy, protocol, decision map.
- `decisions/` — ADRs for this branch, in MADR (Markdown Architectural Decision Records) format.

## Hard rules (a change that breaks one doesn't ship)
- **Synthetic data only.** Never request, store or process real court filings or case data. Fictional parties only.
- **Flags never reject.** The pre-scan suggests codes; a person confirms every code. Trial Rule 88 limits rejection to three grounds, and no flag maps to them.
- **Completeness, not substance.** Checks are present / absent / consistent across documents. Fairness of terms and best interests are never coded.
- **Every check cites its source.** Each code maps to a rule, guideline, statute or packet instruction. No source, no code.
- **Rules first, LLM for fuzzy checks only.** Each check is tagged with its method.
- **Court-hosted model by design.** Packet content never goes to a public LLM API. The demo uses a local open-weight model as the stand-in (proposed; model choice is ADR 0009, pending).
- **Platform-neutral taxonomy.** Codes are tied to rules, not to the screens of Odyssey (the current Tyler e-filing service) or INfile (the state's replacement). See the PRD glossary.
- **Log accountability.** Every reviewed packet records model version, codes flagged, reviewer decision and reviewer identity.

## Where we are (SDLC)
- Phase 1 Requirements: PRD v0.2 drafted 2026-11-06. DEC-1–DEC-8 decided; DEC-9 pending; DEC-10 proposed (ADR 0006).
- ADRs 0001–0005 accepted. Pending:
  - 0006 dashboard audience and stack (proposed)
  - 0007 taxonomy file schema (not yet written)
  - 0008 benchmark generator design (not yet written)
  - 0009 local model choice (not yet written)
- Next, in order:
  1. Taxonomy as a data file (`taxonomy/reason-codes-v0.1.json`: code, tier, outcome, source, method, comment template). Final schema depends on ADR 0007.
  2. Evaluation protocol write-up
  3. Benchmark generator (planted defects, labeled by code)
  4. Pre-scan: extractor → rule engine → LLM checks
  5. Dashboard (after ADR 0006)
  6. Eval run and report

## Open questions that change the build
See PRD §9. Most urgent: who reviews decree packets between clerk and judge (Q1), Allen County's monthly volume of DC (divorce with children) decrees, for audit sizing (Q6), and whether the course accepts the protocol + taxonomy + benchmark as the build (Q10).

## Working agreements
- Rishi makes design decisions: for anything non-trivial, show how to research it, lay out options with trade-offs and what he might be missing, then wait for his call.
- Be to the point. Code in reusable chunks. Comments read like a young professional wrote them.
- Never without asking: install packages, rewrite git history, delete files, send anything off-machine (including pushing).
- Use only verified, official sources (in.gov/courts, rules.incourts.gov, iga.in.gov, indianalegalhelp.org, allencounty.in.gov, allencountyclerk.in.gov).
- Mac (Apple Silicon), zsh, Python via uv.
- On this branch, project docs (this file, `docs/`, `decisions/`) are tracked so the team can read them. Local `.claude/` state and logs stay git-ignored.
