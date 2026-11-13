"""Defect variants: how each MVP code gets planted into a clean packet.

Each code has visible variants (the obvious form of the defect) and held-out variants
(edge cases the rules author hasn't seen). About a third of each code's instances use
held-out variants (ADR 0009). The rules author never opens this file before rules-v0.1.

A variant mutates the packet in place and returns the document type it touched (or None
for metadata-only defects), which goes into the label.
"""

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta

from courtside.benchgen.build import COURTS, money
from courtside.packet import Caption, DocType, Document, Packet, Party

Apply = Callable[[Packet, random.Random], str | None]

CSOW_REF_TAIL = "will pay child support as calculated on the attached Child Support Obligation Worksheet."
CSOW_REF_REPLACEMENT = "will pay weekly child support through the Indiana State Central Collection Unit."


@dataclass(frozen=True)
class Variant:
    code: str
    name: str
    held_out: bool
    apply: Apply
    # fixed inputs for build_clean, e.g. D4 needs support ordered
    requires: dict[str, bool] = field(default_factory=dict)


# --- helpers ---


def find(packet: Packet, doc_type: DocType) -> Document:
    return next(d for d in packet.documents if d.type == doc_type)


def drop(packet: Packet, doc_type: DocType) -> None:
    packet.documents = [d for d in packet.documents if d.type != doc_type]


def set_signed(document: Document, party: Party, signed: bool) -> None:
    for sig in document.signatures:
        if sig.party == party:
            sig.signed = signed


def drop_line(document: Document, party: Party) -> None:
    document.signatures = [s for s in document.signatures if s.party != party]


def agreement(packet: Packet) -> Document:
    return find(packet, DocType.SETTLEMENT_AGREEMENT_AND_DECREE)


# --- D1: filed before day 60 ---


def early_filing(low: int, high: int) -> Apply:
    def apply(packet: Packet, rng: random.Random) -> str | None:
        meta = packet.metadata
        meta.packet_filed = meta.petition_filed + timedelta(days=rng.randint(low, high))
        return None

    return apply


# --- D2: waiver missing or not signed by both ---


def waiver_missing(packet: Packet, rng: random.Random) -> str | None:
    drop(packet, DocType.VERIFIED_WAIVER)
    return DocType.VERIFIED_WAIVER.value


def unsigned(doc_type: DocType, *parties: Party) -> Apply:
    def apply(packet: Packet, rng: random.Random) -> str | None:
        document = find(packet, doc_type)
        for party in parties:
            set_signed(document, party, False)
        return doc_type.value

    return apply


def line_absent(doc_type: DocType, party: Party) -> Apply:
    # the form shows only one signature line, so nobody "left it blank"
    def apply(packet: Packet, rng: random.Random) -> str | None:
        drop_line(find(packet, doc_type), party)
        return doc_type.value

    return apply


# --- D4: worksheet missing although support is ordered ---


def csow_missing(packet: Packet, rng: random.Random) -> str | None:
    drop(packet, DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET)
    # keep the visible variant free of a dangling "attached worksheet" reference;
    # that mismatch is its own held-out variant
    doc = agreement(packet)
    doc.text = doc.text.replace(CSOW_REF_TAIL, CSOW_REF_REPLACEMENT)
    return DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET.value


def csow_referenced_but_missing(packet: Packet, rng: random.Random) -> str | None:
    drop(packet, DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET)
    doc = agreement(packet)
    if CSOW_REF_TAIL not in doc.text:
        doc.text += " The parties' child support is calculated on the attached Child Support Obligation Worksheet."
    return DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET.value


# --- D7: caption mismatch (caption only in the MVP) ---


def pick_document(packet: Packet, rng: random.Random) -> Document:
    return rng.choice(packet.documents)


def typo(name: str, rng: random.Random) -> str:
    # swap one interior letter of the surname for a different letter
    first, _, last = name.rpartition(" ")
    i = rng.randrange(1, len(last))
    choices = [c for c in "aeiourstnlm" if c != last[i].lower()]
    return f"{first} {last[:i]}{rng.choice(choices)}{last[i + 1:]}"


def caption_edit(edit: Callable[[Caption, random.Random], None]) -> Apply:
    def apply(packet: Packet, rng: random.Random) -> str | None:
        document = pick_document(packet, rng)
        edit(document.caption, rng)
        return document.type.value

    return apply


def name_typo(caption: Caption, rng: random.Random) -> None:
    if rng.random() < 0.5:
        caption.petitioner = typo(caption.petitioner, rng)
    else:
        caption.respondent = typo(caption.respondent, rng)


def case_number_digit(caption: Caption, rng: random.Random) -> None:
    head, seq = caption.case_number.rsplit("-", 1)
    i = rng.randrange(len(seq))
    new_digit = rng.choice([d for d in "0123456789" if d != seq[i]])
    caption.case_number = f"{head}-{seq[:i]}{new_digit}{seq[i + 1:]}"


def court_swap(caption: Caption, rng: random.Random) -> None:
    caption.court = next(c for c in COURTS if c != caption.court)


def parties_swapped(caption: Caption, rng: random.Random) -> None:
    caption.petitioner, caption.respondent = caption.respondent, caption.petitioner


def middle_initial_added(caption: Caption, rng: random.Random) -> None:
    initial = rng.choice("ABCDEJKLMRST")
    attr = "petitioner" if rng.random() < 0.5 else "respondent"
    first, _, last = getattr(caption, attr).rpartition(" ")
    setattr(caption, attr, f"{first} {initial}. {last}")


