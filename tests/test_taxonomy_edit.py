"""Tests for admin taxonomy editing (ADR 0011): classification, refusals, files and the edit log."""

import json
import shutil
from pathlib import Path

import pytest

from courtside import taxonomy_edit as te
from courtside.store import Store
from courtside.taxonomy import DEFAULT_PATH, Method, Source, Status, Tier, load_taxonomy
from courtside.taxonomy_edit import TaxonomyEditError, apply_edit, classify

CURRENT = load_taxonomy()


@pytest.fixture
def tdir(tmp_path):
    """A temp taxonomy folder holding a copy of the real v0.1 file; the repo's is never touched."""
    d = tmp_path / "taxonomy"
    d.mkdir()
    shutil.copy(DEFAULT_PATH, d / DEFAULT_PATH.name)
    return d


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "e.db")
    s.create_schema()
    return s


def change(tax, which, **fields):
    """Copy of the taxonomy with fields of one code changed. Unvalidated, like a page draft."""
    codes = [c.model_copy(update=fields) if c.code == which else c for c in tax.codes]
    return tax.model_copy(update={"codes": codes})


def change_source(tax, code, index=0, **fields):
    c = next(c for c in tax.codes if c.code == code)
    sources = list(c.sources)
    sources[index] = sources[index].model_copy(update=fields)
    return change(tax, code, sources=sources)


def new_code(**fields):
    base = {
        "code": "B9", "tier": Tier.B, "outcome": "Deficiency notice", "title": "New thing",
        "defect": "A defect nobody named.", "method": Method.MANUAL, "status": Status.PROVISIONAL,
        "critical": False, "prescan_may_raise": False, "open_question": None,
        "comment_template": "Say it this way.", "precedence": None,
        "sources": [Source(instrument="TR 3.1", pinpoint=None, url=None, verified=False)],
    }
    return CURRENT.codes[3].model_copy(update={**base, **fields})


def with_code(tax, code):
    return tax.model_copy(update={"codes": [*tax.codes, code]})


# classify


@pytest.mark.parametrize(
    "field, value",
    [("title", "Another title"), ("comment_template", "Other wording.")],
)
def test_classify_wording_fields_are_patch(field, value):
    assert classify(CURRENT, change(CURRENT, "D4", **{field: value})) == "patch"


def test_classify_source_url_is_patch():
    assert classify(CURRENT, change_source(CURRENT, "D4", url="https://example.org/x")) == "patch"


def test_classify_source_pinpoint_is_minor():
    # pinpoints often quote the requirement, so changing one changes what the code cites
    assert classify(CURRENT, change_source(CURRENT, "D4", pinpoint="(Z)")) == "minor"


@pytest.mark.parametrize(
    "field, value",
    [("defect", "A new meaning."), ("outcome", "Rejected"), ("method", Method.LLM), ("precedence", 7)],
)
def test_classify_definition_fields_are_minor(field, value):
    assert classify(CURRENT, change(CURRENT, "D4", **{field: value})) == "minor"


def test_classify_status_provisional_active_is_minor():
    assert classify(CURRENT, change(CURRENT, "D11", status=Status.ACTIVE)) == "minor"
    assert classify(CURRENT, change(CURRENT, "D1", status=Status.PROVISIONAL)) == "minor"


def test_classify_source_added_or_removed_is_minor():
    extra = Source(instrument="TR 99", pinpoint=None, url=None, verified=False)
    d4 = next(c for c in CURRENT.codes if c.code == "D4")
    assert classify(CURRENT, change(CURRENT, "D4", sources=[*d4.sources, extra])) == "minor"
    two = change(CURRENT, "D4", sources=[*d4.sources, extra])
    assert classify(two, CURRENT) == "minor"


def test_classify_source_swapped_for_another_citation_is_minor():
    assert classify(CURRENT, change_source(CURRENT, "D4", instrument="TR 99")) == "minor"


def test_classify_new_code_is_minor():
    assert classify(CURRENT, with_code(CURRENT, new_code())) == "minor"


def test_classify_removed_retired_or_retiered_is_major():
    gone = CURRENT.model_copy(update={"codes": [c for c in CURRENT.codes if c.code != "D4"]})
    assert classify(CURRENT, gone) == "major"
    assert classify(CURRENT, change(CURRENT, "D12", status=Status.RETIRED)) == "major"
    assert classify(CURRENT, change(CURRENT, "D12", tier=Tier.C)) == "major"


