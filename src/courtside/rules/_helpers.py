"""Shared lookups for the rules. Kept small so each rule stays readable."""

from courtside.packet import DocType, Document, Packet, Party


def documents(packet: Packet, doc_type: DocType) -> list[Document]:
    """All documents of one type, in packet order. Empty if there are none."""
    return [d for d in packet.documents if d.type == doc_type]


def signed_by(doc: Document) -> set[Party]:
    """Parties whose signature line on this document is signed."""
    return {s.party for s in doc.signatures if s.signed}


def all_signed(doc: Document) -> bool:
    """True if both the petitioner and the respondent signed this document."""
    return {Party.PETITIONER, Party.RESPONDENT} <= signed_by(doc)
