"""Edge-case and stress test for the pre-scan rules.

The benchmark (260 packets) scores 100% because its defects are built from the same
definitions the rules implement. This script probes the edges on purpose.

Batches:
  A  cases aimed at the caption and money-judgment checks
  B  boundary cases across all six checks, plus packets with two problems
  R  robustness under stress: empty and odd packets, huge text, many copies, throughput

Every case mutates the clean demo packet (samples/demo-01.json) and states what a careful
reviewer would code. Each case is scored on all six codes, so a check that fires where it
shouldn't counts as a false alarm even if the case is "about" another code.

Run:  uv run python scripts/stress_test.py              (summary + failures)
      uv run python scripts/stress_test.py --all        (every case)
      uv run python scripts/stress_test.py --json out.json
Synthetic data only: every party and case number is made up.
"""

import argparse
import json
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from courtside.packet import DocType, Packet, Party, Signature, load_packet
from courtside.prescan import RULES_VERSION, run_prescan
from courtside.taxonomy import load_taxonomy

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "samples" / "demo-01.json"
TAXONOMY = ROOT / "taxonomy" / "reason-codes-v0.1.json"
BENCH = ROOT / "benchmark" / "v0.1" / "packets"
CODES = ("D1", "D2", "D4", "D5", "D7", "D13")

PET, WAIVER, AGREE, WS, NOJ = (
    DocType.PETITION,
    DocType.VERIFIED_WAIVER,
    DocType.SETTLEMENT_AGREEMENT_AND_DECREE,
    DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET,
    DocType.NOTICE_OF_JUDGMENT,
)


@dataclass
class Case:
    case_id: str
    batch: str
    note: str
    mutate: Callable[[Packet], None]
    expect: dict[str, bool] = field(default_factory=dict)  # codes not listed are expected clean
    flag_doc: DocType | None = None  # where the main flag should point, if it matters
    arguable: bool = False  # the right answer is a policy call for the court


# ---- mutation helpers (each returns a function that edits a Packet in place)

def doc(p: Packet, t: DocType):
    return next(d for d in p.documents if d.type == t)


def chain(*fns):
    def m(p):
        for f in fns:
            f(p)
    return m


def text(t: str):
    def m(p):
        doc(p, AGREE).text = t
    return m


def gap(days: int, petition: date | None = None):
    def m(p):
        if petition:
            p.metadata.petition_filed = petition
        p.metadata.packet_filed = p.metadata.petition_filed + timedelta(days=days)
    return m


def caption(t: DocType, fld: str, value):
    def m(p):
        d = doc(p, t)
        setattr(d.caption, fld, value(getattr(d.caption, fld)) if callable(value) else value)
    return m


def caption_all(fld: str, value: str):
    def m(p):
        for d in p.documents:
            setattr(d.caption, fld, value)
    return m


def drop(t: DocType):
    def m(p):
        p.documents = [d for d in p.documents if d.type != t]
    return m


def add_copy(t: DocType, as_type: DocType | None = None, signed: bool | None = None, n: int = 1):
    def m(p):
        for _ in range(n):
            c = doc(p, t).model_copy(deep=True)
            if as_type:
                c.type = as_type
                c.text = None
            if signed is not None:
                for s in c.signatures:
                    s.signed = signed
            p.documents.append(c)
    return m


def sign(t: DocType, party: str, signed: bool):
    def m(p):
        for s in doc(p, t).signatures:
            if s.party.value == party:
                s.signed = signed
    return m


def signatures(t: DocType, sigs: list[tuple[str, bool]]):
    def m(p):
        doc(p, t).signatures = [Signature(party=Party(a), signed=b) for a, b in sigs]
    return m


def support(ordered: bool):
    def m(p):
        p.metadata.support_ordered = ordered
    return m


def split_waiver(p: Packet) -> None:
    w = doc(p, WAIVER)
    w2 = w.model_copy(deep=True)
    for s in w.signatures:
        s.signed = s.party.value == "petitioner"
    for s in w2.signatures:
        s.signed = s.party.value == "respondent"
    p.documents.append(w2)


def strip_leading_zeros(cn: str) -> str:
    head, tail = cn.rsplit("-", 1)
    return f"{head}-{tail.lstrip('0')}"


def weekday_petition(weekday: int) -> date:
    """A petition date whose day 60 falls on the given weekday (5 = Saturday)."""
    d = date(2026, 3, 2)
    while (d + timedelta(days=60)).weekday() != weekday:
        d += timedelta(days=1)
    return d


