# 0005: Court-hosted model; local open-weight stand-in for the demo

- Status: accepted (PRD D4, marked decided there; demo stand-in proposed)
- Date: 2026-11-06
- Deciders: Rishi Srikaanth

## Context
Real decree packets contain confidential data. Indiana's Feb 2026 AI toolkit frames
acceptable tools as "closed-and-sequestered," and its Buyer's Guide warns against relying
on vendor claims.

## Considered options
1. Court-hosted or government-cloud model
2. Public LLM API under a vendor data agreement

## Decision outcome
Chosen option: 1. Packet content never goes to a public LLM API. The demo runs a local
open-weight model as the stand-in for the court-hosted one; which model is a separate ADR.
Rationale per PRD v0.2.

## Consequences
- Good: the design holds up under the court's own AI guidance.
- Bad: smaller local models may be weaker on the fuzzy checks, which lowers measured recall.

## Sources
- `docs/architecture/prd.md` §4 (D4)
