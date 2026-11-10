---
status: accepted
date: 2026-11-06
decision-makers: Rishi Srikaanth
---

# 0005: Court-hosted model; local open-weight stand-in for the demo

## Context
Real decree packets contain confidential data. Indiana's Feb 2026 AI toolkit frames
acceptable tools as "closed-and-sequestered," and its Buyer's Guide warns against relying
on vendor claims.

## Considered options
1. Court-hosted or government-cloud model
2. Public LLM API under a vendor data agreement

## Decision outcome
Chosen option: 1. Packet content never goes to a public LLM API. The demo runs a local
open-weight model as the stand-in for the court-hosted one (stand-in proposed; the model
choice is ADR 0010, pending). Rationale: packets are confidential under Access to Court
Records Rule 5, and a court-hosted model fits the toolkit's "closed-and-sequestered" framing
without relying on vendor claims.

## Consequences
- Good: the design holds up under the court's own AI guidance.
- Bad: smaller local models may be weaker on the fuzzy checks, which lowers measured recall.

## Sources
- `docs/architecture/prd.md` §4 (DEC-4)
