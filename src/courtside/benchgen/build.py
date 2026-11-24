"""Build one clean decree packet: every MVP check (D1, D2, D4, D5, D7, D13) passes.

Defects are planted afterwards by mutating a clean packet (see variants.py), so each
defect packet differs from a valid one only where the label says.
"""

import random
from datetime import date, timedelta

from courtside.benchgen.names import FIRST_NAMES, SURNAMES
from courtside.packet import (
    Caption,
    DocType,
    Document,
    Metadata,
    Packet,
    Party,
    Representation,
    ServiceMethod,
    Signature,
)

# fixed "today" so a seed always gives the same dates (ADR 0009)
TODAY = date(2026, 11, 1)

# Allen's two self-represented divorce courts and their case-number court codes
COURTS = {
    "Allen Superior Court 8": "02D08",
    "Allen Circuit Court": "02C01",
}

# Clean packets wait at least 61 days. Day 60 itself is never generated: the ILH waiver
# says "More than sixty (60) days have passed", so its label would be arguable.
CLEAN_MIN_GAP = 61
CLEAN_MAX_GAP = 200

KIDS = ("their child", "their two children", "their three children")

CUSTODY = (
    "The parties will share joint legal custody of {kids}.",
    "Petitioner will have sole legal custody of {kids}.",
    "Respondent will have sole legal custody of {kids}.",
)
PHYSICAL = (
    "Petitioner will have primary physical custody.",
    "Respondent will have primary physical custody.",
)
PARENTING = (
    "The non-custodial parent will have parenting time under the Indiana Parenting Time Guidelines.",
    "Respondent will have parenting time on alternating weekends and one evening each week.",
    "The parties will follow the written parenting time schedule they both signed.",
)
PROPERTY = (
    "Each party keeps the personal property now in their possession.",
    "Each party keeps the vehicle titled in their own name.",
    "The marital residence will be sold and the net proceeds divided equally.",
)
DEBTS = (
    "Each party pays the debts in their own name.",
    "Each party is responsible for the credit card accounts in their own name.",
)
TAX = (
    "The parties will alternate claiming {kids} as dependents for tax purposes.",
    "The custodial parent will claim {kids} as dependents for tax purposes.",
)
# a worksheet reference only appears when the worksheet is in the packet,
# except in the D4 variant that plants exactly that mismatch
SUPPORT_WITH_CSOW_REF = (
    "{payer} will pay child support as calculated on the attached Child Support Obligation Worksheet.",
)
SUPPORT_NO_REF = (
    "{payer} will pay weekly child support to {payee} through the Indiana State Central Collection Unit.",
    "{payer} will pay child support to {payee} each week, starting the first Friday after the decree.",
)
NO_SUPPORT = ("The parties agree that no child support will be ordered at this time.",)

# Money-judgment clauses for clean packets that also file a Notice of Judgment.
# Clean packets never mention a judgment unless the notice is present.
JUDGMENT_CLAUSES = (
    "{payer} will pay {payee} a property equalization payment of ${amount}, "
    "and this amount is reduced to a judgment against {payer}.",
    "{payer} owes a child support arrearage of ${amount}, "
    "and judgment is entered against {payer} for that amount.",
)


def money(rng: random.Random) -> str:
    return f"{rng.randrange(500, 25_000, 50):,}"


def roles(rng: random.Random) -> tuple[str, str]:
    """Return (payer, payee) as party roles, the way the forms refer to them."""
    return ("Respondent", "Petitioner") if rng.random() < 0.6 else ("Petitioner", "Respondent")


def party_names(rng: random.Random) -> tuple[str, str]:
    first_p, first_r = rng.sample(FIRST_NAMES, 2)
    last_p = rng.choice(SURNAMES)
    # most spouses share a surname; some don't
    last_r = last_p if rng.random() < 0.7 else rng.choice(SURNAMES)
    return f"{first_p} {last_p}", f"{first_r} {last_r}"


def case_number(rng: random.Random, court_code: str, petition_filed: date) -> str:
    # Indiana format: court code, YYMM of filing, case type, sequence
    return f"{court_code}-{petition_filed:%y%m}-DC-{rng.randrange(1, 999_999):06d}"


def both_signed() -> list[Signature]:
    return [
        Signature(party=Party.PETITIONER, signed=True),
        Signature(party=Party.RESPONDENT, signed=True),
    ]


def agreement_text(
    rng: random.Random, *, support_ordered: bool, has_csow: bool, money_judgment: bool
) -> str:
    kids = rng.choice(KIDS)
    payer, payee = roles(rng)
    clauses = [
        rng.choice(CUSTODY),
        rng.choice(PHYSICAL),
        rng.choice(PARENTING),
    ]
    if support_ordered:
        pool = SUPPORT_NO_REF + (SUPPORT_WITH_CSOW_REF if has_csow else ())
        clauses.append(rng.choice(pool))
    else:
        clauses.append(rng.choice(NO_SUPPORT))
    clauses += [rng.choice(PROPERTY), rng.choice(DEBTS), rng.choice(TAX)]
    if money_judgment:
        clauses.append(rng.choice(JUDGMENT_CLAUSES).replace("{amount}", money(rng)))
    return " ".join(c.format(kids=kids, payer=payer, payee=payee) for c in clauses)


def build_clean(
    rng: random.Random,
    packet_id: str,
    *,
    support_ordered: bool | None = None,
    money_judgment: bool | None = None,
) -> Packet:
    """Build a clean packet. Pass support_ordered / money_judgment to pin a variant's needs."""
    if support_ordered is None:
        # some agreements order no support; per D4's definition no worksheet is then needed
        support_ordered = rng.random() < 0.9
    if money_judgment is None:
        money_judgment = rng.random() < 0.25

    petition_filed = TODAY - timedelta(days=rng.randint(CLEAN_MAX_GAP + 10, 420))
    packet_filed = petition_filed + timedelta(days=rng.randint(CLEAN_MIN_GAP, CLEAN_MAX_GAP))

    court = rng.choice(list(COURTS))
    petitioner, respondent = party_names(rng)
    caption = Caption(
        petitioner=petitioner,
        respondent=respondent,
        case_number=case_number(rng, COURTS[court], petition_filed),
        court=court,
    )

    def doc(doc_type: DocType, signatures: list[Signature], text: str | None = None) -> Document:
        # each document gets its own caption copy so a defect can change one without the rest
        return Document(
            type=doc_type, caption=caption.model_copy(), signatures=signatures, text=text
        )

    later = [
        doc(DocType.VERIFIED_WAIVER, both_signed()),
        doc(
            DocType.SETTLEMENT_AGREEMENT_AND_DECREE,
            both_signed(),
            agreement_text(
                rng,
                support_ordered=support_ordered,
                has_csow=support_ordered,
                money_judgment=money_judgment,
            ),
        ),
    ]
    if support_ordered:
        later.append(doc(DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET, both_signed()))
    if money_judgment:
        later.append(doc(DocType.NOTICE_OF_JUDGMENT, []))
    # real packets aren't always in the same order; the petition stays first
    rng.shuffle(later)

    return Packet(
        packet_id=packet_id,
        metadata=Metadata(
            petition_filed=petition_filed,
            packet_filed=packet_filed,
            support_ordered=support_ordered,
            service_method=rng.choice(list(ServiceMethod)),
            # the frame is self-represented packets (DEC-9)
            representation=Representation.BOTH_SELF,
        ),
        documents=[doc(DocType.PETITION, [Signature(party=Party.PETITIONER, signed=True)])]
        + later,
    )
