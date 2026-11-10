# Courtside Assist — Requirements (PRD v0.2)

2026-11-06, updated 2026-11-09 · Rishi Srikaanth (project owner) · Formerly Decree Packet Accountability Kit. Supersedes the earlier Filing Field Helper PRD (`docs/prd.md` on the `main` branch).

Status tags: **[decided]** settled · **[proposed]** drafted, awaiting the project owner's decision · **[pending]** waits on an outside answer · **[verified]** confirmed in official text · **[unverified]** not yet confirmed in an official source

## Glossary

- **Filing Field Helper:** a browser widget, built earlier on `main`, that explains each field of Allen County's divorce petition web form (iFiller) in plain language.
- **DC / DN:** Indiana case-type codes for dissolution of marriage with children (DC) and without children (DN). [unverified: expansion not stated in an official source we cite]
- **IOCT:** Indiana Office of Court Technology. Building INfile.
- **OJA:** Office of Judicial Administration (Indiana Supreme Court). Handles bulk court data requests and houses the AI Governance Committee.
- **INfile:** Indiana's new state-built e-filing system, with its own clerk review application. Go-live for Allen family filings unconfirmed (Q4).
- **Odyssey / Tyler:** the current e-filing service (Odyssey File & Serve), provided by the vendor Tyler. INfile is meant to replace it.
- **ILH:** Indiana Legal Help (indianalegalhelp.org), publisher of the self-help divorce form packets.
- **CCA:** organization that, with ILH, controls the official forms. [unverified: expansion not stated in the repo]
- **IC:** Indiana Code (state statutes), e.g. IC 31-15-2-13.
- **TR:** Indiana Trial Rule, e.g. TR 88.
- **LR02 local rules:** Allen County's local court rules, numbered with the prefix LR02 (e.g. LR02-AR1E-1, LR02-FL00-36).
- **CSOW:** Child Support Obligation Worksheet, required by Child Support Guideline 3B.
- **Envelope:** one e-filing submission; it can hold several documents.
- **Bench disposition:** a case-outcome category in Indiana's caseload reports that, per §1, includes agreed decrees. [unverified: no official definition cited]
- **Rule of three:** if 0 events occur in n trials, the 95% upper bound on the event rate is about 3/n.
- **Canary packet:** a packet with a known defect slipped into the review queue to check that reviewers still catch it.
- **Automation bias:** reviewers trusting the AI's output too much and missing what it misses.
- **Cohen's κ:** a measure of agreement between two reviewers, corrected for chance.
- **Clopper–Pearson:** an exact confidence interval for a proportion, valid at small counts and at zero.

## 1. Problem

Self-represented petitioners in agreed Indiana divorces with minor children can't reliably tell, before they submit, whether their decree-stage packet is complete. Indiana courts don't measure how often these packets fail. [unverified]

- 15,779 Indiana divorce/separation cases (DC + DN) had an unrepresented party at some point in 2024: about 27% of DC/DN cases open that year. The share is derived from the 2024 Judicial Service Report tables; the report itself gives no official share. The count doesn't separate petitioner from respondent and excludes defaulted parties. (2024 Judicial Service Report)
- About two-thirds of 2024 DC/DN dispositions were bench dispositions, the category that includes agreed decrees. [unverified: no source cited]
- Under Trial Rule 88, defects become clerk returns or court cure orders, not rejections. Neither is counted or published. [unverified]
- **Documented packet gap:** Indiana Legal Help's "Divorce With Children When Spouses Agree" packet lists 8 forms and says "All forms included in this form packet are required," but the CSOW is not one of them. The decree says support "can be found in the attached Child Support Obligation Worksheet." Child Support Guideline 3B requires the worksheet "in all cases … This includes cases in which agreed orders are submitted," signed by both parties under penalty of perjury.
- Allen County courts are over capacity: 31.25 judicial officers' worth of work for 23.01 officers (utilization 1.36). Superior Court 8, which takes self-represented family petitions, is at 1.29. (2024 Weighted Caseload Measures)

**Goal:** give an Indiana court a reusable way to (1) name decree-packet defects consistently and (2) measure what an AI triage tool misses before trusting it. The AI pre-scan is the system under test, not the product.

## 2. Current process (as-is)

