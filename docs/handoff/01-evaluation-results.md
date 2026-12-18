# 1. Evaluation results and test cases

Team 12 (Rishi Srikaanth, Manav Dhamani, Jonah Chang, Noelle Marcel, Abigail Oliver, Catherine Baeta) · Courtside Assist · 2026-12-17

**Code key:** D1 waiting period (filed before day 60) · D2 hearing waiver missing or unsigned · D4 child support worksheet missing · D5 worksheet not signed by both · D7 caption mismatch (names, case number or court differ between documents) · D11 separate proposed order missing (provisional, not checked) · D12 Notice of Trial Calendar Status missing (provisional, not checked) · D13 money judgment without a Notice of Judgment. "Q" numbers are open questions in the requirements document. The full list of 28 codes is in Section 2.

| Test | Question it answers | Result (rules 0.1.0) |
|---|---|---|
| **Test set** (260 synthetic packets, problems planted on purpose) | Do the rules catch what the code definitions describe? | 223 of 223 caught, 0 false flags |
| **Edge-case suite** (81 cases × 6 codes, written to break the rules) | Where do the rules fail? | 62 of 81 cases right · 9 false flags, 8 misses |
| **Robustness** (empty packets, huge text, 50 duplicate documents, non-Latin names) | Does anything crash or slow down? | No crashes; thousands of packets a second |
| **Unit tests** | Does the software behave as specified? | 777 pass |

Rules 0.1.0 is the version frozen (git tag `rules-v0.1`) before the rules author saw the test set. Every result in this section is for that version.

The test that counts for real filings is the **live shadow pilot** (Section 5). It is designed, but it must be run by the court.

---

## 1.1 Test set

### How the test set was built

- Each packet starts clean, and one to three problems are planted in it, so the right answer is known for every packet.
- The file hashes were committed (`benchmark/manifest.json`) before the packets and answers. The scorer checks them and won't score a changed set.
- Rules 0.1.0 were tagged `rules-v0.1` before the rules author saw the generator code or the packets (design record 0009). Packet IDs are random.
- A third of the planted variants were never described to the rules author, for example day 0–6 filings, a waiver with no respondent line, or a judgment with the amount in words.
- Seed `20261113`. Rerun with `uv run python -m courtside.eval benchmark`.

Composition: 260 packets: 60 clean, 180 with one problem, 20 with two or three. Each of the six codes has 30 or more planted instances.

### Results

Scored 2026-12-01 on rules 0.1.0 (commit `d33af0e`):

| Code | What it checks | Planted | Caught | Missed | False flags | Recall (95% range) | Held-out recall |
|---|---|---|---|---|---|---|---|
| D1 | Filed before day 60 | 40 | 40 | 0 | 0 | 100% (91.2–100) | 15/15 |
| D2 | Waiver missing or not signed by both | 39 | 39 | 0 | 0 | 100% (91.0–100) | 13/13 |
| D4 | Support ordered, worksheet missing | 33 | 33 | 0 | 0 | 100% (89.4–100) | 13/13 |
| D5 | Worksheet not signed by both | 33 | 33 | 0 | 0 | 100% (89.4–100) | 11/11 |
| D7 | Caption mismatch across documents | 39 | 39 | 0 | 0 | 100% (91.0–100) | 14/14 |
| D13 | Money judgment, no Notice of Judgment | 39 | 39 | 0 | 0 | 100% (91.0–100) | 14/14 |
| **All** | | **223** | **223** | **0** | **0** | **100% (98.4–100)** | 80/80 |

Ranges are exact two-sided 95% (Clopper–Pearson) intervals. We report them even at 100%, because 33 catches out of 33 is consistent with a true recall as low as 89%. **D1, D2 and D4 are the critical codes.** Under the decision rule (Section 5), OJA compares their *lower* bounds with its threshold.

### Limits of this result

- The packets are clean structured data. Nothing was scanned, handwritten or extracted from a PDF.
- Most planted problems are structural: a document is missing, a signature box is unticked or a date is early. Only the D13 held-out variants test free-text wording.
- The same team wrote the rules and the generator. Freezing the rules first, keeping the authors apart and holding out variants reduce that bias but don't remove it.

