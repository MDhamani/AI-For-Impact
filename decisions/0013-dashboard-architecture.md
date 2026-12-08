---
status: accepted
date: 2026-11-13
decision-makers: Rishi Srikaanth
---

# 0013: Dashboard architecture

## Context and Problem Statement
ADR 0006 chose Streamlit with an admin metrics view and a review-first screen. Later ADRs
added more for the dashboard to carry:
- blind adjudication (ADR 0007)
- taxonomy editing and a per-review comment box (ADR 0011)
- run records from the pre-scan (ADR 0012)
- an accountability log for every review (protocol §9)

The review-first audit only works if the reviewer can't see the AI flags before locking the
blind pass. How should the dashboard store its data, identify reviewers, keep the blind pass
blind, and get packets in?

## Decision Drivers
- The blind pass must stay blind; a leak voids the reference standard (ADR 0007).
- A review and everything recorded with it (decisions, comment, timestamps) are saved
  together or not at all, so the accountability log can be trusted.
- The metrics page needs aggregate queries across reviews and codes.
- No new packages beyond Streamlit; fits the remaining MVP build days.
- Synthetic data only; a court could later host the same design.

## Considered Options
**Storage**
1. SQLite for analytics plus JSON files for free-text comments.
2. One SQLite file for everything.
3. JSON files only.

**Blindness**
1. UI-only: hide flags in the page until the lock (session state).
2. Loader-level: the data layer refuses to return flags until the review is locked.

**App structure**
1. One app with role-based pages.
2. Separate apps per role.

## Decision Outcome
Chosen: one SQLite file, loader-level blindness, one app with role-based pages.

In the context of a review-first audit dashboard, facing the risk of flags leaking before the
blind pass is locked and of a review's records being saved only in part, we decided for one
SQLite store, a data loader that withholds flags until the lock, and one Streamlit app with
role-based pages, and against split storage, UI-only blindness or separate apps, to achieve
a blind pass that can't leak and an accountability log that stays whole, accepting a
self-declared demo login.

Details:
- **Storage.** One SQLite file (Python's built-in `sqlite3`) holds reviews, per-code
  decisions, adjudications, comments (as `TEXT`), the taxonomy edit log (ADR 0011) and
  pre-scan runs. A review and its comment are written in one transaction. Comments can be
  exported as JSON on request.
  - Rishi Srikaanth first proposed SQL for analytics and JSON for comments. Split storage
    was dropped because a review and its comment could then be saved apart.
- **Login.** A demo login: pick a name and a role (reviewer, adjudicator, admin). The app
  blocks an adjudicator from adjudicating a packet they reviewed blind. Identity is
  self-declared; this is a protocol limitation.
- **Blind code set.** The reviewer answers every non-retired code (tier A, manual, provisional
  and advisory included), as ADR 0007 requires. Which cells are scored is computed later from
  each run's checked codes (protocol §5), so the reference standard doesn't depend on the rules
  version. Each review stores its run, taxonomy version and the code list it was asked.
- **Blindness.** The data loader returns no flags for a review until its `locked_at` is set.
  The database connection is private; pages use narrow read methods.
  The lock is permanent. Changes after the reveal are stored as separate rows, so automation
  bias can be measured (ADR 0007). A unit test pins the loader's refusal.
- **Intake.** An intake step loads packets, decides sampling at a fixed rate (Bernoulli) at
  receipt, runs the pre-scan and stores the packet, run and flags in one transaction, so a
  crash can't leave a packet that looks scanned and clean. Sampling is drawn before the scan runs.
- **Packets.** Hand-made samples for development and testing. Validation uses the synthetic
  benchmark in bulk (ADR 0009).
- **Batch evaluation.** A script, `courtside.eval`, scores the benchmark against its labels.
  The metrics page reads its results; nobody scores 260 packets through the UI.
- **Pages.** Login, Intake, Review-first, Adjudication, Metrics, Taxonomy (admin only).
- **Build order.** The storage layer and the blindness test first, without Streamlit; the
  pages after, once Streamlit is installed (needs approval).

### Consequences
- Good: flags can't reach a reviewer before the lock, whatever the page code does.
- Good: one transaction per review keeps the log complete.
- Good: the core logic is testable without a UI.
- Good: no new dependency for storage.
- Bad: the demo login proves nothing about who reviewed; a real deployment needs court
  authentication.
- Bad: SQLite allows one writer at a time; fine for a demo and a small pilot, not for a busy
  clerk office.
- Bad: Streamlit's rerun model makes multi-step screens (lock, then reveal) fiddly to build.
- Refines ADR 0006 (pages and storage); doesn't change its stack choice.

## Sources
- ADR 0006, ADR 0007, ADR 0011, ADR 0012
- `docs/architecture/protocol.md` §4, §5, §9
- Streamlit documentation: multipage apps (`st.navigation`), Session State
- Python documentation: `sqlite3`

## What I learned
