"""Pydantic models for a decree packet (ADR 0009; PRD section 6 input contract).

Defects are data: these models accept defective packets, only structural errors fail.
"""

from datetime import date
from enum import StrEnum
from pathlib import Path

from pydantic import Field

from courtside._base import Strict


class ServiceMethod(StrEnum):
    CERTIFIED_MAIL = "certified_mail"
    SHERIFF = "sheriff"
    PROCESS_SERVER = "process_server"


class Representation(StrEnum):
    BOTH_SELF = "both_self"
    ONE_ATTORNEY = "one_attorney"
    BOTH_ATTORNEY = "both_attorney"


class Party(StrEnum):
    PETITIONER = "petitioner"
    RESPONDENT = "respondent"


class DocType(StrEnum):
    PETITION = "petition"
    VERIFIED_WAIVER = "verified_waiver"
    SETTLEMENT_AGREEMENT_AND_DECREE = "settlement_agreement_and_decree"
    CHILD_SUPPORT_OBLIGATION_WORKSHEET = "child_support_obligation_worksheet"
    NOTICE_OF_JUDGMENT = "notice_of_judgment"


class Metadata(Strict):
    petition_filed: date = Field(description="Date the petition was filed.")
    packet_filed: date = Field(description="Date the decree packet was filed.")
    support_ordered: bool = Field(description="Whether child support is ordered.")
    service_method: ServiceMethod = Field(description="How the respondent was served.")
    representation: Representation = Field(
        description="Whether each party has an attorney."
    )


class Caption(Strict):
    petitioner: str = Field(description="Petitioner name as printed on the caption.")
    respondent: str = Field(description="Respondent name as printed on the caption.")
    case_number: str = Field(description="Case number as printed on the caption.")
    court: str = Field(description="Court name as printed on the caption.")


class Signature(Strict):
    party: Party = Field(description="Which party this signature line is for.")
    signed: bool = Field(description="True if the line is signed.")


class Document(Strict):
    type: DocType = Field(description="Kind of document in the packet.")
    caption: Caption = Field(description="Caption printed on the document.")
    signatures: list[Signature] = Field(
        description="Signature lines on the document. May be empty."
    )
    text: str | None = Field(
        default=None,
        description="Free text, only where the real form has free text. Null if none.",
    )


class Packet(Strict):
    packet_id: str = Field(description="Unique ID for the packet.")
    metadata: Metadata = Field(description="Case facts the checks depend on.")
    documents: list[Document] = Field(
        description="Documents in the packet. May be empty."
    )


def load_packet(path: Path) -> Packet:
    """Read and validate one packet file."""
    return Packet.model_validate_json(path.read_text(encoding="utf-8"))
