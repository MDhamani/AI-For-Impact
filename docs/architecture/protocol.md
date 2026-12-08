# Courtside Assist: evaluation protocol

Version v0.1 · 2026-11-10 · Status: draft · Owner: Rishi Srikaanth (project owner) · Team 12, AI Impact course, Northeastern

Companion to the requirements document, `docs/architecture/prd.md` (PRD v0.2, updated 2026-11-10), and the decision records in `decisions/` (ADRs). Terms such as DC, CSOW, TR, LR02, Clopper–Pearson and Cohen's κ are defined in the PRD glossary. Status tags follow the PRD: [verified] confirmed in official text, [unverified] not yet confirmed, [estimate] a derived figure.

## 1. Summary

**What is measured.** How often an AI pre-scan misses defects in decree packets for agreed divorces with children in Allen County, Indiana, and how often its flags are wrong. The pre-scan is the system under test, not the product (PRD §1).

**Why.** On Indiana's no-hearing divorce path, the filed papers are all the judge reviews (IC 31-15-2-13) [verified]. No Indiana court counts how often decree packets come back, and Indiana's AI toolkit asks for "oversight and auditing mechanisms" but sets no method for measuring what an AI tool misses [verified negative search, PRD §11]. This protocol supplies that method.

**Two phases.**

| Phase | Data | Run by | Answers |
| --- | --- | --- | --- |
| A. Synthetic benchmark | Fictional packets with planted, labeled defects | The team | Per-code recall and precision, including the three critical codes |
| B. Shadow pilot | Real packets, on court systems | The court (designed, not run) | Field miss rate, precision, automation bias, reviewer time |

**Headline metrics.** Per-code recall on the benchmark for the critical codes D1 (filed before day 60), D2 (waiver missing or not signed by both) and D4 (worksheet missing when support is ordered). Field miss rate in the pilot, over scored codes (§5). Every proportion is reported with a two-sided 95% Clopper–Pearson interval, including at zero misses.

**How the pilot audit works.** Each packet is sampled or not when it arrives. A staff member codes every sampled packet blind, locks the result, and only then sees the AI flags. A second reviewer, who does not know which side is the AI, settles every disagreement (ADR 0007).

**Decision rule (set before use).** The pre-scan stays in shadow mode (flags advisory only, §4) until all three hold: (1) critical-code recall on the benchmark meets the court's threshold, (2) observed critical-code misses in the field audit are at most k, set by the court, and (3) reviewer time does not rise, measured with dashboard timestamps (PRD §7).

**What the kit never does.**

- Flags never reject. The pre-scan never rejects and never recommends rejection; a person decides every outcome. It never raises tier A (clerk reject) codes (PRD DEC-6).
- It checks completeness, never substance: fairness of terms and best interests are never coded.
- The team uses synthetic data only. Phase B runs on court systems and the team never sees real data (DEC-8).

## 2. Scope and definitions

