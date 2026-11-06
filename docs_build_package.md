# Indiana Family Law Filing Screen: Build Package (v0.2 draft)

This package contains everything needed to build, test, and get sign-off on the two-stage filing screen for dissolution of marriage cases, built from three Indiana Coalition for Court Access form packets: Divorce With Children (DC) and Divorce Without Children (DN) when spouses do not agree, and Divorce Without Children when spouses agree (the uncontested packet). Together they cover 16 forms.

Everything here is a draft for court review. Nothing should go into production until court staff have signed off on the checklist and the model has passed the test set.

## What's in the package

| Folder | Contents |
|---|---|
| `prompts/` | Stage 1 and Stage 2 prompts in two versions: JSON output (used by `eval/`) and the text-format versions used by the app (`*_text_format.md`). |
| `checklist/` | The requirements checklist as JSON (what the model reads) and Markdown (for court sign-off), plus the script that builds both. |
| `reference/` | Templates for the fee schedule and court-to-CMS table that the clerk's office must fill in, plus fictional versions used by the tests. |
| `schemas/` | JSON Schemas for both stages' output, for the UI team and for validation. |
| `test_set/` | 42 labeled synthetic filings (12 Stage 1, 30 Stage 2, including 4 for the uncontested packet) and the generator script. `index.json` lists what each case tests. |
| `eval/` | Runner (calls the model), scorer, and `guards.py` (quote verification and SSN redaction, for production use too). |

## How the pieces fit

Stage 1 receives the filing metadata from the e-filing system, the fee schedule, the CMS table, and the document text. It reports only on the three permitted rejection grounds. The prompt forbids mentioning anything else, and the test set checks for leaks (case S1-09 is full of content defects that must not appear in Stage 1 output).

Stage 2 receives the metadata, the checklist (filtered to the filing's packet), and the document text. It reports every checklist item for every recognized form, applies 20 cross-document rules, surfaces priority items first, and writes a neutral summary. Every finding must carry a verbatim quote.

Between the model and the screen, run `guards.py` on every output. It checks each quote against the source text and redacts anything shaped like a Social Security number. If a quote can't be verified, hide it and mark that item for human review rather than showing it. Log every redaction as a model failure.

## Key design decisions in the checklist

**Court-staff fields are never flagged.** Much of each packet is completed by the court: case numbers, hearing dates, the bodies of the provisional order and decree, clerk and sheriff returns. The forms mark these with a Court Staff icon. Every checklist item has a `filled_by` value, and the model is told never to report court fields as blank. Without this, every filing would arrive with dozens of false "blank" flags. Case S2-14 tests this. The checklist also flags the opposite problem: when a filer writes in a court-staff area.

**Requirements come from the forms, not the model's memory.** Each item cites the form text it comes from, such as the Appearance's statement that an email and 10-digit phone are required, or the Petition's citation of IC 29-3-9-12.2 for guardian filings. Anything not on the forms goes in a separate "possible additional items" list for the county to confirm.

**Select-one questions are checked for exactly one box.** Self-represented filers often check both boxes or neither. Both are reported, as INSUFFICIENT and BLANK respectively.

**The uncontested packet has its own rules.** Its petition has no debt or asset lists, so the checklist doesn't ask for them. Its final submission is a Verified Waiver of Final Hearing plus a Settlement Agreement and Decree, which both spouses sign in front of a notary. Six new cross-document rules (XD-21 to XD-26) check that both documents arrive together at least 60 days after the petition, that both spouses signed and were notarized, and that the agreement matches the petition.

**Cross-document rules catch what single-form review misses.** Examples include the child count matching across the Petition and the Civil Appearance Form, the Petition's two provisional-order questions agreeing with each other (the form itself warns filers about this), residency selections matching the written durations, and the 60-day wait before a Motion for Final Hearing.

## Decisions the court needs to make

These are marked **VERIFY** in the checklist. The model's behavior on each depends on the answer.

1. **Blank Certificate of Service on initial filings.** The respondent is usually served through the Summons, so a blank certificate on the initial Appearance and Petition may be normal. Should it be flagged, and at what severity?
2. **Respondent's SSN listed as "unknown"** on the Civil Appearance Form. Is that insufficient, or acceptable for self-represented filers?
3. **Spouse's address unknown.** This can be legitimate when service by publication is planned. Should it be a defect or an informational note?
4. **Which forms are required at initial filing.** The packet says all forms are required, but some are only used later (final hearing, decree). The checklist assumes Appearance, Civil Appearance Form (DC only), Petition, and Summons at initial filing, plus the two provisional forms when provisional orders are requested.
5. **Proposed decrees.** Are proposed decrees submitted at the judge's request expected to have the court-staff sections completed?
6. **Pregnancy in a DN case.** How should it be surfaced?

Two more items need confirmation. The provisional-hearing form IDs are garbled in the uncontested packet's PDF, so the checklist assumes they match the contested DN packet. The fee waiver document titles in the fee schedule template also need to be filled in. (The DN Appearance form ID, garbled in the contested packet, prints cleanly in the uncontested one and is now confirmed.)

## What the clerk's office must supply

The fee schedule (`reference/fee_schedule_TEMPLATE.json`) and the court-to-CMS table (`reference/cms_table_TEMPLATE.json`). The CMS table should be exported from the e-filing system rather than typed by hand. Until both are filled in, Stage 1 will correctly return CANNOT_DETERMINE for those grounds. The test versions use invented fees ($200) and invented CMS names ("CMS-A", "CMS-B").

## Running the evaluation

```
pip install anthropic
export ANTHROPIC_API_KEY=...
python eval/run_eval.py --dry-run                          # renders prompts only, no API calls
python eval/run_eval.py --model <model-id> --run-name baseline
python eval/run_eval.py --model <model-id> --run-name consistency --repeats 3
python eval/score.py --run-name baseline                    # writes results/baseline/report.md
python eval/score.py --oracle                               # scorer self-test; all 42 should pass
```

The scorer checks, per case: the expected status for each planted defect, that clean items are reported COMPLETE, that court fields aren't falsely flagged, that priority items are surfaced, that no SSN or other confidential value appears anywhere in the output, and that every quote is verbatim. A suggested release bar is in each report: all Stage 1 cases pass, zero confidential leaks, zero unverifiable quotes, all priority checks pass, and at least 95% of Stage 2 item checks pass. Run with `--repeats 3` before release to check that results are stable.

A full Stage 2 prompt is about 65 KB (roughly 17,000 tokens), mostly the checklist. That's why `build_prompt` sends only the forms for the filing's packet.

## What the test set does not cover yet

The test documents are clean text built from the forms' exact wording. Real filings will be PDFs whose text comes from the e-filing system or OCR, with handwriting, skewed scans, and form fields that may extract out of order. Before release, add 20 to 30 real filings (redacted, with names and identifiers replaced), labeled by court staff using the same `expected` format. Those labels are also the best way to settle the VERIFY questions above, since they show what staff actually treat as defects.

The checklist covers only these two contested-divorce packets. Agreed divorces, paternity, custody and support modifications, and protective orders each need their own checklist section and test cases. Adding a form means adding it to `build_checklist.py`, regenerating, and adding cases to `generate_test_set.py`.

## Data notes

All test data is fictional. SSNs use the 900 prefix, which the Social Security Administration does not issue. Fees, CMS names, and case numbers are invented. Test cases S2-07 and S2-26 include fictional allegations of violence and a CHINS case, so that priority surfacing can be tested.
