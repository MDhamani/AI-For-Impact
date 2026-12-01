"""Tests for the Phase A scorer (benchmark contract v0.1)."""

import copy
import json
from pathlib import Path

import pytest

from courtside import eval as ev
from courtside.benchmark import BenchmarkLabels, hash_file, hash_packet_set
from courtside.packet import DocType
from courtside.prescan import RULES_VERSION, Flag, RunRecord, rule
from courtside.rules import d2, d4, d13
from courtside.taxonomy import load_taxonomy

FIXTURE = Path(__file__).parent / "fixtures" / "sample-clean.json"
WS = "child_support_obligation_worksheet"
WAIVER = "verified_waiver"
REGISTRY = {"D2": d2.check_d2, "D4": d4.check_d4, "D13": d13.check_d13}


# --- pure scoring ---


def flag(code, document=None, superseded_by=None):
    return Flag(
        code=code, document=document, field=None, evidence="x",
        rules_version=RULES_VERSION, superseded_by=superseded_by,
    )


def record(pid, errored=None, skipped=()):
    return RunRecord(
        rules_version=RULES_VERSION, commit_sha="abc", taxonomy_version="0.1.0",
        packet_id=pid, codes_run=[], not_applicable=[],
        skipped_unregistered=list(skipped), errored=errored or {},
    )


def labels_of(*entries):
    return BenchmarkLabels.model_validate(
        {
            "benchmark_version": "0.1.0",
            "taxonomy_version": "0.1.0",
            "packets": [{"packet_id": pid, "planted": planted} for pid, planted in entries],
        }
    )


def planted(code, document=None, held_out=False):
    return {"code": code, "document": document, "held_out": held_out}


def test_counts_recall_precision_and_held_out():
    labels = labels_of(
        ("p1", [planted("D4", WS)]),
        ("p2", [planted("D4", WS, held_out=True)]),
        ("p3", [planted("D4", WS, held_out=True)]),
        ("p4", []),
        ("p5", []),
    )
    runs = {
        "p1": ([flag("D4", DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET)], record("p1")),
        "p2": ([flag("D4", DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET)], record("p2")),
        "p3": ([], record("p3")),
        "p4": ([flag("D4", DocType.CHILD_SUPPORT_OBLIGATION_WORKSHEET)], record("p4")),
        "p5": ([], record("p5")),
    }
    d4_row = ev.score(labels, runs, ["D4"])["per_code"]["D4"]
    assert (d4_row["tp"], d4_row["fn"], d4_row["fp"], d4_row["tn"]) == (2, 1, 1, 1)
    assert d4_row["recall"]["rate"] == pytest.approx(2 / 3)
    assert d4_row["precision"]["rate"] == pytest.approx(2 / 3)
    assert len(d4_row["recall"]["ci"]) == 2
    assert (d4_row["held_out_recall"]["k"], d4_row["held_out_recall"]["n"]) == (1, 2)


def test_superseded_flag_is_not_an_ai_answer():
    labels = labels_of(("p1", [planted("D5")]), ("p2", []))
    runs = {
        "p1": ([flag("D5", DocType.PETITION, superseded_by="D2")], record("p1")),
        "p2": ([flag("D5", DocType.PETITION, superseded_by="D2")], record("p2")),
    }
    row = ev.score(labels, runs, ["D5"])["per_code"]["D5"]
    assert (row["tp"], row["fn"], row["fp"], row["tn"]) == (0, 1, 0, 1)


def test_errored_and_unregistered_cells_are_not_checked_not_scored():
    labels = labels_of(("p1", [planted("D4")]), ("p2", [planted("D4")]), ("p3", []))
    runs = {
        "p1": ([], record("p1", errored={"D4": "ValueError: boom"})),
        "p2": ([], record("p2", skipped=["D4"])),
        "p3": ([flag("D4")], record("p3")),
    }
    out = ev.score(labels, runs, ["D4"])
    row = out["per_code"]["D4"]
    assert row["not_checked"] == 2
    assert (row["tp"], row["fn"], row["fp"], row["tn"]) == (0, 0, 1, 0)
    assert row["recall"] == {"k": 0, "n": 0, "rate": None, "ci": None}
    assert out["pooled"]["not_checked"] == 2


