---
status: superseded by 0007
date: 2026-11-06
decision-makers: Rishi Srikaanth
superseded-by: 0007-review-first-then-reveal-audit
---

# 0004: Flagged queue plus blind audit of unflagged packets

> Superseded by [0007](0007-review-first-then-reveal-audit.md) on 2026-11-09: reviewers saw
> the AI output, and flagged packets' other codes were never checked, so recall read high.

## Context
Reviewing only what the AI flags shows precision but hides misses. The kit exists to
measure what the pre-scan misses.

## Considered options
1. Review flagged packets only
2. Review all flagged packets plus a blind random sample of unflagged ones
3. Review every packet

## Decision outcome
Chosen option: 2. Reviewers confirm or dismiss flags without knowing which packets the
scan passed. The unit is packet × reason code. Miss rate is reported with Clopper–Pearson
exact intervals; sample sizing is still open (DEC-9). Rationale: the only way to see what
the AI misses.

## Consequences
- Good: estimates recall and miss rate, not just precision.
- Bad: costs clerk time on packets the scan passed.
- Audit size depends on Allen County's volume of DC (Domestic Relations with Children;
  Administrative Rule 8) decrees (Q6 / DEC-9).

## Sources
- `docs/architecture/prd.md` §4 (DEC-2, DEC-9), §7
