"""D4: child support ordered but no Child Support Obligation Worksheet (Guideline 3B)."""

from courtside.packet import DocType, Packet
from courtside.prescan import NOT_APPLICABLE, RULES_VERSION, Flag, RuleResult, rule
from courtside.rules._helpers import documents


@rule("D4")
def check_d4(packet: Packet) -> RuleResult:
    if not packet.metadata.support_ordered:
        return NOT_APPLICABLE
    if documents(packet, DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET):
        return []
    return [
        Flag(
            code="D4",
            document=DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET,
            field=None,
            evidence=(
                "Child support is ordered, but no Child Support Obligation Worksheet is in "
                "the packet. Child Support Guideline 3B requires the worksheet when the "
                "court is asked to order support."
            ),
            rules_version=RULES_VERSION,
        )
    ]
