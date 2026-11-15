---
status: accepted
date: 2026-11-10
decision-makers: Rishi Srikaanth
---

# 0011: Taxonomy editing during the pilot

## Context and Problem Statement
A court admin needs to add and edit reason codes during the pilot. ADR 0008 treats the
taxonomy as a static file that developers change. But the taxonomy is also what the audit
measures against (ADR 0007): recall and miss rate are counted per code, and the benchmark
is frozen against one taxonomy version. If a code's definition changes mid-pilot, results
before and after the change measure different things.

Reviewers will also meet defects the v0.1 taxonomy doesn't name, and today there's nowhere
to record them.

How can an admin change the taxonomy during the pilot without mixing incomparable results
or breaking the hard rules?

## Decision Drivers
- Results stay comparable: each result ties to the definition it was measured under.
- Don't waste pilot time. The sample yields about 6 packets a month (DEC-9).
- Hard rules hold for admin edits: every code cites a source, tier A is never raised by
  the pre-scan, and changes are logged.
- Capture defects that no code fits, as feedback for the next version.
- Fits the Streamlit stack (ADR 0006) and 2 developers.

## Considered Options
1. **Full reset on any edit.** Any change restarts the study at week 0.
2. **Tiered by change type.** Wording edits continue the study; definition changes and new
   codes trigger a recount.
3. **Developer-only edits between releases.** Admins can't edit during the pilot.

## Decision Outcome
Chosen option: 2, tiered by change type.

In the context of a court admin editing the taxonomy during a pilot that measures against
it, facing a trade-off between comparable results and pilot time, we decided for tiered
handling (wording continues, definitions and new codes recount) with a per-review comment
box, and against a full reset on every edit or developer-only edits, to achieve comparable
results without discarding months of pilot data, accepting a recount whenever a definition
changes or a code is added.

Details:
- **Change types and versions (SemVer).**
  - PATCH (0.1.0 → 0.1.1): wording only (comment template, title, URL, pinpoint). The study continues.
  - MINOR (0.1.x → 0.2.0): a definition changes or a code is added. Recount.
  - MAJOR: a code is removed or changes tier.
- **Recount scope.** A definition change restarts that code's recall count only. The overall
  field miss rate restarts on any definition change or new code. Earlier results are kept,
  labeled by taxonomy version.
- **Admin-added codes.** Reviewer-only: `method: manual`, `prescan_may_raise: false`, and
  left out of AI recall until developers build a rule and benchmark packets for them.
- **Locked fields.** The admin can't change `verified`, `critical`, or a tier A code's raise
  flag. The ADR 0008 validators run on every save; an invalid edit is rejected with a
  plain-language message.
- **Edit log.** Each save records who, when, old and new values, a required reason and the
  version bump. Earlier versions are never overwritten.
- **Comment box.** Each review gets a "doesn't fit a code" checkbox plus free text. The
  admin view shows how many reviews used it. In Phase B, comments stay on court systems.
- **Where it lives.** One Streamlit admin page that saves a new JSON version file
  (`taxonomy/reason-codes-v0.1.1.json`, and so on). No database in the MVP.
- **Build.** Lands with the dashboard (build step 5).

### Consequences
- Good: wording fixes don't cost pilot time.
- Good: each result ties to a taxonomy version, so before and after stay separable.
- Good: per-code recounts protect D1, D2 and D4 counts when another code changes.
- Good: the comment box gives a countable signal of taxonomy gaps.
- Bad: definition changes and new codes still cost pilot time on the overall miss rate.
- Bad: classifying an edit as wording vs definition is a judgment call; a misclassified
  edit could mix incomparable results.
- Bad: free text can hold defects that should have been coded, which hides them from
  recall. The checkbox count makes this visible but doesn't prevent it.
- Bad: in Phase B, free text may contain real case details; it must stay on court systems.
- Amends ADR 0008: the taxonomy file is no longer static during a pilot; each version is a
  new file.
- Follow-up (2026-11-15): the edit log lives in the SQLite store (ADR 0013); version files stay JSON. MAJOR changes are developer-only in the admin page; the bump is classified from the changed fields. Pinpoints often quote the requirement, so a pinpoint change is classified MINOR, and verified sources' pinpoints are developer-only.

## Sources
- semver.org (Semantic Versioning 2.0.0)
- NCSC, *Key Considerations* (2025) p.7: evaluation "throughout their use"
- ADR 0006 (Streamlit), ADR 0007 (review first, then reveal), ADR 0008 (taxonomy schema)
- `docs/architecture/prd.md` §7

## What I learned
