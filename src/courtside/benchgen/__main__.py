"""Write the benchmark to disk in the handoff-contract layout (benchmark contract v0.1 §2–§5).

    uv run python -m courtside.benchgen --seed 20261113 --out benchmark

Writes:
- <out>/v0.1/packets/<packet_id>.json   the packets the pre-scan sees
- <out>/v0.1/labels.json                planted codes, documents, held-out flags (BenchmarkLabels)
- <out>/manifest.json                   seed, generator commit, counts, both hashes (Manifest, no labels)

Only the writer follows the contract; planting stays in generate.py and variants.py, so the
packets are the same ones the generator made before the format change.
"""

import argparse
import json
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from courtside.benchgen.generate import Benchmark, generate
from courtside.benchmark import (
    BenchmarkLabels,
    Counts,
    Manifest,
    PacketLabel,
    PlantedDefect,
    hash_file,
    hash_packet_set,
)
from courtside.eval import version_dir_name
from courtside.taxonomy import load_taxonomy

BENCHMARK_VERSION = "0.1.0"


def git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def contract_labels(bench: Benchmark, taxonomy_version: str) -> BenchmarkLabels:
    """The generator's labels in the contract's shape. Validation checks every document name."""
    return BenchmarkLabels(
        benchmark_version=BENCHMARK_VERSION,
        taxonomy_version=taxonomy_version,
        packets=[
            PacketLabel(
                packet_id=label.packet_id,
                planted=[
                    PlantedDefect(
                        code=d.code, document=d.document, held_out=d.held_out, variant=d.variant
                    )
                    for d in label.defects
                ],
            )
            for label in sorted(bench.labels, key=lambda l: l.packet_id)
        ],
    )


def contract_manifest(
    bench: Benchmark, labels: BenchmarkLabels, packets_sha256: str, labels_sha256: str, commit: str
) -> Manifest:
    sizes = Counter(min(len(p.planted), 2) for p in labels.packets)
    per_code = Counter(d.code for p in labels.packets for d in p.planted)
    return Manifest(
        benchmark_version=BENCHMARK_VERSION,
        taxonomy_version=labels.taxonomy_version,
        seed=bench.seed,
        generator_commit=commit,
        created=date.today(),
        packet_count=len(bench.packets),
        counts=Counts(clean=sizes[0], single_defect=sizes[1], multi_defect=sizes[2]),
        per_code=dict(sorted(per_code.items())),
        packets_sha256=packets_sha256,
        labels_sha256=labels_sha256,
    )


def write(bench: Benchmark, out: Path, commit: str = "unknown") -> Manifest:
    version_dir = out / version_dir_name(BENCHMARK_VERSION)
    packet_dir = version_dir / "packets"
    if packet_dir.exists() and any(packet_dir.iterdir()):
        # stale files would silently change the hash, so refuse rather than mix sets
        sys.exit(f"{packet_dir} is not empty; pick a fresh --out directory.")
    for existing in (out / "manifest.json", version_dir / "labels.json"):
        if existing.exists():
            # never overwrite a committed manifest or labels file, even with no packets beside it
            sys.exit(f"{existing} already exists; pick a fresh --out directory.")
    packet_dir.mkdir(parents=True, exist_ok=True)

    for packet in bench.packets:
        path = packet_dir / f"{packet.packet_id}.json"
        path.write_text(packet.model_dump_json(indent=2) + "\n", encoding="utf-8")

    labels = contract_labels(bench, load_taxonomy().taxonomy_version)
    labels_path = version_dir / "labels.json"
    labels_path.write_text(labels.model_dump_json(indent=2) + "\n", encoding="utf-8")

    # hash the files on disk with the contract's functions, the same ones the scorer uses
    manifest = contract_manifest(
        bench, labels, hash_packet_set(packet_dir), hash_file(labels_path), commit
    )
    (out / "manifest.json").write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(prog="courtside.benchgen", description=__doc__.split("\n")[0])
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, default=Path("benchmark"))
    args = parser.parse_args()

    # the manifest names one commit, so that commit alone must reproduce the set
    if git("status", "--porcelain", "--", "src") not in ("",):
        sys.exit("src/ has uncommitted changes (or git is unavailable); commit first.")
    manifest = write(generate(args.seed), args.out, commit=git("rev-parse", "HEAD"))
    print(json.dumps(json.loads(manifest.model_dump_json()), indent=2))


if __name__ == "__main__":
    main()
