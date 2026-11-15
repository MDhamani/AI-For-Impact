"""Tests for the benchmark models and hashes (benchmark contract v0.1)."""

import copy
import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from courtside.benchmark import (
    BenchmarkLabels,
    Manifest,
    check_labels_against_taxonomy,
    hash_file,
    hash_packet_set,
    load_labels,
    load_manifest,
)
from courtside.taxonomy import load_taxonomy

BENCH = Path(__file__).parent / "fixtures" / "bench"
HEX = "a" * 64


def labels_dict() -> dict:
    return json.loads((BENCH / "labels-example.json").read_text(encoding="utf-8"))


def manifest_dict() -> dict:
    return json.loads((BENCH / "manifest-example.json").read_text(encoding="utf-8"))


# --- hashes ---


def make_dir(tmp_path: Path) -> Path:
    d = tmp_path / "packets"
    d.mkdir()
    (d / "b.json").write_text('{"x": 1}', encoding="utf-8")
    (d / "a.json").write_text('{"y": 2}', encoding="utf-8")
    (d / "notes.txt").write_text("ignored", encoding="utf-8")
    return d


def test_hash_file_is_sha256_of_raw_bytes(tmp_path):
    p = tmp_path / "f.json"
    p.write_bytes(b'{"a": 1}\n')
    assert hash_file(p) == hashlib.sha256(b'{"a": 1}\n').hexdigest()


def test_packet_set_hash_matches_contract(tmp_path):
    d = make_dir(tmp_path)
    outer = hashlib.sha256()
    for name, body in (("a.json", b'{"y": 2}'), ("b.json", b'{"x": 1}')):
        outer.update(f"{name}\n{hashlib.sha256(body).hexdigest()}\n".encode())
    assert hash_packet_set(d) == outer.hexdigest()


def test_packet_set_hash_is_stable_and_ignores_non_json(tmp_path):
    d = make_dir(tmp_path)
    first = hash_packet_set(d)
    (d / "notes.txt").write_text("changed", encoding="utf-8")
    assert hash_packet_set(d) == first


def test_packet_set_hash_ignores_creation_order(tmp_path):
    d1 = make_dir(tmp_path)
    d2 = tmp_path / "other"
    d2.mkdir()
    (d2 / "a.json").write_text('{"y": 2}', encoding="utf-8")
    (d2 / "b.json").write_text('{"x": 1}', encoding="utf-8")
    assert hash_packet_set(d1) == hash_packet_set(d2)


def test_reformatting_a_packet_changes_the_hash(tmp_path):
    d = make_dir(tmp_path)
    before = hash_packet_set(d)
    (d / "a.json").write_text('{\n  "y": 2\n}', encoding="utf-8")
    assert hash_packet_set(d) != before


def test_renaming_a_packet_changes_the_hash(tmp_path):
    d = make_dir(tmp_path)
    before = hash_packet_set(d)
    (d / "a.json").rename(d / "c.json")
    assert hash_packet_set(d) != before


# --- models ---


def test_example_labels_and_manifest_load():
    labels = load_labels(BENCH / "labels-example.json")
    assert [p.packet_id for p in labels.packets] == ["bm-0001", "bm-0002"]
    assert load_manifest(BENCH / "manifest-example.json").packet_count == 2


def test_variant_is_optional():
    labels = BenchmarkLabels.model_validate(labels_dict())
    assert labels.packets[0].planted[0].variant is None


def test_duplicate_code_in_a_packet_rejected():
    d = labels_dict()
    d["packets"][0]["planted"].append(copy.deepcopy(d["packets"][0]["planted"][0]))
    with pytest.raises(ValidationError, match="more than once"):
        BenchmarkLabels.model_validate(d)


def test_duplicate_packet_id_rejected():
    d = labels_dict()
    d["packets"][1]["packet_id"] = "bm-0001"
    with pytest.raises(ValidationError, match="Duplicate packet IDs"):
        BenchmarkLabels.model_validate(d)


@pytest.mark.parametrize("bad", ["bm 0001", "d4/x", "", "bm.0001"])
def test_bad_packet_id_rejected(bad):
    d = labels_dict()
    d["packets"][0]["packet_id"] = bad
    with pytest.raises(ValidationError):
        BenchmarkLabels.model_validate(d)


def test_bad_semver_rejected():
    d = labels_dict()
    d["benchmark_version"] = "0.1"
    with pytest.raises(ValidationError):
        BenchmarkLabels.model_validate(d)


def test_extra_key_rejected():
    d = labels_dict()
    d["packets"][0]["planted"][0]["note"] = "x"
    with pytest.raises(ValidationError):
        BenchmarkLabels.model_validate(d)


@pytest.mark.parametrize("bad", ["A" * 64, "a" * 63, "g" * 64, ""])
def test_bad_hex_rejected(bad):
    for key in ("packets_sha256", "labels_sha256"):
        d = manifest_dict()
        d[key] = bad
        with pytest.raises(ValidationError):
            Manifest.model_validate(d)


# --- taxonomy check ---


def test_example_labels_fit_taxonomy():
    check_labels_against_taxonomy(load_labels(BENCH / "labels-example.json"), load_taxonomy())


def test_unknown_code_rejected():
    d = labels_dict()
    d["packets"][0]["planted"][0]["code"] = "Z99"
    with pytest.raises(ValueError, match="Z99: not in taxonomy"):
        check_labels_against_taxonomy(BenchmarkLabels.model_validate(d), load_taxonomy())


def test_tier_a_code_rejected():
    # a tier A code is active but the pre-scan may not raise it
    tax = load_taxonomy()
    tier_a = next(c.code for c in tax.codes if c.tier.value == "A")
    d = labels_dict()
    d["packets"][0]["planted"][0]["code"] = tier_a
    with pytest.raises(ValueError, match="may not raise"):
        check_labels_against_taxonomy(BenchmarkLabels.model_validate(d), tax)


def test_non_active_code_rejected():
    tax = load_taxonomy()
    tax.codes[0].status = type(tax.codes[0].status)("provisional")
    d = labels_dict()
    d["packets"][0]["planted"][0]["code"] = tax.codes[0].code
    with pytest.raises(ValueError, match="not active"):
        check_labels_against_taxonomy(BenchmarkLabels.model_validate(d), tax)


# --- byte order ---


def test_packet_set_hash_uses_byte_order_of_names(tmp_path):
    d = tmp_path / "packets"
    d.mkdir()
    bodies = {}
    for name in ("a.json", "a-b.json", "B.json", "a_b.json"):
        bodies[name] = name.encode()
        (d / name).write_bytes(bodies[name])
    # bytes: 'B' < 'a'; then 'a-' (0x2d) < 'a.' (0x2e) < 'a_' (0x5f)
    order = ["B.json", "a-b.json", "a.json", "a_b.json"]
    outer = hashlib.sha256()
    for name in order:
        outer.update(f"{name}\n{hashlib.sha256(bodies[name]).hexdigest()}\n".encode())
    assert hash_packet_set(d) == outer.hexdigest()
