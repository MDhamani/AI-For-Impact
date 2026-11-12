"""Rule engine for the pre-scan (ADR 0012).

One function per code, a registry, preconditions and a precedence pass.
Rules never call each other, so each code's result stands alone.
"""

import functools
import subprocess
from collections.abc import Callable
from pathlib import Path

from pydantic import Field

from courtside._base import Strict
from courtside.packet import DocType, Packet
from courtside.taxonomy import Method, Taxonomy, Tier

# bump deliberately; matches the rules-v0.1 freeze tag (ADR 0009)
RULES_VERSION = "0.1.0"

# repo root: this file is <repo>/src/courtside/prescan.py
_REPO_ROOT = Path(__file__).resolve().parents[2]


class Flag(Strict):
    code: str = Field(description="Reason code this flag is for, e.g. 'D4'.")
    document: DocType | None = Field(
        description="Document the flag points at. Null if it is about the whole packet."
    )
    field: str | None = Field(
        description="Field or section the flag points at. Null if none."
    )
    evidence: str = Field(
        description="Plain-language reason the rule fired, for the reviewer."
    )
    rules_version: str = Field(description="RULES_VERSION in force when the flag was raised.")
    superseded_by: str | None = Field(
        default=None,
        description="Code that overrules this flag on the same document. Null if none.",
    )


class NotApplicableType:
    """Type of the NOT_APPLICABLE sentinel."""

    def __repr__(self) -> str:
        return "NOT_APPLICABLE"


# a rule returns this when its precondition fails (e.g. D5 with no worksheet)
NOT_APPLICABLE = NotApplicableType()

RuleResult = list[Flag] | NotApplicableType
RuleFn = Callable[[Packet], RuleResult]

_RULES: dict[str, RuleFn] = {}
# remembered so run_prescan can tell the real registry from a test's swapped one
_DEFAULT_RULES = _RULES


def rule(code: str, registry: dict[str, RuleFn] | None = None) -> Callable[[RuleFn], RuleFn]:
    """Register a rule for a code. Registering a code twice is an error."""
    target = _RULES if registry is None else registry

    def decorator(fn: RuleFn) -> RuleFn:
        if code in target:
            raise ValueError(f"Rule already registered for {code}")
        target[code] = fn
        return fn

    return decorator


class RunRecord(Strict):
    rules_version: str = Field(description="RULES_VERSION used for this run.")
    commit_sha: str = Field(description="Git commit of the code that ran. 'unknown' if not found.")
    taxonomy_version: str = Field(description="Version of the taxonomy the run used.")
    packet_id: str = Field(description="ID of the packet that was scanned.")
    codes_run: list[str] = Field(
        description="Codes whose rule ran and gave an answer (flags or none)."
    )
    not_applicable: list[str] = Field(
        description="Codes whose rule ran but its precondition failed, so nothing was checked."
    )
    skipped_unregistered: list[str] = Field(
        description="Eligible codes with no rule written yet."
    )
    errored: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Codes whose rule crashed or returned something invalid, as "
            "'ExceptionType: message'. They are not in codes_run or not_applicable."
        ),
    )


@functools.cache
def commit_sha() -> str:
    """Current git commit, '-dirty' if the tree has changes, 'unknown' if git fails.

    Cached per process so every run record in one session agrees.
    """
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=_REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout.strip()
        if not head:
            return "unknown"
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=_REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout.strip()
        return f"{head}-dirty" if status else head
    except Exception:
        # never crash a scan over a missing sha
        return "unknown"


def _eligible_codes(taxonomy: Taxonomy) -> list[str]:
    # tier A and manual codes have prescan_may_raise false too; the explicit tier check is belt and braces
    return [
        c.code
        for c in taxonomy.codes
        if c.tier != Tier.A  # hard rule: the pre-scan never raises tier A codes
        and c.prescan_may_raise
        and c.method in (Method.RULE, Method.HYBRID)
    ]


def _apply_precedence(flags: list[Flag], taxonomy: Taxonomy) -> None:
    """Mark overruled flags in place. Nothing is deleted.

    Only flags with a document are grouped; document-None flags are never
    superseded and never supersede. Within a document the lowest precedence
    number wins; if several codes share it, the alphabetically first is named
    as superseded_by. Codes tied at the lowest number don't mark each other.
    """
    prec = {c.code: c.precedence for c in taxonomy.codes if c.precedence is not None}
    groups: dict[DocType, list[Flag]] = {}
    for f in flags:
        if f.document is not None and f.code in prec:
            groups.setdefault(f.document, []).append(f)
    for group in groups.values():
        winner = min(group, key=lambda f: (prec[f.code], f.code))
        for f in group:
            if prec[f.code] > prec[winner.code]:
                f.superseded_by = winner.code


def _check_result(code: str, result: object) -> RuleResult:
    """Make sure a rule returned NOT_APPLICABLE or a list of Flags for its own code."""
    if isinstance(result, NotApplicableType):
        return result
    if not isinstance(result, list):
        raise TypeError(
            f"rule for {code} returned {type(result).__name__}, "
            "expected list[Flag] or NOT_APPLICABLE"
        )
    for item in result:
        if not isinstance(item, Flag):
            raise TypeError(f"rule for {code} returned a non-Flag item: {type(item).__name__}")
        if item.code != code:
            raise ValueError(f"rule for {code} returned a flag for {item.code}")
    return result


def run_prescan(
    packet: Packet,
    taxonomy: Taxonomy,
    registry: dict[str, RuleFn] | None = None,
    strict: bool = False,
) -> tuple[list[Flag], RunRecord]:
    """Run every eligible, registered rule on a packet.

    Pass `registry` to use an isolated registry (tests); default is the global one.
    A rule that crashes or returns something invalid is recorded in `errored` and
    the rest still run. `strict=True` re-raises instead (for debugging).
    """
    if registry is None:
        if _RULES is _DEFAULT_RULES:
            # import here: the rule modules import this module, so a top import would be circular
            from courtside.rules import load_rules

            load_rules()
        registry = _RULES
    flags: list[Flag] = []
    codes_run: list[str] = []
    not_applicable: list[str] = []
    skipped: list[str] = []
    errored: dict[str, str] = {}

    for code in _eligible_codes(taxonomy):
        fn = registry.get(code)
        if fn is None:
            skipped.append(code)
            continue
        try:
            result = _check_result(code, fn(packet))
        except Exception as exc:
            if strict:
                raise
            errored[code] = f"{type(exc).__name__}: {exc}"
            continue
        if isinstance(result, NotApplicableType):
            not_applicable.append(code)
        else:
            codes_run.append(code)
            # copy so the precedence pass never mutates rule-owned objects
            flags.extend(f.model_copy() for f in result)

    _apply_precedence(flags, taxonomy)
    # None sorts first via the empty string
    flags.sort(key=lambda f: (f.code, f.document or "", f.field or ""))

    record = RunRecord(
        rules_version=RULES_VERSION,
        commit_sha=commit_sha(),
        taxonomy_version=taxonomy.taxonomy_version,
        packet_id=packet.packet_id,
        codes_run=codes_run,
        not_applicable=not_applicable,
        skipped_unregistered=skipped,
        errored=errored,
    )
    return flags, record
