"""Tests for the rule engine (ADR 0012): registry, eligibility, precedence, run record."""

import subprocess
from pathlib import Path

import pytest

from courtside import prescan
from courtside.packet import DocType, Packet
from courtside.prescan import (
    NOT_APPLICABLE,
    RULES_VERSION,
    Flag,
    RunRecord,
    commit_sha,
    rule,
    run_prescan,
)
from courtside.taxonomy import Method, Taxonomy

FIXTURE = Path(__file__).parent / "fixtures" / "sample-clean.json"


def make_code(code, tier="D", method="rule", may_raise=True, precedence=None) -> dict:
    return {
        "code": code,
        "tier": tier,
        "outcome": "test outcome",
        "title": f"title {code}",
        "defect": "test defect",
        "sources": [
            {"instrument": "TR 1", "pinpoint": None, "url": None, "verified": True}
        ],
        "method": method,
        "status": "active",
        "critical": False,
        "prescan_may_raise": may_raise,
        "open_question": None,
        "comment_template": "test",
        "precedence": precedence,
    }


def make_taxonomy(*codes: dict) -> Taxonomy:
    return Taxonomy.model_validate({"taxonomy_version": "9.9.9", "codes": list(codes)})


@pytest.fixture
def packet() -> Packet:
    return Packet.model_validate_json(FIXTURE.read_text(encoding="utf-8"))


def flag(code, document=DocType.PETITION, field="f") -> Flag:
    return Flag(
        code=code,
        document=document,
        field=field,
        evidence="because",
        rules_version=RULES_VERSION,
    )


def test_tier_a_rule_is_never_called(packet):
    tax = make_taxonomy(make_code("A1", tier="A", method="manual", may_raise=False))

    def boom(p):
        raise AssertionError("tier A rule must not run")

    flags, record = run_prescan(packet, tax, registry={"A1": boom})
    assert flags == []
    assert record.codes_run == []


def test_only_eligible_codes_run(packet):
    tax = make_taxonomy(
        make_code("D1"),
        make_code("D2"),
        make_code("D7", method="hybrid"),
        make_code("D9", method="llm"),
        make_code("C3", tier="C", method="manual", may_raise=False),
    )
    rules = {
        "D1": lambda p: [],
        "D7": lambda p: [],
        "D9": lambda p: [],  # llm method: registered but not eligible
    }
    _, record = run_prescan(packet, tax, registry=rules)
    assert record.codes_run == ["D1", "D7"]
    assert record.skipped_unregistered == ["D2"]
    assert record.not_applicable == []


def test_not_applicable_is_recorded_without_flags(packet):
    tax = make_taxonomy(make_code("D5"))
    flags, record = run_prescan(packet, tax, registry={"D5": lambda p: NOT_APPLICABLE})
    assert flags == []
    assert record.not_applicable == ["D5"]
    assert "D5" not in record.codes_run


def test_precedence_same_document(packet):
    tax = make_taxonomy(make_code("C5", tier="C", precedence=2), make_code("D2", precedence=1))
    rules = {"C5": lambda p: [flag("C5")], "D2": lambda p: [flag("D2")]}
    flags, _ = run_prescan(packet, tax, registry=rules)
    by_code = {f.code: f for f in flags}
    assert by_code["C5"].superseded_by == "D2"
    assert by_code["D2"].superseded_by is None
    assert len(flags) == 2  # nothing deleted


def test_document_none_flags_never_supersede_or_get_superseded(packet):
    tax = make_taxonomy(make_code("C5", tier="C", precedence=2), make_code("D2", precedence=1))
    registry = {
        "C5": lambda p: [flag("C5", document=None)],
        "D2": lambda p: [flag("D2", document=None)],
    }
    flags, _ = run_prescan(packet, tax, registry=registry)
    assert all(f.superseded_by is None for f in flags)


def test_document_none_does_not_affect_real_document_group(packet):
    tax = make_taxonomy(make_code("C5", tier="C", precedence=2), make_code("D2", precedence=1))
    registry = {
        "C5": lambda p: [flag("C5", document=DocType.PETITION), flag("C5", document=None)],
        "D2": lambda p: [flag("D2", document=DocType.PETITION)],
    }
    flags, _ = run_prescan(packet, tax, registry=registry)
    got = {(f.code, f.document): f.superseded_by for f in flags}
    assert got[("C5", DocType.PETITION)] == "D2"
    assert got[("C5", None)] is None


def test_precedence_three_way_lowest_number_then_alphabetical(packet):
    tax = make_taxonomy(
        make_code("C5", tier="C", precedence=2),
        make_code("D2", precedence=1),
        make_code("D5", precedence=1),
    )
    registry = {c: (lambda p, c=c: [flag(c)]) for c in ("C5", "D2", "D5")}
    flags, _ = run_prescan(packet, tax, registry=registry)
    by_code = {f.code: f for f in flags}
    assert by_code["C5"].superseded_by == "D2"  # alphabetically lowest of the precedence-1 codes
    assert by_code["D2"].superseded_by is None
    assert by_code["D5"].superseded_by is None


