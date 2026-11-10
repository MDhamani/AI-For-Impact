---
status: accepted
date: 2026-11-06
decision-makers: Rishi Srikaanth
---

# 0002: Reason codes are platform-neutral

## Context
Indiana's e-filing platform is changing. IOCT (Indiana Office of Court Technology) is
building INfile, a state e-filing system with its own clerk review application, to replace
the current Indiana E-Filing System, where filers submit through electronic filing service
providers (EFSPs); Tyler's e-filing product is Odyssey File & Serve. Odyssey itself is
Tyler's case management system (CMS), not the e-filing layer. INfile's go-live was last
officially dated "Spring 2026," and the September 2026 E-Filing User Guide still describes
the old multi-provider system. No official source says who configures return
reasons (IOCT or each county).

## Considered options
| Option | For | Against |
| --- | --- | --- |
| A. Rule-anchored, platform-neutral | Survives a platform change; reusable by any county; every code is defensible | Needs a mapping step before a court can load it |
| B. Mapped to Odyssey File & Serve reasons | Ready to configure today | May be obsolete if INfile replaces it |
| C. Mapped to INfile | Fits the system IOCT is configuring | Unconfirmed it is live; no access to its design |

## Decision outcome
Chosen option: A. Each reason code is defined by the rule it enforces (Trial Rule 88, the
E-Filing User Guide, Child Support Guideline 3B, IC (Indiana Code) 31-15-2-13, the Allen
Family Law Local Rules, the Indiana Legal Help packet), not by a field or screen in any
e-filing product or CMS. Rationale: INfile's go-live is unconfirmed (Q4), so codes tied to
one platform's screens could be obsolete before a court uses them.

## Consequences
- Good: the taxonomy outlives whichever platform wins.
- Bad: a platform mapping is a later, separate artifact, once IOCT answers Q4 and Q5.
- The taxonomy ships as a data file with a `source` field per code.

## Sources
- `docs/architecture/prd.md` §4 (DEC-7), §9 (Q4, Q5)
