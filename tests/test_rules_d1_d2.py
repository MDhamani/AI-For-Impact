"""Tests for the D1 (filed before day 60) and D2 (waiver) rules."""

import copy
import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

from courtside.packet import DocType, Packet
from courtside.prescan import RULES_VERSION, run_prescan
from courtside.rules import d1, d2, load_rules
from courtside.rules._helpers import all_signed
from courtside.taxonomy import load_taxonomy

FIXTURE = Path(__file__).parent / "fixtures" / "sample-clean.json"

# isolated registry so these tests don't depend on the global one
REGISTRY = {"D1": d1.check_d1, "D2": d2.check_d2}


def clean_dict() -> dict:
    return copy.deepcopy(json.loads(FIXTURE.read_text(encoding="utf-8")))


def doc(data: dict, doc_type: str) -> dict:
    return next(d for d in data["documents"] if d["type"] == doc_type)


def scan(data: dict):
    return run_prescan(Packet.model_validate(data), load_taxonomy(), registry=REGISTRY)


def flags_for(data: dict, code: str):
    flags, _ = scan(data)
    return [f for f in flags if f.code == code]


# --- mutation helpers ---


def file_on_day(data: dict, days: int) -> dict:
    petition = date.fromisoformat(data["metadata"]["petition_filed"])
    data["metadata"]["packet_filed"] = (petition + timedelta(days=days)).isoformat()
    return data


def petition_with_weekend_day_60(data: dict, weekday: int) -> dict:
    """Move the petition date so petition + 60 days lands on `weekday` (Mon=0)."""
    start = date(2026, 3, 1)
    while (start + timedelta(days=60)).weekday() != weekday:
        start += timedelta(days=1)
    data["metadata"]["petition_filed"] = start.isoformat()
    return data


def set_waivers(data: dict, signature_sets: list[list[tuple[str, bool]]]) -> dict:
    """Replace the waiver with one waiver per entry; each entry is (party, signed) pairs."""
    template = doc(data, "verified_waiver")
    data["documents"] = [d for d in data["documents"] if d["type"] != "verified_waiver"]
    for sigs in signature_sets:
        w = copy.deepcopy(template)
        w["signatures"] = [{"party": p, "signed": s} for p, s in sigs]
        data["documents"].append(w)
    return data


# --- clean ---


def test_clean_fixture_has_no_d1_d2_flags():
    flags, record = scan(clean_dict())
    assert [f for f in flags if f.code in ("D1", "D2")] == []
    assert "D1" in record.codes_run
    assert "D2" in record.codes_run


# --- D1 ---


def test_d1_day_59_flagged():
    data = file_on_day(clean_dict(), 59)
    flags = flags_for(data, "D1")
    assert len(flags) == 1
    petition = data["metadata"]["petition_filed"]
    packet = data["metadata"]["packet_filed"]
    day_60 = date.fromisoformat(petition) + timedelta(days=60)
    expected = (
        f"Packet filed 59 days after the petition ({petition} to {packet}). "
        "A summary decree needs at least 60 days (IC 31-15-2-13)."
    )
    if day_60.weekday() >= 5:
        expected += (
            f" Day 60 falls on a {day_60.strftime('%A')}; whether Trial Rule 6(A) "
            "moves that date is an open question for the court."
        )
    assert flags[0].evidence == expected
    assert flags[0].document is None
    assert flags[0].field == "packet_filed"


@pytest.mark.parametrize("days", [60, 61])
def test_d1_day_60_and_after_clean(days):
    assert flags_for(file_on_day(clean_dict(), days), "D1") == []


def test_d1_packet_before_petition_flagged():
    data = petition_with_weekend_day_60(clean_dict(), 2)
    data = file_on_day(data, -1)
    flags = flags_for(data, "D1")
    assert len(flags) == 1
    petition = data["metadata"]["petition_filed"]
    packet = data["metadata"]["packet_filed"]
    assert flags[0].evidence == (
        f"Packet filed before the petition date ({petition} to {packet}). "
        "A summary decree needs at least 60 days after the petition (IC 31-15-2-13)."
    )


@pytest.mark.parametrize("weekday,name", [(5, "Saturday"), (6, "Sunday")])
def test_d1_weekend_day_60_flagged_with_note(weekday, name):
    data = petition_with_weekend_day_60(clean_dict(), weekday)
    flags = flags_for(file_on_day(data, 59), "D1")
    assert len(flags) == 1
    assert flags[0].evidence.endswith(
        f" Day 60 falls on a {name}; whether Trial Rule 6(A) moves that date "
        "is an open question for the court."
    )
    assert "Q16" not in flags[0].evidence


def test_d1_weekend_day_60_filed_on_day_60_clean():
    data = petition_with_weekend_day_60(clean_dict(), 5)
    assert flags_for(file_on_day(data, 60), "D1") == []