Allen County, self-represented, agreed, with children.

1. [verified] Fill in the ILH packet: Appearance, Civil Appearance (confidential), Verified Petition, Summons.
2. [verified] File on paper or e-file; self-represented filers don't have to e-file (E-Filing User Guide, Sep 2026). The clerk may reject only for an unpaid fee, the wrong case management system, or the filer's own request (TR 88(A)(1)).
3. [verified] Self-represented DC/DN petitions alternate between Superior Court 8 and Circuit Court (LR02-AR1E-1).
4. [verified] Serve the spouse by certified mail, sheriff, or process server; file the return of service.
5. [unverified] Parenting class: "may be required" (Allen County site). The family local rule (LR02-FL00-36) orders it for children under 17; confirm the exact text and whether it gates the decree.
6. [unverified] Wait at least 60 days after the petition is filed (IC 31-15-2-10; citation unverified).
7. [verified] File the final packet:
    - Verified Waiver of Final Hearing: both sign under penalty of perjury, no notary.
    - Settlement Agreement and Decree: notarized; ends with a Judicial Officer line.
    - CSOW: required by Guideline 3B, missing from the packet list.
8. [verified] Clerk opens the envelope. Unprocessable → returned with 3 business days to cure (TR 88(A)(2)). Once opened, the filing "must be addressed by the Court" (Allen Clerk e-filing updates; see Sources).
9. [unverified] Any completeness check between clerk and judge: no official source.
10. [verified] Judge signs, issues a cure order (3 business days; a cured filing counts as filed on the original date, TR 88(B)), or may refuse the support order without a worksheet (Guideline 3B).
11. [verified] Decree entered. Orders don't go through e-filing; e-mail notice depends on whether the county uses e-notices.

## 3. Users and scope

| User | Role in the kit |
| --- | --- |
| Court administrator / OJA AI Governance Committee | Primary reader of the evaluation protocol and dashboard |
| Clerk e-filing staff | Confirm or dismiss flags as reason codes; review the audit sample |
| Judicial officer's staff (Superior Court 8, Circuit Court) | Same as clerk staff, for court-cure codes. [unverified: depends on who reviews (Q1)] |
| Self-represented petitioner and respondent | Not users of the kit. They benefit from one complete defect list, and are served separately by the Filing Field Helper (DEC-5) |

**In scope:** decree-stage packets for agreed DC cases in Allen County (waiver, agreement and decree, CSOW) and the filing mechanics around them.
**Out of scope:** initial petitions (the Filing Field Helper covers these), contested and default cases, substance of agreements, real court data.

## 4. Decisions log

| ID | Decision | Status | ADR | Why / trade-off |
| --- | --- | --- | --- | --- |
| DEC-1 | Direction: an accountability study. Deliverables are the reason-code taxonomy, the evaluation protocol and the benchmark; the AI pre-scan is the system under test | [decided] | — | Fills a gap: no court guidance on measuring AI misses [unverified]. Risk: the course may expect a product (Q10) |
| DEC-2 | Experiment: review all flagged packets plus a blind random sample of unflagged ones | [decided] | 0004 | Only way to see what the AI misses; costs clerk time |
| DEC-3 | Rules first; LLM only for fuzzy checks | [decided] | 0003 | Fewer AI errors, easier to defend |
| DEC-4 | Model is court-hosted or government cloud, framed as "closed-and-sequestered" under Indiana's Feb 2026 AI toolkit | [decided] | 0005 | Packets contain confidential data; the toolkit's Buyer's Guide warns against relying on vendor claims |
| DEC-5 | The Filing Field Helper stays in scope as a separate tool for litigants | [decided] | — | Paper filers never reach an e-filing pre-scan |
| DEC-6 | Flags never reject; a person confirms every code; completeness only, never substance | [decided] | — | TR 88 limits rejection; stays off the legal-advice line |
| DEC-7 | Taxonomy is platform-neutral and rule-anchored, not tied to Odyssey or INfile screens | [decided] | 0002 | INfile go-live unconfirmed (Q4) |
| DEC-8 | Synthetic data only, including the demo | [decided] | — | Confidential records under Access to Court Records Rule 5 |
| DEC-9 | Audit sizing: fixed n (~100–150 unflagged packets) vs fraction (20%) | [pending] waits on Q6 | — | Depends on Allen DC decree volume |
| DEC-10 | Dashboard audience and stack | [proposed] | 0006 | Options in ADR 0006; see §8 |

