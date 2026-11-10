---
status: accepted
date: 2026-11-10
decision-makers: Rishi Srikaanth
---

# 0008: Taxonomy file schema

## Context and Problem Statement
The reason-code taxonomy (PRD §5) is the kit's core court artifact. A court must be able
to read it with any tool, and ADR 0002 keeps it platform-neutral. Our own code (rule engine,
benchmark generator, dashboard) also reads it, and a typo in a code, tier or source should
fail at load time rather than at scoring time.

What format should the taxonomy file take, and how is it validated?

## Decision Drivers
- Plain JSON for the court: language-neutral, readable without our code.
- One source of truth for the file's structure.
- Typed access for the rules, benchmark and dashboard.
- Errors caught when the file is loaded.
- Fits 2 developers and about 8 build days.

## Considered Options
1. **Hand-written JSON plus JSON Schema.** Validate with `jsonschema`.
2. **Pydantic models, JSON data, generated schema.** Models validate the JSON and export a
   JSON Schema that is committed beside it.
3. **YAML authored, JSON built.** YAML for comments and long templates, converted to JSON.

## Decision Outcome
Chosen option: 2, Pydantic models with JSON data and a generated schema.

In the context of a taxonomy that both a court and our Python code must read, facing the
need for a language-neutral file and typed, validated access, we decided for Pydantic models
that validate `taxonomy/reason-codes-v0.1.json` and export `taxonomy/reason-codes.schema.json`,
and against a hand-written schema or YAML authoring, to achieve one source of truth with
typed access, accepting a Python-centric definition and a pydantic dependency.

Details:
- **Files.** Data: `taxonomy/reason-codes-v0.1.json`. Schema: `taxonomy/reason-codes.schema.json`
  (generated, committed). Models: `src/courtside/taxonomy.py`.
- **Top level.** `taxonomy_version` (SemVer) and a list of codes.
- **Per code.** `code`, `tier`, `outcome`, `title`, `defect`,
  `sources[{instrument, pinpoint, url, verified}]`, `method` (rule / llm / hybrid / manual),
  `status` (active / provisional / advisory / retired), `critical`, `prescan_may_raise`,
  `open_question`, `comment_template`, `precedence`.
- **Hard rules enforced in the model.** Every code has at least one source. Tier A codes use
  `manual` and have `prescan_may_raise: false`. `critical` is allowed only on active codes.
  Tier `advisory` and status `advisory` go together. Code IDs are unique. `taxonomy_version`
  is SemVer. Unknown fields are rejected.

### Consequences
- Good: one source of truth. The schema is generated from the models, so it can't drift.
- Good: rules, benchmark and dashboard get typed, validated objects.
- Good: the court still gets plain JSON plus a standard JSON Schema.
- Bad: the definition lives in Python; non-Python users depend on the exported schema.
- Bad: cross-field rules live in the Python validators; the exported JSON Schema checks structure only.
- Bad: adds a `pydantic` dependency.
- Bad: a test must check that the committed schema matches the models.

## Sources
- `.claude/plans/0001-build-prep.md` (options and fields)
- `docs/architecture/prd.md` §5
- ADR 0002, platform-neutral taxonomy
- JSON Schema 2020-12 specification (json-schema.org); Pydantic JSON Schema docs (docs.pydantic.dev)

## What I learned
