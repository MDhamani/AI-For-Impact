# Benchmark generator: design notes (co-dev only, `benchmark-gen`)

The rules author doesn't read this file, `src/courtside/benchgen/` or `benchmark/output/`
until rules are tagged `rules-v0.1` (ADR 0009). `src/courtside/packetset.py` is safe to
share: it hashes packets and never touches labels.

## Run
```
uv run python -m courtside.benchgen --seed <seed> --out benchmark/output
```
Commit first. The manifest records `generator_commit`, and `generator_dirty: true` means
that commit alone can't reproduce the set.

## Planting mechanism
1. `build.build_clean` makes a packet that passes all six MVP checks.
2. Each variant in `variants.py` mutates that packet in one place and reports the document it touched.
3. The packet is re-validated against `courtside.packet.Packet`.

Packet IDs are random (`bm-xxxxxxxx`) and the set is shuffled, so neither the ID nor the
order hints at a label.

## Variants (V = visible, H = held-out; 20 V + 10 H per code)
| Code | Visible | Held-out |
| --- | --- | --- |
| D1 | filed day 30–55, day 56–58 | day 59, day 0–6 |
| D2 | waiver missing, respondent unsigned, petitioner unsigned | neither signed, respondent line absent |
| D4 | worksheet missing (no text reference to it) | text says "attached worksheet" but none filed; missing while a Notice of Judgment is present |
| D5 | respondent unsigned, petitioner unsigned | neither signed, petitioner line absent |
| D7 | surname typo, case-number digit changed, other Allen court | parties swapped, middle initial added, case-number month off by one |
| D13 | equalization judgment, arrearage judgment (the PRD's LR02-TR58-20(C) examples) | attorney-fee judgment, judgment mid-text with the amount in words |

Multi-defect packets (20) draw 2–3 compatible codes (never D4 + D5) and any variant.

## Labeling assumptions (to confirm)
- **Day 60 is never generated.** IC 31-15-2-13 says "at least sixty", but the ILH waiver says "more than sixty", so day 60 would be an arguable label. Clean gaps are 61–200 days.
- **No support ordered → no worksheet, and that's clean.** That follows D4's definition ("although support is ordered"). Whether Guideline 3B still wants a worksheet when parents agree to $0 is a legal question; about 10% of clean packets take this path.
- **Clean agreements never mention a judgment** unless a Notice of Judgment is filed, so D13 labels can't be ambiguous.
- **No non-MVP defects are planted.** Agreement signatures are never touched (that would be D3), and case numbers are never blanked (C6).
- All packets are `both_self` (the DEC-9 frame). The Notice of Judgment has no signature lines.

## Known gaps
- Only the D13 held-out variants test the free-text phrasing; the rest are structural.
- The PDF rendering and the datasheet (Gebru et al., 2021) aren't written yet.
