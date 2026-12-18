# 2. Source and rule documentation

Team 12 (Rishi Srikaanth, Manav Dhamani, Jonah Chang, Noelle Marcel, Abigail Oliver, Catherine Baeta) · Courtside Assist · 2026-12-17

**Code key:** D1 waiting period (filed before day 60) · D2 hearing waiver missing or unsigned · D4 child support worksheet missing · D5 worksheet not signed by both · D7 caption mismatch (names, case number or court differ between documents) · D11 separate proposed order missing (provisional, not checked) · D12 Notice of Trial Calendar Status missing (provisional, not checked) · D13 money judgment without a Notice of Judgment. "Q" numbers are open questions in the requirements document. The full list of 28 codes is in Section 2.2 below.

Each reason code cites the rule, statute, guideline or packet instruction it comes from. We used official sources only: in.gov/courts, rules.incourts.gov, iga.in.gov, indianalegalhelp.org, allencounty.in.gov and allencountyclerk.in.gov.

The codes are stored in `taxonomy/reason-codes-v0.1.1.json`, validated against `taxonomy/reason-codes.schema.json` (design record 0008).

## 2.1 Tiers

Indiana publishes no list of reasons for returning e-filings; we searched the official sources and found none (requirements document §11). We built one from Trial Rule 88, Trial Rule 6(H), Trial Rule 10, the Indiana E-Filing User Guide (Sep 2026), Child Support Guideline 3B, Indiana Code 31-15-2-13, the Allen County Family Law Local Rules (LR02) and the Indiana Legal Help packet, and structured it after Oregon's statewide 27-code list.

| Tier | What happens to the filing | Source | Can the tool raise it? |
|---|---|---|---|
| **A. Clerk reject** | Rejected | Trial Rule 88(A)(1): only three grounds | **Never.** Staff code these by hand so rejections are recorded the same way every time |
| **B. Can't be processed** | Returned, 3 business days to cure | Trial Rule 88(A)(2); E-Filing User Guide | Yes (rules) |
| **C. Filing mechanics** | Processed, returned by the clerk for correction | Trial Rule 88(A)(3); E-Filing User Guide | Partly |
| **D. Decree completeness** | Court cure order or refusal | Trial Rule 88(B); Trial Rule 6(H); Child Support Guideline 3B; Indiana Code 31-15-2-13; Indiana Legal Help; Allen County Local Rule LR02-TR58-20; Allen County Local Rule LR02-TR4-4 | Yes (rules, plus a language model for fuzzy checks) |
| **E. Substance** | The judge decides | — | **Never coded.** Fairness of terms and best interests are out of scope |

## 2.2 Codes

"Rule built" means rules 0.1.0 has a working rule for the code.

