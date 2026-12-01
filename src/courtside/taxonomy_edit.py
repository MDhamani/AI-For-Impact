"""Admin edits to the taxonomy (ADR 0011): classify a change, check it, save a new version.

No UI here. The page builds a draft Taxonomy and calls apply_edit; every rule lives in this
file so the page stays thin. Version files are never overwritten: each save is a new file.
"""

import json
import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from courtside.store import Store
from courtside.taxonomy import ReasonCode, Source, Status, Taxonomy, Tier, load_taxonomy

Level = Literal["patch", "minor", "major"]
_RANK = {"patch": 1, "minor": 2, "major": 3}
# wording only: changing these never changes what a code means (everything else is a definition)
_WORDING_FIELDS = {"title", "comment_template"}
# fields the admin can never change on an existing code (ADR 0011 "Locked fields", plus the
# pre-scan fields: the admin can't make the AI raise or stop raising a code)
_LOCKED_FIELDS = ("critical", "prescan_may_raise", "method")
# tiers an admin may add a code to; A is rejection codes, advisory is not a defect tier
_ADMIN_TIERS = (Tier.B, Tier.C, Tier.D)
_ADMIN_STATUSES = (Status.PROVISIONAL,)


class TaxonomyEditError(Exception):
    """An edit that can't be saved. The message is plain and meant for the admin to read."""


def version_key(version: str) -> tuple[int, int, int]:
    """'0.10.0' -> (0, 10, 0), so versions compare as numbers, not text."""
    major, minor, patch = (int(p) for p in version.split("."))
    return major, minor, patch


# classify


def _highest(a: Level | None, b: Level | None) -> Level | None:
    return max((a, b), key=lambda lv: _RANK.get(lv, 0))


def _pair_sources(
    old: list[Source], new: list[Source]
) -> tuple[list[tuple[Source, Source]], list[Source], list[Source]]:
    """Match old and new sources: (pairs, added, removed).

    Exact-equal sources pair first, so inserting a same-instrument source doesn't shift the
    pairing of the others. The rest pair by instrument (a citation's identity), in order.
    """
    pairs: list[tuple[Source, Source]] = []
    old_left, new_left = list(old), []
    for s in new:
        if s in old_left:
            old_left.remove(s)
            pairs.append((s, s))
        else:
            new_left.append(s)
    added = []
    for s in new_left:
        match = next((o for o in old_left if o.instrument == s.instrument), None)
        if match is None:
            added.append(s)
        else:
            old_left.remove(match)
            pairs.append((match, s))
    return pairs, added, old_left


def _classify_sources(old: list[Source], new: list[Source]) -> Level | None:
    pairs, added, removed = _pair_sources(old, new)
    if added or removed:
        return "minor"  # a citation added or removed
    level: Level | None = None
    for before, after in pairs:
        # pinpoints often quote the requirement, so a pinpoint change is a definition change
        if before.verified != after.verified or before.pinpoint != after.pinpoint:
            level = _highest(level, "minor")
        elif before.url != after.url:
            level = _highest(level, "patch")
    return level


def classify_code(old: ReasonCode | None, new: ReasonCode | None) -> Level | None:
    """Level of the change to one code; None if it didn't change."""
    if old is None and new is None:
        raise ValueError("classify_code needs at least one code")
    if new is None:
        return "major"  # removed
    if old is None:
        return "minor"  # added
    if old.tier != new.tier:
        return "major"
    if old.status != new.status and new.status == Status.RETIRED:
        return "major"
    level = _classify_sources(old.sources, new.sources)
    for field in ReasonCode.model_fields:
        if field in ("code", "tier", "sources") or getattr(old, field) == getattr(new, field):
            continue
        # anything not listed as wording is treated as a definition, so a change can't slip
        # through as a patch by accident
        level = _highest(level, "patch" if field in _WORDING_FIELDS else "minor")
    return level


def classify(old: Taxonomy, new: Taxonomy) -> Level | None:
    """Highest level across all codes: patch, minor, major, or None for no change."""
    old_by = {c.code: c for c in old.codes}
    new_by = {c.code: c for c in new.codes}
    level: Level | None = None
    for code in old_by.keys() | new_by.keys():
        level = _highest(level, classify_code(old_by.get(code), new_by.get(code)))
    return level


