# 6. Client handoff materials

Team 12 (Rishi Srikaanth, Manav Dhamani, Jonah Chang, Noelle Marcel, Abigail Oliver, Catherine Baeta) · Courtside Assist · 2026-12-17

**Code key:** D1 waiting period (filed before day 60) · D2 hearing waiver missing or unsigned · D4 child support worksheet missing · D5 worksheet not signed by both · D7 caption mismatch (names, case number or court differ between documents) · D11 separate proposed order missing (provisional, not checked) · D12 Notice of Trial Calendar Status missing (provisional, not checked) · D13 money judgment without a Notice of Judgment. "Q" numbers are open questions in the requirements document. The full list of 28 codes is in Section 2.

## 6.1 What we're handing over

| Item | Where | Licence / access |
|---|---|---|
| Live demo (synthetic data only) | https://ai-for-impact.streamlit.app | Open; demo login |
| Source code, rules, app, tests | https://github.com/MDhamani/AI-For-Impact | Public repository; no credentials in it |
| Reason codes (versioned JSON + schema + edit log) | `taxonomy/` | — |
| Evaluation protocol | `docs/architecture/protocol.md` | — |
| Requirements, process map, open questions | `docs/architecture/prd.md` | — |
| Decision records | `decisions/` | — |
| Test set (260 packets, answers, hash manifest) and generator | `benchmark/`, `src/courtside/benchgen/` | — |
| Official test-set result (rules 0.1.0) | `results/phase-a-0.1.0-….json` | — |
| Edge-case and stress suite (81 cases) | `scripts/stress_test.py` | — |
| 10 demo packets with an answer key | `samples/` | — |
| These handoff documents | `docs/handoff/` | — |

## 6.2 Try it in 5 minutes (hosted demo)

1. Open https://ai-for-impact.streamlit.app. **Log in:** type any name and pick a role. There are no passwords, because every packet is fictional.
2. **As Admin → Load packets.** Set the review share to **100** (default 50) and press **Load the 10 demo packets**. Each packet is checked by the tool right away, and the share decides which packets go to human review.
3. **As Reviewer → Review.** Open a packet and tick every problem you find. The tool's flags are hidden at this stage. Submit: your answer is now locked. Then accept or reject each flag you didn't tick, and press **Finish review**. The app drafts a note for the filer citing the rule, which staff confirm before it's sent.
4. **As Referee** (use a *different* name, since nobody referees their own review) **→ Settle disagreements.** You see answers A and B without knowing which is the tool. Pick one.
5. **As Admin → Results.** *Live reviews* shows disputes and misses; *Test set results* shows the per-code table; *Review log* shows who reviewed what, when, what the tool flagged and the final decision.

**Useful packets:** `demo-09` is a deliberate miss (tick D13; a referee settles it). `demo-10` shows the model's explanation, but only with the local model running. The **Guide** page in the app walks through every screen.

Hosted-demo caveats: no local model (D7 flags have no explanation there), and the database can reset when the app sleeps.

## 6.3 Run it locally

