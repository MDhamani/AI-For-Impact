# Courtside Assist — Requirements (PRD v0.2)

2026-11-06, updated 2026-11-09 · Rishi Srikaanth (project owner) · Formerly Decree Packet Accountability Kit. Supersedes the earlier Filing Field Helper PRD (`docs/prd.md` on the `main` branch).

Status tags: **[decided]** settled · **[proposed]** drafted, awaiting the project owner's decision · **[pending]** waits on an outside answer · **[verified]** confirmed in official text · **[unverified]** not yet confirmed in an official source

## Glossary

- **Filing Field Helper:** a browser widget, built earlier on `main`, that explains each field of Allen County's divorce petition web form (iFiller) in plain language.
- **DC / DN:** Indiana case-type codes: Domestic Relations with Children (DC) and Domestic Relations No Children (DN). (Administrative Rule 8) [verified]
- **CMS:** case management system, the court's internal case record system. Allen County uses more than one (E-Filing User Guide, p.17).
- **Odyssey:** Tyler Technologies' statewide case management system (CMS). It is not the e-filing layer. Tyler's e-filing product is Odyssey File & Serve.
- **Indiana E-Filing System / EFSP:** filers e-file through an electronic filing service provider (EFSP) into the Indiana E-Filing System. INfile is replacing it (Court Times, Aug 2025; User Guide p.6).
- **INfile:** Indiana's new state-built e-filing system, with its own clerk review application. Go-live for Allen family filings unconfirmed (Q4).
- **IOCT:** Indiana Office of Court Technology. Building INfile.
- **OJA:** Office of Judicial Administration (Indiana Supreme Court). Handles bulk court data requests and houses the AI Governance Committee.
- **ILH:** Indiana Legal Help (indianalegalhelp.org), publisher of the self-help divorce form packets.
- **CCA:** Coalition for Court Access. Under Trial Rule 82, forms adopted by the Supreme Court or the CCA "are sufficient under the rules and must be accepted for filing subject to Rule 88." [verified]
- **IC:** Indiana Code (state statutes), e.g. IC 31-15-2-13.
- **TR:** Indiana Trial Rule, e.g. TR 88.
- **LR02 local rules:** Allen County's local court rules, numbered with the prefix LR02 (e.g. LR02-AR1E-1, LR02-FL00-36).
- **CSOW:** Child Support Obligation Worksheet, required by Child Support Guideline 3B.
- **GAL:** guardian ad litem, appointed by the court to represent a child's interests.
- **Imperative form:** order wording that directs action ("shall pay," "shall have"). LR02-TR58-20(A) requires the separate proposed Order to use it.
- **Notice of Trial Calendar Status:** Allen form (Family Law Local Rules, Appendix B) e-filed with all stipulations under LR02-TR58-20(B). The form is written for attorneys.
- **Envelope:** one e-filing submission; it can hold several documents.
- **Bench disposition:** a case-outcome category in Indiana's caseload reports that, per §1, includes agreed decrees. [unverified: no official definition cited]
- **Canary packet:** a packet with a known defect slipped into the review queue to check that reviewers still catch it.
- **Automation bias:** reviewers trusting the AI's output too much and missing what it misses.
- **Cohen's κ:** a measure of agreement between two reviewers, corrected for chance.
- **Clopper–Pearson:** an exact confidence interval for a proportion, valid at small counts and at zero.

## 1. Problem

**Court side.** Allen County's courts carry more work than their judicial officers can cover. The 2025 Weighted Caseload Measures put need at 30.99 judicial officers against 23.00 held (utilization 1.35); Superior Court 8, which takes self-represented family petitions, is at 1.26. [verified] This measures workload, not delay: weighted caseload "is designed to estimate only the average amount of judicial time required to process the cases filed in a court" (Judicial Resources Report 2026, p.9). The same report names "the number of cases involving pro se litigants … and parties submitting AI-generated materials" as considerations (p.10). No official data shows how often decree packets fail or what defects cost in review time. [unverified]

**Litigant side.** Self-represented petitioners in agreed Indiana divorces with minor children can't reliably tell, before they submit, whether their decree-stage packet is complete.