def changed_fields(old: Taxonomy, new: Taxonomy) -> list[dict]:
    """One dict per changed field (or added code), for the edit log. Values are JSON-able."""
    old_by = {c.code: c.model_dump(mode="json") for c in old.codes}
    changes = []
    for c in new.codes:
        dumped = c.model_dump(mode="json")
        if c.code not in old_by:
            changes.append({"code": c.code, "field": "added", "old": None, "new": dumped})
            continue
        for field, value in dumped.items():
            if value != old_by[c.code][field]:
                changes.append(
                    {"code": c.code, "field": field, "old": old_by[c.code][field], "new": value}
                )
    return changes


# version files


def _all_versions(taxonomy_dir: Path) -> list[tuple[Path, Taxonomy]]:
    """Every version file with its taxonomy, oldest first. The version comes from the content."""
    # the 0.1.0 file is reason-codes-v0.1.json, later ones carry full SemVer; the glob takes both
    found = [(p, load_taxonomy(p)) for p in Path(taxonomy_dir).glob("reason-codes-v*.json")]
    if not found:
        raise FileNotFoundError(f"No reason-codes-v*.json file in {taxonomy_dir}")
    return sorted(found, key=lambda pt: (version_key(pt[1].taxonomy_version), pt[0].name))


def latest_taxonomy_path(taxonomy_dir: Path) -> Path:
    """The file with the highest SemVer (0.10.0 beats 0.9.0), not the last by name."""
    return _all_versions(taxonomy_dir)[-1][0]


def version_history(taxonomy_dir: Path) -> list[Taxonomy]:
    """All versions, oldest first."""
    return [t for _, t in _all_versions(taxonomy_dir)]


# edits a developer commits with the repo (not made in the app) are recorded here, so a fresh
# database, like a new deploy's, still knows where each version file came from
COMMITTED_LOG_NAME = "edit-log.json"


def committed_edits(taxonomy_dir: Path) -> list[dict]:
    """Edit rows committed next to the version files, oldest first; [] if there's no record."""
    path = Path(taxonomy_dir) / COMMITTED_LOG_NAME
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def unlogged_versions(taxonomy_dir: Path, store: Store) -> list[str]:
    """Versions after the base file that have no edit-log rows (a crash or a hand-dropped file)."""
    logged = {r["new_version"] for r in [*committed_edits(taxonomy_dir), *store.taxonomy_edits()]}
    versions = [t.taxonomy_version for _, t in _all_versions(taxonomy_dir)]
    return [v for v in versions[1:] if v not in logged]


# checks


