"""Benchmark handoff models and hashes (benchmark contract v0.1, ADR 0009).

The generator owner and the scorer both use these, so the hash definition lives in one place.
"""

import hashlib
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Self

from pydantic import Field, model_validator

from courtside._base import Strict
from courtside.packet import DocType
from courtside.taxonomy import SEMVER_PATTERN, Status, Taxonomy

PACKET_ID_PATTERN = r"^[A-Za-z0-9_-]+$"
SHA256_PATTERN = r"^[0-9a-f]{64}$"


class PlantedDefect(Strict):
    code: str = Field(description="Reason code that was planted, e.g. 'D4'.")
    document: DocType | None = Field(
        description="Document the defect sits in. Null if it is packet-level."
    )
    held_out: bool = Field(
        description="True for a held-out variant, so recall can be reported for them apart."
    )
    variant: str | None = Field(
        default=None,
        description="Free string for the generator owner's bookkeeping. The scorer ignores it.",
    )


class PacketLabel(Strict):
    packet_id: str = Field(
        pattern=PACKET_ID_PATTERN,
        description="ID of the packet; also its file name without '.json'.",
    )
    planted: list[PlantedDefect] = Field(
        description="Defects planted in the packet. Empty for a clean packet."
    )

    @model_validator(mode="after")
    def _one_per_code(self) -> Self:
        counts = Counter(p.code for p in self.planted)
        dupes = sorted(c for c, n in counts.items() if n > 1)
        if dupes:
            raise ValueError(f"Code planted more than once in {self.packet_id}: {', '.join(dupes)}")
        return self


class BenchmarkLabels(Strict):
    benchmark_version: str = Field(
        pattern=SEMVER_PATTERN, description="Benchmark version as MAJOR.MINOR.PATCH."
    )
    taxonomy_version: str = Field(
        pattern=SEMVER_PATTERN, description="Taxonomy version the labels were written against."
    )
    packets: list[PacketLabel] = Field(
        description="One entry per packet file. Packet IDs must be unique."
    )

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        counts = Counter(p.packet_id for p in self.packets)
        dupes = sorted(i for i, n in counts.items() if n > 1)
        if dupes:
            raise ValueError(f"Duplicate packet IDs: {', '.join(dupes)}")
        return self


class Counts(Strict):
    clean: int = Field(ge=0, description="Packets with no planted defect.")
    single_defect: int = Field(ge=0, description="Packets with exactly one planted defect.")
    multi_defect: int = Field(ge=0, description="Packets with two or more planted defects.")


class Manifest(Strict):
    benchmark_version: str = Field(
        pattern=SEMVER_PATTERN, description="Benchmark version as MAJOR.MINOR.PATCH."
    )
    taxonomy_version: str = Field(
        pattern=SEMVER_PATTERN, description="Taxonomy version the benchmark was built for."
    )
    seed: int = Field(description="Random seed the generator used.")
    generator_commit: str = Field(description="Full git SHA of the generator on benchmark-gen.")
    created: date = Field(description="Date the manifest was written.")
    packet_count: int = Field(ge=0, description="Number of packet files in the set.")
    counts: Counts = Field(description="Packets by number of planted defects.")
    per_code: dict[str, int] = Field(
        description="Planted instances per code, including those inside multi-defect packets."
    )
    packets_sha256: str = Field(
        pattern=SHA256_PATTERN, description="hash_packet_set of the packets directory."
    )
    labels_sha256: str = Field(
        pattern=SHA256_PATTERN, description="hash_file of labels.json."
    )


def hash_file(path: Path) -> str:
    """SHA-256 hex of a file's raw bytes. No re-serialization."""
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def hash_packet_set(directory: Path) -> str:
    """SHA-256 over '<name>\\n<file hash>\\n' for each *.json, sorted by file name (byte order)."""
    outer = hashlib.sha256()
    # sort on the encoded name so the order is bytes, not locale or filesystem order
    for path in sorted(directory.glob("*.json"), key=lambda p: p.name.encode("utf-8")):
        outer.update(f"{path.name}\n{hash_file(path)}\n".encode("utf-8"))
    return outer.hexdigest()


def load_labels(path: Path) -> BenchmarkLabels:
    """Read and validate a labels file."""
    return BenchmarkLabels.model_validate_json(path.read_text(encoding="utf-8"))


def load_manifest(path: Path) -> Manifest:
    """Read and validate a manifest file."""
    return Manifest.model_validate_json(path.read_text(encoding="utf-8"))


def check_codes_against_taxonomy(codes: set[str] | list[str], taxonomy: Taxonomy) -> None:
    """Raise ValueError if a code is unknown, not active or not allowed for the pre-scan."""
    by_code = {c.code: c for c in taxonomy.codes}
    problems: set[str] = set()
    for name in codes:
        code = by_code.get(name)
        if code is None:
            problems.add(f"{name}: not in taxonomy {taxonomy.taxonomy_version}")
        elif code.status != Status.ACTIVE:
            problems.add(f"{name}: status is {code.status.value}, not active")
        elif not code.prescan_may_raise:
            problems.add(f"{name}: the pre-scan may not raise this code")
    if problems:
        raise ValueError("Codes do not fit the taxonomy: " + "; ".join(sorted(problems)))


def check_labels_against_taxonomy(labels: BenchmarkLabels, taxonomy: Taxonomy) -> None:
    """Raise ValueError if a planted code is unknown, not active or not allowed for the pre-scan.

    Kept out of the model so the model needs no taxonomy.
    """
    check_codes_against_taxonomy({p.code for l in labels.packets for p in l.planted}, taxonomy)