- 15,779 Indiana divorce/separation cases (DC + DN) had an unrepresented party at some point in 2024: about 27% of DC/DN cases open that year. The share is derived from the 2024 Judicial Service Report tables; the report itself gives no official share. The count doesn't separate petitioner from respondent and excludes defaulted parties. (2024 Judicial Service Report)
- About two-thirds of 2024 DC/DN dispositions were bench dispositions, the category that includes agreed decrees. [unverified: no source cited]
- Under Trial Rule 88, defects become clerk returns or court cure orders, not rejections. Neither is counted or published. [unverified]
- **Documented packet gap:** Indiana Legal Help's "Divorce With Children When Spouses Agree" packet lists 8 forms and says "All forms included in this form packet are required," but the CSOW is not one of them. The decree says support "can be found in the attached Child Support Obligation Worksheet." Child Support Guideline 3B requires the worksheet "in all cases … This includes cases in which agreed orders are submitted," signed by both parties under penalty of perjury.

**National context (non-Indiana):** "The cycle of litigant mistakes and court rejections is taxing for both." (IAALS, Cases Without Counsel, 2016, p.2)

**Goal:** give an Indiana court a reusable way to (1) name decree-packet defects consistently and (2) measure what an AI triage tool misses before trusting it. The AI pre-scan is the system under test, not the product.

**Hypotheses (stated, not claimed in the demo):**

- **H1:** the pre-scan reduces reviewer effort and time. Tested in a pilot with court-staff data against a baseline recorded before go-live (§7).
- **H2:** faster, accurate review helps more people get the legal help they need. Stated, not measured.

## 2. Current process (as-is)

Allen County, self-represented, agreed, with children.

1. [verified] Fill in the ILH packet: Appearance, Civil Appearance (confidential), Verified Petition, Summons.
2. [verified] File on paper or e-file; self-represented filers don't have to e-file (E-Filing User Guide, Sep 2026, p.8). The clerk may reject only for an unpaid fee, the wrong case management system, or the filer's own request (TR 88(A)(1)).
3. [verified] Self-represented DC/DN petitions alternate between Superior Court 8 and Circuit Court (LR02-AR1E-1).
4. [verified] Serve the spouse by certified mail, sheriff, or process server. The Return of Service must be filed (LR02-TR4-4(C)), except when the Allen County Sheriff serves (LR02-TR4-4(A)(2)).
5. [verified] Parenting class: in dissolution or legal separation with children under 17, each party "shall be ordered to attend" court-approved parenting programs unless waived for good cause (LR02-FL00-36). A Certificate of Completion is required only in paternity cases (FL00-36(B)); the sanction for not attending is contempt (FL00-36(C)). It is not a decree condition.
6. [unverified] Wait at least 60 days after the petition is filed (IC 31-15-2-10; citation unverified).
7. [verified] File the final packet:
    - Verified Waiver of Final Hearing: both sign under penalty of perjury, no notary.
    - Settlement Agreement and Decree: notarized; ends with a Judicial Officer line.
    - CSOW: required by Guideline 3B, missing from the packet list.
    - Allen Family Law Local Rules (LR02-TR58-20) add three requirements:
        - (A), p.8: "the terms of the agreement shall be reduced to writing and signed by all parties or their counsel, including the State if it has intervened and the Guardian Ad Litem if one has been appointed. The signed agreement shall be e-filed with the Court. A separate proposed Order including the relevant portions of the agreement in the imperative form shall also be e-filed. The proposed Order shall include instructions regarding the distribution and delivery of the Order pursuant to Trial Rule 72(D)."
        - (B), p.8: a Notice of Trial Calendar Status e-filed with all stipulations (Appendix B form, written for attorneys).
        - (C), p.9: a Notice of Judgment when the agreement creates a money judgment (child support arrearage, property equalization payment, attorney fees).
    - Open conflicts: ILH's combined "Settlement Agreement and Decree" is not a separate proposed Order (Q3). These rules make no exception for self-represented filers (scope, LR02-TR1-1(A), covers DC and DN), yet the User Guide (p.8) says self-represented filers need not e-file (Q13).
