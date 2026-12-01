"""Phase A scorer: run the pre-scan on the frozen benchmark and score it against the labels.

    python -m courtside.eval <benchmark_dir> [--out results/] [--taxonomy path]

A cell is one packet and one code from the manifest's per_code (benchmark contract section 6).
Scoring refuses to start if either hash differs from the manifest.
"""

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from courtside.benchmark import (
    BenchmarkLabels,
    Manifest,
    check_codes_against_taxonomy,
    check_labels_against_taxonomy,
    hash_file,
    hash_packet_set,
    load_labels,
    load_manifest,
)
from courtside.metrics import clopper_pearson
from courtside.packet import Packet, load_packet
from courtside.prescan import RULES_VERSION, Flag, RuleFn, RunRecord, commit_sha, run_prescan
from courtside.taxonomy import Taxonomy, load_taxonomy

Run = tuple[list[Flag], RunRecord]


class BenchmarkError(Exception):
    """The benchmark on disk doesn't match its manifest, so it must not be scored."""


def _prop(k: int, n: int) -> dict:
    # no cells means no proportion, not a zero (same rule as metrics)
    if n == 0:
        return {"k": k, "n": n, "rate": None, "ci": None}
    return {"k": k, "n": n, "rate": k / n, "ci": list(clopper_pearson(k, n))}


def _not_checked(code: str, record: RunRecord) -> bool:
    # an errored rule gave no answer; a code with no rule written yet gave none either
    return code in record.errored or code in record.skipped_unregistered


def score(labels: BenchmarkLabels, runs: dict[str, Run], codes: list[str]) -> dict:
    """Per-code and pooled scores. Pure: needs no files. `runs` is keyed by packet_id."""
    per_code: dict[str, dict] = {}
    pooled = {"tp": 0, "fn": 0, "fp": 0}
    warnings: list[str] = []
    for code in codes:
        tp = fn = fp = tn = not_checked = 0
        held_tp = held_fn = 0
        doc_total = doc_right = 0
        for label in labels.packets:
            flags, record = runs[label.packet_id]
            if _not_checked(code, record):
                not_checked += 1
                continue
            planted = next((p for p in label.planted if p.code == code), None)
            live = [f for f in flags if f.code == code and f.superseded_by is None]
            if planted is None:
                if live:
                    fp += 1
                else:
                    tn += 1
                continue
            hit = bool(live)
            tp += hit
            fn += not hit
            if planted.held_out:
                held_tp += hit
                held_fn += not hit
            if hit and planted.document is not None:
                doc_total += 1
                doc_right += any(f.document == planted.document for f in live)
        per_code[code] = {
            "tp": tp, "fn": fn, "fp": fp, "tn": tn,
            "recall": _prop(tp, tp + fn),
            "precision": _prop(tp, tp + fp),
            "held_out_recall": _prop(held_tp, held_tp + held_fn),
            "right_document": _prop(doc_right, doc_total),
            "not_checked": not_checked,
        }
        if not_checked:
            n = len(labels.packets)
            why = []
            unreg = sum(code in runs[l.packet_id][1].skipped_unregistered for l in labels.packets)
            if unreg:
                why.append(f"no rule registered on {unreg}")
            if not_checked - unreg:
                why.append(f"rule errored on {not_checked - unreg}")
            warnings.append(
                f"{code}: not checked on {not_checked} of {n} packets ({'; '.join(why)})"
            )
        pooled["tp"] += tp
        pooled["fn"] += fn
        pooled["fp"] += fp
    return {
        "warnings": warnings,
        "per_code": per_code,
        "pooled": {
            **pooled,
            "recall": _prop(pooled["tp"], pooled["tp"] + pooled["fn"]),
            "precision": _prop(pooled["tp"], pooled["tp"] + pooled["fp"]),
            "not_checked": sum(v["not_checked"] for v in per_code.values()),
        },
    }


def same_definitions(manifest_version: str, loaded_version: str) -> bool:
    """True when two taxonomy versions differ at most by a patch, i.e. in wording only.

    ADR 0011 bumps the minor version for any change in meaning (a definition, a source, a new
    code), so a patch-only difference can't change what a label means.
    """
    return manifest_version.split(".")[:2] == loaded_version.split(".")[:2]


def version_dir_name(benchmark_version: str) -> str:
    """'0.1.0' -> 'v0.1' (patch releases share a folder)."""
    major, minor, _ = benchmark_version.split(".")
    return f"v{major}.{minor}"


def load_benchmark(
    bench_dir: Path, taxonomy: Taxonomy
) -> tuple[Manifest, BenchmarkLabels, dict[str, Packet]]:
    """Load and verify a benchmark. Raises BenchmarkError on any mismatch or unreadable file."""
    try:
        return _load_benchmark(bench_dir, taxonomy)
    except FileNotFoundError as exc:
        raise BenchmarkError(f"missing file or directory: {exc.filename or exc}") from exc
    except ValidationError as exc:
        raise BenchmarkError(f"invalid benchmark file: {exc}") from exc