**System under test.** The pre-scan reads a packet (documents plus case metadata: petition filing date, service method, support ordered yes/no, parties' representation) and raises reason codes. Rule checks run first; an LLM handles only fuzzy checks (ADR 0003). In the MVP, the LLM runs for D7 only (DEC-12). The model is court-hosted by design; the demo uses a local open-weight stand-in (ADR 0005; model choice is ADR 0010: Gemma 4 E2B on vLLM-Metal).

**Taxonomy.** Reason codes come from `taxonomy/reason-codes-v0.1.json` (version 0.1.0): 27 codes in tiers A–D, plus 1 advisory code. Tier E (substance) is never coded (PRD §5). Each code cites at least one rule, guideline, statute or packet instruction (ADR 0008).

**Unit of analysis.** A cell is one packet × one reason code. A cell is defective when the reference answer says the code applies. Results are reported per code and per packet (PRD §7).

**Reference standard.** Phase A: the planted defect labels. Phase B: the adjudicated answer (§4).

**Codes in scope.**

| Group | Codes | Treatment |
| --- | --- | --- |
| Critical | D1, D2, D4 | Headline recall and the decision rule |
| Scored, MVP benchmark | D1, D2, D4, D5 (worksheet not signed by both), D7 caption part (party names, case number, court), D13 (money judgment without Notice of Judgment) | Benchmark recall and precision (DEC-12) |
| Other active codes | B1–B6, C1–C6, D3, D6, D8, D10 | In the taxonomy and the reviewer checklist; no MVP benchmark or pre-scan check |
| Provisional | D11, D12, D7 children-and-dates part | Excluded from headline recall and the gate; reported separately (ADR 0007). D11 is out of the MVP: under TR 82 it would fire on nearly every Indiana Legal Help packet (PRD §5, Q3) |
| Advisory | ADV1 parenting-class attendance (formerly D9) | Never blocks; excluded from headline metrics |
| Clerk reject | A1–A3 | Staff code by hand; the pre-scan never raises them (DEC-6) |

**Taxonomy version pinning.** The benchmark is frozen against one taxonomy version. Every result is labeled with the taxonomy version it was measured under, so results before and after a change stay separable (ADR 0011; §8).

## 3. Phase A: synthetic benchmark

**Purpose.** Certify per-code recall, which the field sample is too small to do (§6).

**Design.** The generator design is ADR 0009; the set is built (`benchmark/v0.1`). The decided parts (PRD §7, §8):

- **Planted defects.** Fictional parties only. Each packet carries planted defects labeled by code. MVP codes: D1, D2, D4, D5, D7 (caption only), D13. Structured JSON packets come first; filled PDF forms come last if time allows.
- **Volume.** At least 30 instances per critical code (D1, D2, D4). Counts for other codes are set in ADR 0009.
- **Clean packets.** Packets with no planted defect, used to measure precision (false flags).
- **Held-out variants.** Some defect variants are held out unseen by the rules author.

**Independence.** The same team writes the rules and plants the defects, which could inflate recall (PRD §10). Two controls apply (PRD §7):

1. The frozen benchmark manifest (random seed, generator commit, SHA-256 hash of the packet set) is committed to the repository before the rules are written.
2. The rules author does not read the generator code.

**Scoring.** Each pre-scan flag is compared with the planted labels, per cell. Recall and precision are computed per code (§5). Recall can also be reported separately for rule checks and LLM checks (ADR 0003).

**Intervals.** Two-sided 95% Clopper–Pearson. If the pre-scan catches 30 of 30 planted instances of a code, the lower bound on recall is 88.4% (ADR 0007).

## 4. Phase B: shadow pilot

Designed, not run. The court runs it on court systems; the team never sees real data (PRD §7, DEC-8).

**Shadow mode.** Flags are shown to staff as advisory only, and every packet is still reviewed in full as today. Leaving shadow mode (§7) means staff may use flags to prioritise unsampled packets. The audit continues either way.

**Frame.** E-filed, self-represented, agreed DC decree packets in Allen County, flagged and unflagged (DEC-9, DEC-11).

**Roles.**

| Role | Does |
| --- | --- |
| Queue reviewer | Works the normal flag queue: confirms or dismisses each flag as a reason code (PRD §6) |
| Blind reviewer | A different staff member from the queue reviewer. Codes sampled packets blind, then reviews the revealed flags |
| Adjudicator | A second reviewer who settles disagreements without knowing which side came from the AI |
| Agreement reviewer | A second reviewer who independently codes sampled packets to measure agreement (see Reviewer agreement) |

Who fills each role is set by the court (§11).

**Steps.**

1. **Sample at receipt.** Each packet in the frame is sampled or not when it arrives, at a fixed rate, before any scan output exists. This is Bernoulli sampling, not a fixed-size simple random sample (ADR 0007).
2. **Hold out.** Sampled packets stay out of the normal flag queue until the blind pass is locked.
3. **Blind pass.** The blind reviewer codes every reason code on the checklist, then locks the result.
4. **Reveal.** The reviewer sees the AI flags and confirms or dismisses each. Any change from the locked pass is logged.
5. **Adjudicate.** Every disagreement between the locked pass and the AI flags goes to the adjudicator, who sees the two answers without knowing which is the AI. The dashboard shows them as A and B in random order (PRD §8). Recall and precision are scored against the adjudicated answer.

**Why sample every packet, not only unflagged ones.** If only unflagged packets are audited, a flagged packet's other codes are never checked and recall reads high (ADR 0007; see Begg and Greenes 1983 on verification bias). The locked blind pass also keeps the reference standard free of AI output.

**Automation bias.** Reviewers trusting the AI's output too much and missing what it misses (Parasuraman and Manzey 2010). A post-reveal change counts toward automation bias only when it moves the reviewer's answer to match the AI's; changes away from the AI are not counted. Such a change is wrong when the reference answer (adjudicated, else agreement) differs from it (ADR 0007). The reveal shows the reviewer only the AI flags on codes they marked absent; each must be accepted or rejected. When a reviewer acts twice on one code, the later action decides.

**Reviewer agreement.** The agreement reviewer independently codes every sampled packet until 30 are double-coded, then a 20% subset of sampled packets. κ is reported as provisional until 30 packets are double-coded. Report percent agreement and Cohen's κ per code. A code with κ below 0.6 is reported but not scored [project choice] (PRD §7).

**Pilot baseline.** Before the pre-scan goes live, record four timestamps per packet: received, first review, returned or cured, decree entered. These let the court test H1, the hypothesis that the pre-scan reduces reviewer effort and time (PRD §1, §7).

**Reviewer time.** During the pilot, the dashboard logs when a reviewer opens a packet and when they lock or decide it. This gives reviewer minutes per packet with and without flags, and time to first review to compare against the pilot baseline (decision rule 3, §7).

**Canary packets.** Packets with a known defect slipped into the queue to check reviewer vigilance. Designed, not run: fake filings in a real court queue would enter court records (ADR 0007).

**Ongoing evaluation.** NCSC (2025, national) calls for evaluation "Prior to deployment, upon deployment, and throughout their use" and answer keys "vetted by multiple legal professionals" (p.7). The review-first audit, adjudication and two-reviewer κ follow from this (PRD §7).

## 5. Metrics

All proportions carry a two-sided 95% Clopper–Pearson interval, including when the count is zero (PRD §7). Provisional and advisory codes are excluded from headline recall and the gate and reported separately. Admin-added codes are excluded from AI recall until a rule and benchmark packets exist for them (ADR 0011).

**Scored codes.** Active codes with `prescan_may_raise` true that the pre-scan version under test actually checks. A code the pre-scan ruled not applicable counts as checked, so a real defect there is a miss. The field miss rate counts scored codes only (refines ADR 0007). Defects in all other codes (tier A, manual codes C3 and ADV1, provisional, advisory, admin-added, and codes the MVP pre-scan doesn't check) are reported separately as "not checked by AI".

| Metric | Formula | Phase | Reported as |
| --- | --- | --- | --- |
| Per-code recall | TP / (TP + FN) over defective cells for that code | A (certified); B (reported) | Proportion + interval, per code; critical codes headline |
| Field miss rate | Missed defective cells ÷ defective cells in scored codes in the sample | B | Proportion + interval |
| Not checked by AI | Defective cells in codes that are not scored | B | Count, per code |
| Packets with a missed defect | Count of sampled packets with at least one missed defective cell in a scored code | B | Count |
| Precision | AI flags the reference confirms ÷ all AI flags | A (planted labels, clean packets); B (adjudicated answer) | Proportion + interval, per code |
| Automation-bias changes | Post-reveal changes toward the AI's answer; the share the reference judges wrong | B | Count + proportion with interval |
| Pending adjudication | Disagreements not yet adjudicated, excluded from recall, miss rate and precision until decided | B | Count, shown beside each metric |
| Reviewer agreement | Percent agreement and Cohen's κ on double-coded packets | B | Per code; provisional until 30 packets; κ below 0.6 reported, not scored |
| Reviewer minutes per packet | Dashboard time from opening a packet to locking or deciding it | B | With vs without flags |
| Time to first review | Received to first review | B | Compared with the pilot baseline |
| Cure outcomes | From the baseline timestamps (returned or cured, decree entered) | B | As recorded by the court |

TP (true positive): a defective cell the pre-scan flagged. FN (false negative): a defective cell it did not flag.

## 6. Sample size

From DEC-9 and PRD §7:

- About 34% of Allen DC cases had an unrepresented party in 2024 (502 of 1,473; IOCS 2024 Pending/Incoming/Disposed Excel) [verified].
- Applying that share to about 44 bench dispositions a month gives a frame of roughly 15 self-represented agreed packets a month [estimate, unverified: e-filing share unknown, Q12].
- A sampling rate of about 40% yields about 6 sampled packets a month. Allen volume is under 100 a month (Q6), too low for a fixed sample size in a short pilot, so the sample is pooled over months.
- Size on expected defective cells, not packets, using Clopper–Pearson. Worked example: 7 misses in 71 defective cells gives a two-sided 95% interval of 4.1%–19.3%.
- A field sample this size sees too few critical-code defects to certify per-code recall. Per-code claims rest on the benchmark (§3).

## 7. Decision rule

Set before use (PRD §7). The pre-scan stays in shadow mode until all three conditions hold:

1. Critical-code recall (D1, D2, D4) on the benchmark meets the court's threshold, judged on the two-sided Clopper–Pearson lower bound.
2. Observed critical-code misses in the field audit are at most k, with k set by the court before use.
3. Reviewer time does not rise: reviewer minutes per packet with vs without flags, and time to first review vs the pilot baseline, both from dashboard timestamps (§4).

The field audit also reports the overall miss rate over scored codes (§5). Leaving shadow mode means staff may use flags to prioritise unsampled packets; the audit continues. Even after the rule is met, the pre-scan never rejects and a person decides every outcome (DEC-6).

## 8. Taxonomy changes during the pilot

A court administrator may edit the taxonomy during the pilot. Because recall is counted per code, changes are handled by type (ADR 0011):

| Change | Version bump | Effect on the study |
| --- | --- | --- |
| Wording only (comment template, title, URL, pinpoint) | PATCH (0.1.0 → 0.1.1) | Continues |
| A definition changes, or a code is added | MINOR (0.1.x → 0.2.0) | Recount |
| A code is removed or changes tier | MAJOR (0.x → 1.0.0) | Full recount of all metrics |

**Recount scope.** A definition change restarts that code's recall count only. The overall field miss rate restarts on any definition change or new code. A MAJOR change restarts every metric. Earlier results are kept, labeled by taxonomy version.

**Admin-added codes.** Reviewer-only: method `manual`, the pre-scan may not raise them, and they stay out of AI recall until developers build a rule and benchmark packets.

**Locked fields.** The administrator cannot change whether a source is verified, whether a code is critical, or a tier A code's raise flag. The schema checks (ADR 0008) run on every save; an invalid edit is rejected with a plain-language message.

**Edit log.** Each save records who, when, old and new values, a required reason and the version bump. Each version is saved as a new file; earlier versions are never overwritten.

**Comment box.** Each review has a "doesn't fit a code" checkbox and free text. The admin view shows how many reviews used it, as a countable signal of taxonomy gaps.

## 9. Accountability and data handling

**Accountability log.** Per reviewed packet: model version, taxonomy version, codes flagged, reviewer decision and reviewer identity (PRD §7, ADR 0011). Staff own the return; the court owns the threshold; a vendor owns its disclosed error rates.

**Data handling.**

- **Team: synthetic data only**, including the demo. Real packets are confidential under Access to Court Records Rule 5 (DEC-8). The team does not request case data.
- **Phase B data stays on court systems.** The court runs the pilot; the team never sees real data.
- **Court-hosted model.** Packet content never goes to a public LLM API (ADR 0005, DEC-4).
- **Comments stay on court systems.** In Phase B, comment-box free text may contain real case details (ADR 0011).

## 10. Limitations

Grounded in ADR 0005, 0007, 0011 and PRD §1, §10.

- **Rare codes can't be certified in the field.** At about 6 sampled packets a month, per-code recall rests on the synthetic benchmark (ADR 0007).
- **Synthetic realism.** The benchmark may not match the real defect mix. Weight by real defect frequency once known (PRD §10, Q2).
- **Same team builds rules and benchmark.** The frozen manifest, author split and held-out variants reduce but do not remove the risk of inflated recall (PRD §10).
- **The narrow frame lengthens the pilot.** Self-represented, e-filed, agreed packets are a small share of volume, and the volume figure is an estimate (ADR 0007, DEC-9). If defects are rare (PRD §1, riskiest assumption), defective cells accrue slowly.
- **Results cover the frame only.** Paper filings and represented filings are outside it; paper filers never reach an e-filing pre-scan (DEC-5, Q12).
- **Reviewer cost.** The blind pass takes more reviewer time than a flag-only review, adjudication adds time per disagreement, and the sampled workflow differs from normal review, so reviewers need brief training (ADR 0007).
- **Stand-in model.** A smaller local model may be weaker on fuzzy checks, which lowers measured recall (ADR 0005). Demo results for D7 describe the stand-in, not a court-hosted model.
- **Wording vs definition is a judgment call.** A misclassified taxonomy edit could mix incomparable results (ADR 0011).
- **Free text can hide defects.** A defect written in the comment box instead of coded is hidden from recall. The checkbox count shows this but doesn't prevent it (ADR 0011).
- **No canary packets.** Reviewer vigilance is checked only through the audit, not with known-defect test packets (ADR 0007).
- **Moving rules.** Several trial rules changed in 2026, and Allen local-rule amendments take effect 2027-01-01. Source text must be re-pulled before citing (PRD §10).

## 11. Open items

| Item | Owner | PRD Q |
| --- | --- | --- |
| Recall threshold for critical codes (decision rule 1) | Court | — |
| k, the allowed critical-code misses in the field (decision rule 2) | Court | — |
| Final sampling rate (design value about 40%) and pilot length, given the target number of defective cells | Court | Q6, Q12 |
| Who fills the blind reviewer, adjudicator and agreement reviewer roles | Court | Q1 |
| Reviewer training content | Court, with team | — |
| Retention of comment-box text and the accountability log | Court | — |
| Benchmark counts for non-critical codes, number of clean packets, share of held-out variants | Team (ADR 0009) | — |
| Local model choice for the demo | Team (ADR 0010, decided) | — |
| Who reviews decree packets between clerk and judge | Court | Q1 |
| Real defect mix (returns vs cure orders) for weighting | Court | Q2 |
| D11 status: does the combined ILH form satisfy LR02-TR58-20(A)? | Court | Q3, Q14 |
| D12 status: does the Notice of Trial Calendar Status apply to self-represented filers? | Court | Q13, Q14 |
| D4 weighting: is the worksheet gap real in Allen? | Court; ILH/CCA | Q11, Q15 |

## 12. References

- Begg, C. B., and Greenes, R. A. (1983). Assessment of diagnostic tests when disease verification is subject to selection bias. *Biometrics* 39(1).
- Bossuyt, P. M., et al. (2015). STARD 2015. *BMJ* 351:h5527.
- Parasuraman, R., and Manzey, D. H. (2010). Complacency and bias in human use of automation. *Human Factors* 52(3).
- National Center for State Courts (2025). *Key Considerations*. https://www.ncsc.org/sites/default/files/media/document/KeyConsiderations.pdf
- Indiana AI toolkit (Feb 2026), Checklist p.3. https://image.subscription.in.gov/lib/fe2d11747364047b721072/m/1/6fd00fdb-390c-4343-a211-a6144b4ba82f.pdf
- Indiana Office of Court Services. 2024 Pending/Incoming/Disposed (Excel). https://www.in.gov/dA/fb4c66e78f/rpts-ijs-2024-pending-incoming-disposed-miscellaneous.xlsx
- Indiana Office of Court Services. 2024 and 2025 Methods of Disposition (Excel). https://www.in.gov/dA/46835f4279/rpts-ijs-2024-methods-of-disposition.xlsx · https://www.in.gov/courts/iocs/files/rpts-ijs-2025-methods-of-disposition.xlsx
- Indiana Access to Court Records Rule 5. https://www.in.gov/courts/iocs/files/pubs-trial-court-acr-rule-5.pdf
- Indiana Code 31-15-2-13. https://iga.in.gov/ic/2026/Title_31.html
- Semantic Versioning 2.0.0. semver.org
- Project records: `docs/architecture/prd.md` (PRD v0.2); ADRs 0003, 0005, 0007, 0008, 0011 in `decisions/`; `taxonomy/reason-codes-v0.1.json`.
