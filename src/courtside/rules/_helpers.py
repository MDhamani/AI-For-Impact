"""Shared lookups for the rules. Kept small so each rule stays readable."""

import re
import unicodedata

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

    None if any single copy is signed by both parties. Otherwise the signers are
    pooled across copies to name who is missing. Raises ValueError on an empty list
    (callers handle "no copies" themselves).
    """
    if not docs:
        raise ValueError("missing_signature_phrase needs at least one document")
    if any(all_signed(d) for d in docs):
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


# human labels for flag evidence
FIELD_LABELS = {
    "petitioner": "Petitioner's name",
    "respondent": "Respondent's name",
    "case_number": "Case number",
    "court": "Court",
}
DOC_LABELS = {
    DocType.PETITION: "Petition",
    DocType.VERIFIED_WAIVER: "Verified Waiver of Final Hearing",
    DocType.SETTLEMENT_AGREEMENT_AND_DECREE: "Settlement Agreement and Decree",
    DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET: "Child Support Obligation Worksheet",
    DocType.NOTICE_OF_JUDGMENT: "Notice of Judgment",
}


def normalize_text(s: str) -> str:
    """Fold accents, casefold, drop punctuation (keeps hyphens), collapse whitespace.

    Hyphens matter ("Smith-Jones" != "Smith Jones"), but spaces around one don't.
    """
    # NFKD splits "é" into "e" + accent mark, then we drop the marks
    decomposed = unicodedata.normalize("NFKD", s)
    folded = "".join(c for c in decomposed if not unicodedata.combining(c))
    kept = "".join(c if (c.isalnum() or c.isspace() or c == "-") else "" for c in folded.casefold())
    kept = re.sub(r"\s*-\s*", "-", kept)
    return re.sub(r"\s+", " ", kept).strip()


def normalize_case_number(s: str) -> str:
    """Uppercase and remove all whitespace. Nothing else, so digits must still match."""
    return re.sub(r"\s+", "", s).upper()


def middle_only_difference(a: str, b: str) -> bool:
    """True if two names share first and last token and differ only in between."""
    ta, tb = normalize_text(a).split(), normalize_text(b).split()
    if len(ta) < 2 or len(tb) < 2:
        return False
    return ta[0] == tb[0] and ta[-1] == tb[-1] and ta != tb
