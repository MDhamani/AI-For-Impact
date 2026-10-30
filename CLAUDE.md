# Filing Field Helper — handoff for Claude Code

Team 12 class project (AI impact course, Northeastern). Rishi owns design decisions; one co-dev. Build window ~2 weeks, final deadline ~end of Nov 2026 (confirm).

## What we're building
A widget that explains each field of Allen County's divorce-with-children petition (iFiller web form) in place, in plain language, in English/Spanish/Burmese, plus a scoped follow-up chat. It never reads what the user types.

## Read these first
- `docs/prd.md` — requirements (decisions D1–D4, G1–G3, L1, FRs, NFRs, eval plan). Snapshot of the live doc.
- `docs/design-decisions.md` — ADRs. ADR-001 (field identification) is decided; portability rules are proposed.
- `research/ifiller-findings.md` — how iFiller works under the hood, the decoded page-1 field table, raw form definition.
- Live docs (source of truth if they diverge; edit there or tell Rishi to re-export):
  - PRD: https://claude.ai/artifact/Y9wSKH9mSofjGueuXMUpqw
  - Design decisions: https://claude.ai/artifact/V2p12xWPGHR8QDD5VJmQTD

## Hard rules (from the PRD — a change that breaks one doesn't ship)
- Never read field values. The widget reads only click-target boxes, the floating editor's position and the page number. Never parse iFiller's formService responses at runtime (they carry user answers).
- Explain, never advise. No "you should" / no picking an option for the user. Recommendation requests → neutral explanation or refusal + link to human help.
- Field explanations are pre-written content files, not generated at runtime. The LLM is only for the follow-up chat.
- No browser storage, no chat logs. Redact phone/SSN/email/address patterns in the browser before any chat request.
- Portability: one self-contained `widget.js`, config via the script tag's `data-` attributes, Shadow DOM UI, content as versioned JSON. The demo extension only inserts the script tag. Tests inject via a plain script tag.

## Where we are (SDLC)
- Phase 1 Requirements: done (PRD v0.1 signed off 2026-10-30).
- Phase 2 Design: ADR-001 done. Next up, in order:
  1. ADR-002 chat: which LLM, retrieval vs whole source set in prompt, where the API runs
  2. ADR-003 widget stack (plain TS vs small UI lib, within one-bundle rule)
  3. ADR-004 hosting for widget.js + content JSON
- Then: Build → Test/eval → Deploy (demo) → Maintain.
- First build task after design: catalog script that decodes a blank FormInfo per page (pages 2–5 still to capture) into `catalog/<form-version>.json`.

## How Rishi works (follow these)
- He owns design decisions: for anything non-trivial, show how to research it, lay out options with trade-offs and what he might be missing, then wait for his call.
- Learning mode by default: explain why before what. "Speed mode" = skip the teaching.
- Be to the point. Code in reusable chunks. Comments read like a young professional wrote them.
- Never without asking: install packages, rewrite git history, delete files, send anything off-machine.
- Use only verified, primary sources when researching (in.gov/courts, indianalegalhelp.org, allencounty.in.gov, vendor docs).
- Mac (Apple Silicon), zsh, Python via uv.
- Project docs (this file, docs/, research/) are tracked in the repo. Local `.claude/` state and logs are git-ignored.
- Stay on the main thread; park tangents as tasks instead of spiraling.

## Live-form testing etiquette
Dummy text only, never submit, avoid Reset (confirm dialog). Fresh page load = new blank session. See research notes.

## Open questions (blocking production, not the demo)
- Who controls the iFiller setup — Allen County or Formatta? Can a script tag be added? Could reviewed explanations go straight into iFiller's native field tooltips?
- Exact deadline + grading; chat source set; reading-level target; production translation reviewers.
