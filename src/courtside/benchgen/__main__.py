"""Write the benchmark to disk.

    uv run python -m courtside.benchgen --seed 20261113 --out benchmark/output

Writes:
- packets/<packet_id>.json   the packets the pre-scan sees
- labels.json                planted codes, variants, held-out flags (private until rules-v0.1)
- manifest.json              seed, generator commit, packet-set SHA-256, counts (public, no labels)
"""

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

from courtside.benchgen.build import TODAY
from courtside.benchgen.generate import Benchmark, generate
from courtside.benchgen.variants import MVP_CODES
from courtside.packetset import load_packet_dir, packet_set_sha256

BENCHMARK_VERSION = "0.1.0"


def git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def manifest(bench: Benchmark, sha256: str) -> dict:
    per_code = {code: Counter() for code in MVP_CODES}
    for label in bench.labels:
        for defect in label.defects:
            per_code[defect.code][label.set] += 1
    return {
        "benchmark_version": BENCHMARK_VERSION,
        "seed": bench.seed,
        "today": TODAY.isoformat(),
        "generator_commit": git("rev-parse", "HEAD"),
        # a dirty tree means the commit alone can't reproduce the set
        "generator_dirty": git("status", "--porcelain", "--", "src") not in ("", "unknown"),
        "packet_set_sha256": sha256,
        "packet_count": len(bench.packets),
        "sets": dict(Counter(label.set for label in bench.labels)),
        "per_code": {
            code: {"single": c["single"], "multi": c["multi"]} for code, c in per_code.items()
        },
    }


def write(bench: Benchmark, out: Path) -> dict:
    packet_dir = out / "packets"
    if packet_dir.exists() and any(packet_dir.iterdir()):
        # stale files would silently change the hash, so refuse rather than mix sets
        sys.exit(f"{packet_dir} is not empty; pick a fresh --out directory.")
    packet_dir.mkdir(parents=True, exist_ok=True)

    for packet in bench.packets:
        path = packet_dir / f"{packet.packet_id}.json"
        path.write_text(packet.model_dump_json(indent=2) + "\n", encoding="utf-8")

    labels = [label.model_dump() for label in sorted(bench.labels, key=lambda l: l.packet_id)]
    (out / "labels.json").write_text(json.dumps(labels, indent=2) + "\n", encoding="utf-8")

    # hash what's on disk, so the manifest proves the files round-trip
    sha256 = packet_set_sha256(load_packet_dir(packet_dir))
    data = manifest(bench, sha256)
    (out / "manifest.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(prog="courtside.benchgen", description=__doc__.split("\n")[0])
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, default=Path("benchmark/output"))
    args = parser.parse_args()

    data = write(generate(args.seed), args.out)
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
