---
status: accepted
date: 2026-11-16
decision-makers: Rishi Srikaanth
---

# 0010: Local model and D7 LLM check

## Context and Problem Statement
Rules come first and an LLM handles fuzzy checks only (ADR 0003). In the MVP the LLM runs
for D7 only (DEC-12). Packet content never goes to a public LLM API, so the demo uses a
local open-weight model as a stand-in for a court-hosted one (ADR 0005). The LLM is
add-only: it may annotate a rule's flag or add a flag, never remove one (ADR 0012).

The D7 rule already flags every caption difference left after normalization, including
middle-initial differences. Both developers' Macs have 16 GB of memory. What should the
D7 LLM do, which model and runtime should it use, and how are its outputs kept traceable?

## Decision Drivers
- Packet content stays on the machine; the stand-in should resemble what a court could host.
- The LLM can never weaken a rule's flag or the blind pass (ADR 0012, ADR 0013).
- Every LLM output is traceable to the exact model, runtime, prompt and options.
- No change to the benchmark contract the co-dev is building against (ADR 0009).
- Fits 16 GB Macs and the remaining build days; no new Python packages where avoidable.

## Considered Options
**Job of the D7 LLM**
1. Explain rule flags only: label each D7 flag (likely typo, middle name or initial, likely
   different person).
2. Explain, and add flags where raw names differ but normalize to the same string
   (accents, punctuation).
3. Also read party names in free text and flag mismatches with the caption.

**Runtime**
1. Ollama.
2. vLLM, CPU backend on macOS.
3. vLLM with the vLLM-Metal plugin.
4. MLX directly.
5. A hosted model: TypeSafe Jev ("System One" model).

**Model**
1. Gemma: a small default plus a larger model from the same family for comparison.
2. An encoder classifier (zero-shot or few-shot).
3. String similarity, no model.

## Decision Outcome
Chosen: explain-only (job 1), Gemma (model 1) on vLLM with the vLLM-Metal plugin (runtime 3).

In the context of a D7 rule that already flags every normalized caption mismatch, facing
the need for an LLM that is local, traceable and unable to weaken a rule's flag, we decided
for an explain-only Gemma model served by vLLM-Metal behind an OpenAI-compatible API, and
against adding flags in the MVP, Ollama, a hosted model or a non-LLM classifier, to achieve
a court-realistic, traceable LLM check without changing the benchmark, accepting no LLM
recall in Phase A and a community-maintained plugin for the demo.

Details:
- **Job.** The LLM labels each D7 rule flag as `typo`, `middle_name_or_initial`,
  `likely_different_person` or `unclear`, with a one-line reason. It adds no flags and
  removes none.
  - Rishi Srikaanth found all three jobs reasonable and chose explain-only for the MVP.
  - Parked: job 2 (it partly reverses the "ignore accents" rule decision and needs new
    benchmark variants) and job 3 (names in free text go beyond the TR 10 caption source,
    a definition change under ADR 0011).
- **Output.** A JSON schema passed as `response_format` constrains the labels. No
  confidence is shown: a model's self-reported confidence isn't calibrated.
- **Failure.** A malformed or failed call records the annotation as errored. The rule's
  flag stands unchanged.
- **Placement.** Runs after the rules and the precedence pass, on D7 flags only, and is
  stored with the run. The reviewer sees it next to the flag after the reveal, never in
  the blind pass.
- **Model.** Gemma. Rishi Srikaanth proposed comparing fast and standard models; a small
  default and a larger comparison from the same family keep size the only difference.
  Exact sizes are fixed after checking the Gemma model cards and vLLM-Metal's memory use on
  16 GB. The official Phase A run uses the default; the comparison is reported separately.
- **Runtime.** vLLM with vLLM-Metal on the Mac (Rishi Srikaanth: "gemma on vllm"). The
  check calls the OpenAI-compatible chat endpoint with stdlib `urllib`; the base URL and
  model come from settings, so the runtime can be swapped without code changes.
  vLLM-Metal is installed with Homebrew after separate approval, not with `curl | bash`.
- **Trace record.** Each annotation stores the model ID and revision, the vLLM and
  vLLM-Metal versions, a prompt version and its SHA-256, the options (temperature 0, a
  fixed seed) and the raw response.
  - Rishi Srikaanth proposed lowering the temperature as far as possible. That cuts
    variance, but vLLM "does not guarantee the reproducibility of the results by default",
    and only on the same hardware and version. The trace record carries traceability.
- **Tests.** A fake server stands in for the model; no real model runs in tests.

### Consequences
- Good: the LLM can't lower rule recall or leak into the blind pass.
- Good: no change to the benchmark contract; the co-dev's work is unaffected.
- Good: the runtime matches what a court server could run, and is swappable by setting.
- Good: every annotation can be traced to its model, prompt and options.
- Good: no new Python package; the HTTP call uses the standard library.
- Bad: LLM recall is not applicable in Phase A. Its value is measured in Phase B as reviewer
  acceptance per label category.
- Bad: vLLM-Metal is community-maintained; demo setup could fail. vLLM's batch-invariance
  mode, its documented route to determinism, lists only NVIDIA, AMD and Intel hardware.
- Bad: 16 GB limits model size; the larger comparison model may not fit both Macs.
- Bad: Gemma ships under Google's Gemma Terms of Use, not an OSI license; a court would have
  to accept them (to verify against the model card).
- Rejected: Jev is available only as a hosted service in early access, with no weights or
  model license stated, so it fails ADR 0005. Its performance claims are the vendor's own.
- Rejected: Ollama (easy, less court-realistic); vLLM CPU on macOS (experimental, build from
  source, FP32/FP16 only); MLX directly (Apple only); encoder classifiers (need training
  examples, an independence risk under ADR 0009); string similarity (not an LLM; DEC-12
  calls for one).
- Follow-up (2026-11-16): Gemma 4 is released under Apache 2.0 (Gemma 4 model card), so the
  Gemma Terms of Use concern applies only to Gemma 1–3. The MLX 4-bit weights vLLM-Metal loads
  are community conversions (mlx-community). vLLM-Metal 0.33.0 installed via Homebrew; its docs
  don't mention JSON-schema structured outputs; tested on first serve (2026-11-16): the schema
  is enforced (a prompt asking for "typo" under an enum of ["zebra"] returned "zebra").

## Sources
- vLLM documentation: installation (CPU, GPU), structured outputs, reproducibility, batch
  invariance, supported models (docs.vllm.ai)
- vLLM-Metal README (github.com/vllm-project/vllm-metal)
- TypeSafe, "Introducing System One models and Jev" (typesafe.ai blog)
- ADR 0003, ADR 0005, ADR 0009, ADR 0011, ADR 0012, ADR 0013; DEC-12; `docs/architecture/prd.md` §5;
  `docs/architecture/protocol.md` §3

## What I learned
