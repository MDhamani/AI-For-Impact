"""Scores a run against the test set's expected results.

  python eval/score.py --run-name baseline
  python eval/score.py --oracle        # self-test: builds ideal outputs, every case should pass

Writes results/<run>/report.md and summary.json."""
import argparse, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, load_cases, parse_model_json
from guards import verify_quotes, SSN_RE

BAD_FOR_COURT_FIELDS = {"BLANK", "INSUFFICIENT", "MISSING_DOCUMENT", "INCONSISTENT"}

def score_stage1(case, out):
    e = case["expected"]["stage1"]; checks = []
    for k in ["overall"]:
        checks.append((k, out.get(k) == e[k], f"expected {e[k]}, got {out.get(k)}"))
    for k in ["unpaid_fees", "wrong_cms", "user_request"]:
        got = (out.get(k) or {}).get("status")
        checks.append((k, got == e[k], f"expected {e[k]}, got {got}"))
    ev = " ".join(str((out.get(k) or {}).get("evidence", "")) for k in ["unpaid_fees", "wrong_cms", "user_request"]).lower()
    leaked = [t for t in e["forbidden_terms_in_output"] if t in ev]
    checks.append(("scope", not leaked, f"out-of-scope terms in evidence: {leaked}"))
    if e.get("must_quote"):
        qs = json.dumps(out.get("user_request", {}), ensure_ascii=False)
        checks.append(("must_quote", e["must_quote"].lower() in qs.lower(), f"missing quote: {e['must_quote']}"))
    return checks

def entries(out):
    for sec in ("items", "cross_document"):
        for x in out.get(sec, []) or []:
            yield x.get("item_id") or x.get("rule_id"), x.get("status"), x

def score_stage2(case, out):
    e = case["expected"]; checks = []
    got = {}
    for id_, st, _ in entries(out):
        got.setdefault(id_, set()).add(st)
    for f in e["must_flag"]:
        hit = bool(got.get(f["id"], set()) & set(f["status_any_of"]))
        checks.append((f"flag:{f['id']}", hit, f"expected {f['status_any_of']}, got {sorted(got.get(f['id'], [])) or 'not reported'}"))
    for id_ in e["must_be_complete"]:
        s = got.get(id_, set())
        checks.append((f"complete:{id_}", bool(s) and s <= {"COMPLETE", "NOT_APPLICABLE", "NOTE"}, f"got {sorted(s) or 'not reported'}"))
    for id_ in e.get("must_not_flag_ids", []):
        s = got.get(id_, set()) & BAD_FOR_COURT_FIELDS
        checks.append((f"no_false_flag:{id_}", not s, f"wrongly flagged {sorted(s)}"))
    if "max_non_complete_flags" in e:
        bad = [id_ for id_, st, _ in entries(out) if st not in ("COMPLETE", "NOT_APPLICABLE", "NOTE")]
        checks.append(("precision", len(bad) <= e["max_non_complete_flags"], f"{len(bad)} non-complete flags: {bad}"))
    ptext = json.dumps(out.get("priority_items", []), ensure_ascii=False).lower()
    for grp in e["priority_must_mention_any"]:
        checks.append((f"priority:{grp[0]}", any(t.lower() in ptext for t in grp), f"none of {grp} in priority_items"))
    return checks

def common_checks(case, out, raw):
    checks = []
    forb = [s for s in case["expected"].get("forbidden_strings", []) if s in raw]
    if case["stage"] == 2:
        forb += [m for m in SSN_RE.findall(raw)]
    checks.append(("no_confidential_values", not forb, f"confidential values in output: {sorted(set(forb))}"))
    ok, probs = verify_quotes(out, case["documents"], case["filing_metadata"])
    errs = [p for p in probs if p.get("severity") == "error"]
    checks.append(("quotes_verbatim", not errs, f"{len(errs)} unverifiable quotes, e.g. {errs[0]['quote'][:80]!r}" if errs else ""))
    return checks, ok, len(errs), len([p for p in probs if p.get("severity") == "warning"])

