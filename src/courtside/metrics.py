"""Audit metrics (protocol §5): pure functions over a Store's per-cell rows.

A cell is one packet and one code. Its reference answer is the adjudicated answer, or
the blind answer when blind and AI agree. Disagreements nobody adjudicated yet are
pending: left out of the counts and reported as `pending`.
"""

import math
from typing import NamedTuple

from courtside.llm import AnnotationLabel
from courtside.store import MissingRun, Store
from courtside.taxonomy import Status, Taxonomy, Tier
from courtside.taxonomy_edit import classify, classify_code, version_key


def _binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p), 0 < p < 1, summed in log space so big n is safe."""
    log_p, log_q = math.log(p), math.log1p(-p)
    total = 0.0
    for i in range(k + 1):
        log_pmf = (
            math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
            + i * log_p + (n - i) * log_q
        )
        total += math.exp(log_pmf)
    return min(total, 1.0)


def _bisect(f, target: float) -> float:
    """Find p in (0, 1) where the decreasing function f(p) crosses target."""
    lo, hi = 0.0, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if f(mid) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Two-sided exact binomial interval for k successes out of n."""
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= k <= n:
        raise ValueError("k must be between 0 and n")
    half = alpha / 2
    # lower: p where P(X >= k) = half, i.e. 1 - cdf(k-1) rises through half
    lower = 0.0 if k == 0 else _bisect(lambda p: _binom_cdf(k - 1, n, p), 1 - half)
    # upper: p where P(X <= k) = half; cdf falls as p grows
    upper = 1.0 if k == n else _bisect(lambda p: _binom_cdf(k, n, p), half)
    return lower, upper


def _reference(cell: dict) -> bool | None:
    """Adjudicated answer, else the shared answer, else None (still pending)."""
    if cell["adjudicated"] is not None:
        return cell["adjudicated"]
    if cell["blind_present"] == cell["ai_flagged"]:
        return cell["blind_present"]
    return None


def _scored_codes(taxonomy: Taxonomy) -> set[str]:
    # provisional, advisory and retired codes are reported apart (protocol §5)
    return {c.code for c in taxonomy.codes if c.status == Status.ACTIVE and c.tier != Tier.ADVISORY}


class Recount(NamedTuple):
    """Where counting restarts after taxonomy edits (ADR 0011 "Recount scope")."""

    codes: dict[str, str]  # code -> earliest version its definition is unchanged from
    miss_rate: str  # version of the last MINOR edit overall


def recount_since(history: list[Taxonomy]) -> Recount:
    """From the version history (oldest first): where each code's count and the miss rate start.

    A MINOR edit (definition change or new code) restarts that code's count and the overall
    miss rate. PATCH edits (wording) restart nothing. A MAJOR change (developer-made) restarts
    every metric: every code and the miss rate start at that version (protocol section 5).
    """
    first = history[0].taxonomy_version
    codes = {c.code: first for c in history[0].codes}
    miss_rate = first
    for old, new in zip(history, history[1:]):
        version = new.taxonomy_version
        level = classify(old, new)
        if level == "major":
            codes = {c.code: version for c in new.codes}
            miss_rate = version
            continue
        if level == "minor":
            miss_rate = version
        before = {c.code: c for c in old.codes}
        for c in new.codes:
            if classify_code(before.get(c.code), c) in ("minor", "major"):
                codes[c.code] = version
    return Recount(codes, miss_rate)


def _scored_cells(
    store: Store, taxonomy: Taxonomy, since: Recount | None = None, overall: bool = False
) -> list[dict]:
    """Checked cells of scored codes. With `since`, only reviews from that version onward.

    Per-code metrics use each code's own version; `overall` uses the last-MINOR version.
    """
    scored = _scored_codes(taxonomy)
    cells = [c for c in store.cells() if c["checked"] and c["code"] in scored]
    if since is None:
        return cells

    def counts(cell: dict) -> bool:
        start = since.miss_rate if overall else since.codes.get(cell["code"])
        # numeric compare: 0.9.0 is before 0.10.0
        return start is None or version_key(cell["taxonomy_version"]) >= version_key(start)

    return [c for c in cells if counts(c)]


def _prop(k: int, n: int) -> tuple[float | None, tuple[float, float] | None]:
    # no cells means no proportion, not a zero
    return (k / n, clopper_pearson(k, n)) if n else (None, None)


def per_code_recall(
    store: Store, taxonomy: Taxonomy, since: Recount | None = None
) -> dict[str, dict]:
    """Recall per scored code, with pending cells. Codes with no defect and none pending are left out."""
    counts: dict[str, list[int]] = {}
    for cell in _scored_cells(store, taxonomy, since):
        ref = _reference(cell)
        row = counts.setdefault(cell["code"], [0, 0, 0])
        if ref is None:
            row[2] += 1
        elif ref is True:
            row[0 if cell["ai_flagged"] else 1] += 1
    out = {}
    for code, (tp, fn, pending) in sorted(counts.items()):
        if tp + fn + pending == 0:
            continue
        recall, ci = _prop(tp, tp + fn)
        out[code] = {"tp": tp, "fn": fn, "recall": recall, "ci": ci, "pending": pending}
    return out


