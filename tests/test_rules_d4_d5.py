"""Tests for the D4 (missing worksheet) and D5 (worksheet signatures) rules."""

import copy
import json
import subprocess
import sys
from pathlib import Path

from courtside.packet import DocType, Packet
from courtside.prescan import NOT_APPLICABLE, RULES_VERSION, Flag, rule, run_prescan
from courtside.rules import d4, d5, load_rules
from courtside.taxonomy import load_taxonomy

FIXTURE = Path(__file__).parent / "fixtures" / "sample-clean.json"
WS = "child_support_obligation_worksheet"

# isolated registry so these tests don't depend on the global one
REGISTRY = {"D4": d4.check_d4, "D5": d5.check_d5}


def clean_dict() -> dict:
    return copy.deepcopy(json.loads(FIXTURE.read_text(encoding="utf-8")))


def scan(data: dict, registry=REGISTRY):
    return run_prescan(Packet.model_validate(data), load_taxonomy(), registry=registry)


def flags_for(data: dict, code: str):
    flags, _ = scan(data)
    return [f for f in flags if f.code == code]


# --- mutation helpers ---


def set_support(data: dict, ordered: bool) -> dict:
    data["metadata"]["support_ordered"] = ordered
    return data


def drop_worksheets(data: dict) -> dict:
    data["documents"] = [d for d in data["documents"] if d["type"] != WS]
    return data


def set_worksheets(data: dict, signature_sets: list[list[tuple[str, bool]]]) -> dict:
    """Replace the worksheet with one per entry; each entry is (party, signed) pairs."""
    template = next(d for d in data["documents"] if d["type"] == WS)
    drop_worksheets(data)
    for sigs in signature_sets:
        w = copy.deepcopy(template)
        w["signatures"] = [{"party": p, "signed": s} for p, s in sigs]
        data["documents"].append(w)
    return data


# --- clean ---


def test_clean_fixture_has_no_d4_d5_flags():
    flags, record = scan(clean_dict())
    assert [f for f in flags if f.code in ("D4", "D5")] == []
    assert "D4" in record.codes_run
    assert "D5" in record.codes_run


# --- D4 ---


def test_d4_support_ordered_no_worksheet_flagged():
    data = drop_worksheets(set_support(clean_dict(), True))
    flags = flags_for(data, "D4")
    assert len(flags) == 1
    assert flags[0].document == DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET
    assert flags[0].field is None
    assert flags[0].evidence == (
        "Child support is ordered, but no Child Support Obligation Worksheet is in the "
        "packet. Child Support Guideline 3B requires the worksheet when the court is "
        "asked to order support."
    )


def test_d4_support_not_ordered_no_worksheet_not_applicable():
    data = drop_worksheets(set_support(clean_dict(), False))
    flags, record = scan(data)
    assert [f for f in flags if f.code == "D4"] == []
    assert "D4" in record.not_applicable
    assert "D4" not in record.codes_run


def test_d4_support_not_ordered_worksheet_present_not_applicable():
    _, record = scan(set_support(clean_dict(), False))
    assert "D4" in record.not_applicable


def test_d4_two_worksheets_clean():
    data = set_worksheets(clean_dict(), [[], []])
    flags, record = scan(data)
    assert [f for f in flags if f.code == "D4"] == []
    assert "D4" in record.codes_run


# --- D5 ---

W = "The Child Support Obligation Worksheet is not signed by "


def test_d5_petitioner_only_flagged():
    data = set_worksheets(clean_dict(), [[("petitioner", True), ("respondent", False)]])
    flags = flags_for(data, "D5")
    assert len(flags) == 1
    assert flags[0].document == DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET
    assert flags[0].field == "signatures"
    assert flags[0].evidence == W + "the respondent."


def test_d5_respondent_only_flagged():
    data = set_worksheets(clean_dict(), [[("petitioner", False), ("respondent", True)]])
    assert flags_for(data, "D5")[0].evidence == W + "the petitioner."


def test_d5_both_unsigned_names_either_party():
    data = set_worksheets(clean_dict(), [[("petitioner", False), ("respondent", False)]])
    assert flags_for(data, "D5")[0].evidence == W + "either party."


def test_d5_empty_signatures_flagged():
    assert flags_for(set_worksheets(clean_dict(), [[]]), "D5")[0].evidence == W + "either party."


def test_d5_split_copies_flagged_once():
    data = set_worksheets(
        clean_dict(),
        [
            [("petitioner", True), ("respondent", False)],
            [("petitioner", False), ("respondent", True)],
        ],
    )
    flags = flags_for(data, "D5")
    assert len(flags) == 1
    assert flags[0].evidence == (
        "No single Child Support Obligation Worksheet is signed by both the "
        "petitioner and the respondent."
    )


def test_d5_two_copies_one_fully_signed_clean():
    data = set_worksheets(
        clean_dict(),
        [
            [("petitioner", True), ("respondent", False)],
            [("petitioner", True), ("respondent", True)],
        ],
    )
    flags, record = scan(data)
    assert [f for f in flags if f.code == "D5"] == []
    assert "D5" in record.codes_run


def test_d5_no_worksheet_not_applicable_and_d4_flags():
    data = drop_worksheets(set_support(clean_dict(), True))
    flags, record = scan(data)
    assert "D5" in record.not_applicable
    assert [f.code for f in flags if f.code in ("D4", "D5")] == ["D4"]


def test_d5_support_not_ordered_unsigned_worksheet_not_applicable():
    data = set_worksheets(set_support(clean_dict(), False), [[("petitioner", False)]])
    flags, record = scan(data)
    assert [f for f in flags if f.code == "D5"] == []
    assert "D5" in record.not_applicable


def test_d5_returns_not_applicable_sentinel():
    data = drop_worksheets(clean_dict())
    assert d5.check_d5(Packet.model_validate(data)) is NOT_APPLICABLE


# --- precedence ---


def test_d5_supersedes_c5_on_the_worksheet():
    registry = dict(REGISTRY)

    @rule("C5", registry=registry)
    def dummy_c5(packet: Packet) -> list[Flag]:
        return [
            Flag(
                code="C5",
                document=DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET,
                field=None,
                evidence="dummy",
                rules_version=RULES_VERSION,
            )
        ]

    data = set_worksheets(clean_dict(), [[("petitioner", True), ("respondent", False)]])
    flags, _ = scan(data, registry=registry)
    by_code = {f.code: f for f in flags}
    assert by_code["D5"].superseded_by is None
    assert by_code["C5"].superseded_by == "D5"


# --- wiring ---


def test_run_prescan_without_registry_loads_d4_d5():
    _, record = run_prescan(Packet.model_validate(clean_dict()), load_taxonomy())
    assert "D4" in record.codes_run
    assert "D5" in record.codes_run


def test_load_rules_registers_d4_d5():
    assert {"D4", "D5"} <= set(load_rules())


def test_fresh_process_run_prescan_loads_d4_d5():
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
    codes = out.stdout.strip().split(",")
    assert "D4" in codes and "D5" in codes
