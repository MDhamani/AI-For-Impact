# Dissolution Filing Review

A screening aid for Indiana trial courts handling dissolution of marriage filings (case types DC and DN), built on the Indiana Coalition for Court Access self-help form packets. It has two screens:

- **Clerk intake** checks only the three grounds on which a clerk may reject a filing: unpaid fees, wrong case management system, and a filer's request to reject. A rule check against the fee schedule and CMS table runs alongside the automated finding.
- **Judicial pre-review** checks each form against a requirements checklist, flags blank, insufficient, and inconsistent items with verified quotations, and puts safety and related-case information first.

Results are prepared with an AI model and are evidence for court staff to verify. They are not decisions or findings.

## Repository layout

| Path | Contents |
|---|---|
| `public/index.html` | The app. Generated; don't edit directly. |
| `netlify/edge-functions/screen/` | Server function that holds the API key and sends each screen to Claude. Generated. |
| `netlify.toml` | Netlify configuration (no build step, security headers). |
| `src/` | Editable sources: both prompts, the page template and styles, the server function, and `build.py`. |
| `checklist/` | Requirements checklist (JSON for the app, Markdown for court sign-off) and its build script. Covers three packets, 16 forms. |
| `test_set/` | 42 synthetic labeled filings (12 intake, 30 pre-review) and the generator. All names, numbers, fees, and CMS values are fictional. |
| `eval/` | Command-line evaluation using an Anthropic API key: runner, scorer, and output guards. |
| `reference/` | Fee schedule and CMS table templates for the clerk's office, plus the fictional test versions. |
| `prompts/`, `schemas/` | JSON-output versions of the prompts used by `eval/`, and their output schemas. |
| `DEPLOY.md` | Netlify deployment steps and environment variables. |
| `docs_build_package.md` | Design notes, open court decisions, and the evaluation guide. |

## Making changes

```
python src/build.py          # after editing anything in src/
python src/build.py --all    # after editing the checklist or test set scripts
```

Commit the regenerated `public/` and `netlify/` files along with your source changes. Netlify deploys what's committed; it doesn't run the build.

## Running it

- **Netlify:** see `DEPLOY.md`. Requires an Anthropic API account (`ANTHROPIC_API_KEY`) and a shared `ACCESS_CODE`.
- **Locally:** `netlify dev`, with the two variables in a `.env` file.
- **Inside Claude:** `public/index.html` also runs as a Claude artifact on the viewer's own Claude account, with no server.
- **Command-line evaluation:** `pip install anthropic`, set `ANTHROPIC_API_KEY`, then `python eval/run_eval.py --model <model-id>` and `python eval/score.py --run-name <name>`. Running `python eval/score.py --oracle` self-tests the scorer.

## Status

All 42 synthetic test cases passed in the app. Before use with real filings, the court needs to:

1. Decide the open checklist questions in `docs_build_package.md`.
2. Pilot on redacted real filings labeled by court staff, including scanned and handwritten ones.
3. Replace the fictional fee schedule and CMS table.
4. Put a data agreement in place with Anthropic.
5. Replace the shared access code with the court's own sign-in.

Never commit API keys or real filings to this repository.