def test_precedence_tie_marks_nothing(packet):
    tax = make_taxonomy(make_code("D2", precedence=1), make_code("D5", precedence=1))
    registry = {"D2": lambda p: [flag("D2")], "D5": lambda p: [flag("D5")]}
    flags, _ = run_prescan(packet, tax, registry=registry)
    assert all(f.superseded_by is None for f in flags)


def test_null_precedence_flag_on_same_document_untouched(packet):
    tax = make_taxonomy(
        make_code("C5", tier="C", precedence=2),
        make_code("D2", precedence=1),
        make_code("D4"),
    )
    registry = {c: (lambda p, c=c: [flag(c)]) for c in ("C5", "D2", "D4")}
    flags, _ = run_prescan(packet, tax, registry=registry)
    by_code = {f.code: f for f in flags}
    assert by_code["D4"].superseded_by is None
    assert by_code["C5"].superseded_by == "D2"


def test_precedence_different_documents(packet):
    tax = make_taxonomy(make_code("C5", tier="C", precedence=2), make_code("D2", precedence=1))
    rules = {
        "C5": lambda p: [flag("C5", document=DocType.PETITION)],
        "D2": lambda p: [flag("D2", document=DocType.VERIFIED_WAIVER)],
    }
    flags, _ = run_prescan(packet, tax, registry=rules)
    assert all(f.superseded_by is None for f in flags)


def test_null_precedence_never_superseded(packet):
    tax = make_taxonomy(make_code("D2", precedence=1), make_code("D4"))
    rules = {"D2": lambda p: [flag("D2")], "D4": lambda p: [flag("D4")]}
    flags, _ = run_prescan(packet, tax, registry=rules)
    assert all(f.superseded_by is None for f in flags)


def test_flags_sorted_and_carry_rules_version(packet):
    tax = make_taxonomy(make_code("D1"), make_code("D4"))
    rules = {
        "D4": lambda p: [flag("D4", field="b"), flag("D4", field="a")],
        "D1": lambda p: [flag("D1")],
    }
    flags, _ = run_prescan(packet, tax, registry=rules)
    assert [(f.code, f.field) for f in flags] == [("D1", "f"), ("D4", "a"), ("D4", "b")]
    assert all(f.rules_version == RULES_VERSION for f in flags)


def test_duplicate_registration_raises():
    registry: dict = {}
    deco = rule("D1", registry=registry)
    deco(lambda p: [])
    with pytest.raises(ValueError):
        rule("D1", registry=registry)(lambda p: [])


def test_rule_decorator_registers_in_global_registry(monkeypatch):
    isolated: dict = {}
    monkeypatch.setattr(prescan, "_RULES", isolated)
    rule("D1")(lambda p: [])
    assert "D1" in isolated


def test_default_registry_is_the_global_one(packet, monkeypatch):
    monkeypatch.setattr(prescan, "_RULES", {"D1": lambda p: [flag("D1")]})
    tax = make_taxonomy(make_code("D1"))
    flags, record = run_prescan(packet, tax)
    assert [f.code for f in flags] == ["D1"]
    assert record.codes_run == ["D1"]


def test_sort_puts_document_none_first(packet):
    tax = make_taxonomy(make_code("D1"))
    registry = {
        "D1": lambda p: [flag("D1", document=DocType.PETITION), flag("D1", document=None)]
    }
    flags, _ = run_prescan(packet, tax, registry=registry)
    assert [f.document for f in flags] == [None, DocType.PETITION]


def test_sort_works_across_doctypes_and_none(packet):
    tax = make_taxonomy(make_code("D1"))
    docs = list(DocType) + [None]
    registry = {"D1": lambda p: [flag("D1", document=d) for d in docs]}
    flags, _ = run_prescan(packet, tax, registry=registry)
    assert flags[0].document is None
    assert len(flags) == len(docs)


def test_rule_that_raises_is_recorded_and_others_still_run(packet):
    tax = make_taxonomy(make_code("D1"), make_code("D2"), make_code("D4"))

    def boom(p):
        raise ValueError("bad date")

    registry = {"D1": boom, "D2": lambda p: [flag("D2")], "D4": lambda p: NOT_APPLICABLE}
    flags, record = run_prescan(packet, tax, registry=registry)
    assert [f.code for f in flags] == ["D2"]
    assert record.errored == {"D1": "ValueError: bad date"}
    assert record.codes_run == ["D2"]
    assert record.not_applicable == ["D4"]


