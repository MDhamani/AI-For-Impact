"""Hash a set of packets so the eval run can prove it scored the frozen benchmark (ADR 0009).

Safe to share with the rules author: it reads packets, never labels or variants.
"""

import hashlib
import json
from collections.abc import Iterable
from pathlib import Path

from courtside.packet import Packet, load_packet


def canonical_bytes(packet: Packet) -> bytes:
    # hash the parsed model, not the file, so whitespace or key order on disk can't change it
    data = packet.model_dump(mode="json")
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def packet_set_sha256(packets: Iterable[Packet]) -> str:
    """SHA-256 over every packet in packet_id order, one canonical JSON line each."""
    digest = hashlib.sha256()
    for packet in sorted(packets, key=lambda p: p.packet_id):
        digest.update(canonical_bytes(packet))
        digest.update(b"\n")
    return digest.hexdigest()


def load_packet_dir(directory: Path) -> list[Packet]:
    """Load every *.json packet in a directory."""
    return [load_packet(path) for path in sorted(directory.glob("*.json"))]