def _check_manifest_against_labels(manifest: Manifest, labels: BenchmarkLabels) -> None:
    """The manifest's per_code and counts must be what the labels say."""
    derived = Counter(p.code for l in labels.packets for p in l.planted)
    if dict(derived) != manifest.per_code:
        raise BenchmarkError(
            f"manifest per_code {dict(sorted(manifest.per_code.items()))} != "
            f"counts from labels {dict(sorted(derived.items()))}"
        )
    sizes = [len(l.planted) for l in labels.packets]
    want = {
        "clean": sizes.count(0),
        "single_defect": sizes.count(1),
        "multi_defect": sum(1 for n in sizes if n > 1),
    }
    if manifest.counts.model_dump() != want:
        raise BenchmarkError(f"manifest counts {manifest.counts.model_dump()} != from labels {want}")
    if sum(want.values()) != manifest.packet_count:
        raise BenchmarkError(
            f"manifest counts add up to {sum(want.values())}, packet_count is {manifest.packet_count}"
        )


def _load_benchmark(
    bench_dir: Path, taxonomy: Taxonomy
) -> tuple[Manifest, BenchmarkLabels, dict[str, Packet]]:
    manifest = load_manifest(bench_dir / "manifest.json")
    version_dir = bench_dir / version_dir_name(manifest.benchmark_version)
    packets_dir = version_dir / "packets"
    labels_path = version_dir / "labels.json"

    if hash_packet_set(packets_dir) != manifest.packets_sha256:
        raise BenchmarkError("packets_sha256 differs from the manifest; refusing to score")
    if hash_file(labels_path) != manifest.labels_sha256:
        raise BenchmarkError("labels_sha256 differs from the manifest; refusing to score")

    labels = load_labels(labels_path)
    if not same_definitions(manifest.taxonomy_version, taxonomy.taxonomy_version):
        raise BenchmarkError(
            f"manifest taxonomy {manifest.taxonomy_version} and loaded taxonomy "
            f"{taxonomy.taxonomy_version} differ in more than wording"
        )
    if (labels.benchmark_version, labels.taxonomy_version) != (
        manifest.benchmark_version, manifest.taxonomy_version
    ):
        raise BenchmarkError("labels versions differ from the manifest")
    try:
        check_labels_against_taxonomy(labels, taxonomy)
        check_codes_against_taxonomy(list(manifest.per_code), taxonomy)
    except ValueError as exc:
        raise BenchmarkError(str(exc)) from exc

    files = {p.stem: p for p in packets_dir.glob("*.json")}
    label_ids = [p.packet_id for p in labels.packets]
    if set(files) != set(label_ids):
        missing = sorted(set(label_ids) - set(files))
        extra = sorted(set(files) - set(label_ids))
        raise BenchmarkError(
            f"labels and packet files differ: no file for {missing}, no label for {extra}"
        )
    if manifest.packet_count != len(files):
        raise BenchmarkError(
            f"manifest says {manifest.packet_count} packets, found {len(files)}"
        )
    _check_manifest_against_labels(manifest, labels)
    packets = {}
    for packet_id, path in files.items():
        packet = load_packet(path)
        if packet.packet_id != packet_id:
            raise BenchmarkError(f"{path.name} holds packet_id {packet.packet_id}")
        packets[packet_id] = packet
    return manifest, labels, packets


def run_benchmark(
    bench_dir: Path,
    taxonomy: Taxonomy,
    registry: dict[str, RuleFn] | None = None,
) -> dict:
    """Verify, scan and score a benchmark directory. Returns the result dict."""
    manifest, labels, packets = load_benchmark(bench_dir, taxonomy)
    runs = {
        pid: run_prescan(packet, taxonomy, registry=registry) for pid, packet in packets.items()
    }
    scored = score(labels, runs, sorted(manifest.per_code))
    return {
        "rules_version": RULES_VERSION,
        "commit_sha": commit_sha(),
        "taxonomy_version": taxonomy.taxonomy_version,
        "benchmark_version": manifest.benchmark_version,
        "packets_sha256": manifest.packets_sha256,
        "labels_sha256": manifest.labels_sha256,
        # the D7 LLM only explains rule flags, so it has no recall to score here (ADR 0010)
        "llm": "not scored (explain-only, ADR 0010)",
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **scored,
    }


def write_results(result: dict, out_dir: Path) -> Path:
    """Write phase-a-<rules version>-<commit>.json into out_dir and return its path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"phase-a-{result['rules_version']}-{result['commit_sha']}.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="courtside.eval", description=__doc__.split("\n")[0])
    parser.add_argument("benchmark_dir", type=Path)
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--taxonomy", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        result = run_benchmark(args.benchmark_dir, load_taxonomy(args.taxonomy))
    except BenchmarkError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for warning in result["warnings"]:
        print(f"warning: {warning}", file=sys.stderr)
    print(f"wrote {write_results(result, args.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
