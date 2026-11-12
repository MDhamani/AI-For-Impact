"""D2: missing or incompletely signed Verified Waiver of Final Hearing (IC 31-15-2-13)."""

from courtside.packet import DocType, Packet, Party
from courtside.prescan import RULES_VERSION, Flag, rule
from courtside.rules._helpers import all_signed, documents, signed_by


@rule("D2")
def check_d2(packet: Packet) -> list[Flag]:
    waivers = documents(packet, DocType.VERIFIED_WAIVER)
    if not waivers:
        return [
            Flag(
                code="D2",
                document=DocType.VERIFIED_WAIVER,
                field=None,
                evidence=(
                    "No Verified Waiver of Final Hearing in the packet. "
                    "IC 31-15-2-13 allows a summary decree only when verified pleadings "
                    "signed by both parties include a written waiver of final hearing."
                ),
                rules_version=RULES_VERSION,
            )
        ]
    if any(all_signed(w) for w in waivers):
        return []

    # no single waiver has both signatures; name who is missing across all of them
    signed = set().union(*(signed_by(w) for w in waivers))
    prefix = "The Verified Waiver of Final Hearing is not signed by"
    if Party.PETITIONER in signed and Party.RESPONDENT in signed:
        # each party signed a different copy, but no one copy has both
        evidence = (
            "No single Verified Waiver of Final Hearing is signed by both the "
            "petitioner and the respondent."
        )
    elif Party.PETITIONER in signed:
        evidence = f"{prefix} the respondent."
    elif Party.RESPONDENT in signed:
        evidence = f"{prefix} the petitioner."
    else:
        evidence = f"{prefix} either party."
    return [
        Flag(
            code="D2",
            document=DocType.VERIFIED_WAIVER,
            field="signatures",
            evidence=evidence,
            rules_version=RULES_VERSION,
        )
    ]
