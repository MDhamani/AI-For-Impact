---
status: accepted
date: 2026-11-09
decision-makers: Rishi Srikaanth
---

# 0006: Dashboard audience and stack

## Context
Who is the dashboard for, and what is it built with? (PRD §8, deliverable 5.)

## Considered options
Audience:
1. Court-admin view: reason-code rates by tier and document; AI recall and miss rate with
   confidence intervals.
2. Clerk queue + admin view: adds the flag review screen. Shows the full protocol; takes
   more build time.

Stack:

| Option | For | Against |
| --- | --- | --- |
| Streamlit | Fastest; pipeline stays in Python | Generic look; weak for a review queue |
| FastAPI + React | Polished; real review queue | Roughly double the build time |
| Python pipeline + static HTML | Quick, shareable link | Read-only, no queue |

To decide: confirm the two screens below cover the demo, and that 2 developers can ship
them within the MVP's about 8 build days (PRD DEC-12).

## Decision outcome
Recommended (not yet accepted): Streamlit, with an admin metrics view and a review-first
screen for sampled packets. Why: pipeline stays in Python; the review-first workflow
(ADR 0007) needs an input screen, which static HTML can't provide; FastAPI + React roughly
doubles build time for 2 developers.

## Consequences
If accepted:
- Good: one language end to end; the review-first screen demonstrates ADR 0007.
- Bad: generic look; a full clerk queue stays out of scope.

## Sources
- `docs/architecture/prd.md` §4 (DEC-10, DEC-12), §8
- ADR 0007 (review-first audit)
