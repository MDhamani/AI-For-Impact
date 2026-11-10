# 0001: Record architecture decisions

- Status: accepted
- Date: 2026-11-06
- Deciders: Rishi Srikaanth

## Context
Design choices were split between the PRD decisions log and the earlier
`docs/design-decisions.md` (Filing Field Helper era, on `main`). The co-developer and
future reviewers need one place to see what was decided, why, and at what cost.

## Decision outcome
Keep one MADR (Markdown Architectural Decision Records) file per decision in `decisions/`,
named `NNNN-title.md` and started from `adr-template.md`. New ADRs start as `proposed`;
Rishi moves them to `accepted`. The PRD decisions log (§4) stays as the summary index and
links here.

## Consequences
- Good: decisions are tracked in git next to the code they shape.
- Bad: two places to update (PRD log + ADR) until the log only links out.