def _plain_validation_message(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors():
        where = ".".join(str(p) for p in err["loc"])
        msg = err["msg"].removeprefix("Value error, ")
        parts.append(f"{where}: {msg}" if where else msg)
    return "; ".join(parts)


def _refuse_locked(old: Taxonomy, new: Taxonomy) -> None:
    old_by = {c.code: c for c in old.codes}
    for c in new.codes:
        before = old_by.get(c.code)
        if before is None:
            continue
        for field in _LOCKED_FIELDS:
            if getattr(before, field) != getattr(c, field):
                raise TaxonomyEditError(
                    f"{c.code}: '{field}' is locked. Ask a developer to change it."
                )
        pairs, added, _ = _pair_sources(before.sources, c.sources)
        for was, now in pairs:
            if was.verified != now.verified:
                raise TaxonomyEditError(
                    f"{c.code}: 'verified' is locked. Ask a developer to verify a source."
                )
            if was.verified and was.pinpoint != now.pinpoint:
                raise TaxonomyEditError(
                    f"{c.code}: this source has been checked against the official text, so only a developer can change it."
                )
        # a source the admin adds starts unverified
        if any(src.verified for src in added):
            raise TaxonomyEditError(
                f"{c.code}: 'verified' is locked. Ask a developer to verify a source."
            )


def _refuse_bad_new_codes(old: Taxonomy, new: Taxonomy) -> None:
    known = {c.code for c in old.codes}
    for c in (c for c in new.codes if c.code not in known):
        if not all(v.strip() for v in (c.code, c.title, c.defect, c.outcome, c.comment_template)):
            raise TaxonomyEditError("A new code needs a code ID, a title, what the problem is, what happens to the filing, and comment wording.")
        if c.tier not in _ADMIN_TIERS:
            raise TaxonomyEditError(f"{c.code}: a new code must be in tier B, C or D.")
        if c.method.value != "manual":
            raise TaxonomyEditError(f"{c.code}: a new code must use method 'manual'.")
        if c.prescan_may_raise:
            raise TaxonomyEditError(f"{c.code}: a new code can't be raised by the pre-scan.")
        if c.critical:
            raise TaxonomyEditError(f"{c.code}: a new code can't be critical.")
        if c.status not in _ADMIN_STATUSES:
            raise TaxonomyEditError(f"{c.code}: a new code starts as provisional.")
        if not c.sources:
            raise TaxonomyEditError(f"{c.code}: a new code needs at least one source.")
        if any(s.verified for s in c.sources):
            raise TaxonomyEditError(
                f"{c.code}: 'verified' is locked. Ask a developer to verify a source."
            )


def bumped(version: str, level: Level) -> str:
    major, minor, patch = version_key(version)
    return f"{major}.{minor}.{patch + 1}" if level == "patch" else f"{major}.{minor + 1}.0"


def bump_for(current: Taxonomy, new: Taxonomy) -> tuple[Level | None, str | None]:
    """The level of a draft and the version it would get; (None, None) if nothing changed."""
    level = classify(current, new)
    if level is None or level == "major":
        return level, None
    return level, bumped(current.taxonomy_version, level)


def check_not_stale(current: Taxonomy, taxonomy_dir: Path) -> None:
    latest = load_taxonomy(latest_taxonomy_path(taxonomy_dir))
    if latest.taxonomy_version != current.taxonomy_version:
        raise TaxonomyEditError(
            f"Someone else saved first: the reason code list is now version {latest.taxonomy_version} (you edited "
            f"{current.taxonomy_version}). Reload the page and try again."
        )


# apply


def apply_edit(
    current: Taxonomy,
    new: Taxonomy,
    editor: str,
    reason: str,
    taxonomy_dir: Path,
    store: Store,
) -> str:
    """Check a draft, then save it as the next version file and log it. Returns the new version.

    Order of the write: the log rows go in an open transaction, the file is written inside it
    (temp file, then os.replace), and only then does the transaction commit. So a failed log
    insert never leaves a file, a failed file write never leaves log rows, and if the commit
    itself fails the new file is removed. What's left is a hard crash between the file write
    and the commit, which leaves a file without log rows. unlogged_versions finds those, and
    apply_edit (and the page) refuse until a developer sorts it out.
    """
    taxonomy_dir = Path(taxonomy_dir)
    if not reason.strip():
        raise TaxonomyEditError("Give a reason for the change.")
    orphans = unlogged_versions(taxonomy_dir, store)
    if orphans:
        raise TaxonomyEditError(f"Version {orphans[0]} of the reason code list has no change history; ask a developer.")
    check_not_stale(current, taxonomy_dir)
    # drafts built with model_copy skip validation, so the ADR 0008 validators run again here
    try:
        new = Taxonomy.model_validate(new.model_dump(mode="json"))
    except ValidationError as exc:
        raise TaxonomyEditError(_plain_validation_message(exc)) from exc
    level = classify(current, new)
    if level is None:
        raise TaxonomyEditError("No changes to save.")
    if level == "major":
        raise TaxonomyEditError(
            "Removing a code, retiring it or changing its tier is a major change. "
            "Ask a developer."
        )
    _refuse_locked(current, new)
    _refuse_bad_new_codes(current, new)

    version = bumped(current.taxonomy_version, level)
    saved = new.model_copy(update={"taxonomy_version": version})
    path = taxonomy_dir / f"reason-codes-v{version}.json"
    wrote = False

    def write_file() -> None:
        nonlocal wrote
        # checked again now that the write lock is held: another admin may have saved since
        check_not_stale(current, taxonomy_dir)
        if path.exists():
            raise TaxonomyEditError(f"{path.name} already exists, so nothing was saved.")
        text = json.dumps(saved.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"
        fd, tmp = tempfile.mkstemp(dir=taxonomy_dir, prefix=".edit-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(text)
            os.replace(tmp, path)
            wrote = True
        finally:
            Path(tmp).unlink(missing_ok=True)

    try:
        store.record_taxonomy_edit(
            editor, current.taxonomy_version, version, reason.strip(),
            changed_fields(current, new), before_commit=write_file,
        )
    except sqlite3.Error as exc:
        if wrote:
            path.unlink(missing_ok=True)
        raise TaxonomyEditError("The change history couldn't record this change, so nothing was saved.") from exc
    except OSError as exc:
        raise TaxonomyEditError("The new version file couldn't be written, so nothing was saved.") from exc
    return version
