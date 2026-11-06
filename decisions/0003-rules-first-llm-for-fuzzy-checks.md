# 0003: Rules first, LLM only for fuzzy checks

- Status: accepted (PRD D3, marked decided there)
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
Chosen option: 1. Packet → rule checks (tiers B, C, D) → LLM checks for fuzzy items
(D7 near-matches, D8 free-text sections, scanned notary blocks). Every check is tagged
with its method in the taxonomy. Rationale per PRD v0.2: fewer AI errors, easier to defend.

## Consequences
- Good: most flags are reproducible and explainable; LLM errors are confined to a known subset.
- Good: per-method recall can be reported separately.
- Bad: two code paths to build and test; the rule/LLM boundary must be set per code.

## Sources
- `docs/architecture/prd.md` §4 (D3), §6
