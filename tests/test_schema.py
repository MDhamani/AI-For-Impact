"""Tests for the exported JSON Schema: it must match the models."""

import json

from courtside.taxonomy import SCHEMA_PATH, SEMVER_PATTERN, build_schema


def test_committed_schema_matches_models():
    committed = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert committed == build_schema(), (
        "Schema is stale. Run `uv run python -m courtside.taxonomy`."
    )


def test_schema_declares_dialect():
    assert build_schema()["$schema"] == "https://json-schema.org/draft/2020-12/schema"


def test_top_level_description_names_the_python_loader():
    desc = build_schema()["description"]
    assert "enforced by the Python loader" in desc


def test_key_fields_have_descriptions():
    props = build_schema()["$defs"]["ReasonCode"]["properties"]
    for name in ("critical", "prescan_may_raise"):
        assert props[name].get("description"), f"{name} has no description"


def test_taxonomy_version_pattern_is_in_schema():
    props = build_schema()["properties"]
    assert props["taxonomy_version"]["pattern"] == SEMVER_PATTERN


def test_semver_is_not_listed_as_python_only():
    assert "SemVer" not in build_schema()["description"]


def test_every_property_has_a_description():
    schema = build_schema()
    objects = {"root": schema, **schema["$defs"]}
    for where, obj in objects.items():
        for name, prop in obj.get("properties", {}).items():
            assert prop.get("description"), f"{where}.{name} has no description"
