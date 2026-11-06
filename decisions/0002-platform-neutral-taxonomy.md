# 0002: Reason codes are platform-neutral

- Status: accepted (PRD D7)
- Date: 2026-11-06
- Deciders: Rishi Srikaanth

## Context
Indiana's e-filing platform is in flux. IOCT is building INfile, with a new clerk review
application, to replace the Tyler-provided service. Its go-live was last officially dated
"Spring 2026," and the September 2026 E-Filing User Guide still describes the old
multi-provider system. No official source says who configures return reasons (IOCT or
each county).

## Considered options
| Option | For | Against |
| --- | --- | --- |
| A. Rule-anchored, platform-neutral | Survives a platform change; reusable by any county; every code is defensible | Needs a mapping step before a court can load it |
| B. Mapped to Odyssey File & Serve reasons | Ready to configure today | May be obsolete if INfile replaces it |
| C. Mapped to INfile | Fits the system IOCT is configuring | Unconfirmed it is live; no access to its design |

## Decision outcome
Chosen option: A. Each reason code is defined by the rule it enforces (Trial Rule 88,
the E-Filing User Guide, Child Support Guideline 3B, IC 31-15-2-13, the Indiana Legal
Help packet), not by a field or screen in any e-filing product. Rationale per PRD v0.2.

## Consequences
- Good: the taxonomy outlives whichever platform wins.
- Bad: a platform mapping is a later, separate artifact once IOCT answers Q4/Q5.
- The taxonomy ships as a data file with a `source` field per code.

## Sources
- `docs/architecture/prd.md` §4 (D7), §9 (Q4, Q5)
