# 3. Known limitations and failure modes

Team 12 (Rishi Srikaanth, Manav Dhamani, Jonah Chang, Noelle Marcel, Abigail Oliver, Catherine Baeta) · Courtside Assist · 2026-12-17

**Code key:** D1 waiting period (filed before day 60) · D2 hearing waiver missing or unsigned · D4 child support worksheet missing · D5 worksheet not signed by both · D7 caption mismatch (names, case number or court differ between documents) · D11 separate proposed order missing (provisional, not checked) · D12 Notice of Trial Calendar Status missing (provisional, not checked) · D13 money judgment without a Notice of Judgment. "Q" numbers are open questions in the requirements document. The full list of 28 codes is in Section 2.

## 3.1 What the evidence does and doesn't show

| Limitation | Why it matters | What reduces it |
|---|---|---|
| **No real-world accuracy number exists.** The 100% result comes from synthetic packets. | Real packets will have problems and wording we didn't plant. | Run the shadow pilot (Section 5). Per-code recall in the field only becomes meaningful once enough defective packets have been seen. |
| **The edge-case test was also written by the team.** | It shows where the rules break, but it can't prove accuracy. | The pilot's blind review is the independent test; court staff can add their own edge cases. |
| **The same team built the rules and the test set.** | Planted problems may resemble what the rules already catch, which inflates recall. | The test set was frozen by hash, the rules were frozen before anyone saw it, the authors were kept apart, and a third of variants were held out. This reduces the bias but doesn't remove it. |
| **Most planted problems are structural.** | Free-text problems (D13 wording, D7 near-matches) are under-tested. | The 81-case edge-case suite (Section 1.2). Add new variants with each rule change. |
| **The defect mix is unknown.** | We don't know which problems are common in Allen, so the test set weights all codes equally. | The court supplies returns and cure-order counts (requirements document Q2) to weight results. |
| **Packets may rarely come back.** | If Allen staff fix mismatches informally, the problem is smaller than stated. | Questions Q1, Q3, Q11, Q13 and Q15 in the requirements document test this. |

## 3.2 Failure modes

| Failure mode | Effect | Example | Severity |
|---|---|---|---|
| **D13 only knows three keyword families** | Miss | A lump-sum judgment, "past-due support", "counsel fees", "payable as a money judgment"; "Neither party waives the arrearage" (the negation word hides it); a cash property settlement (arguable) | Medium |
| **D13 checks negation only before the keyword** | False flag | "Each party's request for attorney fees is denied"; fees reserved; arrearage left to the state; "paid in full" | Low (quick to dismiss) |
| **D13 flags any mention, even a zero amount** | False flag | "The arrearage is $0", "zero dollars" | Low |
| **D7 strict matching** | False flag | Leading zeros dropped, "Jr.", "Allen County Superior Court No. 8" | Low, but frequent, which risks alert fatigue |
| **D7 always trusts the petition** | Right problem, wrong document | A typo on the petition only: the three correct documents are flagged instead | Low; the problem is still caught (11 of 39 test-set cases) |
| **D4 trusts the "support ordered" field** | Miss | Field says no, text orders support | **High once a PDF reader fills that field** |
| **D1 ignores legal holidays and the Trial Rule 6(A) roll-forward** | Possible false flag or miss around day 60 | Day 60 on a holiday | Low; an open legal question (requirements document Q16) |
| **Only captions are compared** | Miss | A name mismatch inside the agreement's body text | Medium; out of D7's sourced scope |
| **A rule crashes** | That code is "not checked by AI", never "clean" | — | Low; visible on the Results page |
| **Local model unavailable or wrong** | No explanation, or a wrong label; **the flag itself is unaffected** | — | Low (explain-only) |

## 3.3 Not built

- **No PDF reader.** The pre-scan reads structured JSON (documents, captions, signature boxes, metadata). Real packets are PDFs or scans. A PDF reader will have its own error rate, which must be measured separately. Every rule above inherits its mistakes, especially D4 (the support field) and D2/D5 (signature boxes).
- **6 of the 22 codes the tool may raise have rules.** Tiers B and C, plus D3, D6, D8, D10, D11 and D12, are defined and sourced but not checked. They show as "not checked by AI".
- **Stand-in language model.** Gemma 4 E2B (4-bit) runs locally on a Mac through vLLM-Metal. A court-hosted model may perform differently. The model is explain-only, so it isn't scored, and vLLM doesn't guarantee identical output across hardware or versions.
- **Demo login.** It has no passwords; names and roles are self-declared. A court deployment needs real sign-in, which matters because the accountability log records reviewer identity.
- **Hosted demo.** It isn't court infrastructure. Streamlit Community Cloud is used only for synthetic data. Its database resets when the app sleeps, and it runs without the local model.
- **One SQLite file.** This is fine for a pilot at a single site (design record 0013). Many concurrent users or several courts would need a server database.
- **Not built yet:** PDF versions of the test-set packets, and a datasheet describing the test set.

## 3.4 Pilot limits

- **Per-code recall in the field.** At about 15 packets a month in the frame, even 100% sampling gives too few defective packets per code, so per-code recall must rest on the test set. The field audit gives an overall miss rate.
- **Small frame.** The pilot covers e-filed, self-represented, agreed packets with children, roughly 15 a month in Allen (estimated; the e-filing share is unknown, requirements document Q12). Paper filings never reach an e-filing pre-scan.
- **Reviewer cost.** Reviewing first and then seeing the flags takes longer than checking flags alone, and each disagreement adds referee time. Reviewers need brief training.
- **No canary packets.** Planting known-bad fake filings in a real queue would put them in court records, so reviewer attention is checked only through the audit.
- **Wording vs definition is a judgment call.** Under design record 0011, a wording edit keeps the counts going and a definition edit restarts them. Misclassifying an edit could mix results that shouldn't be compared.
- **The comment box can hide problems.** A problem written in free text instead of coded doesn't count toward recall. The admin view counts these but can't prevent them.

## 3.5 Open legal questions

From requirements document §9. Each one changes what the tool should flag.

| Q | Question | If answered, what changes |
|---|---|---|
| Q1 | Does anyone check decree packets between clerk and judge? | Who the users are |
| Q3 / Q14 | Does the Indiana Legal Help combined Settlement Agreement and Decree satisfy Allen County Local Rule LR02-TR58-20(A)? Do clerks reject proposed orders for local-rule violations? | D11 retired or made firm |
| Q11 / Q15 | Is the worksheet gap real in Allen? Do filers use the Indiana Legal Help packet or Allen's own forms? | How much weight D4 gets |
| Q13 | Does the Notice of Trial Calendar Status apply to self-represented filers? | D12 retired or made firm |
| Q16 | Does Trial Rule 6(A) move a weekend or holiday day 60? | D1 boundary |
| — | "At least sixty" (statute) vs "more than sixty" (Indiana Legal Help waiver) | D1 on day 60 |
| — | Do a dropped leading zero, a suffix or a long-form court name count as a mismatch? | D7 normalization |
