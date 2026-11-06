# 0004: Flagged queue plus blind audit of unflagged packets

- Status: accepted (PRD D2, marked decided there)
- Date: 2026-11-06
- Deciders: Rishi Srikaanth

## Context
Reviewing only what the AI flags shows precision but hides misses. The kit's point is
to measure what the pre-scan misses.

## Considered options
1. Review flagged packets only
2. Review all flagged packets plus a blind random sample of unflagged ones
3. Review every packet

## Decision outcome
Chosen option: 2. Reviewers confirm or dismiss flags without knowing which packets the
scan passed. Unit is packet × reason code. Miss rate reported with Clopper–Pearson exact
intervals; sample sizing open (D9). Rationale per PRD v0.2: only way to see what the AI
misses.

## Consequences
- Good: gives an estimate of recall and miss rate, not just precision.
- Bad: costs clerk time on packets the scan passed.
- Audit size depends on Allen DC volume (Q6 / D9).

## Sources
- `docs/architecture/prd.md` §4 (D2, D9), §7
