# Courtside Assist: pitch

**Catch incomplete filings. Know what the AI misses.**

About 2 minutes, plus demos. The three value points are the same ones the app shows on its login
page and in the Guide (`TAGLINE` and `VALUE` in `src/courtside/app/common.py`); keep them in
sync.

## The story

**1. Problem (20 s).** Agreed-divorce decree packets often arrive incomplete: a missing child
support worksheet, a missing waiver, a case number that doesn't match. Each one costs a round trip
between the filer and the court. AI can catch these. But a court can't adopt a tool that only
reports what it flagged; the risk is in what it misses.

**2. Flags incomplete packets (30 s + demo).** As each packet arrives, the AI checks it
against reason codes, each tied to the court rule or form it comes from. It says where it looked
and gives staff comment wording to send to the filer.
*Demo: demo-10. Don't tick D7, submit, and the AI's flag appears: the petitioner's name is spelled
"Castelalno" on one document. Agree, finish, show the comment wording.*

**3. The turn (5 s).** "So how would a court know when it's wrong?"

**4. Measures what it misses (40 s + demo).** Staff review a random share of packets before seeing
the AI's flags, so a miss is a real miss, not someone agreeing with the AI. Disagreements go to a
referee who doesn't know which answer is the AI's. Results show, per kind of problem, how much the
AI caught and the likely range.
*Demo: demo-09. Tick D13 (lump-sum judgment worded unusually); the AI didn't flag it. Log in as a
referee: answers A and B, no labels. Then Results: the miss is counted.*

**5. People decide (15 s).** The AI never rejects a filing or judges whether
terms are fair. Every review is logged: who, which AI version, what it flagged, what was decided.
Packet content never goes to a public AI service; a court would run the model on its own systems.

**6. Evidence, stated plainly (15 s).** On 260 made-up test packets that the rules author never saw
before freezing the rules, it caught every planted problem. That shows the rules do what the reason code definitions
say. It doesn't show how it does on real filings; the review protocol is how a court would find out.

**7. Close.** "Courts will adopt AI triage. Courtside is how they adopt it with their eyes open."

## Don't claim

- Time or cost savings, or rejection rates: we have no data for either.
- "AI that reviews petitions": it checks paperwork is there and consistent, never fairness.
- 223/223 without the caveat in step 6.

## Scope, if asked

- 6 of 27 reason codes are checked by the AI; reviewers can tick all of them.
- The AI reads structured packet data today, not PDFs.
- The live-review stage is designed for a court to run on its own systems; we haven't run it.
- The hosted demo runs without the AI model, so the one-line explanation on name and case-number
  flags (D7) doesn't appear. The flags themselves come from rules and work the same.
- Every packet is made up. The login is a demo: no passwords.