8. [verified] Clerk opens the envelope. Unprocessable → returned with 3 business days to cure (TR 88(A)(2)). Once opened, the filing "must be addressed by the Court" (Allen Clerk e-filing updates; see Sources).
9. [unverified] Any completeness check between clerk and judge: no official source.
10. [verified] Judge signs, issues a cure order (3 business days; a cured filing counts as filed on the original date, TR 88(B)), or may refuse the support order without a worksheet (Guideline 3B).
11. [verified] Decree entered. Orders don't go through e-filing; they are emailed "only to the attorneys of record and self-represented litigants on the case, and only if the county is using e-notices" (User Guide, p.16).

## 3. Users and scope

| User | Role in the kit |
| --- | --- |
| Court administrator / OJA AI Governance Committee | Primary reader of the evaluation protocol and dashboard |
| Clerk e-filing staff | Confirm or dismiss flags as reason codes; review the audit sample |
| Judicial officer's staff (Superior Court 8, Circuit Court) | Same as clerk staff, for court-cure codes. [unverified: depends on who reviews (Q1)] |
| Self-represented petitioner and respondent | Not users of the kit. They benefit from one complete defect list, and are served separately by the Filing Field Helper (DEC-5) |

**In scope:** decree-stage packets for agreed DC cases in Allen County (waiver, agreement and decree, proposed Order, CSOW, related notices) and the filing mechanics around them.
**Out of scope:** initial petitions (the Filing Field Helper covers these), including the LR02-TR65-21 automatic restraining order; the LR02-FL00-35 criminal/domestic-violence disclosure; LR02-TR7-6 stipulations for ruling on motions without hearing (not a decree requirement); contested and default cases; substance of agreements; real court data.

## 4. Decisions log

| ID | Decision | Status | ADR | Why / trade-off |
| --- | --- | --- | --- | --- |
| DEC-1 | Direction: an accountability study. Deliverables are the reason-code taxonomy, the evaluation protocol and the benchmark; the AI pre-scan is the system under test | [decided] | — | Fills a gap: no court guidance on measuring AI misses [unverified]. Risk: the course may expect a product (Q10) |
| DEC-2 | Experiment: measure misses with a blind audit that includes packets the scan passed, not flag review alone. Current design: DEC-11 | [decided] | 0007 (supersedes 0004) | Only way to see what the AI misses; costs reviewer time |
| DEC-3 | Rules first; LLM only for fuzzy checks | [decided] | 0003 | Fewer AI errors, easier to defend |
| DEC-4 | Model is court-hosted or government cloud, framed as "closed-and-sequestered" under Indiana's Feb 2026 AI toolkit | [decided] | 0005 | Packets contain confidential data; the toolkit's Buyer's Guide warns against relying on vendor claims |
| DEC-5 | The Filing Field Helper stays in scope as a separate tool for litigants | [decided] | — | Paper filers never reach an e-filing pre-scan |
| DEC-6 | Flags never reject; a person confirms every code; completeness only, never substance. The pre-scan never raises tier A codes. Tier A exists so staff code rejections consistently | [decided] | — | TR 88 limits rejection; stays off the legal-advice line |
| DEC-7 | Taxonomy is platform-neutral and rule-anchored, not tied to the screens of any e-filing product (e.g. Odyssey File & Serve), CMS or INfile | [decided] | 0002 | INfile go-live unconfirmed (Q4) |
| DEC-8 | Synthetic data only, including the demo | [decided] | — | Confidential records under Access to Court Records Rule 5 |
| DEC-9 | Audit sizing: fixed n (~100–150 sampled packets) vs fraction (20%) of all packets | [pending] waits on Q6 | — | Depends on Allen DC decree volume |
| DEC-10 | Dashboard audience and stack | [proposed] | 0006 | Recommends Streamlit: admin metrics view + review-first screen; see §8 |
| DEC-11 | Audit: review first, then reveal, on a random sample of all packets | [decided] | 0007 | Unbiased recall; reference standard never sees AI output; measures automation bias. Costs more reviewer time per sampled packet |
| DEC-12 | MVP scope (§8) | [proposed] | — | Fits 2 developers in about 8 build days; covers the 3 critical codes, one fuzzy check and two local-rule codes |

## 5. Reason-code taxonomy (v0.1)

