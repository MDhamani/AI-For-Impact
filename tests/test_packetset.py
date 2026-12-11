"""Tests for packet-set hashing (packetset.py, ADR 0009).

The eval run relies on this hash to prove it scored the frozen benchmark, so it must
ignore on-disk formatting but change on any content edit.
"""

import json
from pathlib import Path

from courtside.packet import Packet
from courtside.packetset import canonical_bytes, load_packet_dir, packet_set_sha256

FIXTURE = Path(__file__).parent / "fixtures" / "sample-clean.json"


def clean() -> Packet:
    return Packet.model_validate_json(FIXTURE.read_text(encoding="utf-8"))


def with_id(packet: Packet, packet_id: str) -> Packet:
    return packet.model_copy(update={"packet_id": packet_id})


def test_canonical_bytes_ignore_key_order_and_whitespace():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    reordered = json.dumps(dict(reversed(list(data.items()))), indent=4)
    assert canonical_bytes(Packet.model_validate_json(reordered)) == canonical_bytes(clean())


def test_canonical_bytes_are_compact_sorted_json():
    raw = canonical_bytes(clean())
    assert b"\n" not in raw and b": " not in raw
    parsed = json.loads(raw)
    assert list(parsed) == sorted(parsed)


def test_canonical_bytes_keep_non_ascii_as_utf8():
    packet = clean()
    packet.documents[0].caption.petitioner = "José Peña"
    raw = canonical_bytes(packet)
    assert "José Peña".encode("utf-8") in raw


def test_hash_of_empty_set_is_sha256_of_nothing():
    assert packet_set_sha256([]) == (
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )


def test_hash_ignores_input_order():
    a, b = with_id(clean(), "A-1"), with_id(clean(), "B-2")
    assert packet_set_sha256([a, b]) == packet_set_sha256([b, a])


def test_hash_changes_on_one_field_edit():
    a, b = with_id(clean(), "A-1"), with_id(clean(), "B-2")
    before = packet_set_sha256([a, b])
    b.documents[0].caption.case_number += "9"
    assert packet_set_sha256([a, b]) != before


def test_hash_changes_when_a_packet_is_dropped_or_added():
    a, b = with_id(clean(), "A-1"), with_id(clean(), "B-2")
    pair = packet_set_sha256([a, b])
    assert packet_set_sha256([a]) != pair
    assert packet_set_sha256([a, b, with_id(clean(), "C-3")]) != pair


def test_hash_separates_packets():
    # the newline between packets keeps one big packet from hashing like two small ones
    a = with_id(clean(), "A-1")
    assert packet_set_sha256([a, a]) != packet_set_sha256([a])


def test_load_packet_dir_reads_only_json_sorted(tmp_path):
    for pid in ("B-2", "A-1"):
        (tmp_path / f"{pid}.json").write_text(
            with_id(clean(), pid).model_dump_json(), encoding="utf-8"
        )
    (tmp_path / "notes.txt").write_text("not a packet", encoding="utf-8")
    loaded = load_packet_dir(tmp_path)
    assert [p.packet_id for p in loaded] == ["A-1", "B-2"]


def test_load_packet_dir_empty(tmp_path):
    assert load_packet_dir(tmp_path) == []


def test_round_trip_through_disk_keeps_hash(tmp_path):
    packets = [with_id(clean(), pid) for pid in ("A-1", "B-2", "C-3")]
    for p in packets:
        # pretty-printed on disk; the hash must not care
        (tmp_path / f"{p.packet_id}.json").write_text(p.model_dump_json(indent=2), encoding="utf-8")
    assert packet_set_sha256(load_packet_dir(tmp_path)) == packet_set_sha256(packets)
