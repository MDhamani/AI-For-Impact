# 5. Implementation and scaling recommendations

Team 12 (Rishi Srikaanth, Manav Dhamani, Jonah Chang, Noelle Marcel, Abigail Oliver, Catherine Baeta) · Courtside Assist · 2026-12-17

**Code key:** D1 waiting period (filed before day 60) · D2 hearing waiver missing or unsigned · D4 child support worksheet missing · D5 worksheet not signed by both · D7 caption mismatch (names, case number or court differ between documents) · D11 separate proposed order missing (provisional, not checked) · D12 Notice of Trial Calendar Status missing (provisional, not checked) · D13 money judgment without a Notice of Judgment. "Q" numbers are open questions in the requirements document. The full list of 28 codes is in Section 2.

**Recommendation:** approve a **90-day shadow pilot** of Courtside Assist, with OJA as sponsor and one county as the first site. We suggest Allen County. The pilot is short and run by the court, and it needs staff time, not a software purchase. At day 90, OJA decides to adopt, extend or stop.

## 5.1 Parts of the kit

| Part | Useful without the others? | Cost to adopt |
|---|---|---|
| **Reason codes** (27 + 1 advisory, each tied to a source) | Yes. Staff can code returns and cure orders the same way today, giving Indiana its first count of why decree packets come back. | A checklist and brief training |
| **Review-first audit protocol** | Yes. It can evaluate *any* AI filing-triage tool, including a vendor's. | Reviewer time on sampled packets |
| **Test set + scorer** | Yes. A vendor can be asked to run it and report per-code recall with intervals. | None |
| **Pre-scan + dashboard** | Needs the other three | The pilot readiness steps below |

## 5.2 90-day pilot

| Days | Phase | What happens | Done when |
|---|---|---|---|
| **1–7** | **Charter** | OJA names a pilot lead and a small steering group. A one-page charter fixes scope (the six implemented codes: D1, D2, D4, D5, D7, D13), roles, data handling and the **decision rule, with OJA's thresholds set before any review starts**. | Charter signed |
| **8–14** | **Readiness** | Confirm a court-approved environment; confirm how packets reach the tool (see 5.3); start **baseline timestamps** (received, first review, returned or cured, decree entered); decide whether PDF intake is in scope. Make the rule fixes in 5.4 and record the rules version in the charter. | Environment live; baseline running; intake path agreed |
| **15–30** | **Training and dry run** | Team 12 trains reviewers and the referee on the 10 demo packets and the 260-packet test set. Run one full mock review: blind pass → reveal → referee → Results page. | Mock review completed without help |
| **31–90** | **Shadow pilot** | Court staff run the review-first audit on a random sample. Flags are advisory, and every packet is still reviewed in full as today. | 60 days of reviews logged |
| **90** | **Decision** | OJA receives a short report: per-code misses, precision, automation bias, reviewer minutes per packet, the "problem no code covers" count, and a recommendation to **adopt, extend or stop**. | OJA decision |

**People:** an OJA pilot lead; a county lead; a small review team, for example two reviewers and one referee. The blind reviewer must be a different person from the queue reviewer, and nobody referees their own review. Team 12 handles training and aggregate analysis.

**Team 12 never receives packet data.** Court staff run the review on court systems and share only aggregate metrics.

### Staff time (planning estimate)

These figures are estimates for planning, not measurements. The dashboard records real minutes per packet during the pilot, and the day-90 report replaces them.

| Task | Estimate | Who |
|---|---|---|
| Enter one sampled packet's key fields (dates, support yes/no, captions, signature boxes) | about 5 minutes | Clerk or court staff |
| Blind review of one packet, then accept or reject the flags | 10–15 minutes | Blind reviewer |
| Settle one disagreement | about 5 minutes | Referee |
| Second review for agreement (first 30 packets, then 1 in 5) | 10–15 minutes | Agreement reviewer |
| **Total at about 15 packets a month, 100% sampling** | **roughly 5–7 staff hours a month** | Review team |
| Training (days 15–30) | about 2 hours per person | Team 12 with staff |

## 5.3 Setup decisions (days 8–14)

| Decision | Options | Recommendation |
|---|---|---|
| **Hosting** | Court data centre, government cloud, or an IT-approved workstation | Whatever court IT approves fastest. The app is one Python process with a single database file, and the language model is optional. |
| **How packets get in** | (a) Staff enter the structured fields (dates, support-ordered yes/no, captions, signature boxes) for each sampled packet; (b) build a PDF reader first | **(a) for the pilot.** It takes a few minutes per sampled packet and keeps the pilot to 90 days. A PDF reader is the main item for an extension, and its own accuracy must be measured separately. |
| **Sign-in** | Demo login (names typed in) or the court's sign-in | Use the court's sign-in if it can be connected during readiness. Otherwise, use a fixed list of named accounts set by the pilot lead. The review log must identify real people. |
| **Language model** | None (rules only) or a court-hosted small model for D7 explanations | **Rules only** unless a court-hosted model is already available. The model only explains D7 flags and isn't needed for any decision-rule metric. |
| **Sampling rate** | 40% design value, up to 100% | **100% of the frame during the pilot**, if staff time allows. With a short window, every sampled packet counts (5.5). |

