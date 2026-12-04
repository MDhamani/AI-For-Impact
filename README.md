# Courtside Assist

**AI filing triage a court can check.**

- **Catches incomplete paperwork early.** The AI flags missing or mismatched documents in divorce
  decree packets, says where it looked, and gives comment wording staff can send to the filer.
- **Shows what the AI misses.** People review a random share of packets before seeing the AI's
  flags, so the court knows how much the AI really catches, for each kind of problem.
- **A person decides every outcome.** The AI never rejects a filing or judges whether terms are
  fair, and every check cites the court rule or form it comes from.

Built for Indiana agreed-divorce-with-children **decree packets** (the petition, waiver, settlement
agreement and child support worksheet a couple files to finish their divorce), with Allen County as
the example court. Team 12, AI Impact course, Northeastern University.

> **Demo only.** Every packet in this repo is made up. No real court filings or case data are used,
> stored or requested.

## What's in it

| Part | What it is | Where |
|---|---|---|
| Reason codes | 27 named kinds of packet problem in 5 groups, plus 1 advisory. Each cites the court rule, guideline, statute or form it comes from. | `taxonomy/` |
| AI check | Rules for 6 reason codes (D1, D2, D4, D5, D7, D13). A local AI model adds a short explanation to name and case-number flags (D7); it never changes a flag. | `src/courtside/prescan.py`, `src/courtside/rules/` |
| Review protocol | Review first, then compare with the AI, on a random share of packets. A referee settles disagreements without knowing which answer came from the AI. | `docs/architecture/protocol.md` |
| Test set | 260 made-up packets with problems planted on purpose, so the right answers are known. | `benchmark/` |
| Dashboard | A Streamlit app with pages for reviewers, referees and admins. | `src/courtside/app/` |

## Quick start

