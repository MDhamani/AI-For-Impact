"""Direct unit tests for the shared rule helpers (rules/_helpers.py).

The D2/D5/D7 tests cover these through full packets; these pin each branch on its own
so a helper change fails here first, with a clearer message.
"""

import pytest

from courtside.packet import Caption, DocType, Document, Packet, Party, Signature
from courtside.rules._helpers import (
    DOC_LABELS,
    FIELD_LABELS,
    all_signed,
    documents,
    middle_only_difference,
    missing_signature_phrase,
    normalize_case_number,
    signed_by,
)

CAPTION = Caption(
    petitioner="Sam Example",
    respondent="Alex Example",
    case_number="02D08-2603-DC-000000",
    court="Allen Superior Court 8",
)
NAME = "Verified Waiver of Final Hearing"


def make_doc(doc_type=DocType.VERIFIED_WAIVER, signed=(), unsigned=()) -> Document:
    sigs = [Signature(party=p, signed=True) for p in signed]
    sigs += [Signature(party=p, signed=False) for p in unsigned]
    return Document(type=doc_type, caption=CAPTION, signatures=sigs)


P, R = Party.PETITIONER, Party.RESPONDENT


# --- documents ---


def test_documents_filters_by_type_and_keeps_order():
    first = make_doc(DocType.VERIFIED_WAIVER, signed=[P])
    petition = make_doc(DocType.PETITION)
    second = make_doc(DocType.VERIFIED_WAIVER, signed=[R])
    packet = Packet.model_validate(
        {
            "packet_id": "T-0001",
            "metadata": {
                "petition_filed": "2026-01-05",
                "packet_filed": "2026-04-10",
                "support_ordered": True,
                "service_method": "certified_mail",
                "representation": "both_self",
            },
            "documents": [d.model_dump(mode="json") for d in (first, petition, second)],
        }
    )
    waivers = documents(packet, DocType.VERIFIED_WAIVER)
    assert [signed_by(d) for d in waivers] == [{P}, {R}]
    assert documents(packet, DocType.NOTICE_OF_JUDGMENT) == []


# --- signed_by / all_signed ---


def test_signed_by_ignores_unsigned_lines():
    assert signed_by(make_doc(signed=[P], unsigned=[R])) == {P}


def test_signed_by_empty_when_no_signature_lines():
    assert signed_by(make_doc()) == set()


def test_all_signed_needs_both_parties():
    assert all_signed(make_doc(signed=[P, R]))
    assert not all_signed(make_doc(signed=[P], unsigned=[R]))
    assert not all_signed(make_doc())


def test_all_signed_tolerates_duplicate_lines():
    # a form with a second petitioner line still counts as signed by both
    assert all_signed(make_doc(signed=[P, P, R]))


# --- missing_signature_phrase ---


def test_phrase_none_when_one_copy_is_fully_signed():
    docs = [make_doc(signed=[P]), make_doc(signed=[P, R])]
    assert missing_signature_phrase(docs, NAME) is None


def test_phrase_names_respondent_when_only_petitioner_signed():
    assert missing_signature_phrase([make_doc(signed=[P])], NAME) == (
        f"The {NAME} is not signed by the respondent."
    )


def test_phrase_names_petitioner_when_only_respondent_signed():
    assert missing_signature_phrase([make_doc(signed=[R])], NAME) == (
        f"The {NAME} is not signed by the petitioner."
    )


def test_phrase_either_party_when_nobody_signed():
    docs = [make_doc(unsigned=[P, R]), make_doc()]
    assert missing_signature_phrase(docs, NAME) == f"The {NAME} is not signed by either party."


def test_phrase_split_signatures_across_copies():
    docs = [make_doc(signed=[P]), make_doc(signed=[R])]
    assert missing_signature_phrase(docs, NAME) == (
        f"No single {NAME} is signed by both the petitioner and the respondent."
    )


def test_phrase_pools_signers_across_copies():
    # petitioner signed twice, respondent never: still "not signed by the respondent"
    docs = [make_doc(signed=[P]), make_doc(signed=[P], unsigned=[R])]
    assert missing_signature_phrase(docs, NAME) == f"The {NAME} is not signed by the respondent."


# --- normalization edge cases not covered in test_rules_d7 ---


def test_case_number_keeps_dashes_and_digits():
    # only whitespace and case are forgiven; a dropped dash is a real mismatch
    assert normalize_case_number("02d08-2603-dc-000000") != normalize_case_number(
        "02D082603DC000000"
    )
    assert normalize_case_number("02D08-2603-DC-000001") != normalize_case_number(
        "02D08-2603-DC-000000"
    )


def test_case_number_strips_tabs_and_newlines():
    assert normalize_case_number("02D08-\t2603-\nDC-000000") == "02D08-2603-DC-000000"


@pytest.mark.parametrize(
    "a, b",
    [
        ("Sam Example", "Sam Example"),  # identical
        ("Sam", "Sam"),  # single token
        ("", "Sam J. Example"),  # empty
        ("Sam J. Example", "Sam K. Example Jr."),  # last token differs
    ],
)
def test_middle_only_difference_false_cases(a, b):
    assert not middle_only_difference(a, b)


def test_middle_only_difference_ignores_case_and_punctuation():
    assert middle_only_difference("SAM EXAMPLE", "sam j. example")
    assert middle_only_difference("Sam Example", "Sam Jordan Lee Example")


# --- labels ---


def test_every_doc_type_has_a_label():
    assert set(DOC_LABELS) == set(DocType)


def test_every_caption_field_has_a_label():
    assert set(FIELD_LABELS) == set(Caption.model_fields)