## 5.4 Rule fixes

We recommend these fixes, all found by the edge-case tests (Section 1.2):
1. **Caption check (D7):** when every other document agrees and only the petition differs, put the single flag on the petition. Today the correct documents are flagged instead.
2. **Money-judgment check (D13), misses:** treat any judgment wording plus a dollar amount as a money judgment; count "past-due", "back" and "unpaid" support as arrearage; add "counsel" and "legal" fees; don't let a nearby negation cancel explicit judgment wording.
3. **Money-judgment check (D13), false flags:** don't flag mentions that are denied, waived, reserved, left for later or paid in full, or zero amounts.

The court should decide:
1. **Caption matching:** should dropped leading zeros in case numbers, name suffixes ("Jr.") and long-form court names count as a match?
2. **Money judgments:** does a cash property settlement with no judgment wording need a Notice of Judgment?

Each change follows design record 0011: bump the rules version, add test-set and edge-case variants, rescore, and record the version in the charter. The 0.1.0 results stay on record, so the improvement can be checked.

## 5.5 What the pilot can show

| The pilot *can* show | The pilot *can't* show |
|---|---|
| Whether staff can run review first, then reveal, in a real queue | Certified per-code recall on real filings |
| Reviewer minutes per packet with vs without flags, against the baseline | How the tool performs on PDFs (unless PDF intake is added) |
| Precision: how many flags staff confirm | Performance on rare codes |
| Automation bias: changes after the reveal that the referee judges wrong | Performance in other counties |
| Real misses, including problems the test set doesn't have | |
| How often reviewers find problems no code covers | |

**Per-code recall.** At roughly 15 packets a month in the frame (an estimate; requirements document Q12), 60 days of shadow review gives about 30 packets at 100% sampling, or about 12 at 40%. Only some of those will be defective. That is enough to catch a systematic miss, but too few to put a tight interval on any one code. Per-code recall comes from the test set, and the pilot shows how the tool works in a real queue. A longer audit, more counties or a wider frame would give a usable field miss rate, which is why "extend" is an option at day 90.

**The day-90 decision rule** (set in the charter, before review starts):
1. Critical-code recall (D1, D2, D4) on the test set meets OJA's threshold, judged on the interval's lower bound. Today's lower bounds are 89.4–91.2%.
2. Observed critical-code misses in the field are at or below the limit k that OJA sets.
3. Reviewer time does not rise.

If any condition fails, there is no expansion. Even after adoption, flags are advisory, the tool never rejects, and a person decides every outcome.

## 5.6 Scaling

| Direction | What carries over | What needs work |
|---|---|---|
| **PDF intake** | Rules, dashboard and protocol are unchanged; the reader fills the same packet format | Build the reader and measure its accuracy on its own. D4 depends on reading "support ordered" correctly. |
| **More codes** | The engine takes one function per code | Rules for D10 (proof of service), D3 (agreement signatures and notary) and C6 (blank case number) are cheap and structural. D13 and D8 benefit from a court-hosted model (design record 0003). |
| **Other Indiana counties** | Tiers A–C and statewide tier D codes (statute, Child Support Guideline 3B, Trial Rule 10, Indiana Legal Help packet) | Allen local-rule codes (D10–D13 cite LR02) need a per-county module: tag codes by jurisdiction. |
| **Other case types** | Engine, protocol, dashboard, scorer | New codes. Divorce without children (DN) drops D4–D6. |
| **INfile** | Codes are platform-neutral by design (design record 0002) | Map codes to INfile's clerk-review return reasons once it is live for family filings (requirements document Q4, Q5). |
| **Statewide standard** | OJA could publish the code list and the review-first audit as the way any AI filing tool is evaluated before adoption | Governance of edits: design record 0011 already defines versioning and an edit log. |

**Running costs at scale:** computing costs are small. The model is small and optional, and the rules run on any server. The main costs are **reviewer time** on sampled packets and disputes, and **rule maintenance** as court rules change. Allen's amendments take effect 2027-01-01, so plan a rules review at least once a year and whenever a cited rule changes.

## 5.7 Roles

| Party | During the pilot | After day 90 |
|---|---|---|
| **OJA** | Charter, decision-rule thresholds, the final decision | Whether to keep the kit in-house or include it in a procurement |
| **County** | Its data, its reviewers and every filing outcome | Same |
| **Court staff** | Accepting or rejecting each flag, and the return or cure decision | Same |
| **Team 12** | Training and aggregate analysis | Trains the maintainer OJA names, if needed (Section 6.9) |
| **Any vendor** | — | Its disclosed error rates, measured with this protocol |

## 5.8 Child support worksheet

The statewide Indiana Legal Help agreed-divorce-with-children packet doesn't include the Child Support Obligation Worksheet that Child Support Guideline 3B requires, even though the packet's own decree refers to "the attached" worksheet. We recommend that OJA raise this with Indiana Legal Help and the statewide forms committee, after confirming with county staff how often it causes delays (requirements document Q11, Q15).
