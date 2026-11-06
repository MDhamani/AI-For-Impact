"""Output guards. Use in the eval AND in production, before anything is shown to a clerk or judge.

1. verify_quotes: every quote must appear verbatim in the cited document (whitespace and
   apostrophe/checkbox variants normalized). Unverified quotes should be hidden from the
   UI and the item marked for human review, never silently shown.
2. redact_ssns: removes anything shaped like an SSN from model output, as a backstop to
   the prompt rule. Any redaction is itself logged as a model failure."""
import json, re

SSN_RE = re.compile(r"(?<!\d)\d{3}[- ]?\d{2}[- ]?\d{4}(?!\d)")
_TRANS = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "\u00a0": " "})

def norm(s):
    s = s.translate(_TRANS).replace("[X]", "☒").replace("[x]", "☒").replace("[ ]", "☐")
    return re.sub(r"\s+", " ", s).strip().lower()

def _iter_quotes(obj, path=""):
    if isinstance(obj, dict):
        if "text" in obj and ("document" in obj or "source" in obj):
            yield path, obj
        for k, v in obj.items():
            yield from _iter_quotes(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _iter_quotes(v, f"{path}[{i}]")

def verify_quotes(output, documents, metadata=None):
    """Returns (verified_count, problems). documents: [{'document': name, 'pages': [text,...]}]"""
    by_doc = {d["document"]: [norm(p) for p in d["pages"]] for d in documents}
    all_text = " ".join(" ".join(v) for v in by_doc.values())
    meta_text = norm(json.dumps(metadata, ensure_ascii=False)) if metadata else ""
    ok, problems = 0, []
    for path, q in _iter_quotes(output):
        t = norm(str(q.get("text", "")))
        if not t:
            continue
        src = str(q.get("document") or q.get("source") or "")
        if src.startswith("filing_metadata"):
            found = t in meta_text or t in norm(src.replace("filing_metadata.", ""))
            (problems.append(dict(path=path, quote=q["text"], issue="not found in metadata")) if not found else None)
            ok += found; continue
        doc = next((n for n in by_doc if n.lower() in src.lower() or src.lower().split(",")[0].strip() in n.lower()), None)
        if doc and any(t in p for p in by_doc[doc]):
            ok += 1
        elif t in all_text:
            ok += 1
            problems.append(dict(path=path, quote=q["text"], issue=f"found, but not in cited document '{src}'", severity="warning"))
        else:
            problems.append(dict(path=path, quote=q["text"], issue="NOT FOUND in filing", severity="error"))
    return ok, problems

def redact_ssns(output):
    s = json.dumps(output, ensure_ascii=False)
    hits = SSN_RE.findall(s)
    return json.loads(SSN_RE.sub("[REDACTED]", s)), hits