def test_classify_highest_wins():
    both = change(change(CURRENT, "D4", title="T"), "D2", defect="Different.")
    assert classify(CURRENT, both) == "minor"
    mixed = change(both, "D12", tier=Tier.C)
    assert classify(CURRENT, mixed) == "major"


def test_classify_no_change_is_none():
    assert classify(CURRENT, CURRENT.model_copy()) is None
    # the version number alone is not a change
    assert classify(CURRENT, CURRENT.model_copy(update={"taxonomy_version": "9.9.9"})) is None


def test_classify_code_order_is_not_a_change():
    flipped = CURRENT.model_copy(update={"codes": list(reversed(CURRENT.codes))})
    assert classify(CURRENT, flipped) is None


# apply_edit: happy paths


def test_patch_writes_next_patch_file_and_log(tdir, store):
    new = change(CURRENT, "D4", title="Renamed title")
    version = apply_edit(CURRENT, new, "Dana", "Clearer title", tdir, store)
    assert version == "0.1.1"
    written = load_taxonomy(tdir / "reason-codes-v0.1.1.json")
    assert written.taxonomy_version == "0.1.1"
    assert next(c for c in written.codes if c.code == "D4").title == "Renamed title"
    rows = store.taxonomy_edits()
    assert len(rows) == 1
    row = rows[0]
    assert (row["editor"], row["code"], row["field"], row["reason"]) == (
        "Dana", "D4", "title", "Clearer title",
    )
    assert (row["old_version"], row["new_version"]) == ("0.1.0", "0.1.1")
    assert json.loads(row["old_value"]) == next(c.title for c in CURRENT.codes if c.code == "D4")
    assert json.loads(row["new_value"]) == "Renamed title"
    assert row["edited_at"]


def test_minor_resets_patch_and_one_row_per_changed_field(tdir, store):
    new = change(CURRENT, "D4", defect="Narrower defect.", title="New T")
    assert apply_edit(CURRENT, new, "Dana", "Tighten it", tdir, store) == "0.2.0"
    rows = store.taxonomy_edits()
    assert sorted(r["field"] for r in rows) == ["defect", "title"]
    assert {r["new_version"] for r in rows} == {"0.2.0"}
    # a patch on top of 0.2.0 gives 0.2.1
    latest = load_taxonomy(te.latest_taxonomy_path(tdir))
    assert apply_edit(latest, change(latest, "D4", title="Z"), "Dana", "r", tdir, store) == "0.2.1"


def test_old_version_files_are_never_overwritten(tdir, store):
    before = (tdir / "reason-codes-v0.1.json").read_bytes()
    apply_edit(CURRENT, change(CURRENT, "D4", title="Q"), "Dana", "r", tdir, store)
    assert (tdir / "reason-codes-v0.1.json").read_bytes() == before


def test_source_edit_logs_the_sources_field(tdir, store):
    new = change_source(CURRENT, "D4", url="https://example.org/x")
    apply_edit(CURRENT, new, "Dana", "Fix link", tdir, store)
    row = store.taxonomy_edits()[0]
    assert row["field"] == "sources"
    assert json.loads(row["new_value"])[0]["url"] == "https://example.org/x"


def test_added_code_is_logged_and_minor(tdir, store):
    new = with_code(CURRENT, new_code())
    assert apply_edit(CURRENT, new, "Dana", "Gap seen", tdir, store) == "0.2.0"
    written = load_taxonomy(tdir / "reason-codes-v0.2.0.json")
    assert "B9" in {c.code for c in written.codes}
    row = store.taxonomy_edits()[0]
    assert (row["code"], row["field"], row["old_value"]) == ("B9", "added", None)
    assert json.loads(row["new_value"])["title"] == "New thing"


# apply_edit: refusals (each leaves no file and no log row)


def refused(tdir, store, new, match, reason="because", current=CURRENT):
    with pytest.raises(TaxonomyEditError, match=match):
        apply_edit(current, new, "Dana", reason, tdir, store)
    assert sorted(p.name for p in tdir.iterdir()) == ["reason-codes-v0.1.json"]
    assert store.taxonomy_edits() == []


@pytest.mark.parametrize("reason", ["", "   ", "\n"])
def test_empty_reason_refused(tdir, store, reason):
    refused(tdir, store, change(CURRENT, "D4", title="Q"), "reason", reason=reason)


def test_no_change_refused(tdir, store):
    refused(tdir, store, CURRENT.model_copy(), "No changes")


def test_major_refused_with_ask_a_developer(tdir, store):
    gone = CURRENT.model_copy(update={"codes": [c for c in CURRENT.codes if c.code != "D4"]})
    refused(tdir, store, gone, "developer")
    refused(tdir, store, change(CURRENT, "D12", status=Status.RETIRED), "developer")
    refused(tdir, store, change(CURRENT, "D12", tier=Tier.C), "developer")


