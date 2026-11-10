"""Tests for the packet models: defects load fine, only bad structure fails."""

import copy
import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from courtside.packet import Packet, load_packet

FIXTURE = Path(__file__).parent / "fixtures" / "sample-clean.json"


def clean_dict() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def doc(data: dict, doc_type: str) -> dict:
    return next(d for d in data["documents"] if d["type"] == doc_type)


# --- the clean sample ---


def test_clean_sample_loads():
    packet = load_packet(FIXTURE)
    assert isinstance(packet, Packet)
    assert packet.metadata.support_ordered is True


def test_clean_sample_has_the_four_docs():
    packet = load_packet(FIXTURE)
    types = [d.type for d in packet.documents]
    assert sorted(types) == sorted(
        [
            "petition",
            "verified_waiver",
            "settlement_agreement_and_decree",
            "child_support_obligation_worksheet",
        ]
    )


@pytest.mark.parametrize(
    "doc_type", ["verified_waiver", "child_support_obligation_worksheet"]
)
def test_clean_sample_signed_by_both(doc_type):
    packet = load_packet(FIXTURE)
    d = next(d for d in packet.documents if d.type == doc_type)
    assert {(s.party, s.signed) for s in d.signatures} == {
        ("petitioner", True),
        ("respondent", True),
    }


def test_clean_sample_decree_has_text():
    packet = load_packet(FIXTURE)
    d = next(d for d in packet.documents if d.type == "settlement_agreement_and_decree")
    assert d.text
    assert d.caption.court


def test_clean_sample_filed_at_least_60_days_after_petition():
    m = load_packet(FIXTURE).metadata
    assert (m.packet_filed - m.petition_filed).days >= 60


def test_clean_sample_captions_identical():
    packet = load_packet(FIXTURE)
    assert len({d.caption.model_dump_json() for d in packet.documents}) == 1


# --- defects are data: none of these may be rejected ---


def drop_waiver(d):
    d["documents"] = [x for x in d["documents"] if x["type"] != "verified_waiver"]


def unsign(d):
    doc(d, "verified_waiver")["signatures"][0]["signed"] = False


def remove_signature(d):
    doc(d, "verified_waiver")["signatures"].pop()


def no_signatures(d):
    doc(d, "petition")["signatures"] = []


def mismatched_caption(d):
    doc(d, "petition")["caption"]["respondent"] = "Someone Else"


def filed_too_early(d):
    petition = date.fromisoformat(d["metadata"]["petition_filed"])
    d["metadata"]["packet_filed"] = (petition + timedelta(days=30)).isoformat()


def filed_before_petition(d):
    petition = date.fromisoformat(d["metadata"]["petition_filed"])
    d["metadata"]["packet_filed"] = (petition - timedelta(days=1)).isoformat()


def empty_caption_string(d):
    doc(d, "petition")["caption"]["respondent"] = ""


def duplicate_worksheet(d):
    ws = doc(d, "child_support_obligation_worksheet")
    d["documents"].append(copy.deepcopy(ws))


def both_unsigned_waiver(d):
    for sig in doc(d, "verified_waiver")["signatures"]:
        sig["signed"] = False


def worksheet_without_support(d):
    d["metadata"]["support_ordered"] = False


def drop_worksheet(d):
    d["documents"] = [
        x for x in d["documents"] if x["type"] != "child_support_obligation_worksheet"
    ]


def empty_documents(d):
    d["documents"] = []


@pytest.mark.parametrize(
    "mutate",
    [
        drop_waiver,
        unsign,
        remove_signature,
        no_signatures,
        mismatched_caption,
        filed_too_early,
        filed_before_petition,
        empty_caption_string,
        duplicate_worksheet,
        both_unsigned_waiver,
        worksheet_without_support,
        drop_worksheet,
        empty_documents,
    ],
)
def test_defective_packets_still_load(mutate):
    data = copy.deepcopy(clean_dict())
    mutate(data)
    Packet.model_validate(data)


# --- structural errors fail ---


def test_unknown_field_fails():
    data = clean_dict()
    data["surprise_field"] = 1
    with pytest.raises(ValidationError, match="surprise_field"):
        Packet.model_validate(data)


def test_bad_date_fails():
    data = clean_dict()
    data["metadata"]["petition_filed"] = "2026-13-01"
    with pytest.raises(ValidationError):
        Packet.model_validate(data)


def test_unknown_doc_type_fails():
    data = clean_dict()
    data["documents"][0]["type"] = "mystery_form"
    with pytest.raises(ValidationError):
        Packet.model_validate(data)


def test_unknown_service_method_fails():
    data = clean_dict()
    data["metadata"]["service_method"] = "carrier_pigeon"
    with pytest.raises(ValidationError):
        Packet.model_validate(data)


def test_bad_representation_fails():
    data = clean_dict()
    data["metadata"]["representation"] = "nobody"
    with pytest.raises(ValidationError):
        Packet.model_validate(data)


def test_missing_metadata_fails():
    data = clean_dict()
    del data["metadata"]
    with pytest.raises(ValidationError, match="metadata"):
        Packet.model_validate(data)


# --- schema hygiene ---


def test_every_field_has_a_description():
    schema = Packet.model_json_schema()
    objects = [schema, *schema["$defs"].values()]
    for obj in objects:
        for name, prop in obj.get("properties", {}).items():
            assert prop.get("description"), f"{obj.get('title')}.{name} lacks a description"
