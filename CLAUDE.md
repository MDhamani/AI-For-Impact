# Decree Packet Accountability Kit — handoff for Claude Code

Team 12 class project (AI impact course, Northeastern). Branch `decree-accountability-kit`: the accountability-study direction only. `main` keeps the earlier Filing Field Helper widget work.

Rishi owns design decisions. Problem doc final due Nov 13, 2026; build due late Nov 2026 (confirm).

## What we're building
A reusable kit an Indiana court could use to name decree-packet defects consistently and to measure what an AI filing-triage tool misses:
1. A reason-code taxonomy (25 codes, 5 tiers) for agreed-divorce-with-children decree packets.
2. An evaluation protocol: flagged queue + blind random audit of unflagged packets, miss rate with exact confidence intervals.
3. A synthetic planted-defect benchmark of decree packets.
4. An AI pre-scan as the system under test (rules first, LLM only for fuzzy checks).
5. A web dashboard (audience and stack pending, D10).

## Read these first
- `docs/architecture/prd.md` — requirements v0.2: problem, as-is court process, decisions log, taxonomy, protocol, decision map.
- `decisions/` — ADRs for this branch (MADR).

## Hard rules (a change that breaks one doesn't ship)
- **Synthetic data only.** Never request, store or process real court filings or case data. Fictional parties only.
- **Flags never reject.** The pre-scan suggests codes; a person confirms every code. Trial Rule 88 limits rejection to three grounds, and no flag maps to them.
- **Completeness, not substance.** Checks are present / absent / consistent across documents. Fairness of terms and best interests are never coded.
- **Every check cites its source.** Each code maps to a rule, guideline, statute or packet instruction. No source, no code.
- **Rules first, LLM for fuzzy checks only.** Each check is tagged with its method.
- **Court-hosted model by design.** Packet content never goes to a public LLM API. The demo uses a local open-weight model as the stand-in (proposed).
- **Platform-neutral taxonomy.** Codes are tied to rules, not to Odyssey or INfile screens (proposed).
- **Log accountability.** Every reviewed packet records model version, codes flagged, reviewer decision and reviewer identity.

## Where we are (SDLC)
- Phase 1 Requirements: PRD v0.2 drafted 2026-11-06. D6–D8 proposed, D9–D10 pending.
- Next, in order:
  1. Taxonomy as a data file (`taxonomy/reason-codes-v0.1.json`: code, tier, outcome, source, method, comment template)
  2. Evaluation protocol write-up
  3. Benchmark generator (planted defects, labeled by code)
  4. Pre-scan: extractor → rule engine → LLM checks
  5. Dashboard (after D10)
  6. Eval run and report

## Open questions that change the build
See PRD section 9. Most urgent: who reviews decree packets between clerk and judge (Q1), Allen DC volume for audit sizing (Q6), whether the course accepts the protocol + taxonomy + benchmark as the build (Q10).

## How Rishi works (follow these)
- He owns design decisions: for anything non-trivial, show how to research it, lay out options with trade-offs and what he might be missing, then wait for his call.
- Learning mode by default: explain why before what. "Speed mode" = skip the teaching.
- Be to the point. Code in reusable chunks. Comments read like a young professional wrote them.
- Never without asking: install packages, rewrite git history, delete files, send anything off-machine (including pushing).
- Use only verified, official sources (in.gov/courts, rules.incourts.gov, iga.in.gov, indianalegalhelp.org, allencounty.in.gov, allencountyclerk.in.gov).
- Mac (Apple Silicon), zsh, Python via uv.
- On this branch, project docs (this file, `docs/`, `decisions/`) are tracked so the team can read them. Local `.claude/` state and logs stay git-ignored.
- Stay on the main thread; park tangents as tasks instead of spiraling.
