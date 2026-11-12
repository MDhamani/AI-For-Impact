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


def missing_signature_phrase(docs: list[Document], doc_name: str) -> str | None:
    """Sentence saying who is missing from a set of copies of one document.

    None if any single copy is signed by both parties (or there are no copies).
    Otherwise the signers are pooled across copies to name who is missing.
    """
    if not docs or any(all_signed(d) for d in docs):
        return None
    signed = set().union(*(signed_by(d) for d in docs))
    if Party.PETITIONER in signed and Party.RESPONDENT in signed:
        # each party signed a different copy, but no one copy has both
        return f"No single {doc_name} is signed by both the petitioner and the respondent."
    prefix = f"The {doc_name} is not signed by"
    if Party.PETITIONER in signed:
        return f"{prefix} the respondent."
    if Party.RESPONDENT in signed:
        return f"{prefix} the petitioner."
    return f"{prefix} either party."
