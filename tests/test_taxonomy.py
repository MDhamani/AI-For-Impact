"""Tests for the taxonomy models: one test per validation rule."""

import pytest
from pydantic import ValidationError

from courtside.taxonomy import ReasonCode, Taxonomy


def make_code(**overrides) -> dict:
    """Minimal valid code dict (tier D, active); override fields per test."""
    base = {
        "code": "D4",
        "tier": "D",
        "outcome": "return for correction",
        "title": "Example defect",
        "defect": "Something required is missing.",
        "sources": [
            {"instrument": "TR 88", "pinpoint": "(A)(2)", "url": None, "verified": True}
        ],
        "method": "rule",
        "status": "active",
        "critical": False,
        "prescan_may_raise": True,
        "open_question": None,
        "comment_template": "Please fix {thing}.",
        "precedence": None,
    }
    return {**base, **overrides}


def make_taxonomy(codes=None, **overrides) -> dict:
    base = {"taxonomy_version": "0.1.0", "codes": codes or [make_code()]}
    return {**base, **overrides}


def test_valid_code_and_taxonomy_pass():
    tax = Taxonomy.model_validate(make_taxonomy())
    assert tax.codes[0].code == "D4"
    assert tax.codes[0].tier == "D"  # StrEnum compares equal to plain str


def test_code_with_no_sources_is_rejected():
    with pytest.raises(ValidationError, match="at least one source"):
        ReasonCode.model_validate(make_code(sources=[]))


@pytest.mark.parametrize("method", ["rule", "llm", "hybrid"])
def test_tier_a_must_be_manual(method):
    with pytest.raises(ValidationError, match="manual"):
        ReasonCode.model_validate(
            make_code(tier="A", method=method, prescan_may_raise=False)
        )


def test_tier_a_cannot_be_raised_by_prescan():
    with pytest.raises(ValidationError, match="prescan_may_raise"):
        ReasonCode.model_validate(
            make_code(tier="A", method="manual", prescan_may_raise=True)
        )


def test_valid_tier_a_passes():
    ReasonCode.model_validate(
        make_code(tier="A", method="manual", prescan_may_raise=False)
    )


@pytest.mark.parametrize("status", ["provisional", "advisory", "retired"])
def test_critical_requires_active_status(status):
    # advisory status needs advisory tier too, so only the critical rule fires
    tier = "advisory" if status == "advisory" else "D"
    with pytest.raises(ValidationError, match="critical"):
        ReasonCode.model_validate(make_code(critical=True, status=status, tier=tier))


def test_critical_defaults_to_false():
    data = make_code()
    del data["critical"]
    assert ReasonCode.model_validate(data).critical is False


def test_valid_advisory_code_passes():
    ReasonCode.model_validate(make_code(tier="advisory", status="advisory"))


@pytest.mark.parametrize(
    "field, value", [("tier", "E"), ("method", "magic"), ("status", "draft")]
)
def test_invalid_enum_values_are_rejected(field, value):
    with pytest.raises(ValidationError, match=field):
        ReasonCode.model_validate(make_code(**{field: value}))


def test_advisory_tier_requires_advisory_status():
    with pytest.raises(ValidationError, match="advisory"):
        ReasonCode.model_validate(make_code(tier="advisory", status="active"))


def test_advisory_status_requires_advisory_tier():
    with pytest.raises(ValidationError, match="advisory"):
        ReasonCode.model_validate(make_code(tier="D", status="advisory"))


def test_duplicate_code_ids_are_rejected():
    codes = [make_code(), make_code(title="Another")]
    with pytest.raises(ValidationError, match="Duplicate"):
        Taxonomy.model_validate(make_taxonomy(codes=codes))


@pytest.mark.parametrize("version", ["1.0", "v0.1.0", "0.1.0-beta", "a.b.c", "", "0.1.0\n"])
def test_non_semver_version_is_rejected(version):
    with pytest.raises(ValidationError, match="(?s)taxonomy_version.*should match pattern"):
        Taxonomy.model_validate(make_taxonomy(taxonomy_version=version))


def test_extra_fields_are_rejected():
    with pytest.raises(ValidationError, match="typo_field"):
        ReasonCode.model_validate(make_code(typo_field="oops"))
