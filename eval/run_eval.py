"""Runs test cases through the model and saves raw outputs.

  pip install anthropic
  export ANTHROPIC_API_KEY=...
  python eval/run_eval.py --model <model-id> --run-name baseline
  python eval/run_eval.py --dry-run            # writes rendered prompts only, no API calls

Model IDs: see https://docs.claude.com/en/docs/about-claude/models/overview
"""
import argparse, json, os, pathlib, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, load_cases, build_prompt

ap = argparse.ArgumentParser()
ap.add_argument("--model", default=os.environ.get("SCREEN_MODEL"))
ap.add_argument("--run-name", default=time.strftime("run-%Y%m%d-%H%M%S"))
ap.add_argument("--stage", type=int, choices=[1, 2])
ap.add_argument("--cases", nargs="*")
ap.add_argument("--repeats", type=int, default=1, help="run each case N times to measure consistency")
ap.add_argument("--max-tokens", type=int, default=16000)
ap.add_argument("--dry-run", action="store_true")
a = ap.parse_args()

out = ROOT / "results" / a.run_name
out.mkdir(parents=True, exist_ok=True)
cases = load_cases(a.stage, a.cases)

if a.dry_run:
    for c in cases:
        (out / f"{c['case_id']}.prompt.txt").write_text(build_prompt(c))
    print(f"wrote {len(cases)} prompts to {out}"); sys.exit()

if not a.model: sys.exit("set --model or SCREEN_MODEL")
import anthropic
client = anthropic.Anthropic()
meta = dict(model=a.model, started=time.strftime("%Y-%m-%d %H:%M:%S"), repeats=a.repeats)
for c in cases:
    prompt = build_prompt(c)
    for r in range(a.repeats):
        resp = client.messages.create(model=a.model, max_tokens=a.max_tokens, temperature=0,
                                      messages=[{"role": "user", "content": prompt}])
        text = "".join(b.text for b in resp.content if b.type == "text")
        name = c["case_id"] + (f".r{r+1}" if a.repeats > 1 else "")
        (out / f"{name}.output.txt").write_text(text)
        print(f"{name}: {resp.usage.input_tokens} in / {resp.usage.output_tokens} out")
(out / "run_meta.json").write_text(json.dumps(meta, indent=2))
print(f"done -> {out}\nnext: python eval/score.py --run-name {a.run_name}")
