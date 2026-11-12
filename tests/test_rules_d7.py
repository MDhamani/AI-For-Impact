"""Tests for the D7 (caption mismatch) rule and its normalization helpers."""

import copy
import json
from pathlib import Path

import pytest

from courtside.packet import DocType, Packet
from courtside.prescan import NOT_APPLICABLE, run_prescan
from courtside.rules import d7, load_rules
from courtside.rules._helpers import (
    middle_only_difference,
    missing_signature_phrase,
    normalize_case_number,
    normalize_text,
)
from courtside.taxonomy import load_taxonomy

FIXTURE = Path(__file__).parent / "fixtures" / "sample-clean.json"
REGISTRY = {"D7": d7.check_d7}
TAIL = " Captions should match the other court forms filed in the case (ILH instruction; TR 10)."


def clean_dict() -> dict:
    return copy.deepcopy(json.loads(FIXTURE.read_text(encoding="utf-8")))


def scan(data: dict):
    return run_prescan(Packet.model_validate(data), load_taxonomy(), registry=REGISTRY)


def d7_flags(data: dict):
    flags, _ = scan(data)
    return [f for f in flags if f.code == "D7"]


def doc(data: dict, doc_type: str) -> dict:
    return next(d for d in data["documents"] if d["type"] == doc_type)


def set_caption(data: dict, doc_type: str, **fields) -> dict:
    doc(data, doc_type)["caption"].update(fields)
    return data


# --- helpers ---


def test_normalize_text():
    assert normalize_text("  Allen   Superior, Court #8. ") == "allen superior court 8"


def test_normalize_text_keeps_hyphens():
    assert normalize_text("Smith-Jones") == "smith-jones"
    assert normalize_text("Smith-Jones") != normalize_text("Smith Jones")
    assert normalize_text("Smith-Jones") != normalize_text("SmithJones")


def test_normalize_text_spaces_around_hyphen_collapse():
    assert normalize_text("Smith - Jones") == "smith-jones"


def test_normalize_text_folds_accents():
    assert normalize_text("José") == normalize_text("Jose") == "jose"
    assert normalize_text("Peña") == normalize_text("Pena") == "pena"


def test_normalize_text_drops_apostrophes():
    assert normalize_text("O'Brien") == normalize_text("OBrien") == "obrien"
    assert normalize_text("O\u2019Brien") == "obrien"


def test_normalize_case_number():
    assert normalize_case_number(" 02d08-2603 -dc- 000000 ") == "02D08-2603-DC-000000"


def test_middle_only_difference():
    assert middle_only_difference("Sam Example", "Sam J. Example")
    assert not middle_only_difference("Sam Example", "Samuel Example")
    assert not middle_only_difference("Sam Example", "sam example")
    assert not middle_only_difference("Sam", "Sam J Sam")


def test_missing_signature_phrase_raises_on_empty():
    with pytest.raises(ValueError):
        missing_signature_phrase([], "Verified Waiver of Final Hearing")


# --- clean ---


def test_clean_fixture_has_no_d7_flags():
    flags, record = scan(clean_dict())
    assert [f for f in flags if f.code == "D7"] == []
    assert "D7" in record.codes_run


def test_case_spacing_punctuation_differences_are_clean():
    data = set_caption(
        clean_dict(),
        "verified_waiver",
        petitioner="DANA  EXAMPLE.",
        respondent=" sam, example ",
        court="allen superior court  8",
    )
    assert d7_flags(data) == []


def test_case_number_lowercase_and_spaces_are_clean():
    data = set_caption(clean_dict(), "settlement_agreement_and_decree", case_number="02d08-2603-dc- 000000")
    assert d7_flags(data) == []


# --- petition reference ---


def test_case_number_digit_difference_flagged():
    data = set_caption(clean_dict(), "verified_waiver", case_number="02D08-2603-DC-000001")
    flags = d7_flags(data)
    assert len(flags) == 1
    assert flags[0].document == DocType.VERIFIED_WAIVER
    assert flags[0].field == "caption.case_number"
    assert flags[0].evidence == (
        "Case number on the Verified Waiver of Final Hearing (\"02D08-2603-DC-000001\") "
        "doesn't match the petition (\"02D08-2603-DC-000000\")." + TAIL
    )


