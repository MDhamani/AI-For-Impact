"""Tests for the D13 (money judgment without a Notice of Judgment) rule."""

import copy
import json
from pathlib import Path

from courtside.packet import DocType, Packet
from courtside.prescan import NOT_APPLICABLE, run_prescan
from courtside.rules import d13, load_rules
from courtside.taxonomy import load_taxonomy

FIXTURE = Path(__file__).parent / "fixtures" / "sample-clean.json"
REGISTRY = {"D13": d13.check_d13}
AGREEMENT = "settlement_agreement_and_decree"


def clean_dict() -> dict:
    return copy.deepcopy(json.loads(FIXTURE.read_text(encoding="utf-8")))


def with_text(text, extra_docs=()) -> dict:
    data = clean_dict()
    next(d for d in data["documents"] if d["type"] == AGREEMENT)["text"] = text
    for doc_type in extra_docs:
        base = copy.deepcopy(data["documents"][0])
        base["type"] = doc_type
        base["text"] = None
        data["documents"].append(base)
    return data


def scan(data: dict):
    return run_prescan(Packet.model_validate(data), load_taxonomy(), registry=REGISTRY)


def d13_flags(data: dict):
    flags, _ = scan(data)
    return [f for f in flags if f.code == "D13"]


def evidence(category: str, snippet: str) -> str:
    return (
        f'The agreement mentions {category} ("{snippet}"), but no Notice of Judgment is in the packet. '
        "LR02-TR58-20(C): a Notice of Judgment shall be e-filed when a money judgment is rendered by agreement."
    )


def test_clean_fixture_runs_and_has_no_flag():
    flags, record = scan(clean_dict())
    assert [f for f in flags if f.code == "D13"] == []
    assert "D13" in record.codes_run


def test_registered_in_global_registry():
    assert "D13" in load_rules()


def test_arrearage_flagged_with_category_and_snippet():
    text = "Respondent owes a child support arrearage of $2,000."
    flags = d13_flags(with_text(text))
    assert len(flags) == 1
    f = flags[0]
    assert f.document == DocType.NOTICE_OF_JUDGMENT
    assert f.field is None
    assert f.evidence == evidence("a child support arrearage", text.rstrip("."))


def test_arrears_variant():
    flags = d13_flags(with_text("Father is in arrears on support."))
    assert len(flags) == 1
    assert flags[0].evidence == evidence("a child support arrearage", "Father is in arrears on support")


def test_equalization_payment_flagged():
    flags = d13_flags(with_text("Husband shall make an equalization payment of $5,000 to Wife."))
    assert len(flags) == 1
    assert flags[0].evidence.startswith("The agreement mentions a property equalization payment (")


def test_equalizing_payment_flagged():
    assert len(d13_flags(with_text("Wife shall receive an equalizing payment of $900."))) == 1


def test_equalize_property_flagged():
    assert len(d13_flags(with_text("Husband shall pay $800 to equalize the property division."))) == 1


def test_equalize_without_money_or_property_words_is_clean():
    assert d13_flags(with_text("The parties agree to equalize parenting time.")) == []


def test_attorney_fees_awarded_flagged():
    text = "Respondent shall pay Petitioner's attorney fees of $500"
    flags = d13_flags(with_text(text + "."))
    assert len(flags) == 1
    assert flags[0].evidence == evidence("attorney fees", text)


def test_own_attorney_fees_clean():
    assert d13_flags(with_text("Each party shall pay their own attorney fees.")) == []


def test_his_or_her_own_attorneys_fees_clean():
    assert d13_flags(with_text("Each party pays his or her own attorney's fees.")) == []


def test_no_arrearage_clean():
    assert d13_flags(with_text("There is no child support arrearage.")) == []


def test_without_equalization_payment_clean():
    assert d13_flags(with_text("The division is made without any equalization payment.")) == []


def test_waives_arrearage_clean():
    assert d13_flags(with_text("Mother waives any arrearage.")) == []


