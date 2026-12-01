# Benchmark handoff contract v0.1

Date: 2026-11-13 · For: the benchmark generator owner (`benchmark-gen`) · Implements: ADR 0009 "Freeze and handoff", protocol §3

This file fixes the interface between the benchmark generator and the eval scorer
(`courtside.eval`). It says nothing about how defects are planted; that stays on
`benchmark-gen`.

## 1. Order of events
1. Generator owner builds the generator and the packet set on `benchmark-gen`.
2. Generator owner commits **only** `benchmark/manifest.json` to `court-side` (format in §4).
   No packets, no labels, no generator code.
3. Rules author tags the frozen rules `rules-v0.1`.
4. Generator owner merges `benchmark/v0.1/packets/` and `benchmark/v0.1/labels.json` into `court-side`.
5. `courtside.eval` recomputes both hashes and refuses to score if either differs from the manifest.

If the packet set or labels change after step 2, the manifest must be re-committed, with the
reason, before step 3. A change after step 3 means a new benchmark version.

## 2. Files
```
benchmark/
  manifest.json            # committed at step 2
  v0.1/
    packets/<packet_id>.json   # one courtside.packet.Packet each; file name = packet_id
    labels.json                # BenchmarkLabels, step 4 only
```
- Packets validate against `courtside.packet.Packet` (`load_packet`). Fictional parties only.
- `packet_id` matches `[A-Za-z0-9_-]+` and is unique.
- Packet IDs and file names must not reveal the planted code or variant (e.g. use `bm-0001`, not `d4-missing-01`).

## 3. Labels (`labels.json`)
```json
{
  "benchmark_version": "0.1.0",
  "taxonomy_version": "0.1.0",
  "packets": [
    {
      "packet_id": "bm-0001",
      "planted": [
        {"code": "D4", "document": "worksheet", "held_out": false}
      ]
    },
    {"packet_id": "bm-0002", "planted": []}
  ]
}
```
- One entry per packet file, no more, no less. A clean packet has `"planted": []`.
- `code`: an active reason code that the taxonomy version allows the pre-scan to raise (MVP: D1, D2, D4, D5, D7, D13).
- `document`: the `DocType` value where the defect sits, or `null` when it's packet-level (e.g. D1 dates, a missing document).
- `held_out`: true for the held-out variants (ADR 0009), so recall can be reported for them separately.
- Optional `variant`: a free string for the generator owner's own bookkeeping. The scorer ignores it.
- A code appears at most once per packet.
- Validated by `courtside.benchmark.BenchmarkLabels`, a shared Pydantic model on `court-side`.

## 4. Manifest (`manifest.json`)
```json
{
  "benchmark_version": "0.1.0",
  "taxonomy_version": "0.1.0",
  "seed": 20261113,
  "generator_commit": "<full git SHA on benchmark-gen>",
  "created": "2026-11-20",
  "packet_count": 260,
  "counts": {"clean": 60, "single_defect": 180, "multi_defect": 20},
  "per_code": {"D1": 30, "D2": 30, "D4": 30, "D5": 30, "D7": 30, "D13": 30},
  "packets_sha256": "<hex>",
  "labels_sha256": "<hex>"
}
```
- `per_code` counts planted instances, including those inside multi-defect packets.
- No labels, variants or packet IDs are listed.
- At scoring, `courtside.eval` re-derives `packet_count`, `counts` and `per_code` from the labels
  and refuses on any mismatch. Every `per_code` key must be an active code the pre-scan may raise.
- Validated by `courtside.benchmark.Manifest`.
- `taxonomy_version` must match the loaded taxonomy in MAJOR.MINOR. A patch difference
  (e.g. 0.1.0 vs 0.1.1) is accepted, because under ADR 0011 a patch changes wording only (titles,
  comment templates); any change in meaning bumps the minor version. Added 2026-12-01, when
  plain-language titles moved the list to 0.1.1. Results record the loaded version.

## 5. Hashes
Both sides use the same function, `courtside.benchmark.hash_packet_set(dir)` and
`hash_file(path)`, so the definition lives in one place:
- `packets_sha256`: SHA-256 over, for each `*.json` in `packets/` sorted by file name (byte order):
  `<file name>\n<SHA-256 hex of the file's raw bytes>\n`. Raw bytes, no re-serialization,
  so reformatting a file changes the hash.
- `labels_sha256`: SHA-256 of `labels.json`'s raw bytes.

Hashing the labels too means they can't be adjusted after the rules are seen.

## 6. How the scorer uses them
- One cell = one packet × one code in the manifest's `per_code` (protocol §2).
- Reference: the code is in that packet's `planted` list.
- AI answer: a non-superseded flag for that code. A code that errored is reported as
  "not checked", not scored. "Not applicable" counts as checked: a planted defect there is a miss.
- Outputs per code: recall and precision with two-sided 95% Clopper–Pearson intervals,
  held-out recall separately, and a secondary "right document" rate when `document` is set.
- Results go to `results/phase-a-<rules version>-<commit>.json`, labeled with the rules version,
  commit SHA, taxonomy version and both manifest hashes. Phase A results stay separate from the
  Phase B SQLite store because the reference standards differ.