It does show that each rule does what its definition says, including on variants the rules author never saw.

### Flags on the right document

| Code | Right document | Why |
|---|---|---|
| D2, D4, D5 | 100% | — |
| D7 | 28 of 39 | All 11 misplaced flags are packets where the petition itself had the error. The rule treats the petition as the reference, so it flagged every *other* document instead. The problem is still caught; the reviewer just has to look at the petition. Recommended fix: when every other document agrees and only the petition differs, point the single flag at the petition. |
| D13 | 0 of 39 | A labeling convention, not a detection error. The flag points at the missing Notice of Judgment, while the test set labels the problem as sitting in the agreement. Pointing at the missing document matches how D2 and D4 work. |

---

## 1.2 Edge-case suite: false positives and false negatives

The test set only contains problems we planted, so we also wrote cases meant to break the rules. Each case changes a clean demo packet and states what a careful reviewer would code. **Every case is scored on all six codes,** so a check that fires where it shouldn't counts as a false flag even when the case is about another code. Rerun with `uv run python scripts/stress_test.py`.

| Batch | What it covers | Cases | Result |
|---|---|---|---|
| **A** | Cases aimed at the caption and money-judgment checks | 20 | 8 right · 6 false flags, 5 misses, 1 wrong document |
| **B** | Boundary cases across all six checks, including packets with two problems | 52 | 45 right · 3 false flags, 3 misses, 1 wrong document |
| **R** | Robustness: no documents, petition only, 50 duplicate waivers, a 200,000-character agreement, non-Latin names, blank text | 9 | 9 right, no crashes |

Per code, across all 81 cases:

| Code | Correct flags | Correct no-flags | False flags | Misses |
|---|---|---|---|---|
| D1 waiting period | 7 | 74 | 0 | 0 |
| D2 hearing waiver | 7 | 74 | 0 | 0 |
| D4 worksheet missing | 5 | 75 | 0 | 1 |
| D5 worksheet signatures | 2 | 79 | 0 | 0 |
| D7 caption match | 13 | 65 | 3 | 0 |
| D13 Notice of Judgment | 8 | 60 | 6 | 7 |

The date, waiver and worksheet signature checks made no errors. Almost all the failures are in the money-judgment check (D13), which reads free text.

### Misses (false negatives)

| Case | Packet says | Missed | Why | Recommended fix |
|---|---|---|---|---|
| Lump-sum judgment | "a lump sum of $4,500, and the Court enters judgment for that sum" | D13 | D13 only looks for arrearage, equalization payments and attorney fees. A judgment for any other sum isn't recognized. | Treat any judgment wording plus a dollar amount as a money judgment |
| Judgment entered | "Judgment in the amount of $2,000 is entered" | D13 | Same reason: no category keyword | Same fix |
| Past-due support | "$2,300 in past-due child support, reduced to judgment" | D13 | "past-due" isn't one of the keywords; only "arrearage" is | Count "past-due", "back" and "unpaid" support as arrearage |
| Counsel fees | "$1,200 toward Petitioner's counsel fees … judgment is entered" | D13 | Only "attorney fees" is recognized | Add "counsel fees" and "legal fees" |
| Double negative | "Neither party waives the arrearage of $3,000 … reduced to judgment" | D13 | A negation word shortly before the keyword blocks the match, and "waives" counts as one | Don't let a nearby negation cancel explicit judgment wording with an amount |
| Unusual judgment wording | "$3,000 for the van, payable as a money judgment" | D13 | No keyword matches | Add the phrase, or use the language-model check planned in design record 0003 |
| Property settlement | "$8,000 as a property settlement within 60 days" | D13, *arguable* | No judgment wording at all. Whether this creates a money judgment under LR02-TR58-20(C) is a legal question. | Court decides; then add or exclude |
| Support field wrong | Agreement orders $142 a week, but the packet's "support ordered" field says no; no worksheet | D4 | D4 trusts that field. A PDF reader that misreads one checkbox would hide every missing worksheet. | Cross-check the field against the agreement text once a PDF reader exists (Section 5.6) |