Indiana publishes no e-filing return-reason list [unverified]. This one is built from TR 88, the E-Filing User Guide (Sep 2026), Guideline 3B, IC 31-15-2-13, the Allen Family Law Local Rules and the ILH packet: 27 codes in 5 tiers (tier E is never coded), plus 1 advisory, structured after Oregon's statewide 27-code list.

**What "can't be processed" means:** TR 88 doesn't define it. The User Guide does in effect: "Filings with documents that do not comply cannot be processed by the e-filing system." Size limits (50 MB per document, 75 MB per envelope) block submission outright, so those filings never reach a clerk.

| Tier | Outcome | Codes | Source | Pre-scan |
| --- | --- | --- | --- | --- |
| A. Clerk reject | Rejected | A1 Fee not paid / waiver not selected · A2 Wrong case management system · A3 Filer requested rejection | TR 88(A)(1) | Never. Staff code these by hand |
| B. Can't be processed | Returned, 3 business days to cure | B1 Corrupt or not viewable · B2 Fillable PDF saved, not printed to PDF (entries missing or editable) · B3 Encrypted, password, embedded files · B4 Illegible or below scan standard (300 DPI, OCR) · B5 Unsupported special characters · B6 Wrong page size or orientation | TR 88(A)(2); User Guide | Rules |
| C. Filing mechanics | Processed, returned for correction [unverified: clerk vs court] | C1 Wrong filing code / description · C2 Proposed order attached to another document instead of filed under its own "Proposed Order" code · C3 Confidential document not filed separately · C4 Party information incomplete · C5 Missing signature on a document not covered by D2, D3 or D5 · C6 Case number or court missing | TR 88(A)(3); User Guide | Rules, partly [unverified: per-code method set in the taxonomy file, ADR 0008] |
| D. Decree completeness | Court cure order or refusal | D1–D8, D10–D13 (detail below) | TR 88(B); Guideline 3B; IC 31-15-2-10 and -13; ILH packet; LR02-TR58-20; LR02-TR4-4 | Rules + LLM (D7, D8, D13) |
| E. Substance | Judge decides | Not coded: fairness of terms, best interests | — | Never |

Tier D detail:

| Code | Defect | Source | Method |
| --- | --- | --- | --- |
| D1 | Filed before day 60 | IC 31-15-2-10 [unverified: statute text not checked] | Rules |
| D2 | Waiver missing or not signed by both | IC 31-15-2-13 [unverified: statute text not checked]; ILH packet | Rules |
| D3 | Agreement/decree not signed by both, or by the State/guardian ad litem where required (LR02-TR58-20(A)), or not notarized | ILH packet; LR02-TR58-20(A) | Rules (LLM for scanned notary blocks, §6) |
| D4 | CSOW missing | Guideline 3B (no Allen local rule requires it for agreed decrees; LR02-TR26-9 covers only hearings on provisional orders or modification) | Rules |
| D5 | CSOW not signed by both | Guideline 3B | Rules |
| D6 | Support ≠ worksheet, or deviation with no reason | Guideline 3B | Rules |
| D7 | Names, children or dates don't match across documents | ILH packet [unverified: no rule text cited for cross-document consistency] | Rules + LLM |
| D8 | Custody, parenting time or insurance section blank | ILH packet | Rules + LLM |
| D10 | Return of service missing (not required for sheriff service) | LR02-TR4-4(C), (A)(2) | Rules |
| D11 | No separate proposed order in imperative form [provisional: conflicts with ILH combined form, Q3] | LR02-TR58-20(A) | Rules |
| D12 | Notice of Trial Calendar Status missing [provisional: applicability to self-represented filers, Q13] | LR02-TR58-20(B) | Rules |
| D13 | Agreement creates a money judgment but no Notice of Judgment | LR02-TR58-20(C) | Rules + LLM |

**Advisory (not counted, never blocks):** parenting-class attendance (LR02-FL00-36). Formerly D9; the ID is not reused.

**Precedence:** when codes overlap, use the most specific one.

## 6. How the pre-scan works