def test_right_document_rate_only_over_labelled_true_positives():
    labels = labels_of(
        ("p1", [planted("D2", WAIVER)]),
        ("p2", [planted("D2", WAIVER)]),
        ("p3", [planted("D2", None)]),
    )
    runs = {
        "p1": ([flag("D2", DocType.VERIFIED_WAIVER)], record("p1")),
        "p2": ([flag("D2", DocType.PETITION)], record("p2")),
        "p3": ([flag("D2", DocType.PETITION)], record("p3")),
    }
    row = ev.score(labels, runs, ["D2"])["per_code"]["D2"]
    # p3 has no label document, so it is left out of the denominator
    assert (row["right_document"]["k"], row["right_document"]["n"]) == (1, 2)
    assert row["tp"] == 3


def test_empty_cells_give_null_rates_not_errors():
    row = ev.score(labels_of(("p1", [])), {"p1": ([], record("p1"))}, ["D4"])["per_code"]["D4"]
    assert row["recall"]["rate"] is None and row["precision"]["rate"] is None
    assert row["right_document"]["ci"] is None


def test_pooled_sums_codes():
    labels = labels_of(("p1", [planted("D4"), planted("D2")]))
    runs = {"p1": ([flag("D4")], record("p1"))}
    pooled = ev.score(labels, runs, ["D2", "D4"])["pooled"]
    assert (pooled["tp"], pooled["fn"], pooled["fp"]) == (1, 1, 0)
    assert pooled["recall"]["rate"] == 0.5


# --- file-based runs ---


def clean() -> dict:
    return copy.deepcopy(json.loads(FIXTURE.read_text(encoding="utf-8")))


def drop(data, doc_type):
    data["documents"] = [d for d in data["documents"] if d["type"] != doc_type]
    return data


def with_text(data, text):
    next(d for d in data["documents"] if d["type"] == "settlement_agreement_and_decree")["text"] = text
    return data


def build_bench(tmp_path: Path, entries, per_code, *, taxonomy_version="0.1.0") -> Path:
    """entries: (packet_id, packet dict, planted list). Writes packets, labels, manifest."""
    root = tmp_path / "benchmark"
    packets_dir = root / "v0.1" / "packets"
    packets_dir.mkdir(parents=True)
    label_rows = []
    for pid, data, planted_list in entries:
        data["packet_id"] = pid
        (packets_dir / f"{pid}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        label_rows.append({"packet_id": pid, "planted": planted_list})
    labels_path = root / "v0.1" / "labels.json"
    labels_path.write_text(
        json.dumps({"benchmark_version": "0.1.0", "taxonomy_version": "0.1.0", "packets": label_rows}),
        encoding="utf-8",
    )
    n_planted = [len(p) for _, _, p in entries]
    manifest = {
        "benchmark_version": "0.1.0",
        "taxonomy_version": taxonomy_version,
        "seed": 1,
        "generator_commit": "0" * 40,
        "created": "2026-11-13",
        "packet_count": len(entries),
        "counts": {
            "clean": n_planted.count(0),
            "single_defect": n_planted.count(1),
            "multi_defect": sum(1 for n in n_planted if n > 1),
        },
        "per_code": per_code,
        "packets_sha256": hash_packet_set(packets_dir),
        "labels_sha256": hash_file(labels_path),
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root


def standard_entries():
    return [
        ("bm-0001", clean(), []),
        ("bm-0002", drop(clean(), WS), [planted("D4", WS)]),
        ("bm-0003", drop(clean(), WAIVER), [planted("D2", WAIVER)]),
        # labelled D13 but the text never mentions money: a miss
        ("bm-0004", clean(), [planted("D13", "settlement_agreement_and_decree")]),
        # D4 fires but nothing was planted: a false positive
        ("bm-0005", drop(clean(), WS), []),
    ]


PER_CODE = {"D2": 1, "D4": 1, "D13": 1}


def test_run_benchmark_scores_hand_made_set(tmp_path):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    res = ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)
    rows = res["per_code"]
    assert (rows["D4"]["tp"], rows["D4"]["fp"], rows["D4"]["fn"]) == (1, 1, 0)
    assert rows["D4"]["right_document"]["k"] == 1
    assert (rows["D2"]["tp"], rows["D2"]["fp"]) == (1, 0)
    assert (rows["D13"]["tp"], rows["D13"]["fn"]) == (0, 1)
    assert res["rules_version"] == RULES_VERSION
    assert res["taxonomy_version"] == "0.1.0"
    assert len(res["packets_sha256"]) == 64 and len(res["labels_sha256"]) == 64


def test_phase_a_records_that_the_llm_is_not_scored_and_never_called(tmp_path, monkeypatch):
    from courtside import llm

    def boom(*args, **kwargs):
        raise AssertionError("eval must not call the LLM")

    monkeypatch.setattr(llm, "annotate_d7", boom)
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    res = ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)
    assert res["llm"] == "not scored (explain-only, ADR 0010)"
    path = ev.write_results(res, tmp_path / "out")
    assert json.loads(path.read_text(encoding="utf-8"))["llm"] == res["llm"]