| Code | Tier | Problem | Source(s) | Method | Status | Tool may raise | Rule built |
|---|---|---|---|---|---|---|---|
| A1 | A | Fee not paid | Trial Rule 88(A)(1) | manual | active | no | — |
| A2 | A | Sent to the wrong court case system | Trial Rule 88(A)(1) | manual | active | no | — |
| A3 | A | Filer requested rejection | Trial Rule 88(A)(1) | manual | active | no | — |
| B1 | B | Corrupt or not viewable | Trial Rule 88(A)(2); E-Filing User Guide | rule | active | yes | no |
| B2 | B | Fillable PDF not printed to PDF | Trial Rule 88(A)(2); E-Filing User Guide | rule | active | yes | no |
| B3 | B | Encrypted or embedded files | Trial Rule 88(A)(2); E-Filing User Guide | rule | active | yes | no |
| B4 | B | Illegible or below scan standard | Trial Rule 88(A)(2); E-Filing User Guide | rule | active | yes | no |
| B5 | B | Unsupported special characters | Trial Rule 88(A)(2); E-Filing User Guide | rule | active | yes | no |
| B6 | B | Wrong page size or orientation | Trial Rule 88(A)(2); E-Filing User Guide | rule | active | yes | no |
| C1 | C | Wrong filing code or description | Trial Rule 88(A)(3); E-Filing User Guide | rule | active | yes | no |
| C2 | C | Proposed order not filed on its own | Trial Rule 88(A)(3); E-Filing User Guide | rule | active | yes | no |
| C3 | C | Confidential document not filed separately | Trial Rule 88(A)(3); E-Filing User Guide | manual | active | no | — |
| C4 | C | Party information incomplete | Trial Rule 88(A)(3); E-Filing User Guide | rule | active | yes | no |
| C5 | C | Missing signature (other documents) | Trial Rule 88(A)(3); E-Filing User Guide | rule | active | yes | no |
| C6 | C | Case number or court missing | Trial Rule 88(A)(3); E-Filing User Guide | rule | active | yes | no |
| **D1** | D | Filed before the 60-day waiting period ended *(critical)* | Indiana Code 31-15-2-13; Trial Rule 6(H); Indiana Legal Help packet pp.3, 26; Allen County Divorce page | rule | active | yes | **yes** |
| **D2** | D | Waiver missing or not signed by both *(critical)* | Indiana Code 31-15-2-13(1); Indiana Legal Help packet p.26 | rule | active | yes | **yes** |
| D3 | D | Agreement or decree not signed or notarized | Indiana Legal Help packet; Allen County Local Rule LR02-TR58-20(A) | hybrid | active | yes | no |
| **D4** | D | Child support worksheet missing *(critical)* | Child Support Guideline 3B; Allen County Divorce page; Allen County Child Support page | rule | active | yes | **yes** |
| **D5** | D | Worksheet not signed by both | Child Support Guideline 3B | rule | active | yes | **yes** |
| D6 | D | Support differs from worksheet | Child Support Guideline 3B | rule | active | yes | no |
| **D7** | D | Names, case number or court don't match across documents | Trial Rule 10(G), (I); Indiana Legal Help instruction "match the other court forms filed in this case" | hybrid | active | yes | **yes** (captions only) |
| D8 | D | Custody, parenting time or insurance blank | Indiana Legal Help packet | hybrid | active | yes | no |
| D10 | D | Proof the respondent was served is missing | Allen County Local Rule LR02-TR4-4(C), (A)(2) | rule | active | yes | no |
| D11 | D | No separate proposed order for the judge to sign | Allen County Local Rule LR02-TR58-20(A); Trial Rule 82 | rule | **provisional** | yes | no (left out on purpose) |
| D12 | D | Notice of Trial Calendar Status missing | Allen County Local Rule LR02-TR58-20(B) | rule | **provisional** | yes | no |
| **D13** | D | Money judgment but no Notice of Judgment | Allen County Local Rule LR02-TR58-20(C) | hybrid | active | yes | **yes** (keywords only) |
| ADV1 | advisory | Parenting class may be required | Allen County Local Rule LR02-FL00-36 | manual | advisory | no | — |

D9 was retired and became ADV1, because the parenting-class certificate isn't a decree requirement in dissolution cases (requirements document Q7). Retired IDs are never reused.

**Why D11 is left out:** under Trial Rule 82, forms approved for statewide use "must be accepted for filing subject to Rule 88", and the Indiana Legal Help Settlement Agreement and Decree is one of them (form CCA-DC-0319-1025). D11 would fire on nearly every Indiana Legal Help packet (requirements document Q3, Q14).

## 2.3 6 rules

Each rule is one function in `src/courtside/rules/`. It reads only the packet, never calls another rule, and returns flags with evidence text, or "not applicable" when its precondition fails (design record 0012). `RULES_VERSION = 0.1.0`, frozen as git tag `rules-v0.1` before anyone saw the test set.

### D1: filed before day 60 (`d1.py`)
- **Source:** Indiana Code 31-15-2-13: "At least sixty (60) days after a petition is filed … the court may enter a summary dissolution decree without holding a final hearing." Trial Rule 6(H) and Allen's Divorce page say the same.
- **Input:** `petition_filed` and `packet_filed` dates from the case metadata.
- **Logic:** flag if `packet_filed − petition_filed < 60` days. Day 60 itself passes. A packet dated before its petition gets its own message.
- **Uncertainty:** if day 60 falls on a weekend, the flag adds that whether Trial Rule 6(A) moves the date is an open question (requirements document Q16). Legal holidays aren't handled yet; that needs the court's official holiday calendar.
- **Open:** the Indiana Legal Help waiver says "more than sixty days". If the court follows that wording, day 60 should flag too.