def test_d1_weekday_day_60_has_no_weekend_note():
    data = petition_with_weekend_day_60(clean_dict(), 2)
    flags = flags_for(file_on_day(data, 59), "D1")
    assert len(flags) == 1
    assert "Day 60 falls" not in flags[0].evidence


# --- all_signed helper ---


def _doc_with(sigs):
    return Packet.model_validate(set_waivers(clean_dict(), [sigs])).documents[-1]


def test_all_signed_helper():
    assert all_signed(_doc_with([("petitioner", True), ("respondent", True)]))
    assert not all_signed(_doc_with([("petitioner", True), ("respondent", False)]))
    assert not all_signed(_doc_with([]))


# --- D2 ---

W = "The Verified Waiver of Final Hearing is not signed by "


def test_d2_no_waiver_flagged():
    data = clean_dict()
    data["documents"] = [d for d in data["documents"] if d["type"] != "verified_waiver"]
    flags = flags_for(data, "D2")
    assert len(flags) == 1
    assert flags[0].document == DocType.VERIFIED_WAIVER
    assert flags[0].field is None
    assert flags[0].evidence == (
        "No Verified Waiver of Final Hearing in the packet. IC 31-15-2-13 allows a "
        "summary decree only when verified pleadings signed by both parties include "
        "a written waiver of final hearing."
    )


def test_d2_petitioner_only_flagged():
    data = set_waivers(clean_dict(), [[("petitioner", True), ("respondent", False)]])
    flags = flags_for(data, "D2")
    assert len(flags) == 1
    assert flags[0].field == "signatures"
    assert flags[0].evidence == W + "the respondent."


def test_d2_respondent_only_flagged():
    data = set_waivers(clean_dict(), [[("petitioner", False), ("respondent", True)]])
    flags = flags_for(data, "D2")
    assert len(flags) == 1
    assert flags[0].evidence == W + "the petitioner."


def test_d2_both_unsigned_names_either_party():
    data = set_waivers(clean_dict(), [[("petitioner", False), ("respondent", False)]])
    flags = flags_for(data, "D2")
    assert len(flags) == 1
    assert flags[0].evidence == W + "either party."


def test_d2_empty_signatures_flagged():
    data = set_waivers(clean_dict(), [[]])
    flags = flags_for(data, "D2")
    assert len(flags) == 1
    assert flags[0].evidence == W + "either party."


def test_d2_two_waivers_one_fully_signed_clean():
    data = set_waivers(
        clean_dict(),
        [
            [("petitioner", True), ("respondent", False)],
            [("petitioner", True), ("respondent", True)],
        ],
    )
    assert flags_for(data, "D2") == []


def test_d2_two_waivers_split_signatures_flagged_once():
    data = set_waivers(
        clean_dict(),
        [
            [("petitioner", True), ("respondent", False)],
            [("petitioner", False), ("respondent", True)],
        ],
    )
    flags = flags_for(data, "D2")
    assert len(flags) == 1
    assert flags[0].evidence == (
        "No single Verified Waiver of Final Hearing is signed by both the "
        "petitioner and the respondent."
    )


def test_d2_two_waivers_union_misses_respondent():
    data = set_waivers(
        clean_dict(),
        [[("petitioner", True)], [("petitioner", True), ("respondent", False)]],
    )
    assert flags_for(data, "D2")[0].evidence == W + "the respondent."


def test_d2_two_waivers_union_misses_both():
    data = set_waivers(clean_dict(), [[], [("petitioner", False)]])
    assert flags_for(data, "D2")[0].evidence == W + "either party."


# --- wiring ---


def test_run_prescan_without_registry_loads_d1_d2():
    _, record = run_prescan(Packet.model_validate(clean_dict()), load_taxonomy())
    assert "D1" in record.codes_run
    assert "D2" in record.codes_run


def test_fresh_process_run_prescan_loads_rules():
    # in-process the test module already imports d1/d2, so check in a clean interpreter
    code = (
        "import json; from pathlib import Path; "
        "from courtside.packet import Packet; "
        "from courtside.prescan import run_prescan; "
        "from courtside.taxonomy import load_taxonomy; "
        f"p = Packet.model_validate(json.loads(Path({str(FIXTURE)!r}).read_text())); "
        "_, r = run_prescan(p, load_taxonomy()); "
        "print(','.join(r.codes_run))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert "D1" in out.stdout and "D2" in out.stdout


def test_load_rules_is_idempotent():
    first = load_rules()
    assert load_rules() is first


# --- every flag ---


def test_flags_carry_code_and_rules_version():
    data = file_on_day(clean_dict(), 10)
    data["documents"] = [d for d in data["documents"] if d["type"] != "verified_waiver"]
    flags, _ = scan(data)
    assert {f.code for f in flags} == {"D1", "D2"}
    assert all(f.rules_version == RULES_VERSION for f in flags)