CLEAN_TEXT = (
    "The parties agree to share legal custody of their child. Petitioner will have primary "
    "physical custody. Respondent shall pay child support of $142 per week."
)

# ---- batch A: the original 20 (rules 0.1.0 results are recorded in the handoff docs)

A = [
    Case("A-D13-lump-sum", "A", "Lump-sum judgment, no category keyword", text(
        "Respondent shall pay Petitioner a lump sum of $4,500, and the Court enters judgment for that sum."),
        {"D13": True}),
    Case("A-D13-back-support", "A", "'Past-due support', not 'arrearage'", text(
        "Respondent owes $2,300 in past-due child support, reduced to judgment."), {"D13": True}),
    Case("A-D13-counsel-fees", "A", "'Counsel fees', not 'attorney fees'", text(
        "Respondent shall pay $1,200 toward Petitioner's counsel fees, and judgment is entered for that amount."),
        {"D13": True}),
    Case("A-D13-negation-window", "A", "'Neither party waives' hides a real judgment", text(
        "Neither party waives the arrearage of $3,000 owed by Respondent, which is reduced to judgment."),
        {"D13": True}),
    Case("A-D13-fees-denied", "A", "Attorney fees mentioned only to deny them", text(
        "Each party's request for attorney fees is denied.")),
    Case("A-D13-arrearage-tbd", "A", "Arrearage left to the Title IV-D office", text(
        "Any child support arrearage shall be determined later by the Title IV-D prosecutor.")),
    Case("A-D13-zero-arrearage", "A", "Arrearage is zero", text("The parties agree the child support arrearage is $0.")),
    Case("A-D13-own-fees", "A", "Each party pays their own fees", text("Each party shall pay their own attorney fees.")),
    Case("A-D13-no-arrears", "A", "'There are no arrears'", text("There are no arrears owed by either party.")),
    Case("A-D1-day-60", "A", "Exactly day 60 (statute: 'at least sixty')", gap(60), arguable=True),
    Case("A-D1-day-59", "A", "Day 59", gap(59), {"D1": True}),
    Case("A-D1-negative", "A", "Packet dated before the petition", gap(-3), {"D1": True}),
    Case("A-D2-split-copies", "A", "Two waiver copies, each signed by one party", split_waiver, {"D2": True}),
    Case("A-D4-metadata-wrong", "A", "Text orders support, but the 'support ordered' field says no",
         chain(support(False), text("Respondent shall pay child support of $142 per week to Petitioner."), drop(WS)),
         {"D4": True}),
    Case("A-D4-missing", "A", "Worksheet missing", drop(WS), {"D4": True}),
    Case("A-D7-leading-zeros", "A", "Case number without leading zeros (same case)",
         caption(WAIVER, "case_number", strip_leading_zeros), arguable=True),
    Case("A-D7-suffix", "A", "'Jr.' on one document only", caption(WAIVER, "respondent", lambda v: v + " Jr."),
         arguable=True),
    Case("A-D7-court-longform", "A", "'Allen County Superior Court No. 8'",
         caption(WAIVER, "court", "Allen County Superior Court No. 8"), arguable=True),
    Case("A-D7-caps-spaces", "A", "Same name in capitals with extra spaces",
         caption(WAIVER, "petitioner", lambda v: "  " + v.upper() + " ")),
    Case("A-D7-petition-wrong", "A", "Typo on the petition itself", caption(PET, "petitioner", lambda v: v + "x"),
         {"D7": True}, flag_doc=PET),
]

# ---- batch B: new edge and boundary cases

