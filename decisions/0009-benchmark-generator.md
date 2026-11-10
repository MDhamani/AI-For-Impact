---
status: proposed
date: 2026-11-10
decision-makers: Rishi Srikaanth
---

# 0009: Synthetic benchmark generator

## Context and Problem Statement
Phase A measures per-code recall on a synthetic benchmark of decree packets with planted
defects (PRD §7, protocol §3). The MVP covers D1, D2, D4, D5, D7 (caption only) and D13,
with JSON packets first and PDF last (DEC-12). Per-code claims rest on this benchmark, so
it must be independent of the rules it tests: if the rules author knows how defects are
planted, recall reads high.

Rishi Srikaanth writes the rules. How should the benchmark be built, sized and handed over
so the rules never see it in advance?

## Decision Drivers
- Independence: the rules author never sees defect variants or labels before rules freeze.
- One packet shape shared by the generator, the rules and the later PDF extractor.
- Enough instances per code for a meaningful Clopper–Pearson bound.
- Reproducible: the same seed gives the same packets and the same hash.
- Fictional parties only; no new packages where avoidable.
- Fits 2 developers and about 8 build days.

## Considered Options
**Who builds the generator**
1. Co-dev, in their own session.
2. Rules author builds it first, freezes it, then writes rules.
3. Claude builds it in the rules author's session without review.

**Packet format**
1. Structured fields plus free text only where the real form has free text.
2. Plain text per document.

**Counts**
1. 30 single-defect instances for every MVP code.
2. 30 for critical codes (D1, D2, D4), 15 for the rest.

**Freeze and handoff**
1. Separate branch, public hash-only manifest, release after a rules tag.
2. Same branch, relying on the rules author not opening it.

## Decision Outcome
Chosen: co-dev builds the generator; structured fields plus text; 30 per code; separate
branch with a hash-only manifest.

In the context of a synthetic benchmark that must test rules written by Rishi Srikaanth,
facing the risk that a rules author who knows the planted defects inflates recall, we decided
for a co-dev-owned generator on its own branch, a shared structured packet format and a
hash-only public manifest released after a rules tag, and against building the generator
in the rules author's session or relying on trust, to achieve recall that reflects unseen
defects, accepting a handoff step and a dependency on the co-dev.

Details:
- **Ownership.** The co-dev builds the generator in their own session. The rules author never
  opens the generator code or the held-out manifest.
- **Packet format.** Pydantic models, following ADR 0008:
  - Case metadata: `petition_filed`, `packet_filed`, `support_ordered`, `service_method`,
    `representation` (PRD §6 input contract).
  - Documents: `type`, caption (`petitioner`, `respondent`, `case_number`, `court`),
    `signatures`, and free text only where the real form has free text (for example,
    agreement terms for D13).
  - The PDF extractor, built later, outputs the same shape.
- **Counts (260 packets).**

  | Set | Count |
  | --- | --- |
  | Single-defect, 30 per code × 6 codes | 180 |
  | Clean (0 false flags in 60 gives a two-sided 95% upper bound of about 6%) | 60 |
  | Multi-defect, 2–3 defects each | 20 |

  About one-third of each code's 30 instances are held-out variants chosen by the co-dev.
- **Reproducibility.** `random.Random(seed)`, a fixed "today" date and a seeded list of
  fictional names. No Faker dependency.
- **Freeze and handoff.**
  1. The generator lives on a `benchmark-gen` branch owned by the co-dev.
  2. A public manifest on `court-side` records the seed, generator commit, SHA-256 of the
     packet set and counts per code. No labels or variants.
  3. The rules author develops against their own hand-made sample packets, separate from
     the benchmark.
  4. The rules author tags the frozen rules `rules-v0.1`.
  5. Only then does the co-dev merge the packets and labels.
  6. The eval run checks the packet set's SHA-256 against the manifest before scoring.
- **Left to the co-dev.** The planting mechanism, defect variants, held-out set and PDF
  rendering. They are recorded on `benchmark-gen`, not here.
- **Datasheet.** The benchmark ships with a datasheet (Gebru et al., 2021), written by the
  co-dev after release.

### Consequences
- Good: recall reflects defects the rules author didn't see, including held-out variants.
- Good: one packet shape serves the generator, rules, extractor and dashboard.
- Good: the hash check makes any change to the packet set after freeze visible.
- Good: equal evidence per code (30 of 30 caught gives a lower bound of 88.4%).
- Bad: depends on the co-dev's time and on a clean handoff.
- Bad: the rules author tests only against hand-made samples until release, so rule bugs
  surface late.
- Bad: the packet format is shared, so its fields hint at what can be checked; only the
  variants are hidden.
- Bad: structured fields skip text extraction, so Phase A on JSON doesn't test the extractor.
- Follow-up (2026-11-10): the co-dev confirmed they own the generator.

## Sources
- `docs/architecture/prd.md` §6, §7; `docs/architecture/protocol.md` §3
- ADR 0007 (benchmark independence), ADR 0008 (Pydantic pattern), DEC-12
- Gebru, T., et al. (2021). Datasheets for datasets. *Communications of the ACM* 64(12).
- Python documentation, `random` module, "Notes on Reproducibility"

## What I learned
