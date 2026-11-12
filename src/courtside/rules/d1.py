"""D1: decree packet filed before day 60 (IC 31-15-2-13, ADR 0012)."""

from datetime import timedelta

from courtside.packet import Packet
from courtside.prescan import RULES_VERSION, Flag, rule

WAIT_DAYS = 60


@rule("D1")
def check_d1(packet: Packet) -> list[Flag]:
    petition = packet.metadata.petition_filed
    filed = packet.metadata.packet_filed
    days = (filed - petition).days
    if days >= WAIT_DAYS:
        return []

    if days < 0:
        evidence = (
            f"Packet filed before the petition date ({petition} to {filed}). "
            "A summary decree needs at least 60 days after the petition (IC 31-15-2-13)."
        )
    else:
        evidence = (
            f"Packet filed {days} days after the petition ({petition} to {filed}). "
            "A summary decree needs at least 60 days (IC 31-15-2-13)."
        )
    day_60 = petition + timedelta(days=WAIT_DAYS)
    # weekends only; Indiana legal holidays need a verified list first
    # whether TR 6(A) moves a weekend day 60 is PRD Q16 (open), so we state it as a question
    if day_60.weekday() >= 5:
        evidence += (
            f" Day 60 falls on a {day_60.strftime('%A')}; whether Trial Rule 6(A) "
            "moves that date is an open question for the court."
        )
    return [
        Flag(
            code="D1",
            document=None,
            field="packet_filed",
            evidence=evidence,
            rules_version=RULES_VERSION,
        )
    ]
