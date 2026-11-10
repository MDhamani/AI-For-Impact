# 0006: Dashboard audience and stack

- Status: proposed (PRD DEC-10)
- Date: 2026-11-09
- Deciders: Rishi Srikaanth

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

To decide: list the 3–5 screens the demo must show, then check what the co-developer can
ship in a week.

## Decision outcome
Not yet decided.

## Consequences
- To be filled in once decided.

## Sources
- `docs/architecture/prd.md` §4 (DEC-10), §8