B = [
    # waiting period
    Case("B-D1-day-61", "B", "Day 61", gap(61)),
    Case("B-D1-same-day", "B", "Packet filed the same day as the petition", gap(0), {"D1": True}),
    Case("B-D1-day-60-saturday", "B", "Day 60 falls on a Saturday", gap(60, weekday_petition(5)), arguable=True),
    Case("B-D1-day-59-saturday", "B", "Day 59, with day 60 on a Saturday", gap(59, weekday_petition(5)), {"D1": True}),
    Case("B-D1-year-boundary", "B", "59 days across New Year", gap(59, date(2026, 12, 1)), {"D1": True}),
    Case("B-D1-leap-year", "B", "59 days across 29 February 2028", gap(59, date(2028, 1, 15)), {"D1": True}),
    Case("B-D1-long-gap", "B", "Filed 400 days after the petition", gap(400)),
    # hearing waiver
    Case("B-D2-no-signature-lines", "B", "Waiver has no signature lines at all", signatures(WAIVER, []), {"D2": True}),
    Case("B-D2-extra-unsigned-copy", "B", "A signed waiver plus an unsigned duplicate", add_copy(WAIVER, signed=False)),
    Case("B-D2-petitioner-twice", "B", "Petitioner signed twice, no respondent line",
         signatures(WAIVER, [("petitioner", True), ("petitioner", True)]), {"D2": True}),
    Case("B-D2-only-respondent", "B", "Only the respondent signed", sign(WAIVER, "petitioner", False), {"D2": True}),
    Case("B-D2-missing-with-gap", "B", "Waiver missing and filed early (two problems)",
         chain(drop(WAIVER), gap(45)), {"D2": True, "D1": True}),
    # worksheet
    Case("B-D4-two-worksheets", "B", "Two signed worksheets", add_copy(WS)),
    Case("B-D4-not-ordered-none", "B", "No support ordered, no worksheet", chain(support(False), drop(WS))),
    Case("B-D4-ordered-unsigned", "B", "Worksheet filed but unsigned (signature check, not missing check)",
         chain(sign(WS, "petitioner", False), sign(WS, "respondent", False)), {"D5": True}),
    Case("B-D4-referenced-missing", "B", "Agreement cites 'the attached worksheet', none filed",
         chain(text(CLEAN_TEXT + " Support is shown in the attached Child Support Obligation Worksheet."), drop(WS)),
         {"D4": True}),
    Case("B-D5-good-plus-unsigned-copy", "B", "One fully signed worksheet plus an unsigned copy",
         add_copy(WS, signed=False)),
    Case("B-D5-no-signature-lines", "B", "Worksheet has no signature lines", signatures(WS, []), {"D5": True}),
    Case("B-D5-not-ordered-unsigned", "B", "No support ordered, unsigned worksheet attached anyway",
         chain(support(False), sign(WS, "respondent", False)), arguable=True),
    # caption
    Case("B-D7-accent", "B", "Accent on one copy ('Quillféather')",
         caption(WAIVER, "respondent", lambda v: v.replace("Quillfeather", "Quillféather"))),
    Case("B-D7-apostrophe", "B", "'O'Quillfeather' vs 'OQuillfeather'",
         chain(caption_all("petitioner", "Maple O'Quillfeather"), caption(WAIVER, "petitioner", "Maple OQuillfeather"))),
    Case("B-D7-case-number-spaces", "B", "Case number with spaces instead of hyphens? No: spaces added",
         caption(WAIVER, "case_number", lambda v: v.replace("-", " - "))),
    Case("B-D7-case-number-lowercase", "B", "Case number in lowercase", caption(WAIVER, "case_number", str.lower)),
    Case("B-D7-other-court", "B", "Decree says Allen Circuit Court", caption(AGREE, "court", "Allen Circuit Court"),
         {"D7": True}, flag_doc=AGREE),
    Case("B-D7-petition-odd-case-number", "B", "Only the petition has a different case number",
         caption(PET, "case_number", "02D08-2604-DC-000110"), {"D7": True}, flag_doc=PET),
    Case("B-D7-swapped-parties", "B", "Petitioner and respondent swapped on the decree",
         chain(caption(AGREE, "petitioner", "Rowan Quillfeather"), caption(AGREE, "respondent", "Maple Quillfeather")),
         {"D7": True}, flag_doc=AGREE),
    Case("B-D7-hyphen", "B", "'Quillfeather-Ross' vs 'Quillfeather Ross'",
         chain(caption_all("respondent", "Rowan Quillfeather-Ross"), caption(WS, "respondent", "Rowan Quillfeather Ross")),
         {"D7": True}, arguable=True),
    Case("B-D7-blank-court", "B", "Court left blank on the worksheet", caption(WS, "court", ""), {"D7": True},
         flag_doc=WS),
    Case("B-D7-two-docs-differ", "B", "Waiver and decree each wrong in a different way",
         chain(caption(WAIVER, "petitioner", "Maple Quilfeather"), caption(AGREE, "petitioner", "Mable Quillfeather")),
         {"D7": True}),
    Case("B-D7-split-two-two", "B", "Petition and waiver say one court, decree and worksheet another",
         chain(caption(AGREE, "court", "Allen Circuit Court"), caption(WS, "court", "Allen Circuit Court")),
         {"D7": True}),
    Case("B-D7-full-middle-name", "B", "'Maple Ann Quillfeather' on the decree",
         caption(AGREE, "petitioner", "Maple Ann Quillfeather"), {"D7": True}, arguable=True),
    Case("B-D7-nickname", "B", "'Ro Quillfeather' for 'Rowan Quillfeather'", caption(WS, "respondent", "Ro Quillfeather"),
         {"D7": True}),
    Case("B-D7-no-petition", "B", "No petition in the packet; waiver differs from the rest",
         chain(drop(PET), caption(WAIVER, "case_number", "02D08-2604-DC-000111")), {"D7": True}),
    # money judgment
    Case("B-D13-judgment-entered", "B", "'Judgment in the amount of $2,000 is entered'", text(
        CLEAN_TEXT + " Judgment in the amount of $2,000 is entered against Respondent."), {"D13": True}),
    Case("B-D13-arrears-reduced", "B", "Arrears reduced to judgment", text(
        "Respondent's arrears of $500 are reduced to judgment."), {"D13": True}),
    Case("B-D13-equalize-estate", "B", "Payment to equalize the marital estate", text(
        "Respondent shall pay Petitioner $10,000 to equalize the marital estate."), {"D13": True}),
    Case("B-D13-equalize-time", "B", "'Equalize parenting time' (no money)", text(
        "The parties will equalize parenting time over the summer.")),
    Case("B-D13-fees-ordered", "B", "Attorney's fees ordered", text(
        "Respondent shall pay $750 toward Petitioner's attorney's fees."), {"D13": True}),
    Case("B-D13-with-notice", "B", "Arrearage judgment and a Notice of Judgment is filed",
         chain(text("Respondent's arrearage of $900 is reduced to judgment."), add_copy(PET, as_type=NOJ))),
    Case("B-D13-no-arrearage-exists", "B", "'No arrearage exists'", text("No arrearage exists between the parties.")),
    Case("B-D13-mr-abbreviation", "B", "'Mr.' splits the sentence early", text(
        "Mr. Quillfeather owes an arrearage of $1,200 to Petitioner."), {"D13": True}),
    Case("B-D13-wrapped-line", "B", "Sentence wrapped over two lines", text(
        "Respondent owes Petitioner an\narrearage of $1,200, reduced to judgment."), {"D13": True}),
    Case("B-D13-dissolution-judgment", "B", "'Judgment is entered dissolving the marriage' (no money)", text(
        CLEAN_TEXT + " Judgment is entered dissolving the marriage.")),
    Case("B-D13-own-fees-apostrophe", "B", "'their own attorney's fees'", text(
        "Each party shall pay their own attorney's fees.")),
    Case("B-D13-fees-reserved", "B", "Fees reserved for later", text("Attorney fees are reserved for later determination.")),
    Case("B-D13-zero-words", "B", "Arrearage of zero dollars", text("The arrearage is zero dollars.")),
    Case("B-D13-cents", "B", "Arrearage of $1,000.00", text("Respondent owes an arrearage of $1,000.00."), {"D13": True}),
    Case("B-D13-as-money-judgment", "B", "'payable as a money judgment' (unusual wording)", text(
        "Respondent will reimburse Petitioner $3,000 for the van, payable as a money judgment."), {"D13": True}),
    Case("B-D13-property-settlement", "B", "Cash property settlement with no judgment wording", text(
        "Respondent shall pay Petitioner $8,000 as a property settlement within 60 days."), {"D13": True},
         arguable=True),
    Case("B-D13-paid-in-full", "B", "'The prior arrearage has been paid in full'", text(
        "The prior arrearage has been paid in full.")),
    Case("B-D13-support-only", "B", "Weekly support only", text(CLEAN_TEXT)),
    Case("B-D13-and-D4", "B", "Arrearage judgment and no worksheet (two problems)",
         chain(text("Respondent's arrearage of $700 is reduced to judgment."), drop(WS)), {"D13": True, "D4": True}),
]

