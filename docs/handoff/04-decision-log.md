# 4. Decision log

Team 12 (Rishi Srikaanth, Manav Dhamani, Jonah Chang, Noelle Marcel, Abigail Oliver, Catherine Baeta) · Courtside Assist · 2026-12-17

**Code key:** D1 waiting period (filed before day 60) · D2 hearing waiver missing or unsigned · D4 child support worksheet missing · D5 worksheet not signed by both · D7 caption mismatch (names, case number or court differ between documents) · D11 separate proposed order missing (provisional, not checked) · D12 Notice of Trial Calendar Status missing (provisional, not checked) · D13 money judgment without a Notice of Judgment. "Q" numbers are open questions in the requirements document. The full list of 28 codes is in Section 2.

Two layers: **project decisions** (DEC-1 to DEC-12, from requirements document §4) and **architecture decision records** (design records 0001–0013 in `decisions/`, a standard decision-record format, each with the options considered and their trade-offs). Rishi Srikaanth, the project owner, made the design calls.

## 4.1 Project decisions

| ID | Decision | Date | Why / trade-off | Design record |
|---|---|---|---|---|
| DEC-1 | **Pivot to an accountability study.** The deliverables are the reason codes, the evaluation protocol and the test set; the automated pre-scan is the system under test, not the product. | Nov 2026 | Indiana's AI toolkit asks for "oversight and auditing mechanisms" but gives no way to measure misses, and no Indiana source does. Replaced the earlier Filing Field Helper (a litigant-facing form explainer). | — |
| DEC-2 | Measure misses with a blind audit that includes packets the scan passed, not by reviewing flags alone. | Nov 2026 | It's the only way to see what the tool misses. It costs reviewer time. | 0004 → 0007 |
| DEC-3 | **Rules first; language model only for fuzzy checks.** | Nov 2026 | Fewer model errors, easier to defend, and each check is tagged with its method. | 0003 |
| DEC-4 | **Court-hosted model.** Packet content never goes to a public AI service. | Nov 2026 | Packets are confidential. The AI toolkit's buyer's guide warns against relying on vendor claims. | 0005 |
| DEC-5 | The Filing Field Helper stays separate, as a tool for litigants. | Nov 2026 | Paper filers never reach an e-filing pre-scan. | — |
| DEC-6 | **The pre-scan never rejects and never recommends rejection.** It never raises tier A. Completeness only, never substance. | Nov 2026 | Trial Rule 88(A)(1) limits rejection to three grounds; this stays off the legal-advice line. The National Center for State Courts rates procedural filings as moderate risk, needing a human in the loop. | — |
| DEC-7 | Codes are tied to rules, not to any vendor's e-filing screens. | Nov 2026 | INfile's go-live for Allen is unconfirmed (Q4), so the codes must survive a platform change. | 0002 |
| DEC-8 | **Synthetic data only**, including the demo. | Nov 2026 | Real packets are confidential under Access to Court Records Rule 5. | — |
| DEC-9 | Audit sizing: e-filed, self-represented, agreed packets with children; each packet independently sampled at about 40%, pooled over months; sized on defective cells with exact intervals. | 2026-11-10 | Allen sees under 100 a month (about 15 in the frame), too few for a fixed sample in a short pilot. Per-code claims rest on the test set. | 0007 |
| DEC-10 | Dashboard in Streamlit: admin metrics view plus a review-first screen. | 2026-11-10 | The pipeline stays in Python, and the review-first workflow needs an input screen. | 0006 |
| DEC-11 | **Review first, then reveal**, on a random sample of all packets in the frame; disagreements go to a referee who doesn't know which answer is the tool. | 2026-11-10 | Unbiased recall, with a reference answer that never sees the tool's output, and automation bias becomes measurable. Costs more reviewer time per sampled packet. | 0007 |
| DEC-12 | First-version scope: rules for D1, D2, D4, D5, D7 (captions) and D13; language model for D7 only; D11 out; structured JSON before PDFs. | 2026-11-10 | Fits 2 developers in about 8 build days. Covers the 3 critical codes, a signature check, one fuzzy check and one local-rule check. | — |