### False flags (false positives)

| Case | Packet says | False flag | Why | Recommended fix |
|---|---|---|---|---|
| Fees denied | "Each party's request for attorney fees is denied." | D13 | The negation check only looks at words *before* the keyword | Also block on "denied", "waived", "reserved", "determined" and "dismissed" after it |
| Fees reserved | Attorney fees reserved for a later hearing | D13 | Same reason | Same fix |
| Left to the state | "Any child support arrearage shall be determined later by the Title IV-D (state child support) prosecutor." | D13 | Same reason | Same fix |
| Zero arrearage | "The child support arrearage is $0." | D13 | A zero amount isn't treated as "nothing owed" | Block on zero amounts ($0.50 and $1,000.00 would still count) |
| Zero in words | "an arrearage of zero dollars" | D13 | Same reason | Same fix |
| Paid in full | "The prior arrearage has been paid in full." | D13 | "paid in full" isn't recognized as "nothing owed" | Add it to the blocking list |
| Leading zeros | `02D08-2604-DC-101` vs `02D08-2604-DC-000101` | D7, *arguable* | Case numbers must match character for character | Court decides what counts as a match |
| Suffix | "Rowan Quillfeather Jr." on one document only | D7, *arguable* | Any name difference is flagged | Court decides |
| Court long form | "Allen County Superior Court No. 8" vs "Allen Superior Court 8" | D7, *arguable* | Court names aren't mapped to a standard form | Court decides |

### Flag on the wrong document

| Case | Result | Why |
|---|---|---|
| Petitioner's name misspelled on the petition only | D7 flagged the three correct documents, not the petition | Same cause as the 28-of-39 result in Section 1.1: the petition is always the reference |
| Only the petition has a different case number | Same | Same |

Four of the 17 errors are policy calls, not bugs. We left the D7 matching rules and the property-settlement question for the court to decide rather than guessing what a clerk would accept. The rest have a specific recommended fix, listed above. Each fix should be made as a new rules version, rescored on the test set and the edge-case suite, and recorded in the pilot charter before shadow review starts (Section 5.4).

### Cases the rules got right (some examples)

| Case | Result |
|---|---|
| Filed on day 59, day 0, day 59 across New Year, day 59 across 29 February 2028 | Flagged |
| Filed on day 60 or 61 | No flag. Day 60 follows Indiana Code 31-15-2-13 ("at least sixty"); the Indiana Legal Help waiver says "more than sixty", so **the court should confirm**. When day 60 is a Saturday, the evidence notes that Trial Rule 6(A) may move it. |
| Waiver with no signature lines; petitioner signed twice; only respondent signed; two copies each signed by one party | Flagged |
| A signed waiver or worksheet plus an unsigned duplicate | No flag |
| Worksheet filed but unsigned | Signature check (D5) fires, missing-worksheet check (D4) doesn't, which is correct |
| Accents, apostrophes, capitals, extra spaces, lowercase case numbers | No flag |
| Parties swapped on the decree; court changed; blank court; nickname; two documents wrong in different ways; no petition in the packet | Flagged |
| "to equalize the marital estate"; "Mr. Quillfeather owes an arrearage…"; a judgment sentence split over two lines | Flagged |
| "Judgment is entered dissolving the marriage" (no amount); "equalize parenting time"; weekly support only | No flag |
| Arrearage judgment with a Notice of Judgment filed | No flag |
| Two problems in one packet (waiver missing + filed early; judgment + no worksheet) | Both flagged, nothing else |
| 200,000-character agreement with a judgment in the last sentence | Flagged, in well under a second |

### Implications

- We wrote these cases ourselves, so they aren't an independent test. The pilot's blind review is. Court staff can add their own cases to `scripts/stress_test.py`.
- The money-judgment check (D13) depends most on wording. It only knows the three examples in LR02-TR58-20(C): arrearage, equalization payments and attorney fees. These cases can be used to test the fixes above.
- A false flag takes a reviewer a few seconds to dismiss. A miss matters more, but during the pilot staff still review every packet in full.