1. Packet filed → rule checks (tiers B, C, D) → LLM checks for fuzzy items (D7 near-matches, D8 free-text sections, D13 money-judgment terms, scanned notary blocks). The pre-scan never raises tier A codes.
2. Any flag → flagged queue; staff confirm or dismiss each flag as a reason code.
3. Audit (ADR 0007): a simple random sample of all packets, flagged and unflagged, is reviewed blind first. The reviewer codes the full checklist and locks it, then the flags are revealed and the reviewer confirms or dismisses each.
4. Confirmed codes feed the dashboard.

## 7. Evaluation protocol

Design: ADR 0007.

- **Unit:** packet × reason code. Report per code and per packet.
- **Critical codes:** D1 (filed before day 60), D2 (waiver), D4 (CSOW missing).
- **Reference standard:** the reviewer's blind first pass, locked before any AI output is shown. Two reviewers on a subset; report Cohen's κ. A code reviewers can't agree on can't be scored.
- **Phase A — benchmark (synthetic):** planted-defect packets, ≥30 instances per critical code. 30/30 → two-sided 95% lower bound 88.4% (Clopper–Pearson). The benchmark is frozen before rules are written, or authored by a different person than the rules.
- **Phase B — shadow pilot:** review first, then reveal, on a simple random sample of all packets. Changes from the locked pass after reveal are the automation-bias measure. Canary packets are designed, not run: fake filings in a real court queue would enter court records.
- **Pilot baseline:** record timestamps (received, first review, returned or cured, decree entered) before go-live, so H1 can be tested.
- **Metrics:** miss rate and recall in the audit sample; precision (confirmed ÷ flagged); per-code recall (benchmark); changes after reveal; reviewer minutes per packet; cure outcomes.
- **Sample size:** to estimate miss rate p ± e at 95%, n ≈ 1.96² · p(1−p) / e² (p = 10%, ±5% → ~139). At realistic rates for rare critical codes, a field sample this size sees too few misses to certify per-code recall; per-code claims rest on the benchmark. Report two-sided Clopper–Pearson exact intervals throughout, including at zero misses.
- **Decision rule (set before use):** stay in shadow mode until the 95% upper bound on misses for critical codes is below a threshold the court sets, and reviewer time doesn't rise.
- **Accountability log:** per packet, record model version, codes flagged, reviewer decision and reviewer identity. Staff own the return; the court owns the threshold; a vendor owns its disclosed error rates.

## 8. Deliverables and build plan

**MVP scope (DEC-12) [proposed]:** 2 developers, about 8 build days.

| # | Deliverable | MVP | Notes |
| --- | --- | --- | --- |
| 1 | Reason-code taxonomy v0.1 + plain-language comment template per code | All codes, as JSON (schema: ADR 0008) | §5 |
| 2 | Evaluation protocol (4–6 pages + 1-page summary) | Full write-up; Phase B designed, not run | §7 |
| 3 | Synthetic planted-defect benchmark + datasheet | D1, D2, D4, D7, D11, D13 | Fictional parties; filled ILH forms; frozen or split authors (ADR 0007); generator design ADR 0009 |
| 4 | Pre-scan (system under test): extractor, rule engine, LLM checks | Rules for the 6 benchmark codes; LLM for D7 only | A local open-weight model stands in for the court-hosted one (ADR 0010) |
| 5 | Web dashboard | Streamlit: admin metrics view + review-first screen | [proposed] DEC-10, ADR 0006 |
| 6 | One-page packet completeness checklist for filers | Dropped | CCA and ILH control the official forms |

Order: taxonomy → protocol → benchmark → pre-scan → dashboard → eval run.

## 9. Decision map (open questions)

