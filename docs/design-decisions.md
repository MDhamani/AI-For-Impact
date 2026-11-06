# Decree Packet Accountability Kit — Design Decisions

Nov 6, 2026 · Rishi Srikaanth

One record per design decision (ADR). Requirements live in `prd.md`. Widget ADRs live on `main`.

## ADR-001: Reason codes are platform-neutral

**Status:** proposed (PRD D7), needs Rishi's OK.

**Decision.** Each reason code is defined by the rule it enforces (Trial Rule 88, the E-Filing User Guide, Child Support Guideline 3B, IC 31-15-2-13, the Indiana Legal Help packet), not by a field or screen in any e-filing product.

**Context.** Indiana's e-filing platform is in flux. IOCT is building INfile, with a new clerk review application, to replace the Tyler-provided service. Its go-live was last officially dated "Spring 2026," and the September 2026 E-Filing User Guide still describes the old multi-provider system. No official source says who configures return reasons (IOCT or each county).

**Options**

| Option | For | Against |
| --- | --- | --- |
| **A. Rule-anchored, platform-neutral** | Survives a platform change; reusable by any county; every code is defensible | Needs a mapping step before a court can load it |
| B. Mapped to Odyssey File & Serve reasons | Ready to configure today | May be obsolete if INfile replaces it |
| C. Mapped to INfile | Fits the system IOCT is configuring | Unconfirmed it is live; no access to its design |

**Consequences.** The taxonomy ships as a data file with a `source` field per code. A platform mapping becomes a later, separate artifact once IOCT answers Q4/Q5.

## ADR-002: Dashboard audience and stack

**Status:** pending (PRD D10), Rishi's call.

**Question.** Who is the dashboard for, and what is it built with?

**Audience options**
- Court-admin view: reason-code rates by tier and document; AI recall and miss rate with confidence intervals.
- Clerk queue + admin view: adds the flag review screen. Shows the full protocol, more build time.

**Stack options**

| Option | For | Against |
| --- | --- | --- |
| Streamlit | Fastest; pipeline stays in Python | Generic look; weak for a review queue |
| FastAPI + React | Polished; real review queue | Roughly double the build time |
| Python pipeline + static HTML | Quick, shareable link | Read-only, no queue |

**To decide it:** list the 3–5 screens the demo must show, then check what the co-dev can ship in a week.

## Next decisions
- [ ] ADR-003: taxonomy file schema (fields, versioning)
- [ ] ADR-004: benchmark generator (how defects are planted and labeled)
- [ ] ADR-005: which local open-weight model stands in for the court-hosted one