### D2: waiver missing or not signed by both (`d2.py`)
- **Source:** Indiana Code 31-15-2-13 requires "verified pleadings, signed by both parties, containing: (1) a written waiver of final hearing."
- **Logic:** flag if there is no Verified Waiver. Otherwise flag unless at least one copy is signed by both parties. The message names who is missing, or says "no single waiver is signed by both" when each party signed a different copy.
- **Not checked:** whether the waiver is properly verified, meaning the penalty-of-perjury statement.

### D4: support ordered, worksheet missing (`d4.py`)
- **Source:** Child Support Guideline 3B: a worksheet is required "when the court is asked to order support. This includes cases in which agreed orders are submitted." Allen's Child Support page: without it "the court may not approve your Agreed Entry, and your case will be delayed."
- **Logic:** if `support_ordered` is false → not applicable. If true and no worksheet is filed → flag.
- **Why it matters:** the statewide Indiana Legal Help agreed-divorce packet doesn't include the worksheet, even though its decree refers to "the attached Child Support Obligation Worksheet." This is the main gap we found.
- **Open:** Allen's Divorce page says the worksheet is required "for all cases involving children", which is broader than Child Support Guideline 3B (requirements document Q11). Whether a $0 agreement still needs one is a legal question.

### D5: worksheet not signed by both (`d5.py`)
- **Source:** Child Support Guideline 3B (a worksheet signed by both parties).
- **Logic:** not applicable if support isn't ordered or there is no worksheet (a missing worksheet is D4's job). Otherwise the same signature logic as D2.

### D7: caption doesn't match across documents (`d7.py`)
- **Source:** Trial Rule 10 (captions); Indiana Legal Help instruction "Fill out this top section to match the other court forms filed in this case."
- **Fields:** petitioner, respondent, case number, court.
- **Logic:** the petition is the reference copy. Each other document's caption is compared with the petition after normalizing: names and court ignore case, accents, punctuation and extra spaces, but keep hyphens; case numbers ignore spaces and case only. Blank fields count as mismatches. With no petition, documents are compared with each other.
- **Uncertainty:** names that differ only in the middle get an extra note. The local language model labels each D7 flag (*typo*, *middle name or initial*, *likely different person*, *unclear*), explain-only (design record 0010).
- **Known issues:** when the petition itself has the error, the rule flags every *other* document instead of the petition (11 of 39 test-set cases; the fix is in Section 5.4). Leading zeros in case numbers, name suffixes and long-form court names are flagged. Whether they should count as a match is left to the court (Section 1.2). Checking children and dates across documents is provisional and not built, because no rule states it.

### D13: money judgment, no Notice of Judgment (`d13.py`)
- **Source:** Allen County Local Rule LR02-TR58-20(C): a Notice of Judgment shall be e-filed when a money judgment is rendered by agreement. The rule names child support arrearage, property equalization payment and attorney fees as examples.
- **Logic:** not applicable without agreement text. No flag if a Notice of Judgment is filed. Otherwise the rule searches the agreement sentence by sentence, for the three examples the local rule names, in this order: (1) child support arrearage ("arrears", "arrearage"); (2) an equalization payment ("equaliz…", only when the same sentence names a payment, property or estate); (3) attorney fees ("attorney fees", "attorney's fees"). A match is skipped if one of the four words before it is a negation ("no", "not", "none", "without", "waive…") or, for fees, "own". Any other match is flagged, with the sentence quoted as evidence.
- **Known issues:** misses judgments outside the three keyword families (a lump sum, "past-due support", "counsel fees", "payable as a money judgment"). Because negation is only checked *before* the keyword, it flags fees that are denied or reserved, arrearages left for later, zero amounts and "paid in full" (Section 1.2; fixes in Section 5.4). Design record 0003 plans a language-model check for D13; it isn't built.

## 2.4 What every rule shares

- **Never tier A, never a rejection.** The engine refuses to run tier A or manual codes, regardless of what a rule file says.
- **Precedence.** When two codes flag the same document, the more specific code wins, and the other flag is marked `superseded_by`, not deleted.
- **Traceability.** Every run records `RULES_VERSION`, the git commit (marked `-dirty` if the code was edited), the taxonomy version and which codes ran, were not applicable, errored or have no rule yet.

## 2.5 Sources

The full source list with URLs is in `docs/architecture/prd.md` (Sources) and in each code's `sources` entry in the taxonomy file.