def test_strict_reraises(packet):
    tax = make_taxonomy(make_code("D1"))

    def boom(p):
        raise ValueError("bad date")

    with pytest.raises(ValueError):
        run_prescan(packet, tax, registry={"D1": boom}, strict=True)


def test_rule_returning_none_is_errored(packet):
    tax = make_taxonomy(make_code("D1"))
    flags, record = run_prescan(packet, tax, registry={"D1": lambda p: None})
    assert flags == []
    assert "D1" in record.errored
    assert "None" in record.errored["D1"]
    assert record.codes_run == []


def test_rule_returning_wrong_code_flag_is_errored_with_no_flags(packet):
    tax = make_taxonomy(make_code("D1"), make_code("D2"))
    registry = {"D1": lambda p: [flag("D1"), flag("D2")], "D2": lambda p: []}
    flags, record = run_prescan(packet, tax, registry=registry)
    assert flags == []
    assert "D1" in record.errored
    assert "D2" in record.errored["D1"]
    assert record.codes_run == ["D2"]


@pytest.mark.parametrize("bad", ["text", [1], (flag("D1"),), {"a": 1}])
def test_rule_returning_other_junk_is_errored(packet, bad):
    tax = make_taxonomy(make_code("D1"))
    flags, record = run_prescan(packet, tax, registry={"D1": lambda p: bad})
    assert flags == []
    assert "D1" in record.errored


def test_strict_reraises_on_invalid_return(packet):
    tax = make_taxonomy(make_code("D1"))
    with pytest.raises(Exception):
        run_prescan(packet, tax, registry={"D1": lambda p: None}, strict=True)


SHARED_FLAG = flag("C5")


def test_rule_owned_flags_are_not_mutated(packet):
    tax = make_taxonomy(make_code("C5", tier="C", precedence=2), make_code("D2", precedence=1))
    registry = {"C5": lambda p: [SHARED_FLAG], "D2": lambda p: [flag("D2")]}
    first, _ = run_prescan(packet, tax, registry=registry)
    assert {f.code: f.superseded_by for f in first}["C5"] == "D2"
    assert SHARED_FLAG.superseded_by is None
    # second run without the winner: stale mark must not leak through
    second, _ = run_prescan(packet, tax, registry={"C5": lambda p: [SHARED_FLAG]})
    assert second[0].superseded_by is None
    assert second[0] is not SHARED_FLAG


def test_tier_a_never_runs_even_if_taxonomy_says_otherwise(packet):
    base = make_taxonomy(make_code("A1", tier="A", method="manual", may_raise=False))
    forged_code = base.codes[0].model_copy(
        update={"prescan_may_raise": True, "method": Method.RULE}
    )
    forged = base.model_copy(update={"codes": [forged_code]})

    def boom(p):
        raise AssertionError("tier A rule must not run")

    flags, record = run_prescan(packet, forged, registry={"A1": boom}, strict=True)
    assert flags == []
    assert record.codes_run == [] and record.skipped_unregistered == []


@pytest.fixture(autouse=True)
def _fresh_sha_cache():
    commit_sha.cache_clear()
    yield
    commit_sha.cache_clear()


def fake_git(head="abc123\n", status=""):
    def run(cmd, **kwargs):
        out = head if "rev-parse" in cmd else status
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

    return run


def test_commit_sha_returns_something():
    sha = commit_sha()
    assert isinstance(sha, str) and sha


def test_commit_sha_clean(monkeypatch):
    monkeypatch.setattr(prescan.subprocess, "run", fake_git())
    assert commit_sha() == "abc123"


def test_commit_sha_dirty(monkeypatch):
    monkeypatch.setattr(prescan.subprocess, "run", fake_git(status=" M file.py\n"))
    assert commit_sha() == "abc123-dirty"


def test_commit_sha_falls_back_to_unknown(monkeypatch):
    def fail(*a, **k):
        raise OSError("no git")

    monkeypatch.setattr(prescan.subprocess, "run", fail)
    assert commit_sha() == "unknown"


def test_commit_sha_is_cached(monkeypatch):
    calls = []
    inner = fake_git()

    def counting(cmd, **kw):
        calls.append(cmd)
        return inner(cmd, **kw)

    monkeypatch.setattr(prescan.subprocess, "run", counting)
    commit_sha()
    n = len(calls)
    commit_sha()
    assert len(calls) == n


def test_run_record_identifies_run(packet):
    tax = make_taxonomy(make_code("D1"))
    _, record = run_prescan(packet, tax, registry={})
    assert record.taxonomy_version == "9.9.9"
    assert record.packet_id == packet.packet_id
    assert record.rules_version == RULES_VERSION
    assert record.commit_sha


@pytest.mark.parametrize("model", [Flag, RunRecord])
def test_every_field_has_a_description(model):
    for name, info in model.model_fields.items():
        assert info.description, f"{model.__name__}.{name} has no description"
