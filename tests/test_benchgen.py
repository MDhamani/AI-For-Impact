"""Tests for the benchmark generator: counts, reproducibility and label truth.

The oracle below is a label check, not the pre-scan: it knows how the generator writes
packets, which the real rules must not.
"""

import json
from collections import Counter

import pytest

from courtside.benchgen import generate
from courtside.benchgen.__main__ import write
from courtside.benchgen.build import CLEAN_MIN_GAP
from courtside.benchgen.variants import MVP_CODES
from courtside.packet import DocType, Packet
from courtside.packetset import load_packet_dir, packet_set_sha256
from courtside.benchmark import hash_file, hash_packet_set, load_labels
from courtside.eval import load_benchmark
from courtside.taxonomy import load_taxonomy

SEED = 20261113


@pytest.fixture(scope="module")
def bench():
    return generate(SEED)


def docs(packet: Packet, doc_type: DocType):
    return [d for d in packet.documents if d.type == doc_type]


def both_signed(document) -> bool:
    signed = {s.party.value for s in document.signatures if s.signed}
    return signed == {"petitioner", "respondent"}


def oracle(packet: Packet) -> set[str]:
    """Which MVP codes truly apply, read straight off the packet."""
    found = set()
    meta = packet.metadata
    if (meta.packet_filed - meta.petition_filed).days < 60:
        found.add("D1")
    waivers = docs(packet, DocType.VERIFIED_WAIVER)
    if not waivers or not all(both_signed(w) for w in waivers):
        found.add("D2")
    csows = docs(packet, DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET)
    if meta.support_ordered and not csows:
        found.add("D4")
    if csows and not all(both_signed(c) for c in csows):
        found.add("D5")
    if len({d.caption.model_dump_json() for d in packet.documents}) > 1:
        found.add("D7")
    text = " ".join(d.text or "" for d in packet.documents).lower()
    if "judgment" in text and not docs(packet, DocType.NOTICE_OF_JUDGMENT):
        found.add("D13")
    return found


# --- counts (ADR 0009) ---


def test_total_is_260(bench):
    assert len(bench.packets) == 260


def test_set_sizes(bench):
    assert Counter(l.set for l in bench.labels) == {"single": 180, "clean": 60, "multi": 20}


def test_30_single_instances_per_code_10_held_out(bench):
    singles = [l.defects[0] for l in bench.labels if l.set == "single"]
    assert all(len(l.defects) == 1 for l in bench.labels if l.set == "single")
    for code in MVP_CODES:
        mine = [d for d in singles if d.code == code]
        assert len(mine) == 30
        assert sum(d.held_out for d in mine) == 10


def test_multi_packets_have_2_or_3_distinct_codes(bench):
    for label in (l for l in bench.labels if l.set == "multi"):
        codes = [d.code for d in label.defects]
        assert 2 <= len(codes) <= 3
        assert len(set(codes)) == len(codes)


def test_every_variant_is_used(bench):
    from courtside.benchgen.variants import VARIANTS

    used = {(d.code, d.variant) for l in bench.labels for d in l.defects}
    for code, variants in VARIANTS.items():
        for v in variants:
            assert (code, v.name) in used


# --- labels match the packets ---


def test_labels_match_oracle(bench):
    for packet, label in zip(bench.packets, bench.labels, strict=True):
        assert packet.packet_id == label.packet_id
        assert oracle(packet) == {d.code for d in label.defects}, label


def test_clean_packets_never_hit_day_60(bench):
    # day 60 is arguable (the ILH waiver says "more than sixty"), so it's never generated
    for packet in bench.packets:
        gap = (packet.metadata.packet_filed - packet.metadata.petition_filed).days
        assert gap != 60
        assert gap < 60 or gap >= CLEAN_MIN_GAP


def test_clean_packets_have_no_judgment_without_notice(bench):
    for packet, label in zip(bench.packets, bench.labels):
        if label.set == "clean":
            assert oracle(packet) == set()


def test_ids_are_unique_and_opaque(bench):
    ids = [p.packet_id for p in bench.packets]
    assert len(set(ids)) == len(ids)
    assert all(i.startswith("bm-") and len(i) == 11 for i in ids)


# --- reproducibility ---


def test_same_seed_same_hash(bench):
    assert packet_set_sha256(generate(SEED).packets) == packet_set_sha256(bench.packets)


def test_other_seed_other_hash(bench):
    assert packet_set_sha256(generate(SEED + 1).packets) != packet_set_sha256(bench.packets)


def test_hash_ignores_file_order(bench):
    assert packet_set_sha256(reversed(bench.packets)) == packet_set_sha256(bench.packets)


# --- output on disk ---


def test_write_round_trips_and_manifest_has_no_labels(bench, tmp_path):
    manifest = write(bench, tmp_path)
    packets = tmp_path / "v0.1" / "packets"
    # same packets as in memory, and the contract hashes match the files
    assert packet_set_sha256(load_packet_dir(packets)) == packet_set_sha256(bench.packets)
    assert manifest.packets_sha256 == hash_packet_set(packets)
    assert manifest.labels_sha256 == hash_file(tmp_path / "v0.1" / "labels.json")
    assert manifest.packet_count == 260
    assert manifest.counts.model_dump() == {"clean": 60, "single_defect": 180, "multi_defect": 20}
    # per_code counts multi-defect instances too, so every code has at least its 30 singles
    assert set(manifest.per_code) == set(MVP_CODES) and min(manifest.per_code.values()) >= 30

    text = (tmp_path / "manifest.json").read_text(encoding="utf-8")
    for leak in ("variant", "held_out", "bm-"):
        assert leak not in text

    labels = load_labels(tmp_path / "v0.1" / "labels.json")
    assert len(labels.packets) == 260


def test_written_benchmark_loads_in_the_scorer(bench, tmp_path):
    # the end-to-end contract check: the scorer's own loader accepts what the generator wrote
    write(bench, tmp_path)
    manifest, labels, packets = load_benchmark(tmp_path, load_taxonomy())
    assert len(packets) == manifest.packet_count == len(labels.packets)


def test_write_refuses_a_non_empty_dir(bench, tmp_path):
    write(bench, tmp_path)
    with pytest.raises(SystemExit):
        write(bench, tmp_path)


def test_write_refuses_an_existing_manifest_with_no_packets(bench, tmp_path):
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        write(bench, tmp_path)
    assert (tmp_path / "manifest.json").read_text(encoding="utf-8") == "{}"