Needs Python 3.13 and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/MDhamani/AI-For-Impact.git
cd AI-For-Impact
uv sync
uv run streamlit run src/courtside/app/main.py     # opens http://localhost:8501
uv run pytest                                      # 777 tests
uv run python -m courtside.eval benchmark          # rescore the test set
uv run python scripts/stress_test.py               # 81 edge cases, false flags and misses per code
```

Optional local model for D7 explanations (Mac with vLLM-Metal; a court would point this at its own hosted model):

```sh
vllm serve mlx-community/gemma-4-e2b-it-4bit --host 127.0.0.1 --port 8000 --max-model-len 4096
export COURTSIDE_LLM_URL=http://127.0.0.1:8000
export COURTSIDE_LLM_MODEL=mlx-community/gemma-4-e2b-it-4bit
```

The app refuses any model URL that isn't on the same machine (`127.0.0.1` or `localhost`), so packet text can't be sent to a public service by mistake. Settings (`COURTSIDE_DB`, `COURTSIDE_TAXONOMY_DIR`, `COURTSIDE_RESULTS` and others) are listed in the repo README.

## 6.4 Staff guide

| Role | Screen | Does | Must not |
|---|---|---|---|
| **Reviewer** | Review | Step 1: code the whole packet with the flags hidden, then lock it. Step 2: accept or reject each flag on codes they marked absent. Use "problem no code covers" plus a comment when nothing fits. | Look at the tool's output before locking; referee their own review |
| **Referee** | Settle disagreements | Choose answer A or B for each disputed code | Try to work out which answer is the tool |
| **Admin** | Load packets, Results, Reason codes | Set the sampling share; read results and the log; edit code wording | Edit a code's *meaning* without accepting that its counts restart (6.6) |

What a flag is: a note that a problem *may* be present, with the evidence and the rule it relies on. **It is never a rejection.** Staff decide every outcome.

## 6.5 Developer guide

**Add or change a rule** (design record 0012)
1. Write one function in `src/courtside/rules/<code>.py`, decorated with `@rule("<CODE>")`. It returns a list of `Flag`s with evidence and a source citation, or `NOT_APPLICABLE` when its precondition fails. It must not call other rules.
2. Import it in `src/courtside/rules/__init__.py` (`load_rules`).
3. Add tests in `tests/test_rules_<code>.py`, including edge cases like those in Section 1.2.
4. Bump `RULES_VERSION` in `src/courtside/prescan.py`, commit, and tag a frozen copy (as with `rules-v0.1`).
5. The code must exist in the taxonomy with `prescan_may_raise: true` and method `rule` or `hybrid`. Tier A codes are refused by the engine.

**Add test-set coverage** (design record 0009, `docs/architecture/benchmark-contract.md`)

- Add variants in `src/courtside/benchgen/variants.py`, then generate a **new version** from a clean commit:
  `uv run python -m courtside.benchgen --seed <seed> --out <empty dir>`.
- Commit the manifest first, then packets and answers. Never edit v0.1 in place; the scorer refuses to score a changed set.
- Ideally someone other than the rules author writes the variants.

**Score a version:** `uv run python -m courtside.eval benchmark` writes `results/phase-a-<version>-<commit>.json`; the Results page reads the newest.

**Edit the reason codes** (design record 0011): use Admin → Reason codes in the app, or edit a new versioned JSON file. Every save is schema-checked and logged (who, when, old/new value, reason).

## 6.6 Code list versions

| Change | Version bump | Effect on the study |
|---|---|---|
| Wording only (title, comment template, URL, pinpoint) | PATCH (0.1.0 → 0.1.1) | Counts continue |
| A definition changes or a code is added | MINOR (0.1.x → 0.2.0) | That code's recall restarts; the overall miss rate restarts |
| A code is removed or changes tier | MAJOR | All metrics restart |

Earlier results are kept and labeled with their taxonomy version. Codes an admin adds are manual-only, and stay out of the tool's recall until a rule and test-set packets exist.

## 6.7 Rules that don't change

1. **Synthetic data only** for development; real packets stay on court systems.
2. **Flags never reject**, the pre-scan never raises tier A, and a person decides every outcome.
3. **Completeness, not substance:** never code the fairness of terms or best interests.
4. **Every check cites its source.** No source, no code.
5. **Rules first;** a language model only for fuzzy checks, and it may add or explain, never remove.
6. **Court-hosted model.** Packet content never goes to a public AI service.
7. **Platform-neutral codes,** tied to rules, not to any vendor's screens.
8. **Log accountability:** model version, flags, reviewer decision and reviewer identity for every review.

## 6.8 Pilot checklist

**Days 1–7: Charter**

- [ ] OJA names a pilot lead and a steering group
- [ ] One-page charter: scope (D1, D2, D4, D5, D7, D13), roles, data handling, decision rule
- [ ] OJA sets the recall threshold for D1/D2/D4 and the field-miss limit k **before any review**

**Days 8–14: Readiness**

- [ ] Court-approved environment running the app (6.3), with named accounts
- [ ] Packet intake path agreed (staff-entered structured fields recommended; Section 5.3)
- [ ] Baseline timestamps started: received, first review, returned or cured, decree entered
- [ ] Rule fixes from Section 5.4 made and rescored; caption-matching and property-settlement questions decided; rules version recorded in the charter
- [ ] Every cited rule checked against Allen's local-rule amendments that take effect 2027-01-01

**Days 15–30: Training and dry run**

- [ ] Reviewers and referee trained on the 10 demo packets (6.2) and the test set
- [ ] One full mock review: blind pass → reveal → referee → Results

**Days 31–90: Shadow pilot**

- [ ] Sample at receipt; blind pass locked before the reveal; disputes sent to the referee
- [ ] Every packet still reviewed in full; flags advisory
- [ ] Weekly check of the Results page: pending disputes, "problem no code covers" count

**Day 90: Decision**

- [ ] Report: per-code misses, precision, automation bias, reviewer minutes, recommendation
- [ ] OJA: adopt, extend or stop

## 6.9 Maintenance

| Question | Answer |
|---|---|
| What has to be maintained? | A Python 3.13 app built from open-source parts (Streamlit, Pydantic), one database file and the reason-code list. There are no paid services or licences. The language model is optional. |
| Who can maintain it? | One developer comfortable with Python and automated tests, such as court IT staff or a contractor. No machine-learning expertise is needed, because the checks are plain rules. |
| How much effort? | A new check is one function plus tests, usually a day's work with test-set variants. Day to day, the app needs no attention beyond normal server upkeep. |
| What's recurring? | A rules review once a year and whenever a cited rule changes (Allen's amendments take effect 2027-01-01). Each change gets a version bump and a fresh test-set run (6.5, 6.6). |
| How is knowledge kept? | The design records explain why each part works the way it does, the 777 automated tests and the 81-case edge-case suite catch regressions, and every run records the rules version and code commit. |
| Who decides? | OJA names a long-term maintainer by day 90. If needed, Team 12 trains that person and court staff on the code, the tests and the release steps (6.5, 6.6). |

## 6.10 Team

Team 12, AI for Impact, Northeastern University (Fall 2026): Rishi Srikaanth (project owner: reason codes, protocol, rules, dashboard), Manav Dhamani (test-set generator, viewer, hosted deployment), Jonah Chang, Noelle Marcel, Abigail Oliver and Catherine Baeta. During the pilot, Team 12 provides training and aggregate analysis. Questions about the code can be raised as issues on the GitHub repository.