# ---- batch R: robustness. No code expectations beyond "no crash" unless stated.

R = [
    Case("R-no-documents", "R", "Packet with no documents", lambda p: setattr(p, "documents", []),
         {"D2": True, "D4": True}),
    Case("R-petition-only", "R", "Only a petition",
         lambda p: setattr(p, "documents", [doc(p, PET)]), {"D2": True, "D4": True}),
    Case("R-50-waiver-copies", "R", "50 extra copies of the waiver", add_copy(WAIVER, n=50)),
    Case("R-200k-text-clean", "R", "200,000-character agreement, clean", text((CLEAN_TEXT + " ") * 1100)),
    Case("R-200k-text-judgment-at-end", "R", "200,000-character agreement, arrearage judgment in the last sentence",
         text((CLEAN_TEXT + " ") * 1100 + "Respondent's arrearage of $650 is reduced to judgment."), {"D13": True}),
    Case("R-unicode-names", "R", "Names in non-Latin scripts, matched across documents",
         chain(caption_all("petitioner", "Мейпл Квилфезер"), caption_all("respondent", "罗文 奎尔"))),
    Case("R-unicode-mismatch", "R", "Non-Latin name differs on one document",
         chain(caption_all("respondent", "罗文 奎尔"), caption(WAIVER, "respondent", "罗文 奎")), {"D7": True}),
    Case("R-whitespace-text", "R", "Agreement text is only whitespace", text("   \n\t  ")),
    Case("R-punctuation-only-name", "R", "Name is only punctuation on one copy", caption(WAIVER, "petitioner", "..."),
         {"D7": True}),
]

