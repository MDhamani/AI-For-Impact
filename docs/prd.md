# Decree Packet Accountability Kit — Requirements (PRD v0.2)

Nov 6, 2026 · Rishi Srikaanth · supersedes the widget PRD (kept as `prd-widget-v0.1.md`)

Status tags: **[decided]** Rishi's call · **[proposed]** drafted, needs Rishi's OK · **[pending]** waits on an outside answer · ❓ unconfirmed in official sources

## 1. Problem

Self-represented petitioners in agreed Indiana divorces with minor children can't reliably tell, before they submit, whether their final decree-stage packet is complete. Indiana courts don't measure how often these packets fail.

- 15,779 Indiana divorce/separation cases (DC + DN) had an unrepresented party at some point in 2024: ~27% of DC/DN cases open that year (our calculation from the report's tables; the report defines no official share). The count doesn't separate petitioner from respondent and excludes defaulted parties. (2024 Judicial Service Report)
- About two-thirds of 2024 DC/DN dispositions were bench dispositions, the category that includes agreed decrees.
- Under Trial Rule 88, defects become clerk returns or court cure orders, not rejections. Neither is counted or published.
- **Documented packet gap:** Indiana Legal Help's "Divorce With Children When Spouses Agree" packet lists 8 forms and says "All forms included in this form packet are required," but the Child Support Obligation Worksheet (CSOW) is not one of them. The decree says support "can be found in the attached Child Support Obligation Worksheet." Child Support Guideline 3B requires the worksheet "in all cases … This includes cases in which agreed orders are submitted," signed by both parties under penalty of perjury.
- Allen County courts are over capacity: 31.25 judicial officers' worth of work for 23.01 officers (utilization 1.36). Superior Court 8, which takes self-represented family petitions, is at 1.29. (2024 Weighted Caseload Measures)

**Goal:** give an Indiana court a reusable way to (1) name decree-packet defects consistently and (2) measure what an AI triage tool misses before trusting it. The AI pre-scan is the system under test, not the product.

## 2. Current process (as-is)

Allen County, self-represented, agreed, with children. ✅ = confirmed in official text.

1. ✅ Fill in the Indiana Legal Help packet: Appearance, Civil Appearance (confidential), Verified Petition, Summons.
2. ✅ File on paper or e-file; self-represented filers are not required to e-file (E-Filing User Guide, Sep 2026). The clerk may reject only for an unpaid fee, the wrong case management system, or the filer's own request (TR 88(A)(1)).
3. ✅ Self-represented DC/DN petitions alternate between Superior Court 8 and Circuit Court (LR02-AR1E-1).
4. ✅ Serve the spouse by certified mail, sheriff, or process server; return of service.
5. ❓ Parenting class: "may be required" (Allen County site). The family local rule (LR02-FL00-36) orders it for children under 17; confirm the exact text and whether it gates the decree.
6. ✅ Wait at least 60 days after the petition.
7. ✅ Final packet:
    - Verified Waiver of Final Hearing: both sign under penalty of perjury, no notary.
    - Settlement Agreement and Decree: notarized; ends with a Judicial Officer line.
    - CSOW: required by Guideline 3B, missing from the packet list.
8. ✅ Clerk opens the envelope. Unprocessable → returned with 3 business days to cure (TR 88(A)(2)). Once opened, the filing "must be addressed by the Court" (Allen Clerk guidance).
9. ❓ Any completeness check between clerk and judge: no official source.
10. ✅ Judge signs, issues a cure order (3 business days; cured filing is deemed filed on the original date, TR 88(B)), or may refuse the support order without a worksheet (Guideline 3B).
11. ✅ Decree entered. Orders don't go through e-filing; e-mail notice depends on whether the county uses e-notices.

## 3. Users and scope

| User | Role in the kit |
| --- | --- |
| Court administrator / OJA AI Governance Committee | Primary reader of the evaluation protocol and dashboard |
| Clerk e-filing staff | Confirm or dismiss flags as reason codes; audit sample reviewers |
| Judicial officer's staff (Superior 8, Circuit) | Same as clerk, for court-cure codes ❓ depends on who reviews (Q1) |
| Self-represented petitioner and respondent | Not users of the kit. Benefit through one complete defect list. Served separately by the widget (kept for now) |

**In scope:** decree-stage packets for agreed DC cases in Allen County: waiver, agreement and decree, CSOW, plus the filing mechanics around them.
**Out of scope:** initial petitions (widget covers these), contested and default cases, substance of agreements, real court data.

## 4. Decisions log

| ID | Decision | Status | Why / trade-off |
| --- | --- | --- | --- |
| D1 | Direction: accountability study ("Option B"). Deliverables are the reason-code taxonomy, the evaluation protocol and the benchmark; the AI pre-scan is the system under test | [decided] | Fills a documented gap (no court guidance on measuring AI misses); risk: course may expect a product (Q10) |
| D2 | Experiment: review all flagged packets plus a blind random sample of unflagged ones | [decided] | Only way to see what the AI misses; costs clerk time |
| D3 | Rules first; LLM only for fuzzy checks | [decided] | Fewer AI errors, easier to defend |
| D4 | Model is court-hosted or government cloud; framed as "closed-and-sequestered" under Indiana's Feb 2026 AI toolkit | [decided] | Packets contain confidential data; Buyer's Guide warns against relying on vendor claims |
| D5 | Keep the litigant widget for now | [decided] | Paper filers never reach an e-filing pre-scan |
| D6 | Flags never reject; a person confirms every code; completeness only, never substance | [proposed] | TR 88 limits rejection; stays off the legal-advice line |
| D7 | Taxonomy is platform-neutral and rule-anchored, not tied to Odyssey or INfile screens | [proposed] | INfile go-live unconfirmed (Q4) |
| D8 | Synthetic data only, including the demo | [proposed] | Confidential records under Access to Court Records Rule 5 |
| D9 | Audit sizing: fixed n (~100–150 unflagged packets) vs fraction (20%) | [pending] Q6 | Depends on Allen DC volume |
| D10 | Dashboard audience and stack | [pending] Rishi | See section 8 |

## 5. Reason-code taxonomy (v0.1)

Indiana publishes no e-filing return-reason list. This one is built from TR 88, the E-Filing User Guide (Sep 2026), Guideline 3B, IC 31-15-2-13 and the ILH packet. 25 codes in 5 tiers; structure modeled on Oregon's statewide 27-code list.

**What "can't be processed" means:** TR 88 doesn't define it. The User Guide does in effect: "Filings with documents that do not comply cannot be processed by the e-filing system." Size limits (50 MB/document, 75 MB/envelope) block submission entirely, so they never reach a clerk.

| Tier | Outcome | Codes | Source | Pre-scan |
| --- | --- | --- | --- | --- |
| A. Clerk reject | Rejected | A1 Fee not paid / waiver not selected · A2 Wrong case management system · A3 Filer requested rejection | TR 88(A)(1) | No (e-filing system) |
| B. Can't be processed | Returned, 3 business days to cure | B1 Corrupt or not viewable · B2 Fillable PDF saved, not printed to PDF (entries missing or editable) · B3 Encrypted, password, embedded files · B4 Illegible or below scan standard (300 DPI, OCR) · B5 Unsupported special characters · B6 Wrong page size or orientation | TR 88(A)(2); User Guide | Rules |
| C. Filing mechanics | Processed, returned for correction ❓ clerk vs court | C1 Wrong filing code / description · C2 Proposed order attached to another document instead of its own "Proposed Order" code · C3 Confidential document not filed separately · C4 Party information incomplete · C5 Missing signature · C6 Case number or court missing | TR 88(A)(3); User Guide | Rules, partly |
| D. Decree completeness | Court cure order or refusal | D1 Filed before day 60 · D2 Waiver missing or not signed by both · D3 Agreement/decree not signed by both or not notarized · D4 CSOW missing · D5 CSOW not signed by both · D6 Support ≠ worksheet, or deviation with no reason · D7 Names, children or dates don't match across documents · D8 Custody, parenting time or insurance section blank · D9 Parenting-class certificate ❓ · D10 Return of service missing ❓ | TR 88(B); Guideline 3B; IC 31-15-2-13; ILH packet | Rules + LLM (D7, D8) |
| E. Substance | Judge decides | Not coded: fairness of terms, best interests | — | Never |

## 6. How the pre-scan works

1. Packet filed → rule checks (tiers B, C, D) → LLM checks for fuzzy items (D7 near-matches, D8 free-text sections, scanned notary blocks).
2. Any flag → flagged queue. No flag → passed; a blind random sample joins the review queue.
3. Clerk or court staff confirm or dismiss each flag as a reason code, without knowing which packets the scan passed.
4. Confirmed codes feed the dashboard.

## 7. Evaluation protocol

- **Unit:** packet × reason code. Report per code and per packet.
- **Reference standard:** staff determination using the taxonomy, blind to the AI output. Two reviewers on a subset; report Cohen's κ. A code people can't agree on can't be scored.
- **Phase A — benchmark (synthetic):** planted-defect packets, ≥30 instances per priority code. 30/30 caught → recall lower bound ≈ 90% (rule of three).
- **Phase B — shadow mode:** flagged queue + blind audit sample; a few known-defect "canary" packets to measure reviewer vigilance (automation bias).
- **Metrics:** miss rate in the audit sample; estimated recall; precision (confirmed ÷ flagged); per-code recall; reviewer minutes per packet; cure outcomes.
- **Sample size:** miss rate p ± e at 95% → n ≈ 1.96² · p(1−p) / e² (p = 10%, ±5% → ~139). Zero misses in n → upper bound ≈ 3/n. Report Clopper–Pearson exact intervals.
- **Decision rule (set before use):** don't leave shadow mode unless the 95% upper bound on misses for critical codes (D1, D2, D4) is under an agreed threshold and reviewer time doesn't rise.
- **Accountability log:** per packet, model version, codes flagged, reviewer decision, reviewer identity. Staff own the return; the court owns the threshold; a vendor owns its disclosed error rates.

## 8. Deliverables and build plan

| # | Deliverable | Notes |
| --- | --- | --- |
| 1 | Reason-code taxonomy v0.1 + plain-language comment template per code | Section 5 |
| 2 | Evaluation protocol (4–6 pages + 1-page summary) | Section 7 |
| 3 | Synthetic planted-defect benchmark + datasheet | Fictional parties; filled ILH forms |
| 4 | Pre-scan (system under test): extractor, rule engine, LLM checks | Local open-weight model stands in for court-hosted |
| 5 | Web dashboard | [pending] D10: audience (admin view vs clerk queue + admin) and stack (Streamlit / FastAPI + React / static HTML) |
| 6 | One-page completeness checklist | Optional; ILH/CCA controls official forms |

Order: taxonomy → protocol → benchmark → pre-scan → dashboard → eval run.

## 9. Decision map (open questions)

Q3 (ILH combined form vs a separate-proposed-order rule) is retired: the rule we cited is in Allen's civil rules, which "shall not apply to family" cases. The related filing-code question lives in code C2.

| Q | Question | Current answer | Ask | If → then | When |
| --- | --- | --- | --- | --- | --- |
| Q1 | Does anyone check decree packets between clerk and judge? | ❓ | Allen court staff (Sup. 8, Circuit) | Court staff do → target them. No one → target clerk intake + chambers; state the gap as a finding | Before Nov 13 |
| Q2 | Most common decree defects; returns vs cure orders? | Rules say mostly court-side; no data | Clerk's office, court staff | Returns dominate → weight tiers B/C. Cure orders dominate → weight tier D | Tiers now; weights before build |
| Q4 | Is INfile live for Allen family filings? | ❓ "Spring 2026" last official date | IOCT (O'Malley) | Live → map codes to its clerk review app. Not → stay platform-neutral | Before build |
| Q5 | Who configures return reasons? | ❓ | IOCT, clerk | Central → one statewide pitch. County → Allen pilot | Before build |
| Q6 | Allen DC decree volume | In 2024 caseload Excel, not yet pulled | Team (download) | ≥100/month → fixed n. Lower → fraction pooled over months | Before Nov 13 |
| Q7 | Parenting-class certificate a decree gate? | ❓ | Court staff; family local rules | Gate → D9 becomes a tier-D code. Not → advisory flag | Before build |
| Q8 | Return notice content; missed cure windows? | Subject line known; no data | Clerk's office | Free-text + often missed → add a return-notice template. Else drop | Before build |
| Q9 | Does Indiana AI policy allow a court-hosted pre-scan? | Toolkit allows court-adopted tools with safeguards; court-by-court | IOCT / AI Governance Committee | Fits → keep D4 framing. Allen has no policy → recommend adopting via the Checklist first | Before Nov 13 |
| Q10 | Will the course accept protocol + taxonomy + benchmark as the build? | ❓ | Instructor | Yes → as planned. No → make the dashboard or widget the shipped artifact | This week |
| Q11 | Is the CSOW omission intentional; does it cause returns or refusals? | Gap documented; impact ❓ | ILH/CCA; court staff | Confirmed → headline + recommend packet fix. Courts supply it → demote | Before Nov 13 |
| Q12 | Share of self-represented filings on paper | ❓ | Clerk's office | High → widget/checklist matters more. Low → focus clerk side | Before build |

**Outreach notes:** the Allen County Clerk changes in January 2027 (Nancarrow's term ends 2026), so address the office. Don't request case data; bulk data goes through OJA under Administrative Rule 9(F).

## 10. Risks

- **Course mismatch:** a method may read as "no build." Mitigation: Q10 this week; dashboard as the visible artifact.
- **No court response before deadlines.** Mitigation: every unknown is listed as a ranked question; the kit works on rules alone.
- **Synthetic realism.** Benchmark may not match real defect mix. Mitigation: state it; weight by Q2 when known.
- **Automation bias in review.** Mitigation: blind audit + canaries.
- **Moving rules:** TR 86 (Jan 2026), TR 87 (Aug 2026), Allen amendments effective Jan 1, 2027. Re-pull text before citing.

## 11. To verify before citing

- IC 31-15-2-10 and -13 text from iga.in.gov (current quotes come from FindLaw).
- Allen Family Law Local Rules exact text (FL00-36, TR58-20, TR65-21, TR7-6).
- Order 26S-MS-8 effective date (order says Aug 1, 2026).

## Sources

- [2024 Indiana Judicial Service Report](https://secure.in.gov/courts/iocs/files/2024-indiana-judicial-service-report.pdf) · [2024 trial court statistics (Excel)](https://www.in.gov/courts/iocs/statistics/trial-probation/2024) · [2024 Weighted Caseload Measures](https://www.in.gov/courts/iocs/files/courtmgmt-2024-weighted-caseload-measures.pdf)
- [Trial Rule 88](https://rules.incourts.gov/Content/trial/rule88/current.htm) · [Trial Rule 86](https://rules.incourts.gov/Content/trial/rule86/current.htm) · [Trial Rule 82](https://rules.incourts.gov/Content/trial/rule82/current.htm) · [Child Support Guideline 3B](https://rules.incourts.gov/Content/child-support/guideline3b/current.htm) · [Access to Court Records Rule 5](https://www.in.gov/courts/iocs/files/pubs-trial-court-acr-rule-5.pdf) · [Administrative Rule 9](https://rules.incourts.gov/Content/admin/rule9/current.htm)
- [Indiana E-Filing User Guide (Sep 2026)](https://www.in.gov/courts/files/efiling-user-guide.pdf) · [Indiana e-filing changes (INfile)](https://secure.in.gov/courts/efiling/2025) · [Court Times: INfile (Aug 2025)](https://times.courts.in.gov/2025/08/06/writing-a-new-chapter) · [Court Times: AI toolkit (Feb 2026)](https://times.courts.in.gov/2026/02/17/ai-toolkit)
- [ILH Divorce With Children When Spouses Agree packet](https://indianalegalhelp.org/wp-content/uploads/2025/02/Divorce-With-Children-When-Spouses-Agree-202509.pdf)
- [Allen County: Dissolution of Marriage](https://www.allencounty.in.gov/1097/Dissolution-of-Marriage) · [Allen County: Divorce](https://www.allencounty.in.gov/1082/Divorce) · [Allen Family Law Local Rules](https://www.allencounty.in.gov/DocumentCenter/View/11863) · [Allen Civil Local Rules (Jul 2026)](https://allencounty.in.gov/DocumentCenter/View/11861/Civil-Local-Rules-Effective-07012026-PDF?bidId=) · [Allen Clerk e-filing updates](https://allencountyclerk.in.gov/wp-content/uploads/2026/07/Compilation-E-Filing-Updates-1-2022.7-2026.pdf) · [Allen Superior/Circuit case assignment order (22S-MS-244)](https://secure.in.gov/courts/files/order-local-rules-2022-22S-MS-244.pdf)
- [Oregon OJD e-filing acceptance standards](https://www.courts.Oregon.gov/services/online/Documents/eFile/OJD-Policy-and-Standards-for-Acceptance-of-Electronic-Filings-in-the-Oregon-Circuit-Courts.pdf) (model for code structure)
