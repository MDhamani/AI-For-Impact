# Note: variety in packets (demo samples and benchmark)

Status: note, not a decision. Raised in class demo feedback, 2026-11-17.

## Why
All 10 demo samples use made-up English-style names, a female petitioner, a male respondent and a
shared surname. Real Allen County filers vary more than that. Variety matters where it can change
whether the pre-scan catches a defect. Names feed D7 (caption must match across documents), so name
shape is the main risk.

## What "diverse" means here
Variety that could change a check's result. It does not mean demographic quotas. We don't report recall
per group: with about 30 packets per code, the intervals would be too wide to support any claim.

Name patterns worth covering (fictional names only):
- No family name or a single name (common in Burmese naming; Allen County has a large Burmese
  community; verify before citing)
- Accented letters (José, Nguyễn): the normalizer folds accents, so "José" matches "Jose"
- Hyphenated and two-part surnames (Smith-Jones, de la Cruz)
- Suffixes (Jr., III)
- Spouses with different surnames
- Same-sex couples (either spouse as petitioner)
- Long names that might be cut off in a caption

Other dimensions that touch MVP checks:
- Number of children (D4/D5 worksheet)
- Filing dates near the 60-day line (D1)

## Who does what
- Demo samples (`samples/`): Rishi updates them.
- Benchmark: the co-dev owns the generator (ADR 0009). This note is an input to the benchmark
  contract only; it doesn't specify how the generator works. The manifest should record which
  patterns each packet covers, so coverage can be checked without opening the labels.