def test_middle_initial_flagged_with_middle_sentence():
    data = set_caption(clean_dict(), "verified_waiver", respondent="Sam J. Example")
    flags = d7_flags(data)
    assert len(flags) == 1
    assert flags[0].field == "caption.respondent"
    assert flags[0].evidence == (
        "Respondent's name on the Verified Waiver of Final Hearing (\"Sam J. Example\") "
        "doesn't match the petition (\"Sam Example\"). "
        "The names differ only by a middle name or initial." + TAIL
    )


def test_different_first_name_flagged_without_middle_sentence():
    data = set_caption(clean_dict(), "verified_waiver", respondent="Samuel Example")
    flags = d7_flags(data)
    assert len(flags) == 1
    assert flags[0].evidence == (
        "Respondent's name on the Verified Waiver of Final Hearing (\"Samuel Example\") "
        "doesn't match the petition (\"Sam Example\")." + TAIL
    )


def test_blank_respondent_on_worksheet():
    data = set_caption(clean_dict(), "child_support_obligation_worksheet", respondent="  ")
    flags = d7_flags(data)
    assert len(flags) == 1
    assert flags[0].document == DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET
    assert flags[0].field == "caption.respondent"
    assert flags[0].evidence == (
        "Respondent's name is blank on the Child Support Obligation Worksheet; "
        "the petition shows \"Sam Example\"." + TAIL
    )


def test_two_documents_differ_two_flags():
    data = set_caption(clean_dict(), "verified_waiver", court="Allen Circuit Court")
    set_caption(data, "settlement_agreement_and_decree", court="Allen Circuit Court")
    flags = d7_flags(data)
    # run_prescan sorts flags, so compare as sets
    assert len(flags) == 2
    assert {f.document for f in flags} == {
        DocType.VERIFIED_WAIVER,
        DocType.SETTLEMENT_AGREEMENT_AND_DECREE,
    }
    assert all(f.field == "caption.court" for f in flags)


def test_one_document_two_fields_two_flags():
    data = set_caption(
        clean_dict(), "verified_waiver", petitioner="Dina Example", court="Allen Circuit Court"
    )
    flags = d7_flags(data)
    assert {f.field for f in flags} == {"caption.petitioner", "caption.court"}
    assert len(flags) == 2
    assert {f.document for f in flags} == {DocType.VERIFIED_WAIVER}


def test_second_petition_compared_to_first():
    data = clean_dict()
    extra = copy.deepcopy(doc(data, "petition"))
    extra["caption"]["case_number"] = "02D08-2603-DC-999999"
    data["documents"].append(extra)
    flags = d7_flags(data)
    assert len(flags) == 1
    assert flags[0].document == DocType.PETITION
    assert flags[0].evidence.startswith("Case number on the Petition (\"02D08-2603-DC-999999\")")


def test_hyphen_difference_flagged_in_caption():
    data = set_caption(clean_dict(), "verified_waiver", respondent="Sam Smith Jones")
    set_caption(data, "petition", respondent="Sam Smith-Jones")
    flags = d7_flags(data)
    assert any(f.field == "caption.respondent" for f in flags)


def test_accent_and_apostrophe_differences_are_clean():
    data = set_caption(clean_dict(), "petition", petitioner="José O'Brien", respondent="Peña")
    set_caption(data, "verified_waiver", petitioner="Jose O\u2019Brien", respondent="Pena")
    for other in ("settlement_agreement_and_decree", "child_support_obligation_worksheet"):
        set_caption(data, other, petitioner="JOSE OBRIEN", respondent="pena")
    assert d7_flags(data) == []


def test_suffix_flagged_without_middle_sentence():
    data = set_caption(clean_dict(), "verified_waiver", respondent="Sam Example Jr.")
    flags = d7_flags(data)
    assert len(flags) == 1
    assert flags[0].evidence == (
        "Respondent's name on the Verified Waiver of Final Hearing (\"Sam Example Jr.\") "
        "doesn't match the petition (\"Sam Example\")." + TAIL
    )