| Q | Question | Current answer | Ask | If → then | When |
| --- | --- | --- | --- | --- | --- |
| Q1 | Does anyone check decree packets between clerk and judge? | [unverified] | Allen court staff (Superior Court 8, Circuit Court) | Court staff do → target them. No one → target clerk intake + chambers; report the gap as a finding | By 2026-11-13 |
| Q2 | Most common decree defects; returns vs cure orders? | Rules say mostly court-side; no data | Clerk's office, court staff | Returns dominate → weight tiers B/C. Cure orders dominate → weight tier D | Tiers now; weights before build |
| Q3 | Does ILH's combined "Settlement Agreement and Decree" satisfy LR02-TR58-20(A)? | [verified] The rule requires "A separate proposed Order including the relevant portions of the agreement in the imperative form." The ILH packet combines agreement and decree in one form. Whether Allen accepts it is [unverified] | Allen court staff; ILH | Combined form accepted → retire D11. Separate order required → D11 firm; report as a packet gap beside the CSOW | Before build |
| Q4 | Is INfile live for Allen family filings? | [unverified] Last official go-live date is "Spring 2026" (Indiana e-filing changes page) | IOCT (INfile team) | Live → map codes to its clerk review app. Not → stay platform-neutral | Before build |
| Q5 | Who configures return reasons? | [unverified] | IOCT, clerk | Central → one statewide pitch. County → Allen pilot | Before build |
| Q6 | Allen DC decree volume | In the 2024 caseload Excel, not yet pulled | Team (download) | ≥100/month → fixed n. Lower → fraction pooled over months | By 2026-11-13 |
| Q7 | Is a parenting-class certificate a decree gate? | Answered [verified]: no. LR02-FL00-36 orders attendance in dissolution; the certificate is required only in paternity; the sanction is contempt. D9 is now advisory | — | — | Answered 2026-11-09 |
| Q8 | Return notice content; missed cure windows? | Subject line known; no data | Clerk's office | Free-text and often missed → add a return-notice template. Else drop | Before build |
| Q9 | Does Indiana AI policy allow a court-hosted pre-scan? | The AI toolkit allows court-adopted tools with safeguards, court by court | IOCT / AI Governance Committee | Fits → keep the DEC-4 framing. Allen has no AI policy → recommend it adopt one using the AI toolkit's checklist first | By 2026-11-13 |
| Q10 | Will the course accept protocol + taxonomy + benchmark as the build? | [unverified] | Instructor | Yes → as planned. No → make the dashboard or the Filing Field Helper the shipped artifact | By 2026-11-13 |
| Q11 | Is the CSOW omission intentional; does it cause returns or refusals? | Gap documented; impact [unverified] | ILH/CCA; court staff | Confirmed → headline finding + recommend a packet fix. Courts supply it → demote | By 2026-11-13 |
| Q12 | Share of self-represented filings on paper | [unverified] | Clerk's office | High → the Filing Field Helper matters more. Low → focus on the clerk side | Before build |
| Q13 | Does the LR02-TR58-20(B) Notice of Trial Calendar Status apply to self-represented agreed decrees? | [unverified] The rules make no self-represented exception, but the Appendix B form is written for attorneys and the User Guide (p.8) says self-represented filers need not e-file | Allen court staff; clerk's office | Applies → D12 firm. Doesn't → retire D12 | Before build |

**Outreach notes:** the current Allen County Clerk's term ends in 2026, with a new clerk from January 2027 [unverified], so address letters to the Allen County Clerk's office, not a person. Don't request case data; bulk data goes through OJA under Administrative Rule 9(F).

## 10. Risks

- **Course mismatch:** a method may read as "no build." Mitigation: get Q10 answered by 2026-11-13; make the dashboard the visible artifact.
- **No court response before deadlines.** Mitigation: every unknown is a ranked question in §9; the kit works on rules alone.
- **Synthetic realism.** The benchmark may not match the real defect mix. Mitigation: state it; weight by Q2 when known.
- **Benchmark built by the team that writes the rules.** Planted defects may match what the rules already catch, inflating recall. Mitigation: freeze the benchmark before rules are written, or split authors (ADR 0007).
- **Automation bias in review.** Mitigation: review first, then reveal (ADR 0007); changes after reveal are measured. Canary packets designed, not run.
- **Moving rules:** TR 86 (Jan 2026), TR 87 (Aug 2026), Allen amendments effective Jan 1, 2027. Re-pull text before citing.

## 11. To verify before citing