## 5. Reason-code taxonomy (v0.1)

Indiana publishes no e-filing return-reason list [unverified]. This one is built from TR 88, the E-Filing User Guide (Sep 2026), Guideline 3B, IC 31-15-2-13 and the ILH packet: 25 codes in 5 tiers, structured after Oregon's statewide 27-code list.

**What "can't be processed" means:** TR 88 doesn't define it. The User Guide does in effect: "Filings with documents that do not comply cannot be processed by the e-filing system." Size limits (50 MB per document, 75 MB per envelope) block submission outright, so those filings never reach a clerk.

| Tier | Outcome | Codes | Source | Pre-scan |
| --- | --- | --- | --- | --- |
| A. Clerk reject | Rejected | A1 Fee not paid / waiver not selected · A2 Wrong case management system · A3 Filer requested rejection | TR 88(A)(1) | No (e-filing system) |
| B. Can't be processed | Returned, 3 business days to cure | B1 Corrupt or not viewable · B2 Fillable PDF saved, not printed to PDF (entries missing or editable) · B3 Encrypted, password, embedded files · B4 Illegible or below scan standard (300 DPI, OCR) · B5 Unsupported special characters · B6 Wrong page size or orientation | TR 88(A)(2); User Guide | Rules |
| C. Filing mechanics | Processed, returned for correction [unverified: clerk vs court] | C1 Wrong filing code / description · C2 Proposed order attached to another document instead of filed under its own "Proposed Order" code · C3 Confidential document not filed separately · C4 Party information incomplete · C5 Missing signature · C6 Case number or court missing | TR 88(A)(3); User Guide | Rules, partly |
| D. Decree completeness | Court cure order or refusal | D1 Filed before day 60 · D2 Waiver missing or not signed by both · D3 Agreement/decree not signed by both or not notarized · D4 CSOW missing · D5 CSOW not signed by both · D6 Support ≠ worksheet, or deviation with no reason · D7 Names, children or dates don't match across documents · D8 Custody, parenting time or insurance section blank · D9 Parenting-class certificate (provisional, pending Q7) · D10 Return of service missing [unverified] | TR 88(B); Guideline 3B; IC 31-15-2-13; ILH packet | Rules + LLM (D7, D8) |
| E. Substance | Judge decides | Not coded: fairness of terms, best interests | — | Never |

## 6. How the pre-scan works

1. Packet filed → rule checks (tiers B, C, D) → LLM checks for fuzzy items (D7 near-matches, D8 free-text sections, scanned notary blocks).
2. Any flag → flagged queue. No flag → passed; a blind random sample of passed packets joins the review queue.
3. Clerk or court staff confirm or dismiss each flag as a reason code, without knowing which packets the scan passed.
4. Confirmed codes feed the dashboard.

## 7. Evaluation protocol

- **Unit:** packet × reason code. Report per code and per packet.
- **Critical codes:** D1 (filed before day 60), D2 (waiver), D4 (CSOW missing).
- **Reference standard:** staff determination using the taxonomy, blind to the AI output. Two reviewers on a subset; report Cohen's κ. A code reviewers can't agree on can't be scored.
- **Phase A — benchmark (synthetic):** planted-defect packets, ≥30 instances per critical code. 30/30 caught → recall lower bound ≈ 90% (rule of three).
- **Phase B — shadow mode:** flagged queue + blind audit sample, plus a few canary packets to measure reviewer vigilance (automation bias).
- **Metrics:** miss rate in the audit sample; estimated recall; precision (confirmed ÷ flagged); per-code recall; reviewer minutes per packet; cure outcomes.
- **Sample size:** to estimate miss rate p ± e at 95%, n ≈ 1.96² · p(1−p) / e² (p = 10%, ±5% → ~139). Zero misses in n → upper bound ≈ 3/n. Report Clopper–Pearson exact intervals.
- **Decision rule (set before use):** stay in shadow mode until the 95% upper bound on misses for critical codes is below a threshold the court sets, and reviewer time doesn't rise.
- **Accountability log:** per packet, record model version, codes flagged, reviewer decision and reviewer identity. Staff own the return; the court owns the threshold; a vendor owns its disclosed error rates.

