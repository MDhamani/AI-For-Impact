---
status: proposed
date: 2026-11-12
decision-makers: Rishi Srikaanth
---

# 0012: Rule engine structure

## Context and Problem Statement
The pre-scan checks a decree packet (`courtside.packet`) and raises flags that a person
confirms or dismisses. Rules come first, and an LLM handles fuzzy checks only (ADR 0003).
The MVP covers D1, D2, D4, D5, D7 (caption only) and D13 (DEC-12). Recall is measured per
code (ADR 0007), so one code's result must not depend on another code's rule. Some codes
are related: if the worksheet is missing (D4), "worksheet not signed" (D5) can't apply.

Rishi Srikaanth writes the rules (ADR 0009). How should rules be structured, related,
versioned and scoped so each code's recall stays independent and every flag is traceable?

## Decision Drivers
- Independent per-code results: a bug in one rule must not become another code's miss.
- Flags never reject; the pre-scan never raises tier A or manual codes.
- Every flag is traceable: code, location, evidence and rule version.
- Each check follows its cited source exactly.
- Reusable helpers; simple enough for 2 developers in the MVP window.

## Considered Options
1. **Rules that call each other.** A rule triggers related rules when it fires.
2. **One function per code, with preconditions and a precedence pass.**
3. **One monolithic checker** that walks the packet once.
4. **A declarative rule table** interpreted by a generic engine.

## Decision Outcome
Chosen option: 2, one function per code with preconditions and a precedence pass.

In the context of a pre-scan whose recall is measured per code, facing related codes whose
checks could couple, we decided for one function per code with preconditions, shared
helpers and a precedence pass, and against rules that call each other, a monolithic checker
or a declarative table, to achieve independent per-code results and traceable flags,
accepting some repeated lookups across rules.

Details:
- **Interface.** Each rule is `check(packet) -> list[Flag]`, registered by code ID. The
  registry runs only codes the taxonomy marks `prescan_may_raise: true` with method `rule`
  or `hybrid`.
- **Flag.** Code, location (document and field), evidence and rule version.
- **Preconditions.** A rule whose precondition fails (for example, D5 with no worksheet)
  raises nothing and logs "not applicable". Rules never call each other; shared helpers
  (find a document, collect captions) do the common lookups.
- **Outcomes per code.** Every eligible code ends in exactly one state: flagged, clean (ran, no
  flags), not applicable, or errored. A rule that raises or returns malformed output is logged
  as errored and the other codes still run.
- **Precedence pass.** Runs after all rules and applies the taxonomy's `precedence` to flags on
  the same document. Flags with no document are never superseded. Equal precedence supersedes
  nothing. Overruled flags are kept and marked `superseded_by`, never deleted.
- **D1, filed before day 60.** IC 31-15-2-13: "At least sixty (60) days after a petition is
  filed". TR 6(A) (effective 2026-07-01) excludes the day of the event and includes the last
  day unless it falls on a weekend, legal holiday or day the office is closed. The rule flags
  when `packet_filed − petition_filed < 60` days. When day 60 falls on a weekend or holiday,
  the evidence says so. Whether TR 6(A)'s roll-forward applies to a waiting period is open
  (PRD Q16, for court staff).
- **D7, caption mismatch.** Compare after normalizing case, whitespace and punctuation. A
  middle name or initial difference is flagged, with evidence saying so (ILH instruction:
  "match the other court forms"). The LLM, added later, is add-only: it may annotate or add
  flags but never remove a rule's flag.
- **D13, money judgment without a Notice of Judgment.** LR02-TR58-20(C): "In the event a money
  judgment is to be rendered against any party by agreement such as a child support arrearage,
  property equalization payment, and/or attorney fees, a Notice of Judgment shall be e-filed."
  The rule matches those three categories in the agreement text and flags when no Notice of
  Judgment is present. Periodic child support does not trigger it. "Such as" makes the list
  non-exhaustive; this limit is recorded in D13's `open_question`.
  - Rejected: any dollar amount plus "judgment" (fires on nearly every packet) and a structured
    `money_judgment` field (real forms have none).
- **Rule version.** A `RULES_VERSION` (SemVer), bumped deliberately, plus the git commit SHA
  recorded at each run, with `-dirty` appended when the working tree has uncommitted changes. It matches the `rules-v0.1` freeze tag (ADR 0009). A date-time stamp
  was considered and rejected: it changes when the rules don't, so it doesn't identify them.

### Consequences
- Good: each code's recall depends only on its own rule.
- Good: precedence and "not applicable" are visible in the log, so "clean" and "couldn't
  check" stay distinct.
- Good: the add-only LLM can't lower rule-based recall.
- Good: D1 and D13 follow their sources' wording.
- Bad: rules repeat some lookups; shared helpers limit this.
- Bad: D7 flags middle-initial differences that a court may consider harmless; reviewer
  dismissals will show whether to relax it (a definition change under ADR 0011).
- Bad: D13 misses money judgments outside the three named categories until the LLM check.
- Bad: the D1 weekend boundary stays open until the court answers Q16.

## Sources
- IC 31-15-2-13 (local copy, `.claude/sources/ic-31-15-2-10-and-13.pdf`)
- Indiana Trial Rule 6(A), 6(H), effective 2026-07-01 (rules.incourts.gov)
- Allen County Family Law Local Rules, LR02-TR58-20(C)
- ILH Divorce with Children packet, caption instruction
- ADR 0003, ADR 0007, ADR 0009, ADR 0011; `docs/architecture/prd.md` §5, §6

## What I learned