def test_apostrophe_name_renders_cleanly_in_quotes():
    data = set_caption(clean_dict(), "verified_waiver", respondent="Sam O'Brien")
    flags = d7_flags(data)
    assert len(flags) == 1
    assert 'Verified Waiver of Final Hearing ("Sam O\'Brien") doesn\'t match' in flags[0].evidence


def test_blank_petition_field_one_flag_on_petition():
    data = set_caption(clean_dict(), "petition", respondent="  ")
    # other documents differ on that field, but are not compared
    set_caption(data, "verified_waiver", respondent="Someone Else")
    flags = d7_flags(data)
    assert len(flags) == 1
    assert flags[0].document == DocType.PETITION
    assert flags[0].field == "caption.respondent"
    assert flags[0].evidence == "Respondent's name is blank on the Petition." + TAIL


def test_blank_petition_field_other_fields_still_compared():
    data = set_caption(clean_dict(), "petition", respondent="")
    set_caption(data, "verified_waiver", court="Allen Circuit Court")
    flags = d7_flags(data)
    assert {(f.document, f.field) for f in flags} == {
        (DocType.PETITION, "caption.respondent"),
        (DocType.VERIFIED_WAIVER, "caption.court"),
    }


# --- no petition ---


def test_no_petition_one_flag_listing_values():
    data = clean_dict()
    data["documents"] = [
        d for d in data["documents"] if d["type"] in ("verified_waiver", "settlement_agreement_and_decree")
    ]
    set_caption(data, "settlement_agreement_and_decree", court="Allen Circuit Court")
    flags = d7_flags(data)
    assert len(flags) == 1
    assert flags[0].document is None
    assert flags[0].field == "caption.court"
    assert flags[0].evidence == (
        "Court differs across documents: \"Allen Superior Court 8\" "
        "(Verified Waiver of Final Hearing); \"Allen Circuit Court\" "
        "(Settlement Agreement and Decree)." + TAIL
    )


def test_no_petition_groups_docs_with_same_value():
    data = clean_dict()
    data["documents"] = [d for d in data["documents"] if d["type"] != "petition"]
    set_caption(data, "child_support_obligation_worksheet", court="Allen Circuit Court")
    flags = d7_flags(data)
    assert len(flags) == 1
    assert (
        "\"Allen Superior Court 8\" (Verified Waiver of Final Hearing, "
        "Settlement Agreement and Decree); \"Allen Circuit Court\" "
        "(Child Support Obligation Worksheet)." in flags[0].evidence
    )


def test_no_petition_blank_value_group_renders_empty_quotes():
    data = clean_dict()
    data["documents"] = [
        d for d in data["documents"] if d["type"] in ("verified_waiver", "settlement_agreement_and_decree")
    ]
    set_caption(data, "settlement_agreement_and_decree", respondent="  ")
    flags = d7_flags(data)
    assert len(flags) == 1
    assert flags[0].evidence == (
        "Respondent's name differs across documents: \"Sam Example\" "
        "(Verified Waiver of Final Hearing); \"\" "
        "(Settlement Agreement and Decree)." + TAIL
    )


# --- not applicable / precedence ---


def test_empty_documents_not_applicable():
    packet = Packet.model_validate(clean_dict()).model_copy(update={"documents": []})
    assert d7.check_d7(packet) is NOT_APPLICABLE



def test_single_document_not_applicable():
    data = clean_dict()
    data["documents"] = data["documents"][:1]
    packet = Packet.model_validate(data)
    assert d7.check_d7(packet) is NOT_APPLICABLE


def test_d7_flags_never_superseded():
    data = set_caption(clean_dict(), "verified_waiver", respondent="Samuel Example")
    assert all(f.superseded_by is None for f in d7_flags(data))


# --- wiring ---


def test_load_rules_registers_d7():
    assert "D7" in load_rules()


def test_run_prescan_without_registry_runs_d7():
    _, record = run_prescan(Packet.model_validate(clean_dict()), load_taxonomy())
    assert "D7" in record.codes_run
