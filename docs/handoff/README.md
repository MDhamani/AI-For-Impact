# Courtside Assist: evaluation and handoff materials

**Deliverable 5 · AI for Impact, Fall 2026 · Team 12, Northeastern University**
**For:** Indiana Office of Judicial Administration (OJA) · **Date:** 2026-12-17

Team: Rishi Srikaanth (project owner), Manav Dhamani, Jonah Chang, Noelle Marcel, Abigail Oliver, Catherine Baeta

- **Try it:** https://ai-for-impact.streamlit.app (demo login: type any name and pick a role; no password)
- **Code:** https://github.com/MDhamani/AI-For-Impact

All packets are synthetic. No real court filing was requested, stored or processed.

## Overview

On Indiana's no-hearing path for an agreed divorce, the judge reviews only the filed papers, and no Indiana court counts how often those decree packets come back incomplete. Courtside Assist is a kit a court can use to (1) name decree-packet problems the same way every time, with 27 reason codes, each tied to a rule, statute, guideline or form instruction, and (2) **measure what an automated pre-scan misses before trusting it.** Staff review first, then see the tool's flags, and a referee who doesn't know which answer came from the tool settles any disagreement. The tool never rejects a filing, and a person decides every outcome.

## Sections

| # | Section | What it answers | File |
|---|---|---|---|
| 1 | Evaluation results and test cases | How accurate is it? Where does it get things wrong? How does it handle uncertainty? | [01-evaluation-results.md](01-evaluation-results.md) |
| 2 | Source and rule documentation | Where does each check come from, and what does each rule test? | [02-sources-and-rules.md](02-sources-and-rules.md) |
| 3 | Known limitations and failure modes | What must the court not assume? | [03-limitations.md](03-limitations.md) |
| 4 | Decision log | Why is it built this way? | [04-decision-log.md](04-decision-log.md) |
| 5 | Implementation and scaling recommendations | The 90-day pilot step by step; what it can and can't show; how the kit scales | [05-implementation-and-scaling.md](05-implementation-and-scaling.md) |
| 6 | Client handoff materials | How do staff run it, and how does a developer change it? | [06-client-handoff.md](06-client-handoff.md) |

## Key points

1. **On our 260-packet test set, the rules caught 223 of 223 planted problems and raised no false flags.** The 95% interval runs from 98.4% to 100% overall and from about 89% to 100% for each code. This shows that the rules do what the code definitions say. It doesn't show how they would perform on real filings.
2. **We also ran 81 edge cases.** It got 62 of 81 cases right, with 9 false flags and 8 misses. Almost all of them are in the money-judgment check, which reads free text, and four are policy calls for the court. Each has a recommended fix (Sections 1.2 and 5.4).
3. **Six of the 22 codes the tool may raise have rules today** (D1, D2, D4, D5, D7, D13). The other 16 are defined and sourced, but no rule checks them yet, so staff still review those by hand.
4. **The pre-scan reads structured packet data, not PDFs.** A PDF reader is the largest missing piece, and its own error rate has to be measured before any real use.
5. **We ask OJA to approve a 90-day shadow pilot in one county**: 30 days for the charter, readiness and training, then 60 days of shadow review, with an adopt, extend or stop decision at day 90. OJA sets the thresholds before review starts. Flags stay advisory, every packet is still reviewed in full, and Team 12 never sees packet data (Section 5).

## Other files in the repo

| Material | Path in the repo |
|---|---|
| Requirements (problem, process, decisions, open questions) | `docs/architecture/prd.md` |
| Evaluation protocol (full) | `docs/architecture/protocol.md` |
| Architecture decision records (design records 0001–0013) | `decisions/` |
| Reason codes (machine-readable, versioned) | `taxonomy/reason-codes-v0.1.1.json` |
| Rules | `src/courtside/rules/` |
| Test set (260 packets, answers, hash manifest) | `benchmark/` |
| Official test-set result | `results/phase-a-0.1.0-d33af0e….json` |
| Edge-case and stress suite | `scripts/stress_test.py` |