CASES = A + B + R


def run_case(case: Case, taxonomy) -> dict:
    packet = load_packet(BASE)
    packet.packet_id = f"stress-{case.case_id}"
    case.mutate(packet)
    packet = Packet.model_validate(packet.model_dump())
    t0 = time.perf_counter()
    flags, record = run_prescan(packet, taxonomy)
    ms = (time.perf_counter() - t0) * 1000
    live = [f for f in flags if f.superseded_by is None]
    raised = {f.code for f in live}
    cells = {}
    for code in CODES:
        exp, got = case.expect.get(code, False), code in raised
        cells[code] = "TP" if exp and got else "FN" if exp else "FP" if got else "TN"
    doc_ok = None
    if case.flag_doc is not None:
        main = next(iter(case.expect))
        doc_ok = {f.document for f in live if f.code == main} == {case.flag_doc}
    wrong = [c for c, v in cells.items() if v in ("FP", "FN")]
    return {
        "case": case.case_id,
        "batch": case.batch,
        "note": case.note,
        "expect": sorted(c for c, v in case.expect.items() if v),
        "raised": sorted(raised),
        "cells": cells,
        "pass": not wrong and doc_ok is not False and not record.errored,
        "wrong": wrong,
        "right_document": doc_ok,
        "arguable": case.arguable,
        "errored": record.errored,
        "ms": round(ms, 2),
        "evidence": [f.evidence for f in live][:2],
    }


def throughput(taxonomy, rounds: int = 5) -> dict:
    packets = [load_packet(p) for p in sorted(BENCH.glob("*.json"))]
    t0 = time.perf_counter()
    for _ in range(rounds):
        for p in packets:
            run_prescan(p, taxonomy)
    secs = time.perf_counter() - t0
    n = len(packets) * rounds
    return {"packets": n, "seconds": round(secs, 2), "per_second": round(n / secs)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path)
    ap.add_argument("--all", action="store_true", help="print every case, not just failures")
    args = ap.parse_args()
    taxonomy = load_taxonomy(TAXONOMY)
    rows = [run_case(c, taxonomy) for c in CASES]
    speed = throughput(taxonomy)

    print(f"rules {RULES_VERSION}: {len(rows)} cases x {len(CODES)} codes\n")
    for batch in ("A", "B", "R"):
        br = [r for r in rows if r["batch"] == batch]
        cells = Counter(v for r in br for v in r["cells"].values())
        print(f"batch {batch}: {sum(r['pass'] for r in br)}/{len(br)} cases pass · "
              f"TP {cells['TP']} · TN {cells['TN']} · FP {cells['FP']} · FN {cells['FN']}")
    print("\nper code (all batches):")
    for code in CODES:
        c = Counter(r["cells"][code] for r in rows)
        print(f"  {code:4} TP {c['TP']:3} TN {c['TN']:3} FP {c['FP']:3} FN {c['FN']:3}")
    errors = [r for r in rows if r["errored"]]
    slowest = max(rows, key=lambda r: r["ms"])
    print(f"\nrule crashes: {len(errors)} · slowest case: {slowest['case']} ({slowest['ms']} ms) · "
          f"throughput: {speed['per_second']} packets/s over {speed['packets']} scans")
    print("\nfailing cases (* = right answer is a policy call for the court):")
    for r in rows:
        if args.all or not r["pass"]:
            mark = "*" if r["arguable"] else " "
            status = "pass" if r["pass"] else "FAIL " + ",".join(f"{c}:{r['cells'][c]}" for c in r["wrong"])
            if r["right_document"] is False:
                status += " (wrong document)"
            print(f" {mark} {r['case']:32} {status:28} {r['note']}")
    if args.json:
        args.json.write_text(json.dumps({"rules_version": RULES_VERSION, "throughput": speed, "cases": rows},
                                        indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
