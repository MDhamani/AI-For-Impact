"""D7: caption doesn't match across documents (ILH instruction; TR 10, ADR 0012)."""

from courtside.packet import Document, DocType, Packet
from courtside.prescan import NOT_APPLICABLE, RULES_VERSION, Flag, RuleResult, rule
from courtside.rules._helpers import (
    DOC_LABELS,
    FIELD_LABELS,
    documents,
    middle_only_difference,
    normalize_case_number,
    normalize_text,
)

FIELDS = ("petitioner", "respondent", "case_number", "court")
TAIL = " Captions should match the other court forms filed in the case (ILH instruction; TR 10)."


def _norm(field: str, value: str) -> str:
    return normalize_case_number(value) if field == "case_number" else normalize_text(value)


def _flag(doc_type: DocType | None, field: str, evidence: str) -> Flag:
    return Flag(
        code="D7",
        document=doc_type,
        field=f"caption.{field}",
        evidence=evidence,
        rules_version=RULES_VERSION,
    )


def _against_petition(reference: Document, doc: Document, field: str) -> Flag | None:
    ref_raw = getattr(reference.caption, field)
    raw = getattr(doc.caption, field)
    if ref_raw.strip() == "":
        return None  # a blank petition is flagged once, in _blank_petition_field
    # blank values count as mismatches, even if the petition is blank too
    blank = raw.strip() == ""
    if not blank and _norm(field, raw) == _norm(field, ref_raw):
        return None
    label, doc_label = FIELD_LABELS[field], DOC_LABELS[doc.type]
    if blank:
        evidence = f"{label} is blank on the {doc_label}; the petition shows \"{ref_raw}\"." + TAIL
    else:
        evidence = f"{label} on the {doc_label} (\"{raw}\") doesn't match the petition (\"{ref_raw}\")."
        if field in ("petitioner", "respondent") and middle_only_difference(raw, ref_raw):
            evidence += " The names differ only by a middle name or initial."
        evidence += TAIL
    return _flag(doc.type, field, evidence)


def _blank_petition_field(reference: Document, field: str) -> Flag | None:
    if getattr(reference.caption, field).strip() != "":
        return None
    label = FIELD_LABELS[field]
    return _flag(DocType.PETITION, field, f"{label} is blank on the Petition." + TAIL)


def _across_documents(packet: Packet, field: str) -> Flag | None:
    # group by normalized value, in order of first appearance
    groups: dict[str, tuple[str, list[str]]] = {}
    for doc in packet.documents:
        raw = getattr(doc.caption, field)
        _, labels = groups.setdefault(_norm(field, raw), (raw, []))
        labels.append(DOC_LABELS[doc.type])
    if len(groups) < 2:
        return None
    parts = "; ".join(f'"{raw.strip()}" ({", ".join(labels)})' for raw, labels in groups.values())
    return _flag(None, field, f"{FIELD_LABELS[field]} differs across documents: {parts}." + TAIL)


@rule("D7")
def check_d7(packet: Packet) -> RuleResult:
    if len(packet.documents) < 2:
        return NOT_APPLICABLE

    petitions = documents(packet, DocType.PETITION)
    flags: list[Flag] = []
    if petitions:
        reference = petitions[0]
        for field in FIELDS:
            blank_flag = _blank_petition_field(reference, field)
            if blank_flag:
                flags.append(blank_flag)
        for doc in packet.documents:
            if doc is reference:
                continue
            for field in FIELDS:
                flag = _against_petition(reference, doc, field)
                if flag:
                    flags.append(flag)
    else:
        for field in FIELDS:
            flag = _across_documents(packet, field)
            if flag:
                flags.append(flag)
    return flags