def field_miss_rate(store: Store, taxonomy: Taxonomy, since: Recount | None = None) -> dict:
    """Missed defective cells over all defective cells in scored codes."""
    cells = _scored_cells(store, taxonomy, since, overall=True)
    defective = [c for c in cells if _reference(c) is True]
    missed = [c for c in defective if not c["ai_flagged"]]
    rate, ci = _prop(len(missed), len(defective))
    return {
        "missed": len(missed),
        "defective": len(defective),
        "rate": rate,
        "ci": ci,
        "packets_with_miss": len({c["packet_id"] for c in missed}),
        "pending": sum(1 for c in cells if _reference(c) is None),
    }


def _precision_of(cells: list[dict]) -> dict:
    flagged = [c for c in cells if c["ai_flagged"]]
    judged = [c for c in flagged if _reference(c) is not None]
    confirmed = sum(1 for c in judged if _reference(c) is True)
    value, ci = _prop(confirmed, len(judged))
    # only AI-flagged cells can move precision, so only those count as pending here
    return {
        "confirmed": confirmed,
        "flagged": len(judged),
        "value": value,
        "ci": ci,
        "pending": len(flagged) - len(judged),
    }


def precision(store: Store, taxonomy: Taxonomy) -> dict:
    """AI-flagged scored cells the reference confirms, over all those with a reference."""
    return _precision_of(_scored_cells(store, taxonomy))


def per_code_precision(
    store: Store, taxonomy: Taxonomy, since: Recount | None = None
) -> dict[str, dict]:
    """Precision per scored code. Codes the AI never flagged are left out."""
    by_code: dict[str, list[dict]] = {}
    for cell in _scored_cells(store, taxonomy, since):
        by_code.setdefault(cell["code"], []).append(cell)
    out = {code: _precision_of(cells) for code, cells in sorted(by_code.items())}
    return {c: v for c, v in out.items() if v["flagged"] + v["pending"] > 0}


def not_checked_by_ai(store: Store, taxonomy: Taxonomy) -> dict:
    """Defective cells in codes outside the scored set, or that the run didn't check.

    Also counts errored cells (any reference) apart, so a broken rule shows up on its own.
    """
    scored = _scored_codes(taxonomy)
    by_code: dict[str, int] = {}
    errored = 0
    for cell in store.cells():
        if cell["run_status"] == "errored":
            errored += 1
        if _reference(cell) is True and not (cell["checked"] and cell["code"] in scored):
            by_code[cell["code"]] = by_code.get(cell["code"], 0) + 1
    return {"by_code": dict(sorted(by_code.items())), "errored": errored}


def automation_bias(store: Store) -> dict:
    """Changes toward the AI after the reveal, and how many adjudication says were wrong."""
    # a change counts only if the reviewer left their blind answer for the AI's answer
    changes = [
        c for c in store.cells()
        if c["final_present"] != c["blind_present"] and c["final_present"] == c["ai_flagged"]
    ]
    # only adjudicated cells can be judged wrong
    wrong = [
        c for c in changes
        if c["adjudicated"] is not None and c["adjudicated"] != c["final_present"]
    ]
    return {"changes": len(changes), "wrong": len(wrong)}


def comment_count(store: Store) -> dict:
    """Reviews flagged 'doesn't fit', out of all locked reviews."""
    reviews = store.review_comment_flags()
    return {"doesnt_fit": sum(reviews), "total_reviews": len(reviews)}


def llm_label_acceptance(store: Store) -> dict:
    """How often reviewers accepted a D7 flag, by the label the LLM gave it (ADR 0010).

    Explain-only: this is not recall, not label accuracy, and not scored in Phase A. It looks at
    D7 flags shown in a locked review's reveal (the reviewer marked D7 absent) that carry an ok
    note. One unit is one review and one label, so several flags with the same label on one
    packet don't inflate the interval. On its latest decisions a unit is `undecided` if any of
    its flags has no decision yet; otherwise `accepted` if all its flags were confirmed,
    `dismissed` if all were dismissed, and `mixed` if some of each. The rate is
    accepted / (accepted + dismissed) with an exact interval; mixed and undecided units are
    counts only. Errored and not_run notes are counted per shown flag.
    """
    # [accepted units, dismissed units, mixed units]
    by_label = {l.value: [0, 0, 0] for l in AnnotationLabel}
    undecided = errored = not_run = 0
    for review in store.reviews():
        if review["locked_at"] is None:
            continue
        rid = review["review_id"]
        try:
            notes = {n["flag_id"]: n for n in store.annotations_for_review(rid)}
        except MissingRun:
            continue
        decisions = store.reveal_decisions(rid)
        outcomes: dict[str, list[str | None]] = {}  # label -> each flag's decision, None if undecided
        for flag in store.differing_flags(rid):
            note = notes.get(flag["flag_id"])
            if note is None:
                continue
            if note["status"] == "errored":
                errored += 1
            elif note["status"] == "not_run":
                not_run += 1
            elif note["label"] in by_label:  # a label this code doesn't know is skipped
                outcomes.setdefault(note["label"], []).append(decisions.get(flag["flag_id"]))
        for label, seen in outcomes.items():
            if None in seen:
                undecided += 1
            else:
                by_label[label][0 if set(seen) == {"confirm"} else 1 if set(seen) == {"dismiss"} else 2] += 1
    out = {}
    for label, (confirmed, dismissed, mixed) in by_label.items():
        rate, ci = _prop(confirmed, confirmed + dismissed)
        out[label] = {
            "confirmed": confirmed, "dismissed": dismissed, "mixed": mixed, "rate": rate, "ci": ci,
        }
    return {"by_label": out, "undecided": undecided, "errored": errored, "not_run": not_run}
