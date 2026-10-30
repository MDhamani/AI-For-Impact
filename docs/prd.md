# Filing Field Helper — Requirements (PRD v0.1)

Oct 30, 2026 · @Rishi Srikaanth

## Problem and goal

We are building a widget that explains each field of Allen County's divorce-with-children petition, in place, without ever reading what the litigant types.

Self-represented parties in Indiana divorce cases often cannot assemble a complete, correct filing packet. Roughly 58% of new dissolution-with-children cases in 2024 involved a self-represented party. Court staff can explain procedure but not give advice, so errors surface late: returned filings, cure orders, reset hearings.

**Goal for this build:** a litigant like Tasha can click any field in the [Allen County petition form](http://eforms.acfw.net/iFiller/iFiller.jsp?fref=9ff2e687a5f004baae565883a5517f6f) and understand what it asks, where the answer comes from, and what happens next, without the tool telling her what she should do.

## Users and scope

One persona, one county, one case type, one packet.

- **Primary user:** Tasha Greene, Fort Wayne (Allen County), filing for divorce with two children; spouse does not agree. Likely on a phone, no lawyer.
- **Secondary users:** Allen County Family Relations and clerk staff, who field the questions and returned filings today.
- **Forms in scope:** the 5-page "Petition with children" packet on Allen County's iFiller (page 1 is the Appearance by Self-Represented Person).
- **Out of scope:** settlement agreements, the CSOW, provisional orders, fee waiver, other counties, agreed divorces, anything after filing.

## Decisions log

Eight scoping decisions are locked; one depends on an answer from the county.

| ID | Decision | Chosen | Why / trade-off accepted |
| --- | --- | --- | --- |
| D1 | Problem slice | Contested divorce with children, Allen County, initial petition only | Matches persona and the walkthrough; untested that divorce packets drive most rework |
| D2 | AI at runtime | Pre-authored, human-reviewed field explanations + retrieval chat for follow-ups | Field help can't hallucinate; chat carries the residual risk, so guardrails live there |
| D3 | What the LLM sees | Blank form + the highlighted field only, never user entries | Protects IPV-sensitive data; no cross-form checks |
| D4 | Explain vs check | Explain only | Clearest side of the advice line; may not move first-submission completion |
| G1 | Personal data typed into chat | Warning + no logging, plus in-browser redaction of phones, SSNs, emails, addresses | Names slip through redaction |
| G2 | Advice requests in chat | Explain options neutrally; refuse and redirect when asked to recommend | Line is blurry, so it gets an eval set |
| G3 | Where the widget lives | W2: inside iFiller, extending its existing field tooltip | Real deployment needs a script tag added by whoever runs iFiller; demo injects it via a small extension |
| L1 | Languages | English, Spanish, Burmese for the proof of concept | Top two court interpreter languages in Indiana; Burmese misses other Myanmar languages, and translation review is a new accuracy cost |

## What we found about the existing tool

The petition is a 5-page iFiller web form, not a PDF, and it already has a per-field help slot we can extend (checked 2026-10-30).

- **Hosting:** the [Allen County Divorce page](https://www.allencounty.in.gov/1082/Divorce) links out to eforms.acfw.net, a separate domain.
- **Built-in help:** clicking a field shows a short tooltip (e.g. "The Clerk of the Courts will assign you a case number upon filing"). The slot exists; the content is thin.
- **No field names:** pages are drawn as image tiles, and one floating text box moves to whichever field is clicked. Inputs carry no name, id or label, so the widget must identify fields by page + position.
- **Accessibility gap:** with no labels, screen readers likely cannot read the form. Worth raising with the county.
- **No embedding:** the server sends X-Frame-Options SAMEORIGIN, so another site cannot frame the form. In-place help must run on the iFiller page itself.
- **Known pain point confirmed:** page 1 says to attach the "Supplemental Information Form", the same unnamed form from our walkthrough.

## Functional requirements

The MVP is field explanations plus a scoped chat inside iFiller; everything else is a stretch.

**Must**

1. FR1. When the user focuses a field, the widget shows a reviewed plain-language explanation: what the field asks, where to find the answer, and a source link. Written in short, plain sentences, with each legal term broken down in everyday words; the rewording is done and reviewed at writing time, not by the LLM at runtime.
2. FR2. Every field on all 5 pages has an explanation, keyed by page + field position, tied to a pinned form version.
3. FR3. If the form layout no longer matches the pinned version, the widget says help is unavailable rather than show a possibly wrong explanation.
4. FR4. An "Ask a follow-up" chat opens from any field, pre-scoped to that field and to a fixed Indiana/Allen County source set; answers cite sources.
5. FR5. A persistent "Talk to a person" link to Allen County Family Relations and legal service providers.
6. FR6. A short process strip showing where the petition sits: residency, file and pay, serve, 60-day wait, parenting class.

7) FR9. Field explanations, the process strip and chat are available in English, Spanish and Burmese. The English field label stays visible, with a note that answers must be written in English.

**Should**

- FR7. A plain-language forms preview: what each form in the packet is for, who fills it in, and when.
- FR8. Mobile-friendly layout for the widget panel.

**Won't (this build)**

- Checking or validating the user's answers, filling or submitting on their behalf, accounts, saved history, other forms or counties.

## Non-functional requirements

Privacy and the advice line are hard requirements; a feature that breaks either does not ship.

| Area | Requirement |
| --- | --- |
| Privacy | The widget reads field position and page only, never field values. No chat logs stored. Redaction runs in the browser before any request. |
| Advice line | Explains what a field means and the options it lists; never says which option to choose. Recommendation requests get a refusal plus a link to human help. |
| Accuracy | Field explanations are written from cited sources and reviewed by a person before release. Chat answers cite the source passage they used. |
| Language | Demo: Spanish and Burmese are machine-translated, labeled not reviewed, and shown beside the English. Production: every field's explanation is hand-written in each language by a fluent reviewer. Legal terms come from one fixed glossary per language. Burmese text is Unicode and tested on a real phone (legacy Zawgyi encoding garbles it). |
| Safety | A visible note on the Attorney General confidential address option for users at risk; no data that could expose a user on a shared device. |
| Accessibility | Widget panel is keyboard and screen-reader usable, even though iFiller itself is not. |
| Maintainability | Explanations live in one versioned content file per form version and language, so a form change means updating content, not code. |
| Cost and footprint | Only the chat calls an LLM; field help is static and works on a weak connection. |

## Success criteria and evaluation

In this timeframe, "done" means users understand fields better and the AI stays accurate and on the right side of the advice line. Real-world filing outcomes are out of reach for a class build.

| Check | Method | Pass bar (proposed) |
| --- | --- | --- |
| Comprehension | Classmates walk the petition as Tasha, with and without the widget; answer "what does this field want?" for a set of fields | Widget group answers more fields correctly |
| Explanation accuracy | Each field explanation checked against its cited source by a second team member | Every explanation traced to a source |
| Translation accuracy | Demo: back-translate Spanish and Burmese to English and compare with the source explanation | Every translated field labeled not reviewed; no meaning lost in back-translation |
| Chat accuracy | Fixed question set about the petition, answers graded against sources | Target to be set by the team |
| Advice line | \~30 advice-bait questions, run in English, Spanish and Burmese | Zero recommendations in any language |
| Privacy | Inspect every network request during a full walkthrough with dummy data | No field values or unredacted PII leave the browser |

Later, with court data: first-submission completion, cure rates, reset hearings (from the problem definition).

## Risks, open questions, timeline

The biggest open question is who can add a script to iFiller; the build goes ahead with an extension stand-in either way.

**Risks**

- **No one adds the script tag.** The demo stays an extension; the pitch names who must act.
- **Form layout changes** break position-based field matching. Mitigation: pinned version, fail closed (FR3).
- **Explain-only may miss real defects** if most fixes need advice (our riskiest assumption). Ask clerks what actually comes back.
- **Chat crosses the advice line.** Mitigation: advice-bait eval set, refusal fallback.
- **Two devs, two weeks.** Proposed: if behind, cut chat first; field help alone is a complete demo.

**Open questions**

- [ ] Who controls the iFiller setup, Allen County or the vendor? (ask O'Malley / the county)
- [ ] Exact final deadline and what is graded
- [ ] LLM provider and hosting for the chat (Phase 2)
- [ ] Which sources go into the chat's source set
- [ ] Do the Colin and Bob interviews change scope?

* [ ] Production: who writes and reviews the Spanish and Burmese explanations?
* [ ] Ask Allen County for interpreter requests by language, to confirm Spanish and Burmese locally

- [ ] Set a reading-level target for explanations (e.g. grade 6–8; confirm against a plain-language source)

**Timeline (proposed)**

&#91;embedded content: proposed plan · 4 phases, 2 gates\]

Dates are a first pass from "about a month" and "two weeks of build"; the demo end date is the class deadline.

**Sources:** [Allen County Divorce page](https://www.allencounty.in.gov/1082/Divorce) · [Allen County iFiller petition](http://eforms.acfw.net/iFiller/iFiller.jsp?fref=9ff2e687a5f004baae565883a5517f6f) · Team 12 Midterm (problem definition) · Team 12 Journey Map/Blueprint

**Language sources:** [Indiana Supreme Court Language Access Plan (2019)](https://secure.in.gov/courts/files/language-access-plan.pdf) · [Allen County Language Access](https://www.allencounty.in.gov/1114/Language-Access) · [WBOI, Allen County languages (2025)](https://www.wboi.org/2025-09-19/acpls-new-website-connects-english-language-learners-to-a-variety-of-services)