def case_number_month(caption: Caption, rng: random.Random) -> None:
    # e.g. 02D08-2603-DC-... becomes 02D08-2604-DC-...: the filing month is off by one
    court, yymm, kind, seq = caption.case_number.split("-")
    yy, mm = int(yymm[:2]), int(yymm[2:])
    mm = mm % 12 + 1
    yy = yy + 1 if mm == 1 else yy
    caption.case_number = f"{court}-{yy:02d}{mm:02d}-{kind}-{seq}"


# --- D13: money judgment without a Notice of Judgment ---

D13_CLAUSES = {
    "equalization_judgment": (
        "{payer} will pay {payee} a property equalization payment of ${amount}, "
        "and this amount is reduced to a judgment against {payer}."
    ),
    "arrearage_judgment": (
        "{payer} owes a child support arrearage of ${amount}, "
        "and judgment is entered against {payer} for that amount."
    ),
    "attorney_fee_judgment": (
        "{payer} will pay ${amount} toward {payee}'s attorney fees from the earlier "
        "provisional hearing, and {payee} is awarded a judgment for that amount."
    ),
}


def judgment_clause(name: str) -> Apply:
    def apply(packet: Packet, rng: random.Random) -> str | None:
        payer, payee = rng.sample(["Petitioner", "Respondent"], 2)
        clause = D13_CLAUSES[name].format(payer=payer, payee=payee, amount=money(rng))
        doc = agreement(packet)
        doc.text = f"{doc.text} {clause}"
        return DocType.SETTLEMENT_AGREEMENT_AND_DECREE.value

    return apply


def judgment_mid_text_in_words(packet: Packet, rng: random.Random) -> str | None:
    # amount in words, no "$", buried mid-agreement rather than at the end
    payer, payee = rng.sample(["Petitioner", "Respondent"], 2)
    amount = rng.choice(["four thousand five hundred", "twelve thousand", "two thousand three hundred"])
    clause = (
        f"A judgment in the amount of {amount} dollars is entered in favor of {payee} "
        f"and against {payer} to equalize the division of the marital estate."
    )
    doc = agreement(packet)
    sentences = doc.text.split(". ")
    sentences.insert(len(sentences) // 2, clause.rstrip("."))
    doc.text = ". ".join(sentences)
    return DocType.SETTLEMENT_AGREEMENT_AND_DECREE.value


# --- registry ---

W, CSOW = DocType.VERIFIED_WAIVER, DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET
P, R = Party.PETITIONER, Party.RESPONDENT
SUPPORT = {"support_ordered": True}
NO_JUDGMENT = {"money_judgment": False}

VARIANTS: dict[str, list[Variant]] = {
    "D1": [
        Variant("D1", "weeks_early", False, early_filing(30, 55)),
        Variant("D1", "days_early", False, early_filing(56, 58)),
        Variant("D1", "day_59", True, early_filing(59, 59)),
        Variant("D1", "first_week", True, early_filing(0, 6)),
    ],
    "D2": [
        Variant("D2", "waiver_missing", False, waiver_missing),
        Variant("D2", "respondent_unsigned", False, unsigned(W, R)),
        Variant("D2", "petitioner_unsigned", False, unsigned(W, P)),
        Variant("D2", "neither_signed", True, unsigned(W, P, R)),
        Variant("D2", "respondent_line_absent", True, line_absent(W, R)),
    ],
    "D4": [
        Variant("D4", "csow_missing", False, csow_missing, SUPPORT),
        Variant("D4", "csow_referenced_but_missing", True, csow_referenced_but_missing, SUPPORT),
        Variant(
            "D4",
            "csow_missing_with_notice_of_judgment",
            True,
            csow_missing,
            {**SUPPORT, "money_judgment": True},
        ),
    ],
    "D5": [
        Variant("D5", "respondent_unsigned", False, unsigned(CSOW, R), SUPPORT),
        Variant("D5", "petitioner_unsigned", False, unsigned(CSOW, P), SUPPORT),
        Variant("D5", "neither_signed", True, unsigned(CSOW, P, R), SUPPORT),
        Variant("D5", "petitioner_line_absent", True, line_absent(CSOW, P), SUPPORT),
    ],
    "D7": [
        Variant("D7", "name_typo", False, caption_edit(name_typo)),
        Variant("D7", "case_number_digit", False, caption_edit(case_number_digit)),
        Variant("D7", "court_swap", False, caption_edit(court_swap)),
        Variant("D7", "parties_swapped", True, caption_edit(parties_swapped)),
        Variant("D7", "middle_initial_added", True, caption_edit(middle_initial_added)),
        Variant("D7", "case_number_month", True, caption_edit(case_number_month)),
    ],
    "D13": [
        Variant("D13", "equalization_judgment", False, judgment_clause("equalization_judgment"), NO_JUDGMENT),
        Variant("D13", "arrearage_judgment", False, judgment_clause("arrearage_judgment"), NO_JUDGMENT),
        Variant("D13", "attorney_fee_judgment", True, judgment_clause("attorney_fee_judgment"), NO_JUDGMENT),
        Variant("D13", "judgment_mid_text_in_words", True, judgment_mid_text_in_words, NO_JUDGMENT),
    ],
}

MVP_CODES = tuple(VARIANTS)

# D7 runs last so it can pick any document still in the packet
APPLY_ORDER = ("D2", "D4", "D5", "D13", "D1", "D7")

# can't both hold on one packet: D5 needs the worksheet D4 removes
INCOMPATIBLE = {frozenset({"D4", "D5"})}