- IC 31-15-2-10 and -13: statute text not yet checked against iga.in.gov.
- Order 26S-MS-8 effective date (the order says Aug 1, 2026).
- §1: Indiana courts don't measure packet failure; clerk returns and cure orders are not counted or published.
- §1: about two-thirds of 2024 DC/DN dispositions were bench dispositions (no source yet).
- §2 step 6: the 60-day wait and its statute (IC 31-15-2-10).
- §4 DEC-1: no court guidance exists on measuring AI misses.
- §5: Indiana publishes no e-filing return-reason list.
- §9 outreach: Allen County Clerk term end (2026) and handover (January 2027).
- Glossary: definition of bench disposition.
- Source link needed: TR 87; Indiana's AI toolkit itself (only the Court Times article is linked); the toolkit's Buyer's Guide; Order 26S-MS-8; IC 31-15-2-10 and IC 31-15-2-13.
- Unread leads: IOCS 2024/2025 Pending/Incoming/Disposed Excel (Allen DC clearance); CCA 2018 annual report; Commission on Indiana's Legal Future 2025 report; NCSC/IAALS Landscape of Domestic Relations Cases (2018); Allen County Divorce page listing the worksheet (returned 403, unread).

## Sources

- [2024 Indiana Judicial Service Report](https://secure.in.gov/courts/iocs/files/2024-indiana-judicial-service-report.pdf) · [2024 trial court statistics (Excel)](https://www.in.gov/courts/iocs/statistics/trial-probation/2024) · [2025 Weighted Caseload Measures (amended 7/16/2026)](https://www.in.gov/dA/cd7b969ee5/courtmgmt-2025-weighted-caseload-measures.pdf?language_id=1) · [Judicial Resources Report 2026](https://www.in.gov/courts/iocs/files/judicial-resources-report-2026.pdf)
- [Trial Rule 88](https://rules.incourts.gov/Content/trial/rule88/current.htm) · [Trial Rule 86](https://rules.incourts.gov/Content/trial/rule86/current.htm) · [Trial Rule 82](https://rules.incourts.gov/Content/trial/rule82/current.htm) · [Child Support Guideline 3B](https://rules.incourts.gov/Content/child-support/guideline3b/current.htm) · [Access to Court Records Rule 5](https://www.in.gov/courts/iocs/files/pubs-trial-court-acr-rule-5.pdf) · [Administrative Rule 8](https://rules.incourts.gov/Content/admin/rule8/current.htm) · [Administrative Rule 9](https://rules.incourts.gov/Content/admin/rule9/current.htm)
- [Indiana E-Filing User Guide (Sep 2026)](https://www.in.gov/courts/files/efiling-user-guide.pdf) · [Indiana e-filing changes (INfile)](https://secure.in.gov/courts/efiling/2025) · [Court Times: INfile (Aug 2025)](https://times.courts.in.gov/2025/08/06/writing-a-new-chapter) · [Court Times: AI toolkit (Feb 2026)](https://times.courts.in.gov/2026/02/17/ai-toolkit)
- [ILH Divorce With Children When Spouses Agree packet](https://indianalegalhelp.org/wp-content/uploads/2025/02/Divorce-With-Children-When-Spouses-Agree-202509.pdf)
- [Allen Family Law Local Rules (effective Aug 1, 2020, amended through July 1, 2026)](https://www.allencounty.in.gov/DocumentCenter/View/11863) · [Allen County: Dissolution of Marriage](https://www.allencounty.in.gov/1097/Dissolution-of-Marriage) · [Allen County: Divorce](https://www.allencounty.in.gov/1082/Divorce) · [Allen Civil Local Rules (Jul 2026)](https://allencounty.in.gov/DocumentCenter/View/11861/Civil-Local-Rules-Effective-07012026-PDF?bidId=) · [Allen Clerk e-filing updates](https://allencountyclerk.in.gov/wp-content/uploads/2026/07/Compilation-E-Filing-Updates-1-2022.7-2026.pdf) · [Allen Superior/Circuit case assignment order (22S-MS-244)](https://secure.in.gov/courts/files/order-local-rules-2022-22S-MS-244.pdf)
- [Oregon OJD e-filing acceptance standards](https://www.courts.Oregon.gov/services/online/Documents/eFile/OJD-Policy-and-Standards-for-Acceptance-of-Electronic-Filings-in-the-Oregon-Circuit-Courts.pdf) (model for the code structure)
- National (non-Indiana): [IAALS, Cases Without Counsel (2016)](https://iaals.du.edu/sites/default/files/documents/publications/cases_without_counsel_research_report.pdf)
