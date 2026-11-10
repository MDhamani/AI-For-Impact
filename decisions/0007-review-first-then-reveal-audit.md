---
status: accepted
date: 2026-11-09
decision-makers: Rishi Srikaanth
supersedes: 0004-flagged-queue-plus-blind-audit
---

# 0007: Review first, then reveal audit

## Context and Problem Statement
ADR 0004 measured misses by reviewing every flagged packet and a random sample of
unflagged ones. An independent review on 2026-11-09 found two flaws:

- **Not blind.** Reviewers confirm or dismiss flags, so they see the AI output. That
  invites automation bias.
- **Recall is biased.** The unit is packet × reason code, but only unflagged packets
  are audited. A flagged packet's other codes are never checked, so misses there
  go uncounted and recall reads high.

The kit's purpose stays as in PRD §1: name decree-packet defects consistently and
measure what an AI pre-scan misses. Two hypotheses sit beside it, stated but not
claimed in the demo:

- The product reduces reviewer effort and time. A pilot tests this with court-staff data.
- Faster, accurate review helps more people get the legal help they need. Stated, not measured.

How should the audit work so recall is unbiased and the reference standard never
sees AI output?

## Decision Drivers
- Unbiased recall at the packet × code level.
- Reference standard blind to AI output.
- Measure automation bias, not just assume it.
- Keep extra reviewer time bounded.
- Explainable to a court administrator.
- Fits 2 developers and about 8 build days.

## Considered Options
1. **Two tracks.** Normal flag queue for precision; a separate team does a blind full
   review of a simple random sample of all packets for recall.
2. **Stratified sample with weighting.** Blind full review, sampling flagged and
   unflagged packets at different rates, then weighting back (Begg and Greenes, 1983).
3. **Review first, then reveal.** On a random sample, the reviewer completes the full
   checklist blind, locks it, then sees the AI flags and confirms or dismisses each.

## Decision Outcome
Chosen option: 3, review first, then reveal.

In the context of measuring what an AI pre-scan misses in decree packets, facing an
audit that showed reviewers the AI output and never checked flagged packets' other
codes, we decided for a review-first, then-reveal audit on a random sample of all
packets in the frame, with blind adjudication of disagreements, and against two tracks
or a weighted stratified sample, to achieve unbiased recall and a direct measure of
automation bias, accepting extra reviewer time on the sampled packets.

Details:
- **Sample frame.** E-filed, self-represented, agreed divorce-with-children decree
  packets in Allen County, flagged and unflagged. Each packet is sampled or not at
  receipt, before any scan output exists, at a fixed rate (Bernoulli sampling, not a
  simple random sample of fixed size).
- **Hold-out.** Sampled packets stay out of the normal flag queue until the blind pass
  is locked. The blind reviewer is a different staff member from the queue reviewer.
- **Blind first pass.** Reviewer codes every reason code, then locks the result.
- **Reveal.** Reviewer then sees the flags and confirms or dismisses each one. Changes
  from the locked pass are logged.
- **Adjudication.** Every disagreement between the locked blind pass and the AI flags
  goes to a second reviewer who does not know which side came from the AI. Recall and
  precision are scored against the adjudicated answer. A post-reveal change counts as
  automation bias only when adjudication says the change was wrong.
- **Metrics units.** Per-code recall = TP / (TP + FN) over defective packet × code
  cells. Field miss rate = missed defective cells ÷ all defective cells in the sample.
  Also report the number of packets with at least one missed defect.
- **Sizing.** Size the pilot on expected defective cells, not packets, using
  Clopper–Pearson.
- **Gate.** Critical-code recall is certified on the synthetic benchmark (two-sided
  Clopper–Pearson). The field audit reports the overall miss rate and checks that
  observed critical-code misses ≤ k, with k set by the court before use.
- **Excluded codes.** Provisional and advisory codes are left out of headline recall
  and the gate, and reported separately.
- **Intervals.** Two-sided Clopper–Pearson. 30 of 30 caught gives recall of at least 88.4%.
- **Benchmark independence.** Freeze the planted-defect set before rules are written,
  or have different people write rules and plant defects. PRD §7 sets how.
- **Pilot baseline.** Record timestamps (received, first review, returned or cured,
  decree entered) before the pre-scan goes live, so the time hypothesis can be tested.
- **Canary packets.** Designed, not run. Fake filings in a real court queue would
  enter court records.

### Consequences
- Good: recall is unbiased, because flagged packets get a full blind check too.
- Good: the locked-then-revealed pair measures automation bias directly.
- Good: every sampled packet gives both a reference answer and an operational decision.
- Bad: more reviewer time per sampled packet than a flag-only review.
- Bad: the sampled workflow differs from normal clerk review, so reviewers need brief training.
- Bad: the field sample can't certify rare codes; that claim rests on the synthetic benchmark.
- Bad: adjudication costs extra reviewer time per disagreement.
- Bad: the narrower frame (self-represented, e-filed, agreed) yields fewer packets a
  month, so the pilot takes longer.
- Follow-up (2026-11-10, project owner approved editing in place): added hold-out,
  adjudication, metric units, gate and excluded codes after independent review #2.
- Follow-up (2026-11-10, project owner approved): the field miss rate now counts scored codes only (active, `prescan_may_raise` true, checked by the pre-scan version under test). Other defects are reported as "not checked by AI". Reviewer agreement double-codes every sampled packet until 30, then 20%. See `docs/architecture/protocol.md` §5 and PRD §7.
- Follow-up (done 2026-11-09): PRD §6–§7 updated; ADR 0004 marked superseded; pending
  ADRs renumbered to 0008 taxonomy schema, 0009 benchmark generator, 0010 local model choice.

## Sources
- Begg, C. B., and Greenes, R. A. (1983). Assessment of diagnostic tests when disease
  verification is subject to selection bias. *Biometrics* 39(1).
- Bossuyt, P. M., et al. (2015). STARD 2015. *BMJ* 351:h5527.
- Parasuraman, R., and Manzey, D. H. (2010). Complacency and bias in human use of
  automation. *Human Factors* 52(3).
- `docs/architecture/prd.md` §1, §7

## What I learned