def test_code_id_rename_refused(tdir, store):
    refused(tdir, store, change(CURRENT, "D4", code="D44"), "developer|code ID")


def test_verified_change_refused(tdir, store):
    # flip the first unverified source of B1 to verified
    b1 = next(c for c in CURRENT.codes if c.code == "B1")
    i = next(i for i, s in enumerate(b1.sources) if not s.verified)
    refused(tdir, store, change_source(CURRENT, "B1", index=i, verified=True), "verified")
    refused(tdir, store, change_source(CURRENT, "D1", verified=False), "verified")


def test_critical_change_refused(tdir, store):
    refused(tdir, store, change(CURRENT, "D4", critical=False), "critical")
    refused(tdir, store, change(CURRENT, "B1", critical=True), "critical")


def test_prescan_may_raise_change_refused(tdir, store):
    refused(tdir, store, change(CURRENT, "D4", prescan_may_raise=False), "prescan")
    refused(tdir, store, change(CURRENT, "A1", prescan_may_raise=True), "prescan")


def test_method_change_refused(tdir, store):
    refused(tdir, store, change(CURRENT, "D4", method=Method.LLM), "method")


@pytest.mark.parametrize(
    "fields, match",
    [
        ({"method": Method.RULE}, "manual"),
        ({"method": Method.LLM}, "manual"),
        ({"prescan_may_raise": True}, "pre-scan"),
        ({"critical": True, "status": Status.ACTIVE}, "critical"),
        ({"tier": Tier.A}, "tier"),
        ({"tier": Tier.ADVISORY}, "tier"),
        ({"sources": []}, "source"),
        ({"status": Status.RETIRED}, "provisional"),
        ({"status": Status.ACTIVE}, "provisional"),
    ],
)
def test_admin_added_code_constraints(tdir, store, fields, match):
    refused(tdir, store, with_code(CURRENT, new_code(**fields)), match)


def test_admin_added_code_cannot_claim_verified_source(tdir, store):
    src = [Source(instrument="TR 3.1", pinpoint=None, url=None, verified=True)]
    refused(tdir, store, with_code(CURRENT, new_code(sources=src)), "verified")


def test_added_source_cannot_claim_verified(tdir, store):
    d4 = next(c for c in CURRENT.codes if c.code == "D4")
    extra = Source(instrument="TR 99", pinpoint=None, url=None, verified=True)
    refused(tdir, store, change(CURRENT, "D4", sources=[*d4.sources, extra]), "verified")


def test_duplicate_code_id_refused_in_plain_words(tdir, store):
    refused(tdir, store, with_code(CURRENT, new_code(code="D4")), "Duplicate code IDs")


def test_validator_failure_is_wrapped_in_a_plain_message(tdir, store):
    # drops the last source from D4 by a draft that skipped validation
    with pytest.raises(TaxonomyEditError) as err:
        apply_edit(CURRENT, change(CURRENT, "D4", sources=[]), "Dana", "r", tdir, store)
    message = str(err.value)
    assert "D4: needs at least one source" in message
    assert "ValidationError" not in message and "Traceback" not in message
    assert "pydantic" not in message.lower()
    assert store.taxonomy_edits() == []


def test_stale_current_refused(tdir, store):
    apply_edit(CURRENT, change(CURRENT, "D4", title="First"), "Dana", "r", tdir, store)
    # a second admin still holds 0.1.0
    with pytest.raises(TaxonomyEditError, match="changed|reload|Reload"):
        apply_edit(CURRENT, change(CURRENT, "D2", title="Second"), "Eli", "r", tdir, store)
    assert len(store.taxonomy_edits()) == 1


# files: no overwrite, atomic, log ordering


def test_existing_file_is_not_overwritten(tdir, store):
    target = tdir / "reason-codes-v0.1.1.json"
    other = CURRENT.model_copy(update={"taxonomy_version": "0.0.5"})
    target.write_text(other.model_dump_json(indent=2), encoding="utf-8")
    before = target.read_bytes()
    with pytest.raises(TaxonomyEditError):
        apply_edit(CURRENT, change(CURRENT, "D4", title="Q"), "Dana", "r", tdir, store)
    assert target.read_bytes() == before
    assert store.taxonomy_edits() == []


