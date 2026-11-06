"""Shared helpers: load files, render documents and prompts."""
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

def load_json(p): return json.loads(pathlib.Path(p).read_text())

def load_cases(stage=None, ids=None):
    cases = [load_json(p) for p in sorted((ROOT / "test_set" / "cases").glob("*.json"))]
    if stage: cases = [c for c in cases if c["stage"] == stage]
    if ids: cases = [c for c in cases if c["case_id"] in ids]
    return cases

def render_documents(docs):
    """Documents as the model sees them. In production, replace page text with the
    e-filing system's extracted/OCR text, keeping the same structure."""
    out = []
    for d in docs:
        pages = "\n".join(f'<page number="{i+1}">\n{t}\n</page>' for i, t in enumerate(d["pages"]))
        out.append(f'<document name="{d["document"]}" pages="{len(d["pages"])}">\n{pages}\n</document>')
    return "\n".join(out)

def build_prompt(case, checklist_path=None, fee_path=None, cms_path=None):
    md = json.dumps(case["filing_metadata"], indent=2)
    docs = render_documents(case["documents"])
    if case["stage"] == 1:
        t = (ROOT / "prompts" / "stage1_clerk_intake.md").read_text()
        fee = (pathlib.Path(fee_path) if fee_path else ROOT / "reference" / "test_fee_schedule.json").read_text()
        cms = (pathlib.Path(cms_path) if cms_path else ROOT / "reference" / "test_cms_table.json").read_text()
        return (t.replace("{{FEE_SCHEDULE}}", fee).replace("{{CMS_TABLE}}", cms)
                 .replace("{{FILING_METADATA}}", md).replace("{{DOCUMENTS}}", docs))
    t = (ROOT / "prompts" / "stage2_judicial_prereview.md").read_text()
    ck = json.loads((pathlib.Path(checklist_path) if checklist_path else ROOT / "checklist" / "checklist_family_law_dissolution.json").read_text())
    ct = case["filing_metadata"].get("case_type_selected")
    if ct in ck["packets"]:  # send only the forms for this packet; keeps the prompt smaller and focused
        ck["forms"] = [f for f in ck["forms"] if ct in f["packets"]]
        ck["packets"] = {ct: ck["packets"][ct]}
    ck = json.dumps(ck, ensure_ascii=False)
    return t.replace("{{FILING_METADATA}}", md).replace("{{CHECKLIST}}", ck).replace("{{DOCUMENTS}}", docs)

def parse_model_json(text):
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1].rsplit("```", 1)[0]
    s, e = t.find("{"), t.rfind("}")
    return json.loads(t[s:e + 1])