---

## 1.3 How the tool handles uncertainty

The pre-scan doesn't give probabilities. This is how it handles uncertainty:

| Source of uncertainty | How Courtside Assist handles it |
|---|---|
| **Is the flag right?** | Every flag shows its evidence: the actual values it compared and the rule it relies on, for example *"Packet filed 59 days after the petition (2026-04-02 to 2026-05-31). A summary decree needs at least 60 days (Indiana Code 31-15-2-13)."* The reviewer can check it in seconds and dismiss it. |
| **The law itself is unsettled** | The rule states the open question instead of deciding it. Example: when day 60 falls on a weekend, D1 adds *"whether Trial Rule 6(A) moves that date is an open question for the court"* (requirements document Q16). D7 notes when names "differ only by a middle name or initial." |
| **A check couldn't run** | Each code gets one of three results: *checked*, *not applicable* (for example, D5 when no worksheet exists) or *errored*. An errored or unbuilt check is reported as **"not checked by AI"**, never as clean. One rule crashing doesn't stop the others. |
| **Codes overlap** | A more specific code overrides a less specific one on the same document, but the overridden flag is marked, not deleted. |
| **The language model's explanation** | The local model only explains D7 flags, with the labels *typo*, *middle name or initial*, *likely different person* or ***unclear***. It can't add or remove a flag. **No confidence score is shown**, because a model's self-reported confidence isn't calibrated. If the model call fails, the explanation is marked as errored and the rule's flag stands. Every explanation records the model, runtime, prompt version and its fingerprint. |
| **Automation bias** | The reviewer codes the packet before seeing any tool output, and that pass is locked. Only afterwards are the flags revealed. Changes made after the reveal are logged and checked against the referee's answer. |
| **Reviewer and tool disagree** | A referee sees the two answers as "A" and "B" in random order, without knowing which is the tool, and decides. Recall and precision are scored against the referee's answer. Pending disputes are shown, not counted. |
| **Problems no code covers** | Each review has a "problem no reason code covers" box with free text. The admin view counts how often it's used, as a signal that the code list has gaps. |
| **Small numbers** | Every proportion carries an exact 95% interval, including at zero misses. A code whose two reviewers agree poorly (Cohen's kappa, a standard agreement score, below 0.6) is reported but not scored. Codes still marked provisional (D11, D12) stay out of the main results. |
| **Final say** | The pre-scan never rejects a filing and never recommends rejection. A person decides every outcome. |

---

## 1.4 Demo packets

The 10 hand-made packets in `samples/` load with one click (Admin → Load packets → share 100 → "Load the 10 demo packets").

| Packet | Planted problem | Tool result | Why it's useful |
|---|---|---|---|
| demo-01, demo-02 | None | No flags | Clean packets give no false flags |
| demo-03 | Filed 44 days after the petition | D1 | Date check |
| demo-04 | No Verified Waiver | D2 | Missing document |
| demo-05 | Support ordered, no worksheet | D4 | The main gap in the Indiana Legal Help packet |
| demo-06 | Respondent didn't sign the worksheet | D5 | Signature check |
| demo-07 | Case number differs on the decree | D7 | Caption check |
| demo-08 | Arrearage judgment, no Notice of Judgment | D13 | Local-rule check |
| **demo-09** | Lump-sum judgment outside the three keyword categories ("the Court enters judgment for that sum") | **No flag: a deliberate miss** | The reviewer codes D13, a referee settles it, and the Results page counts the miss |
| demo-10 | Petitioner's name typo ("Castelalno") | D7 + model explanation (local model only) | The explain-only model |

## 1.5 Unit tests

777 automated tests (`uv run pytest`, about 70 seconds) cover each rule's edge cases, the rule engine (preconditions, precedence, crash isolation), the scorer and interval maths, the test-set fingerprint checks, the generator, the taxonomy schema and edit rules, the database (including the rule that a referee can't settle their own review) and the app pages. The language model is replaced by a fake server in tests, so no real model runs.