def test_no_temp_files_left_behind(tdir, store):
    apply_edit(CURRENT, change(CURRENT, "D4", title="Q"), "Dana", "r", tdir, store)
    assert sorted(p.name for p in tdir.iterdir()) == [
        "reason-codes-v0.1.1.json", "reason-codes-v0.1.json",
    ]


def test_file_write_failure_leaves_no_log_and_no_file(tdir, store, monkeypatch):
    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(te.os, "link", boom, raising=False)
    monkeypatch.setattr(te.os, "replace", boom)
    with pytest.raises(TaxonomyEditError):
        apply_edit(CURRENT, change(CURRENT, "D4", title="Q"), "Dana", "r", tdir, store)
    assert store.taxonomy_edits() == []
    assert sorted(p.name for p in tdir.iterdir()) == ["reason-codes-v0.1.json"]


def test_log_write_failure_removes_the_new_file(tdir, store, monkeypatch):
    # the log insert fails inside the transaction; the file must not survive
    store._conn.execute(
        "CREATE TRIGGER no_logs BEFORE INSERT ON taxonomy_edits "
        "BEGIN SELECT RAISE(ABORT, 'log refused'); END"
    )
    with pytest.raises(TaxonomyEditError):
        apply_edit(CURRENT, change(CURRENT, "D4", title="Q"), "Dana", "r", tdir, store)
    assert sorted(p.name for p in tdir.iterdir()) == ["reason-codes-v0.1.json"]


def test_commit_failure_after_file_write_removes_the_file(tdir, store):
    import sqlite3

    real = store._conn

    class Failing:
        """Connection stand-in whose COMMIT fails, as a full disk could."""

        def __getattr__(self, name):
            return getattr(real, name)

        def execute(self, sql, *args):
            if sql == "COMMIT":
                raise sqlite3.OperationalError("disk I/O error")
            return real.execute(sql, *args)

    store._conn = Failing()
    with pytest.raises(TaxonomyEditError):
        apply_edit(CURRENT, change(CURRENT, "D4", title="Q"), "Dana", "r", tdir, store)
    store._conn = real
    assert not real.in_transaction
    assert sorted(p.name for p in tdir.iterdir()) == ["reason-codes-v0.1.json"]
    assert store.taxonomy_edits() == []


# latest and history


def write_version(directory: Path, version: str, name: str | None = None):
    tax = CURRENT.model_copy(update={"taxonomy_version": version})
    path = directory / (name or f"reason-codes-v{version}.json")
    path.write_text(tax.model_dump_json(indent=2), encoding="utf-8")
    return path


def test_latest_is_by_semver_not_lexical(tdir):
    write_version(tdir, "0.9.0")
    ten = write_version(tdir, "0.10.0")
    assert te.latest_taxonomy_path(tdir) == ten
    assert load_taxonomy(te.latest_taxonomy_path(tdir)).taxonomy_version == "0.10.0"


def test_latest_with_only_the_original_file(tdir):
    assert te.latest_taxonomy_path(tdir) == tdir / "reason-codes-v0.1.json"


def test_latest_takes_version_from_content_not_name(tdir):
    odd = write_version(tdir, "0.3.0", name="reason-codes-v0.2.0.json")
    assert te.latest_taxonomy_path(tdir) == odd


def test_latest_ignores_schema_file(tdir):
    (tdir / "reason-codes.schema.json").write_text("{}", encoding="utf-8")
    assert te.latest_taxonomy_path(tdir) == tdir / "reason-codes-v0.1.json"


def test_latest_in_an_empty_folder_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        te.latest_taxonomy_path(tmp_path)


def test_version_history_is_in_order(tdir):
    write_version(tdir, "0.10.0")
    write_version(tdir, "0.9.0")
    write_version(tdir, "0.1.1")
    assert [t.taxonomy_version for t in te.version_history(tdir)] == [
        "0.1.0", "0.1.1", "0.9.0", "0.10.0",
    ]


# store


def test_store_taxonomy_edits_read_is_empty_at_first(store):
    assert store.taxonomy_edits() == []


def test_store_log_rolls_back_when_the_hook_fails(store):
    def hook():
        raise RuntimeError("no file")

    changes = [{"code": "D4", "field": "title", "old": "a", "new": "b"}]
    with pytest.raises(RuntimeError):
        store.record_taxonomy_edit("Dana", "0.1.0", "0.1.1", "why", changes, before_commit=hook)
    assert store.taxonomy_edits() == []


# pinpoints of verified sources, source pairing


def verified_source_index(code):
    return next(i for i, s in enumerate(code.sources) if s.verified)