You need macOS or Linux, Python 3.13 and [uv](https://docs.astral.sh/uv/).

```zsh
git clone https://github.com/MDhamani/AI-For-Impact.git
cd AI-For-Impact
uv sync
uv run streamlit run src/courtside/app/main.py
```

Run it from the repo root, so the app finds its theme in `.streamlit/`. It opens at
http://localhost:8501.

**First run:** log in with any name as **Admin**. A short tour opens; then, on **Load packets**, set
the share to **100** and press **Load the 10 demo packets**. Log out and log in as a **Reviewer** to
review one. The **Guide** page in the menu walks through every role, screen by screen.

### Optional: AI explanations (local model)

Explanations for D7 flags come from Gemma 4 E2B (4-bit), served on your own machine by vLLM with the
vLLM-Metal plugin (ADR 0010). Packet text never goes to a public AI service. On a Mac with
vLLM-Metal installed:

```zsh
vllm serve mlx-community/gemma-4-e2b-it-4bit --host 127.0.0.1 --port 8000 --max-model-len 4096
```

Then start the app with:

```zsh
export COURTSIDE_LLM_URL=http://127.0.0.1:8000
export COURTSIDE_LLM_MODEL=mlx-community/gemma-4-e2b-it-4bit
export COURTSIDE_RUNTIME_NOTE="vLLM-Metal <version>, <model revision>"   # so each explanation can be traced
uv run streamlit run src/courtside/app/main.py
```

Explanations are written when packets are loaded, so load them **after** the model is running (use
a fresh database, below). Without the model, everything else works; D7 flags just have no
explanation.

### Settings

| Variable | Default | What it does |
|---|---|---|
| `COURTSIDE_DB` | `data/courtside.db` | The database file. Point it at a new file for a clean start. |
| `COURTSIDE_LLM_URL` | not set (explanations off) | Local model server. Must be on this machine (`127.0.0.1` or `localhost`). |
| `COURTSIDE_LLM_MODEL` | server default | Model name to request. |
| `COURTSIDE_LLM_TIMEOUT`, `COURTSIDE_LLM_SEED` | built-in | Request timeout and sampling seed. |
| `COURTSIDE_RUNTIME_NOTE` | not set | Records the runtime and model version with each explanation. |
| `COURTSIDE_RESULTS` | `results` | Where test set results are read from. |
| `COURTSIDE_TAXONOMY_DIR` | `taxonomy` | Where the reason code list is read from. |

## Roles

| Role | Page | What they do |
|---|---|---|
| Reviewer | Review | **Step 1:** check a packet and tick every problem, with the AI's flags hidden. **Step 2:** decide on each problem the AI flagged that they didn't tick. |
| Referee | Settle disagreements | Picks between answer A and answer B (the reviewer's and the AI's, in random order) without knowing which is which. |
| Admin | Load packets, Results, Reason codes | Loads packets and sets the share picked for review, reads the results and the review log, and edits reason code wording. |

The login is a demo: there are no passwords, and names and roles are self-declared.

## Demo packets

`samples/` holds 10 hand-made packets. Their IDs don't reveal the problem; this is the key.

| Packet | Planted problem | AI flags |
|---|---|---|
| demo-01, demo-02 | none | none |
| demo-03 | D1: filed 44 days after the petition | D1 |
| demo-04 | D2: no Verified Waiver | D2 |
| demo-05 | D4: support ordered, no worksheet | D4 |
| demo-06 | D5: respondent didn't sign the worksheet | D5 |
| demo-07 | D7: case number on the decree differs | D7, with AI explanation |
| demo-08 | D13: arrearage, no Notice of Judgment | D13 |
| demo-09 | D13: lump-sum judgment worded unusually | none (the AI misses it) |
| demo-10 | D7: petitioner's name typo ("Castelalno") | D7, with AI explanation |

Good demo paths: **demo-10** shows the AI explanation; **demo-09** shows a miss that a referee settles.

## Test set and results

The test set was generated from a fixed seed and committed with a manifest of hashes, so any change
to the packets or answers is detected before scoring (ADR 0009, `docs/architecture/benchmark-contract.md`).
The AI's rules were frozen (git tag `rules-v0.1`) before the rules author saw the test set.

```zsh
uv run python -m courtside.eval benchmark          # score the test set, writes results/
uv run python -m courtside.benchgen --seed 20261113 --out <empty dir>   # regenerate it
```

**Result for `rules-v0.1`:** every planted problem was caught and every flag was right, across all
6 codes (223 of 223; likely range 98–100% overall, 89–100% per code). Read this with care: the
packets are clean structured data with no PDF or scanning step, and most planted problems are
structural. It shows the rules do what the reason code definitions say. It doesn't show how the AI
would do on real filings. The **Results** page shows the full table.

## Tests

```zsh
uv run pytest
```

## Repo layout

```
benchmark/        test set: manifest, packets, answers (v0.1)
decisions/        architecture decision records (ADRs 0001–0013)
docs/architecture prd.md (requirements), protocol.md (review protocol), benchmark-contract.md
prompts/          versioned prompts for the D7 explanation
results/          test set results
samples/          10 demo packets
src/courtside/    the package: packet models, rules, AI check, store, eval, generator, app
taxonomy/         reason code list (versioned JSON), its schema and change record
tests/            pytest suite
```

## Design rules

These come from the requirements; a change that breaks one doesn't ship.

- **Made-up data only.** Fictional parties; no real filings.
- **Flags never reject.** The AI never rejects or recommends rejection, and never raises group A codes.
- **Paperwork, not fairness.** Checks are present, missing or consistent; never whether terms are fair.
- **Every check cites its source.** No source, no reason code.
- **Rules first.** The AI model is used only where a rule can't decide, and only to explain.
- **Court-hosted model.** Packet content never goes to a public AI service.
- **Not tied to one e-filing product.** Codes follow court rules, not any vendor's screens.
- **Everything is recorded.** Each review logs the model version, flags, decision and reviewer.

## Status and limits

- Built: reason code list, review protocol, test set, rules for 6 codes, D7 explanations, dashboard,
  test set results.
- Not built yet: reading real PDF packets (the AI check reads structured JSON today).
- The live-review stage (a court running the protocol on its own systems) is designed, not run.
- The demo login proves nothing about identity; a court deployment would need real sign-in.
- On a hosted copy, the database may reset when the app restarts or sleeps.

## Team

Rishi Srikaanth (project owner: reason codes, protocol, rules, dashboard) and Manav Dhamani (test set
generator). See `decisions/` for why things are the way they are.
