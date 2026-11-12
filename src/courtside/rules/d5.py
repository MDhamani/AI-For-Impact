"""D5: Child Support Obligation Worksheet not signed by both parties (Guideline 3B)."""

from courtside.packet import DocType, Packet
from courtside.prescan import NOT_APPLICABLE, RULES_VERSION, Flag, RuleResult, rule
from courtside.rules._helpers import documents, missing_signature_phrase


@rule("D5")
def check_d5(packet: Packet) -> RuleResult:
    worksheets = documents(packet, DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET)
    # a missing worksheet is D4's job, so D5 has nothing to check
    if not packet.metadata.support_ordered or not worksheets:
        return NOT_APPLICABLE
    evidence = missing_signature_phrase(worksheets, "Child Support Obligation Worksheet")
    if evidence is None:
        return []
    return [
        Flag(
            code="D5",
            document=DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET,
            field="signatures",
            evidence=evidence,
            rules_version=RULES_VERSION,
        )
    ]
