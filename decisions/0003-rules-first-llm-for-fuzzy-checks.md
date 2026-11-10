# 0003: Rules first, LLM only for fuzzy checks

- Status: accepted (PRD DEC-3)
- Date: 2026-11-06
- Deciders: Rishi Srikaanth

## Context
The pre-scan is the system under test. Most completeness checks are deterministic
(present / absent / consistent across documents). A few are not: near-matching names
or values, free-text sections, scanned notary blocks.

## Considered options
1. Rules first, LLM only for the fuzzy checks
2. LLM for every check
3. Rules only, fuzzy items left to people

## Decision outcome
Chosen option: 1. Packet → rule checks (tiers B, C, D) → LLM checks for fuzzy items:
reason codes D7 (near-matches) and D8 (free-text sections); see PRD §5. Scanned notary
blocks also go to the LLM. The taxonomy tags every check with its method. Rationale in
PRD v0.2: fewer AI errors, easier to defend.

## Consequences
- Good: most flags are reproducible and explainable; LLM errors are confined to a known subset.
- Good: recall can be reported separately per method.
- Bad: two code paths to build and test; the rule/LLM boundary must be set per code.

## Sources
- `docs/architecture/prd.md` §4 (DEC-3), §6