def test_negation_in_other_sentence_does_not_exclude():
    assert len(d13_flags(with_text("There is no dispute. Father owes an arrearage."))) == 1


def test_negation_far_from_match_does_not_exclude():
    text = "Not all of the funds that were held by the parties remain, and Father owes an arrearage."
    assert len(d13_flags(with_text(text))) == 1


def test_arrearage_with_notice_of_judgment_clean():
    data = with_text("Father owes an arrearage of $300.", extra_docs=["notice_of_judgment"])
    assert d13_flags(data) == []


def test_no_agreement_not_applicable():
    data = clean_dict()
    data["documents"] = [d for d in data["documents"] if d["type"] != AGREEMENT]
    assert d13.check_d13(Packet.model_validate(data)) is NOT_APPLICABLE
    _, record = scan(data)
    assert "D13" in record.not_applicable


def test_blank_or_none_text_not_applicable():
    for text in (None, "", "   \n"):
        packet = Packet.model_validate(with_text(text))
        assert d13.check_d13(packet) is NOT_APPLICABLE


def test_regular_support_only_clean():
    assert d13_flags(with_text("Father shall pay $100 per week in child support.")) == []


def test_multiple_categories_one_flag_names_first():
    text = "Respondent shall pay Petitioner's attorney fees. An equalization payment is due. Father owes an arrearage."
    flags = d13_flags(with_text(text))
    assert len(flags) == 1
    assert flags[0].evidence == evidence("a child support arrearage", "Father owes an arrearage")


def test_long_snippet_truncated():
    sentence = "Father owes an arrearage " + "and so on " * 20
    flags = d13_flags(with_text(sentence.strip() + "."))
    snippet = " ".join(sentence.split())[:79] + "…"
    assert len(snippet) == 80
    assert flags[0].evidence == evidence("a child support arrearage", snippet)


def test_whitespace_collapsed_in_snippet():
    flags = d13_flags(with_text("Father   owes  an \t arrearage"))
    assert flags[0].evidence == evidence("a child support arrearage", "Father owes an arrearage")


def test_newline_splits_sentences():
    # the limit: a sentence broken across lines is read as two
    text = "There is no\nchild support arrearage."
    assert len(d13_flags(with_text(text))) == 1


def test_decimal_amount_does_not_split_sentence():
    flags = d13_flags(with_text("Respondent shall pay $1,200.50 in attorney fees to Petitioner."))
    assert len(flags) == 1
    assert "$1,200.50 in attorney fees" in flags[0].evidence


def test_negation_kept_with_decimal_amount():
    assert d13_flags(with_text("There is no arrearage over $1.50.")) == []


def test_waiving_arrearage_clean():
    assert d13_flags(with_text("Petitioner is waiving arrearage.")) == []


def test_waiver_of_arrearage_clean():
    assert d13_flags(with_text("Waiver of arrearage is agreed.")) == []


# Known false positives: flags never reject; a reviewer dismisses these.
def test_known_fp_arrearage_determined_to_be_zero():
    assert len(d13_flags(with_text("The arrearage is determined to be $0."))) == 1


def test_known_fp_arrearage_if_any_is_waived():
    assert len(d13_flags(with_text("Arrearage, if any, is waived."))) == 1


def test_known_fp_responsible_for_his_or_her_attorney_fees():
    text = "Each party shall be responsible for his or her attorney fees."
    assert len(d13_flags(with_text(text))) == 1


def test_attorney_fees_evidence_has_no_article():
    flags = d13_flags(with_text("Respondent shall pay Petitioner's attorney fees of $500."))
    assert flags[0].evidence.startswith("The agreement mentions attorney fees (")


def test_taxonomy_open_question_text():
    code = next(c for c in load_taxonomy().codes if c.code == "D13")
    assert code.open_question == (
        "LR02-TR58-20(C) lists its examples after 'such as', so the list isn't complete. "
        "The MVP rule matches only child support arrearage, property equalization payment and attorney fees."
    )