def test_run_benchmark_uses_default_rules(tmp_path):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    res = ev.run_benchmark(root, load_taxonomy())
    assert res["per_code"]["D4"]["tp"] == 1


def test_errored_rule_is_not_checked(tmp_path):
    reg = dict(REGISTRY)
    broken: dict = {}

    @rule("D4", registry=broken)
    def boom(packet):
        raise RuntimeError("boom")

    reg["D4"] = boom
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    row = ev.run_benchmark(root, load_taxonomy(), registry=reg)["per_code"]["D4"]
    assert row["not_checked"] == 5
    assert row["recall"]["rate"] is None


def test_packet_hash_mismatch_refused(tmp_path):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    p = root / "v0.1" / "packets" / "bm-0001.json"
    p.write_text(p.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ev.BenchmarkError, match="packets_sha256"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_labels_hash_mismatch_refused(tmp_path):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    p = root / "v0.1" / "labels.json"
    p.write_text(p.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ev.BenchmarkError, match="labels_sha256"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_packet_file_without_label_refused(tmp_path):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    # drop a label and re-hash so only the count check can catch it
    labels_path = root / "v0.1" / "labels.json"
    data = json.loads(labels_path.read_text(encoding="utf-8"))
    data["packets"].pop()
    labels_path.write_text(json.dumps(data), encoding="utf-8")
    manifest_path = root / "manifest.json"
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    m["labels_sha256"] = hash_file(labels_path)
    manifest_path.write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(ev.BenchmarkError, match="no label for \\['bm-0005'\\]"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_packet_id_must_match_file_name(tmp_path):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    p = root / "v0.1" / "packets" / "bm-0001.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    data["packet_id"] = "other"
    p.write_text(json.dumps(data), encoding="utf-8")
    m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    m["packets_sha256"] = hash_packet_set(root / "v0.1" / "packets")
    (root / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(ev.BenchmarkError, match="holds packet_id other"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_taxonomy_version_mismatch_refused(tmp_path):
    root = build_bench(tmp_path, standard_entries(), PER_CODE, taxonomy_version="0.2.0")
    with pytest.raises(ev.BenchmarkError, match="taxonomy"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_wording_only_taxonomy_version_still_scores(tmp_path):
    # the list moved 0.1.0 -> 0.1.1 (titles only, ADR 0011); the test set built on 0.1.0 still scores
    root = build_bench(tmp_path, standard_entries(), PER_CODE, taxonomy_version="0.1.0")
    reworded = load_taxonomy().model_copy(update={"taxonomy_version": "0.1.1"})
    result = ev.run_benchmark(root, reworded, registry=REGISTRY)
    assert result["taxonomy_version"] == "0.1.1"


@pytest.mark.parametrize(
    "manifest, loaded, same",
    [("0.1.0", "0.1.0", True), ("0.1.0", "0.1.7", True), ("0.1.0", "0.2.0", False), ("0.1.0", "1.1.0", False)],
)
def test_same_definitions_allows_patch_only(manifest, loaded, same):
    assert ev.same_definitions(manifest, loaded) is same


def test_label_with_ineligible_code_refused(tmp_path):
    entries = [("bm-0001", clean(), [planted("A1")])]
    root = build_bench(tmp_path, entries, {"A1": 1})
    with pytest.raises(ev.BenchmarkError, match="may not raise"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_version_dir_name():
    assert ev.version_dir_name("0.1.0") == "v0.1"
    assert ev.version_dir_name("1.12.3") == "v1.12"


def test_write_results_names_file_by_rules_and_commit(tmp_path):
    res = {"rules_version": "0.1.0", "commit_sha": "abc123"}
    path = ev.write_results(res, tmp_path / "out")
    assert path.name == "phase-a-0.1.0-abc123.json"
    assert json.loads(path.read_text(encoding="utf-8")) == res


def test_cli_smoke(tmp_path, capsys):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    out = tmp_path / "results"
    assert ev.main([str(root), "--out", str(out)]) == 0
    files = list(out.glob("phase-a-*.json"))
    assert len(files) == 1
    written = json.loads(files[0].read_text(encoding="utf-8"))
    assert set(written["per_code"]) == {"D2", "D4", "D13"}
    assert "wrote" in capsys.readouterr().out


def test_cli_refuses_on_hash_mismatch(tmp_path, capsys):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    p = root / "v0.1" / "packets" / "bm-0001.json"
    p.write_text(p.read_text(encoding="utf-8") + " ", encoding="utf-8")
    out = tmp_path / "results"
    assert ev.main([str(root), "--out", str(out)]) == 1
    assert "refusing to score" in capsys.readouterr().err
    assert not out.exists()


# --- manifest cross-checks (M1) ---


def edit_manifest(root: Path, **changes) -> None:
    path = root / "manifest.json"
    m = json.loads(path.read_text(encoding="utf-8"))
    m.update(changes)
    path.write_text(json.dumps(m), encoding="utf-8")


def test_per_code_key_must_fit_taxonomy(tmp_path):
    root = build_bench(tmp_path, standard_entries(), {**PER_CODE, "A1": 0})
    with pytest.raises(ev.BenchmarkError, match="A1: the pre-scan may not raise"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_per_code_count_must_match_labels(tmp_path):
    root = build_bench(tmp_path, standard_entries(), {**PER_CODE, "D4": 2})
    with pytest.raises(ev.BenchmarkError, match="per_code"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_planted_code_missing_from_per_code_refused(tmp_path):
    root = build_bench(tmp_path, standard_entries(), {"D2": 1, "D4": 1})
    with pytest.raises(ev.BenchmarkError, match="per_code"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_per_code_key_with_nothing_planted_refused(tmp_path):
    root = build_bench(tmp_path, standard_entries(), {**PER_CODE, "D1": 1})
    with pytest.raises(ev.BenchmarkError, match="per_code"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_counts_must_match_labels(tmp_path):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    edit_manifest(root, counts={"clean": 1, "single_defect": 2, "multi_defect": 2})
    with pytest.raises(ev.BenchmarkError, match="counts"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_multi_defect_counted_from_labels(tmp_path):
    entries = [
        ("bm-0001", drop(drop(clean(), WS), WAIVER), [planted("D4", WS), planted("D2", WAIVER)]),
        ("bm-0002", clean(), []),
    ]
    root = build_bench(tmp_path, entries, {"D2": 1, "D4": 1})
    res = ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)
    assert res["per_code"]["D4"]["tp"] == 1
    edit_manifest(root, counts={"clean": 1, "single_defect": 1, "multi_defect": 0})
    with pytest.raises(ev.BenchmarkError, match="counts"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_counts_must_add_up_to_packet_count(tmp_path):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    edit_manifest(root, packet_count=6)
    # the file count check fires first; either way the benchmark is refused
    with pytest.raises(ev.BenchmarkError, match="packet"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_labels_version_mismatch_refused(tmp_path):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    labels_path = root / "v0.1" / "labels.json"
    data = json.loads(labels_path.read_text(encoding="utf-8"))
    data["benchmark_version"] = "0.1.1"
    labels_path.write_text(json.dumps(data), encoding="utf-8")
    edit_manifest(root, labels_sha256=hash_file(labels_path))
    with pytest.raises(ev.BenchmarkError, match="labels versions"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


# --- warnings (M2, L3) ---


def test_score_warns_for_unregistered_and_errored():
    labels = labels_of(("p1", []), ("p2", []))
    runs = {
        "p1": ([], record("p1", skipped=["D5"], errored={"D4": "X: y"})),
        "p2": ([], record("p2", skipped=["D5"])),
    }
    w = ev.score(labels, runs, ["D4", "D5"])["warnings"]
    assert w == [
        "D4: not checked on 1 of 2 packets (rule errored on 1)",
        "D5: not checked on 2 of 2 packets (no rule registered on 2)",
    ]


def test_no_warnings_when_everything_checked():
    labels = labels_of(("p1", []))
    assert ev.score(labels, {"p1": ([], record("p1"))}, ["D4"])["warnings"] == []


def test_unregistered_code_through_run_benchmark(tmp_path):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    reg = {k: v for k, v in REGISTRY.items() if k != "D13"}
    res = ev.run_benchmark(root, load_taxonomy(), registry=reg)
    row = res["per_code"]["D13"]
    assert row["not_checked"] == 5 and row["recall"]["rate"] is None
    assert res["warnings"] == ["D13: not checked on 5 of 5 packets (no rule registered on 5)"]


def test_cli_prints_warnings_to_stderr(tmp_path, capsys, monkeypatch):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    real = ev.run_prescan
    monkeypatch.setattr(
        ev, "run_prescan",
        lambda packet, taxonomy, registry=None: real(
            packet, taxonomy, registry={k: v for k, v in REGISTRY.items() if k != "D13"}
        ),
    )
    assert ev.main([str(root), "--out", str(tmp_path / "r")]) == 0
    assert "warning: D13: not checked" in capsys.readouterr().err


# --- unreadable input (L1) ---


def test_missing_manifest_is_a_benchmark_error(tmp_path):
    with pytest.raises(ev.BenchmarkError, match="missing"):
        ev.run_benchmark(tmp_path, load_taxonomy())


def test_invalid_manifest_is_a_benchmark_error(tmp_path):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    edit_manifest(root, packets_sha256="nothex")
    with pytest.raises(ev.BenchmarkError, match="invalid"):
        ev.run_benchmark(root, load_taxonomy(), registry=REGISTRY)


def test_cli_missing_dir_returns_1(tmp_path, capsys):
    assert ev.main([str(tmp_path / "nope")]) == 1
    assert capsys.readouterr().err.startswith("error:")


def test_cli_invalid_labels_returns_1(tmp_path, capsys):
    root = build_bench(tmp_path, standard_entries(), PER_CODE)
    labels_path = root / "v0.1" / "labels.json"
    labels_path.write_text('{"nope": 1}', encoding="utf-8")
    edit_manifest(root, labels_sha256=hash_file(labels_path))
    assert ev.main([str(root), "--out", str(tmp_path / "r")]) == 1
    assert capsys.readouterr().err.startswith("error:")
