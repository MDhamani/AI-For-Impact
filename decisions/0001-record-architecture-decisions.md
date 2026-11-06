# 0001: Record architecture decisions

- Status: accepted
- Date: 2026-11-06
- Deciders: Rishi Srikaanth

## Context
Design choices for the kit were scattered across the PRD decisions log and a single
design-decisions doc. The co-dev and future reviewers need one place to see what was
decided, why, and what it costs.

## Decision outcome
Keep one MADR record per decision in `decisions/`, numbered `NNNN-title.md`, starting
from `adr-template.md`. New ADRs start as `proposed`; Rishi moves them to `accepted`.
The PRD decisions log stays as the summary index and points here.

## Consequences
- Good: decisions are tracked in git next to the code they shape.
- Bad: two places to update (PRD log + ADR) until the log just links out.