## 8. Deliverables and build plan

| # | Deliverable | Notes |
| --- | --- | --- |
| 1 | Reason-code taxonomy v0.1 + plain-language comment template per code | §5 |
| 2 | Evaluation protocol (4–6 pages + 1-page summary) | §7 |
| 3 | Synthetic planted-defect benchmark + datasheet | Fictional parties; filled ILH forms |
| 4 | Pre-scan (system under test): extractor, rule engine, LLM checks | A local open-weight model stands in for the court-hosted one |
| 5 | Web dashboard | [proposed] DEC-10, ADR 0006: audience (admin view vs clerk queue + admin) and stack (Streamlit / FastAPI + React / static HTML) |
| 6 | One-page packet completeness checklist for filers | Optional; ILH/CCA control the official forms |

Order: taxonomy → protocol → benchmark → pre-scan → dashboard → eval run.

## 9. Decision map (open questions)

Q3 (whether the ILH combined agreement-and-decree form conflicts with a separate-proposed-order rule) is closed: that rule is in Allen's Civil Local Rules, which "shall not apply to family" cases. The related filing-code issue is covered by code C2.

| Q | Question | Current answer | Ask | If → then | When |
| --- | --- | --- | --- | --- | --- |
| Q1 | Does anyone check decree packets between clerk and judge? | [unverified] | Allen court staff (Superior Court 8, Circuit Court) | Court staff do → target them. No one → target clerk intake + chambers; report the gap as a finding | By 2026-11-13 |
| Q2 | Most common decree defects; returns vs cure orders? | Rules say mostly court-side; no data | Clerk's office, court staff | Returns dominate → weight tiers B/C. Cure orders dominate → weight tier D | Tiers now; weights before build |
| Q4 | Is INfile live for Allen family filings? | [unverified] Last official go-live date is "Spring 2026" (Indiana e-filing changes page) | IOCT (INfile team) | Live → map codes to its clerk review app. Not → stay platform-neutral | Before build |
| Q5 | Who configures return reasons? | [unverified] | IOCT, clerk | Central → one statewide pitch. County → Allen pilot | Before build |
| Q6 | Allen DC decree volume | In the 2024 caseload Excel, not yet pulled | Team (download) | ≥100/month → fixed n. Lower → fraction pooled over months | By 2026-11-13 |
| Q7 | Is a parenting-class certificate a decree gate? | [unverified] | Court staff; family local rules | Gate → keep D9 as a tier-D code. Not → demote D9 to an advisory flag | Before build |
| Q8 | Return notice content; missed cure windows? | Subject line known; no data | Clerk's office | Free-text and often missed → add a return-notice template. Else drop | Before build |
| Q9 | Does Indiana AI policy allow a court-hosted pre-scan? | The AI toolkit allows court-adopted tools with safeguards, court by court | IOCT / AI Governance Committee | Fits → keep the DEC-4 framing. Allen has no AI policy → recommend it adopt one using the AI toolkit's checklist first | By 2026-11-13 |
| Q10 | Will the course accept protocol + taxonomy + benchmark as the build? | [unverified] | Instructor | Yes → as planned. No → make the dashboard or the Filing Field Helper the shipped artifact | By 2026-11-13 |
| Q11 | Is the CSOW omission intentional; does it cause returns or refusals? | Gap documented; impact [unverified] | ILH/CCA; court staff | Confirmed → headline finding + recommend a packet fix. Courts supply it → demote | By 2026-11-13 |
| Q12 | Share of self-represented filings on paper | [unverified] | Clerk's office | High → the Filing Field Helper and checklist matter more. Low → focus on the clerk side | Before build |

**Outreach notes:** the current Allen County Clerk's term ends in 2026, with a new clerk from January 2027 [unverified], so address letters to the Allen County Clerk's office, not a person. Don't request case data; bulk data goes through OJA under Administrative Rule 9(F).

## 10. Risks