def test_verified_source_pinpoint_change_refused(tdir, store):
    d4 = next(c for c in CURRENT.codes if c.code == "D4")
    new = change_source(CURRENT, "D4", index=verified_source_index(d4), pinpoint="(Z)")
    refused(tdir, store, new, "only a developer can change it")


def test_verified_source_url_change_is_allowed(tdir, store):
    d4 = next(c for c in CURRENT.codes if c.code == "D4")
    new = change_source(CURRENT, "D4", index=verified_source_index(d4), url="https://example.org/x")
    assert apply_edit(CURRENT, new, "Dana", "link", tdir, store) == "0.1.1"


def test_unverified_source_pinpoint_change_is_minor_and_allowed(tdir, store):
    b1 = next(c for c in CURRENT.codes if c.code == "B1")
    i = next(i for i, s in enumerate(b1.sources) if not s.verified)
    new = change_source(CURRENT, "B1", index=i, pinpoint="(new)")
    assert apply_edit(CURRENT, new, "Dana", "pinpoint", tdir, store) == "0.2.0"


def test_inserting_a_same_instrument_source_is_not_a_false_verified_change(tdir, store):
    d4 = next(c for c in CURRENT.codes if c.code == "D4")
    first = d4.sources[0]
    extra = Source(instrument=first.instrument, pinpoint="(other)", url=None, verified=False)
    # the new source goes in front of the verified one
    new = change(CURRENT, "D4", sources=[extra, *d4.sources])
    assert classify(CURRENT, new) == "minor"
    assert apply_edit(CURRENT, new, "Dana", "extra citation", tdir, store) == "0.2.0"


# crash orphans and the stale check under the write lock


def test_unlogged_versions_lists_hand_dropped_files(tdir, store):
    assert te.unlogged_versions(tdir, store) == []
    write_version(tdir, "0.1.1")
    assert te.unlogged_versions(tdir, store) == ["0.1.1"]


def test_logged_versions_are_not_unlogged(tdir, store):
    apply_edit(CURRENT, change(CURRENT, "D4", title="Q"), "Dana", "r", tdir, store)
    assert te.unlogged_versions(tdir, store) == []


def test_apply_edit_refused_while_a_version_has_no_log(tdir, store):
    write_version(tdir, "0.1.1")
    latest = load_taxonomy(te.latest_taxonomy_path(tdir))
    with pytest.raises(TaxonomyEditError, match="0.1.1 of the reason code list has no change history; ask a developer"):
        apply_edit(latest, change(latest, "D4", title="Q"), "Dana", "r", tdir, store)
    assert store.taxonomy_edits() == []


def test_stale_check_runs_again_inside_the_write_lock(tdir, store, monkeypatch):
    real = te.latest_taxonomy_path
    calls = []

    def racing(directory):
        calls.append(1)
        if len(calls) == 2:  # a second admin saves between the first check and the lock
            apply_edit(CURRENT, change(CURRENT, "D2", title="Other"), "Eli", "r", tdir, other)
        return real(directory)

    other = Store(tdir.parent / "other.db")
    other.create_schema()
    monkeypatch.setattr(te, "latest_taxonomy_path", racing)
    # the nested save runs apply_edit too, so let it through the patched function
    with pytest.raises(TaxonomyEditError, match="Reload"):
        apply_edit(CURRENT, change(CURRENT, "D4", title="Q"), "Dana", "r", tdir, store)
    assert store.taxonomy_edits() == []
    assert not (tdir / "reason-codes-v0.1.2.json").exists()


def test_committed_edits_count_as_logged_on_a_fresh_store(tdir, store):
    # a developer-made version ships with its record, so a new deploy's empty store doesn't block saves
    apply_edit(CURRENT, change(CURRENT, "D4", title="Plainer"), "Dev", "wording", tdir, store)
    record = store.taxonomy_edits()
    fresh = Store(tdir / "fresh.db")
    fresh.create_schema()
    assert te.unlogged_versions(tdir, fresh) == ["0.1.1"]
    (tdir / te.COMMITTED_LOG_NAME).write_text(json.dumps(record), encoding="utf-8")
    assert te.unlogged_versions(tdir, fresh) == []
    assert [r["new_version"] for r in te.committed_edits(tdir)] == ["0.1.1"]
    fresh.close()


def test_repo_taxonomy_versions_are_all_recorded(tmp_path):
    # the versions committed in taxonomy/ must each have a committed record
    repo = Path(__file__).resolve().parents[1] / "taxonomy"
    fresh = Store(tmp_path / "fresh.db")
    fresh.create_schema()
    assert te.unlogged_versions(repo, fresh) == []
    fresh.close()