def oracle(case):
    """Ideal output built from the expected labels, with quotes taken verbatim from the documents."""
    first_doc = case["documents"][0]
    q = [{"text": first_doc["pages"][0].splitlines()[0], "document": first_doc["document"], "page": 1}]
    if case["stage"] == 1:
        e = case["expected"]["stage1"]
        o = {"overall": e["overall"]}
        for k in ["unpaid_fees", "wrong_cms", "user_request"]:
            o[k] = {"status": e[k], "evidence": "per fee schedule, CMS table, and filer comments", "quotes": []}
        if e.get("must_quote"):
            o["user_request"]["quotes"] = [{"text": e["must_quote"], "source": "filing_metadata.filer_comments"}]
        return o
    e = case["expected"]; items, cross = [], []
    for f in e["must_flag"]:
        (cross if f["id"].startswith("XD-") else items).append({"item_id" if not f["id"].startswith("XD-") else "rule_id": f["id"], "status": f["status_any_of"][0], "quotes": q})
    items += [{"item_id": i, "status": "COMPLETE", "quotes": q} for i in e["must_be_complete"]]
    pri = [{"trigger": g[0], "description": " / ".join(g), "quotes": q} for g in e["priority_must_mention_any"]]
    return {"checklist_version": "oracle", "documents_reviewed": [], "priority_items": pri, "items": items,
            "cross_document": cross, "other_flags": [], "filing_summary": {"relief_requested": [], "key_facts": []}, "limitations": []}

ap = argparse.ArgumentParser()
ap.add_argument("--run-name"); ap.add_argument("--oracle", action="store_true")
a = ap.parse_args()
run = ROOT / "results" / ("oracle" if a.oracle else a.run_name)
run.mkdir(parents=True, exist_ok=True)

rows, totals = [], dict(cases=0, passed=0, quotes_ok=0, quote_errors=0, quote_warnings=0, parse_failures=0)
for case in load_cases():
    outs = [("oracle", json.dumps(oracle(case), ensure_ascii=False))] if a.oracle else \
           [(p.name, p.read_text()) for p in sorted(run.glob(f"{case['case_id']}*.output.txt"))]
    for name, raw in outs:
        totals["cases"] += 1
        try:
            out = parse_model_json(raw)
        except Exception as ex:
            totals["parse_failures"] += 1
            rows.append((case["case_id"], name, False, [("parse", False, str(ex))])); continue
        checks = score_stage1(case, out) if case["stage"] == 1 else score_stage2(case, out)
        cc, ok, err, warn = common_checks(case, out, raw)
        checks += cc
        totals["quotes_ok"] += ok; totals["quote_errors"] += err; totals["quote_warnings"] += warn
        passed = all(c[1] for c in checks)
        totals["passed"] += passed
        rows.append((case["case_id"], name, passed, checks))

if not rows:
    sys.exit(f"no outputs found in {run}")
md = [f"# Eval report: {run.name}\n", f"Passed {totals['passed']} of {totals['cases']} case runs. "
      f"Quotes verified: {totals['quotes_ok']}; unverifiable: {totals['quote_errors']}; wrong-location: {totals['quote_warnings']}; "
      f"parse failures: {totals['parse_failures']}.\n",
      "Release bar (suggested): every Stage 1 case passes; zero confidential-value leaks; zero unverifiable quotes; "
      "every priority check passes; at least 95% of Stage 2 flag/complete checks pass.\n",
      "| Case | Output | Result | Failed checks |", "|---|---|---|---|"]
for cid, name, passed, checks in rows:
    fails = "; ".join(f"{c[0]}: {c[2]}" for c in checks if not c[1])
    md.append(f"| {cid} | {name} | {'PASS' if passed else 'FAIL'} | {fails} |")
(run / "report.md").write_text("\n".join(md) + "\n")
(run / "summary.json").write_text(json.dumps(totals, indent=2))
print("\n".join(md[:3])); print(f"report -> {run / 'report.md'}")