- **Course mismatch:** a method may read as "no build." Mitigation: get Q10 answered by 2026-11-13; make the dashboard the visible artifact.
- **No court response before deadlines.** Mitigation: every unknown is a ranked question in §9; the kit works on rules alone.
- **Synthetic realism.** The benchmark may not match the real defect mix. Mitigation: state it; weight by Q2 when known.
- **Automation bias in review.** Mitigation: blind audit + canary packets.
- **Moving rules:** TR 86 (Jan 2026), TR 87 (Aug 2026), Allen amendments effective Jan 1, 2027. Re-pull text before citing.

## 11. To verify before citing

- IC 31-15-2-10 and -13: statute text not yet checked against iga.in.gov.
- Allen Family Law Local Rules exact text (FL00-36, TR58-20, TR65-21, TR7-6).
- Order 26S-MS-8 effective date (the order says Aug 1, 2026).
- §1: Indiana courts don't measure packet failure; clerk returns and cure orders are not counted or published.
- §1: about two-thirds of 2024 DC/DN dispositions were bench dispositions (no source yet).
- §2 step 6: the 60-day wait and its statute (IC 31-15-2-10).
- §4 DEC-1: no court guidance exists on measuring AI misses.
- §5: Indiana publishes no e-filing return-reason list.
- §9 outreach: Allen County Clerk term end (2026) and handover (January 2027).
- Glossary: DC/DN and CCA expansions; definition of bench disposition.
- Source link needed: TR 87; Indiana's AI toolkit itself (only the Court Times article is linked); the toolkit's Buyer's Guide; Order 26S-MS-8; IC 31-15-2-10 and IC 31-15-2-13.

## Sources

- [2024 Indiana Judicial Service Report](https://secure.in.gov/courts/iocs/files/2024-indiana-judicial-service-report.pdf) · [2024 trial court statistics (Excel)](https://www.in.gov/courts/iocs/statistics/trial-probation/2024) · [2024 Weighted Caseload Measures](https://www.in.gov/courts/iocs/files/courtmgmt-2024-weighted-caseload-measures.pdf)
- [Trial Rule 88](https://rules.incourts.gov/Content/trial/rule88/current.htm) · [Trial Rule 86](https://rules.incourts.gov/Content/trial/rule86/current.htm) · [Child Support Guideline 3B](https://rules.incourts.gov/Content/child-support/guideline3b/current.htm) · [Access to Court Records Rule 5](https://www.in.gov/courts/iocs/files/pubs-trial-court-acr-rule-5.pdf) · [Administrative Rule 9](https://rules.incourts.gov/Content/admin/rule9/current.htm)
- [Indiana E-Filing User Guide (Sep 2026)](https://www.in.gov/courts/files/efiling-user-guide.pdf) · [Indiana e-filing changes (INfile)](https://secure.in.gov/courts/efiling/2025) · [Court Times: INfile (Aug 2025)](https://times.courts.in.gov/2025/08/06/writing-a-new-chapter) · [Court Times: AI toolkit (Feb 2026)](https://times.courts.in.gov/2026/02/17/ai-toolkit)
- [ILH Divorce With Children When Spouses Agree packet](https://indianalegalhelp.org/wp-content/uploads/2025/02/Divorce-With-Children-When-Spouses-Agree-202509.pdf)
- [Allen County: Dissolution of Marriage](https://www.allencounty.in.gov/1097/Dissolution-of-Marriage) · [Allen County: Divorce](https://www.allencounty.in.gov/1082/Divorce) · [Allen Family Law Local Rules](https://www.allencounty.in.gov/DocumentCenter/View/11863) · [Allen Civil Local Rules (Jul 2026)](https://allencounty.in.gov/DocumentCenter/View/11861/Civil-Local-Rules-Effective-07012026-PDF?bidId=) · [Allen Clerk e-filing updates](https://allencountyclerk.in.gov/wp-content/uploads/2026/07/Compilation-E-Filing-Updates-1-2022.7-2026.pdf) · [Allen Superior/Circuit case assignment order (22S-MS-244)](https://secure.in.gov/courts/files/order-local-rules-2022-22S-MS-244.pdf)
- [Oregon OJD e-filing acceptance standards](https://www.courts.Oregon.gov/services/online/Documents/eFile/OJD-Policy-and-Standards-for-Acceptance-of-Electronic-Filings-in-the-Oregon-Circuit-Courts.pdf) (model for the code structure)