## 4.2 Design records

| Record | Decision | Status | Key trade-off |
|---|---|---|---|
| 0001 | Record design decisions in a standard format, with the options considered | accepted | — |
| 0002 | Reason codes are platform-neutral | accepted | No ready-made mapping to any e-filing product, but codes survive a switch to INfile |
| 0003 | Rules first, language model only for fuzzy checks | accepted | Lower recall on fuzzy wording (see D13), but every flag can be explained |
| 0004 | Flagged queue plus a blind audit of unflagged packets | **superseded by 0007** | Auditing only unflagged packets never checks the *other* codes on flagged packets, so recall reads high (verification bias) |
| 0005 | Court-hosted model; a local open-weight model stands in for the demo | accepted | The stand-in may be weaker than what a court would host |
| 0006 | Dashboard audience (administrators, reviewers) and stack (Streamlit) | accepted | Fast to build, but limited UI control |
| 0007 | Review first, then reveal, with a blind referee | accepted | Costs more reviewer time, but gives unbiased recall and measures automation bias |
| 0008 | The code list is a JSON file validated by Pydantic models, with the schema generated from the models | accepted | One source of truth for the app, the rules and the scorer |
| 0009 | Test-set generator owned by a co-developer on a separate branch; rules author kept apart; hash-only manifest committed first; 260 packets | accepted | Slower handoff, but it limits the bias of a team grading its own work |
| 0010 | Local model is Gemma on vLLM-Metal; the D7 model check is **explain-only**, and no confidence is shown | accepted | No language-model recall to report, but the model can never weaken a flag or leak into the blind pass |
| 0011 | Admins may edit codes during the pilot: a wording change keeps the counts going, a definition change or new code restarts them; every review gets a comment box | accepted | Flexibility for the court; the wording/definition call is a judgment |
| 0012 | Rule engine: one function per code, preconditions, precedence, the language model only adds, every run records `RULES_VERSION` and the commit | accepted | Rules can't share logic, but each code's result stands alone |
| 0013 | Dashboard: one SQLite store; the blind pass is enforced where data is loaded, not just hidden on screen; demo login; one Streamlit app | accepted | Simple to run; needs a real database and real sign-in to scale |

## 4.3 Decisions for OJA and the county

These are OJA's or the county's to make, most of them in the day 1–14 charter and readiness steps of the 90-day pilot (Section 5). The design leaves a slot for each (protocol §11):

| Decision | Where it plugs in |
|---|---|
| Recall threshold for the critical codes (D1, D2, D4) | Decision rule 1 |
| k, the number of critical-code misses allowed in the field audit | Decision rule 2 |
| Sampling rate (design value about 40%; we recommend 100% of the frame for the 90-day pilot) | DEC-9, Section 5.3 |
| How packets reach the tool (staff-entered structured fields vs a PDF reader) | Section 5.3 |
| Who acts as blind reviewer, referee and agreement reviewer | Protocol §4 |
| How long to keep comment-box text and the accountability log | Protocol §9 |
| D11 and D12: retire or make firm | requirements document Q3, Q13, Q14 |
| D1 when the packet is filed on day 60, or day 60 falls on a weekend or holiday | Statute vs Indiana Legal Help wording; requirements document Q16 |
| What counts as a D7 caption match (leading zeros, suffixes, court name forms) | Section 1.2 |

## 4.4 Final recommendation

| Decision | Date | Why |
|---|---|---|
| Ask OJA to approve a **90-day shadow pilot** in one county, sponsored by OJA | 2026-12-11 | Of three options (wait for a vendor, roll out now, run a bounded pilot), only the pilot answers what the tool misses and whether review time rises before adoption, without a purchase or a statewide rollout |
