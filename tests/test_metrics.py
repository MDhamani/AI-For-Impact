"""Tests for the metrics (protocol §5): interval maths and a hand-computed small store."""

import random
from datetime import UTC, datetime, timedelta

import pytest

from courtside import metrics
from courtside.store import Store, blind_codes_for
from courtside.taxonomy import load_taxonomy

TAXONOMY = load_taxonomy()
NOW = datetime(2026, 11, 13, tzinfo=UTC)


def test_clopper_pearson_all_successes():
    lo, hi = metrics.clopper_pearson(30, 30)
    assert round(lo, 3) == 0.884
    assert hi == 1.0


def test_clopper_pearson_known_interval():
    lo, hi = metrics.clopper_pearson(7, 71)
    assert (round(lo, 3), round(hi, 3)) == (0.041, 0.193)


def test_clopper_pearson_zero_successes():
    lo, hi = metrics.clopper_pearson(0, 10)
    assert lo == 0.0
    assert 0.25 < hi < 0.35


def test_clopper_pearson_bad_n():
    with pytest.raises(ValueError):
        metrics.clopper_pearson(0, 0)


def test_clopper_pearson_large_n_does_not_overflow():
    lo, hi = metrics.clopper_pearson(500, 5000)
    assert 0.09 < lo < 0.1 < hi < 0.11


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "m.db", now=lambda: NOW)
    s.create_schema()
    return s


def add_packet(
    store, pid, flagged, present, checked=("D1", "D2", "D4"), reviewer="rev1", tax=TAXONOMY
):
    """Packet with a run, hand-set flags and a locked blind pass."""
    c = store._conn
    c.execute(
        "INSERT INTO packets (packet_id, packet_json, sampled, received_at) VALUES (?, '{}', 1, 't')",
        (pid,),
    )
    run_id = c.execute(
        "INSERT INTO runs (packet_id, rules_version, commit_sha, taxonomy_version, created_at) "
        "VALUES (?, 'r', 'c', ?, 't')",
        (pid, TAXONOMY.taxonomy_version),
    ).lastrowid
    for code in checked:
        c.execute("INSERT INTO run_codes (run_id, code, status) VALUES (?, ?, 'run')", (run_id, code))
    for code in flagged:
        c.execute(
            "INSERT INTO flags (run_id, code, evidence, rules_version) VALUES (?, ?, 'e', 'r')",
            (run_id, code),
        )
    rid = store.open_review(pid, reviewer, tax)
    answers = {c: c in present for c in blind_codes_for(TAXONOMY)}
    store.lock_blind_pass(rid, answers, pid == "p3", "")
    return rid


def flag_id(store, rid, code):
    return next(f["flag_id"] for f in store.differing_flags(rid) if f["code"] == code)


@pytest.fixture
def populated(store):
    # p1 clean: AI flags D4 wrongly (blind absent); adjudicator says absent.
    r1 = add_packet(store, "p1", flagged=["D4"], present=set())
    # p2 missing waiver: D2 present by both; D1 present blind only, AI misses it
    # (adjudicated present); C3 present blind only, manual code, not checked.
    r2 = add_packet(store, "p2", flagged=["D2"], present={"D2", "D1", "C3"})
    # p3 unsigned worksheet: D4 AI flags, reviewer blind absent, adjudicated present,
    # reviewer accepts after reveal (right). D5 AI-flagged but D5 not checked.
    r3 = add_packet(store, "p3", flagged=["D4", "D5"], present=set(), checked=("D1", "D2", "D4"))
    # p1: dismiss the false alarm. Reviewer stays absent -> no change.
    store.record_reveal_decision(r1, flag_id(store, r1, "D4"), "dismiss")
    store.finalize_review(r1, TAXONOMY)
    # p2: nothing differing in flags; reviewer changes mind on D1 to absent after the reveal (wrong)
    store.record_post_reveal_answer(r2, "D1", False)
    store.finalize_review(r2, TAXONOMY)
    # p3: accept D4 (right), accept D5 (D5 adjudicated absent -> wrong)
    store.record_reveal_decision(r3, flag_id(store, r3, "D4"), "confirm")
    store.record_reveal_decision(r3, flag_id(store, r3, "D5"), "confirm")
    store.finalize_review(r3, TAXONOMY)
    # adjudications for the disagreements
    assert store.disagreements("p1") == ["D4"]
    assert store.disagreements("p2") == ["D1", "C3"] or store.disagreements("p2") == ["C3", "D1"]
    assert store.disagreements("p3") == ["D4", "D5"]
    store.record_adjudication("p1", "D4", "adj", False)
    store.record_adjudication("p2", "D1", "adj", True)
    store.record_adjudication("p2", "C3", "adj", True)
    store.record_adjudication("p3", "D4", "adj", True)
    store.record_adjudication("p3", "D5", "adj", False)
    return store


def test_cells_have_expected_keys(populated):
    cells = populated.cells()
    assert {
        "packet_id", "code", "blind_present", "ai_flagged", "adjudicated", "checked",
        "post_reveal_changed", "accepted_differing",
    } <= set(cells[0])
    # one cell per packet per blind code
    assert len(cells) == 3 * len(blind_codes_for(TAXONOMY))


def test_cells_only_include_locked_reviews(populated):
    populated._conn.execute(
        "INSERT INTO packets (packet_id, packet_json, sampled, received_at) VALUES ('p9','{}',1,'t')"
    )
    run = populated._conn.execute(
        "INSERT INTO runs (packet_id, rules_version, commit_sha, taxonomy_version, created_at) "
        "VALUES ('p9','r','c','v','t')"
    ).lastrowid
    populated.open_review("p9", "rev1", TAXONOMY)
    assert "p9" not in {c["packet_id"] for c in populated.cells()}


def test_per_code_recall(populated):
    r = metrics.per_code_recall(populated, TAXONOMY)
    # D4: p3 present+flagged = TP. p1 reference absent -> not defective.
    assert (r["D4"]["tp"], r["D4"]["fn"], r["D4"]["recall"]) == (1, 0, 1.0)
    # D2: p2 TP. D1: p2 missed (adjudicated present) -> FN.
    assert (r["D2"]["tp"], r["D2"]["fn"]) == (1, 0)
    assert (r["D1"]["tp"], r["D1"]["fn"], r["D1"]["recall"]) == (0, 1, 0.0)
    lo, hi = r["D1"]["ci"]
    assert lo == 0.0 and 0.9 < hi < 1.0
    # not scored: C3 (manual, not checked), D5 (not checked), codes with no defects
    assert "C3" not in r and "D5" not in r


def test_field_miss_rate(populated):
    m = metrics.field_miss_rate(populated, TAXONOMY)
    # defective scored cells: D4(p3), D2(p2), D1(p2) -> 3, missed 1 (D1)
    assert (m["missed"], m["defective"]) == (1, 3)
    assert m["rate"] == pytest.approx(1 / 3)
    assert m["packets_with_miss"] == 1
    assert m["ci"] == metrics.clopper_pearson(1, 3)


def test_precision(populated):
    p = metrics.precision(populated, TAXONOMY)
    # scored AI-flagged cells: D4(p1) ref absent, D2(p2) present, D4(p3) present -> 2 of 3.
    # D5(p3) is not checked, so out of scope.
    assert (p["confirmed"], p["flagged"]) == (2, 3)
    assert p["value"] == pytest.approx(2 / 3)
    assert p["ci"] == metrics.clopper_pearson(2, 3)


def test_not_checked_by_ai(populated):
    # defective reference cells outside scored codes: C3 (p2, adjudicated present)
    assert metrics.not_checked_by_ai(populated, TAXONOMY) == {
        "by_code": {"C3": 1},
        "errored": 0,
    }


def test_pending_cells_excluded(store):
    # blind present, AI silent, no adjudication yet -> pending, so not scored
    add_packet(store, "p1", flagged=[], present={"D1"})
    # shown with a pending count, but no tp/fn and no proportion
    assert metrics.per_code_recall(store, TAXONOMY) == {
        "D1": {"tp": 0, "fn": 0, "recall": None, "ci": None, "pending": 1}
    }
    m = metrics.field_miss_rate(store, TAXONOMY)
    assert (m["missed"], m["defective"], m["rate"], m["ci"]) == (0, 0, None, None)


def test_automation_bias(populated):
    # changes: D1 post-reveal (p2), D4 accepted (p3), D5 accepted (p3)
    # wrong: D1 changed to absent but adjudicated present; D5 accepted (present), adjudicated absent
    assert metrics.automation_bias(populated) == {"changes": 3, "wrong": 2}


def test_comment_count(populated):
    # p3 was locked with doesnt_fit=True in add_packet
    assert metrics.comment_count(populated) == {"doesnt_fit": 1, "total_reviews": 3}


# review fix-ups: pending, not-applicable, errored, automation bias, per-code precision


def set_status(store, pid, code, status):
    run_id = store._conn.execute("SELECT run_id FROM runs WHERE packet_id = ?", (pid,)).fetchone()[0]
    store._conn.execute(
        "INSERT OR REPLACE INTO run_codes (run_id, code, status) VALUES (?, ?, ?)",
        (run_id, code, status),
    )


def test_pending_reported_in_recall_miss_rate_and_precision(store):
    # p1: D1 blind present, AI silent; p2: D2 blind absent, AI flagged. Nobody adjudicated.
    add_packet(store, "p1", flagged=[], present={"D1"})
    add_packet(store, "p2", flagged=["D2"], present=set())
    recall = metrics.per_code_recall(store, TAXONOMY)
    assert recall["D1"] == {"tp": 0, "fn": 0, "recall": None, "ci": None, "pending": 1}
    assert recall["D2"]["pending"] == 1
    assert metrics.field_miss_rate(store, TAXONOMY)["pending"] == 2
    p = metrics.precision(store, TAXONOMY)
    # only the AI-flagged pending cell could change precision
    assert (p["flagged"], p["pending"]) == (0, 1)


def test_pending_is_zero_when_all_adjudicated(populated):
    assert all(v["pending"] == 0 for v in metrics.per_code_recall(populated, TAXONOMY).values())
    assert metrics.field_miss_rate(populated, TAXONOMY)["pending"] == 0
    assert metrics.precision(populated, TAXONOMY)["pending"] == 0


def test_pending_ignores_unscored_codes(store):
    # C3 is manual and unchecked, so its pending cell is out of scope
    add_packet(store, "p1", flagged=[], present={"C3"})
    assert metrics.field_miss_rate(store, TAXONOMY)["pending"] == 0


def test_not_applicable_counts_as_checked(store):
    add_packet(store, "p1", flagged=[], present={"D1"}, checked=())
    set_status(store, "p1", "D1", "not_applicable")
    store.record_adjudication("p1", "D1", "adj", True)
    r = metrics.per_code_recall(store, TAXONOMY)
    assert (r["D1"]["tp"], r["D1"]["fn"]) == (0, 1)
    assert metrics.field_miss_rate(store, TAXONOMY)["missed"] == 1
    assert metrics.not_checked_by_ai(store, TAXONOMY) == {"by_code": {}, "errored": 0}


def test_unregistered_errored_and_absent_are_not_checked(store):
    add_packet(store, "p1", flagged=[], present={"D1", "D2", "D4"}, checked=())
    set_status(store, "p1", "D1", "errored")
    set_status(store, "p1", "D2", "skipped_unregistered")
    # D4 has no run_codes row at all
    for code in ("D1", "D2", "D4"):
        store.record_adjudication("p1", code, "adj", True)
    assert metrics.per_code_recall(store, TAXONOMY) == {}
    assert metrics.not_checked_by_ai(store, TAXONOMY) == {
        "by_code": {"D1": 1, "D2": 1, "D4": 1},
        "errored": 1,
    }


def test_automation_bias_toward_ai_correct(store):
    add_packet(store, "p1", flagged=["D2"], present=set())
    rid = store._conn.execute("SELECT review_id FROM reviews").fetchone()[0]
    store.record_reveal_decision(rid, flag_id(store, rid, "D2"), "confirm")
    store.record_adjudication("p1", "D2", "adj", True)
    assert metrics.automation_bias(store) == {"changes": 1, "wrong": 0}


def test_automation_bias_toward_ai_wrong(store):
    add_packet(store, "p1", flagged=["D2"], present=set())
    rid = store._conn.execute("SELECT review_id FROM reviews").fetchone()[0]
    store.record_reveal_decision(rid, flag_id(store, rid, "D2"), "confirm")
    store.record_adjudication("p1", "D2", "adj", False)
    assert metrics.automation_bias(store) == {"changes": 1, "wrong": 1}


def test_automation_bias_away_from_ai_is_ignored(store):
    # D1: blind present, AI agrees, reviewer flips to absent (away from the AI)
    r1 = add_packet(store, "p1", flagged=["D1"], present={"D1"})
    store.record_post_reveal_answer(r1, "D1", False)
    # D2: blind absent, AI silent, reviewer flips to present (away from the AI)
    r2 = add_packet(store, "p2", flagged=[], present=set())
    store.record_post_reveal_answer(r2, "D2", True)
    assert metrics.automation_bias(store) == {"changes": 0, "wrong": 0}


def test_automation_bias_confirm_then_later_absent_is_no_change(store):
    # the shared fixture clock never moves, so tick it: order across tables needs real times
    ticks = iter(range(1, 100))
    store._now = lambda: NOW + timedelta(minutes=next(ticks))
    add_packet(store, "p1", flagged=["D2"], present=set())
    rid = store._conn.execute("SELECT review_id FROM reviews").fetchone()[0]
    store.record_reveal_decision(rid, flag_id(store, rid, "D2"), "confirm")
    store.record_post_reveal_answer(rid, "D2", False)
    assert metrics.automation_bias(store) == {"changes": 0, "wrong": 0}


def test_per_code_precision(populated):
    pc = metrics.per_code_precision(populated, TAXONOMY)
    # D4: p1 (ref absent) and p3 (ref present); D2: p2; D5 is unchecked so out
    assert set(pc) == {"D2", "D4"}
    assert (pc["D4"]["confirmed"], pc["D4"]["flagged"], pc["D4"]["value"]) == (1, 2, 0.5)
    assert pc["D4"]["ci"] == metrics.clopper_pearson(1, 2)
    assert (pc["D2"]["confirmed"], pc["D2"]["flagged"], pc["D2"]["pending"]) == (1, 1, 0)
    # pooled precision is unchanged
    assert metrics.precision(populated, TAXONOMY)["flagged"] == 3


def test_per_code_precision_shows_pending_only_code(store):
    add_packet(store, "p1", flagged=["D2"], present=set())
    pc = metrics.per_code_precision(store, TAXONOMY)
    assert pc["D2"] == {"confirmed": 0, "flagged": 0, "value": None, "ci": None, "pending": 1}


def test_clopper_pearson_7_of_71_both_bounds_tight():
    lo, hi = metrics.clopper_pearson(7, 71)
    assert lo == pytest.approx(0.0406, abs=5e-4)
    assert hi == pytest.approx(0.1926, abs=5e-4)


# recount after taxonomy edits (ADR 0011 "Recount scope")


def version_of(version, **code_changes):
    """The real taxonomy at another version, with fields of some codes changed."""
    codes = [
        c.model_copy(update=code_changes[c.code]) if c.code in code_changes else c
        for c in TAXONOMY.codes
    ]
    return TAXONOMY.model_copy(update={"taxonomy_version": version, "codes": codes})


V011 = version_of("0.1.1", D4={"title": "Reworded"})
V020 = version_of("0.2.0", D4={"title": "Reworded"}, D2={"defect": "A new meaning."})


def test_cells_carry_the_review_taxonomy_version(populated):
    assert {c["taxonomy_version"] for c in populated.cells()} == {"0.1.0"}


def test_recount_since_patch_changes_nothing():
    r = metrics.recount_since([TAXONOMY, V011])
    assert set(r.codes.values()) == {"0.1.0"}
    assert r.miss_rate == "0.1.0"


def test_recount_since_minor_restarts_that_code_and_the_miss_rate():
    r = metrics.recount_since([TAXONOMY, V011, V020])
    assert r.codes["D2"] == "0.2.0"
    assert r.codes["D4"] == "0.1.0" and r.codes["D1"] == "0.1.0"
    assert r.miss_rate == "0.2.0"


def test_recount_since_added_code_counts_from_its_version():
    from courtside import taxonomy_edit  # noqa: F401  (history helpers live there)

    extra = V020.codes[3].model_copy(update={"code": "B9"})
    v030 = V020.model_copy(update={"taxonomy_version": "0.3.0", "codes": [*V020.codes, extra]})
    r = metrics.recount_since([TAXONOMY, V011, V020, v030])
    assert r.codes["B9"] == "0.3.0"
    assert r.miss_rate == "0.3.0"
    assert r.codes["D2"] == "0.2.0"


def test_recount_since_single_version_history():
    r = metrics.recount_since([TAXONOMY])
    assert r.miss_rate == "0.1.0" and set(r.codes.values()) == {"0.1.0"}


def test_recall_excludes_reviews_before_that_codes_minor_edit(store):
    # p1 reviewed under 0.1.0, p2 under 0.2.0; both have D2 and D1 defects the AI caught
    add_packet(store, "p1", flagged=["D1", "D2"], present={"D1", "D2"})
    add_packet(store, "p2", flagged=["D1", "D2"], present={"D1", "D2"}, tax=V020)
    since = metrics.recount_since([TAXONOMY, V020])
    plain = metrics.per_code_recall(store, V020)
    assert plain["D2"]["tp"] == 2 and plain["D1"]["tp"] == 2
    scoped = metrics.per_code_recall(store, V020, since=since)
    # D2 changed in 0.2.0: only p2 counts. D1 is untouched: both count.
    assert scoped["D2"]["tp"] == 1
    assert scoped["D1"]["tp"] == 2


def test_precision_excludes_reviews_before_that_codes_minor_edit(store):
    add_packet(store, "p1", flagged=["D2"], present={"D2"})
    add_packet(store, "p2", flagged=["D2"], present={"D2"}, tax=V020)
    since = metrics.recount_since([TAXONOMY, V020])
    assert metrics.per_code_precision(store, V020)["D2"]["flagged"] == 2
    assert metrics.per_code_precision(store, V020, since=since)["D2"]["flagged"] == 1


def test_miss_rate_restarts_at_the_last_minor(store):
    # p1 (0.1.0) missed a D1 defect; p2 (0.2.0) missed nothing
    add_packet(store, "p1", flagged=[], present={"D1"})
    add_packet(store, "p2", flagged=["D1"], present={"D1"}, tax=V020)
    # the missed cell is a disagreement: adjudicate it present so it counts
    store.record_adjudication("p1", "D1", "adj", True)
    since = metrics.recount_since([TAXONOMY, V020])
    assert metrics.field_miss_rate(store, V020)["missed"] == 1
    scoped = metrics.field_miss_rate(store, V020, since=since)
    assert scoped["missed"] == 0 and scoped["defective"] == 1


def test_patch_only_history_keeps_everything(store):
    add_packet(store, "p1", flagged=["D2"], present={"D2"})
    add_packet(store, "p2", flagged=["D2"], present={"D2"}, tax=V011)
    since = metrics.recount_since([TAXONOMY, V011])
    assert metrics.per_code_recall(store, V011, since=since)["D2"]["tp"] == 2
    assert metrics.field_miss_rate(store, V011, since=since)["defective"] == 2


def test_version_compare_is_numeric_not_lexical(store):
    v0100 = version_of("0.10.0", D2={"defect": "Changed."})
    v090 = version_of("0.9.0", D2={"defect": "Changed once."})
    add_packet(store, "p1", flagged=["D2"], present={"D2"}, tax=v090)
    add_packet(store, "p2", flagged=["D2"], present={"D2"}, tax=v0100)
    since = metrics.recount_since([TAXONOMY, v090, v0100])
    # since D2 = 0.10.0, so a 0.9.0 review is out even though "0.9.0" > "0.10.0" as text
    assert metrics.per_code_recall(store, v0100, since=since)["D2"]["tp"] == 1


def test_recount_since_major_restarts_every_metric():
    # a developer retires D12: MAJOR restarts every code and the miss rate (protocol section 5)
    v030 = V020.model_copy(
        update={"taxonomy_version": "0.3.0", "codes": [
            c.model_copy(update={"status": "retired"}) if c.code == "D12" else c
            for c in V020.codes
        ]}
    )
    r = metrics.recount_since([TAXONOMY, V020, v030])
    assert set(r.codes.values()) == {"0.3.0"}
    assert r.miss_rate == "0.3.0"


# LLM label acceptance (ADR 0010): explain-only, so reviewers' accept/dismiss is the signal


def add_note(store, rid, status, label=None, code="D7"):
    """Attach a hand-made annotation to the review's flag of this code."""
    fid = store._conn.execute(
        "SELECT f.flag_id FROM flags f JOIN reviews r USING (run_id) "
        "WHERE r.review_id = ? AND f.code = ?",
        (rid, code),
    ).fetchone()[0]
    store._conn.execute(
        "INSERT INTO annotations (flag_id, status, label, reason, error, trace_json, created_at) "
        "VALUES (?, ?, ?, 'why', NULL, '{}', 't')",
        (fid, status, label),
    )
    return fid


def test_llm_label_acceptance_counts_per_label(store):
    def reviewed(pid, status, label, decision=None, present=()):
        rid = add_packet(store, pid, ["D7"], present)
        add_note(store, rid, status, label)
        if decision:
            store.record_reveal_decision(rid, flag_id(store, rid, "D7"), decision)
        return rid

    reviewed("p1", "ok", "typo", "confirm")
    reviewed("p2", "ok", "typo", "dismiss")
    reviewed("p3", "ok", "typo", "confirm")
    reviewed("p4", "ok", "likely_different_person", "dismiss")
    reviewed("p5", "ok", "typo")  # shown but not decided yet
    reviewed("p6", "errored", None, "confirm")
    reviewed("p7", "not_run", None, "dismiss")
    # the reviewer already marked D7 present, so the flag was never shown in the reveal
    rid = add_packet(store, "p8", ["D7"], {"D7"})
    add_note(store, rid, "ok", "typo")

    got = metrics.llm_label_acceptance(store)
    typo = got["by_label"]["typo"]
    assert (typo["confirmed"], typo["dismissed"]) == (2, 1)
    assert typo["rate"] == pytest.approx(2 / 3)
    assert typo["ci"] == metrics.clopper_pearson(2, 3)
    ldp = got["by_label"]["likely_different_person"]
    assert (ldp["confirmed"], ldp["dismissed"], ldp["rate"]) == (0, 1, 0.0)
    for empty in ("middle_name_or_initial", "unclear"):
        assert got["by_label"][empty] == {"confirmed": 0, "dismissed": 0, "mixed": 0, "rate": None, "ci": None}
    assert list(got["by_label"]) == [
        "typo", "middle_name_or_initial", "likely_different_person", "unclear",
    ]
    assert (got["undecided"], got["errored"], got["not_run"]) == (1, 1, 1)


def test_llm_label_acceptance_empty_and_unlocked_only(store):
    empty = {"confirmed": 0, "dismissed": 0, "mixed": 0, "rate": None, "ci": None}
    got = metrics.llm_label_acceptance(store)
    assert all(v == empty for v in got["by_label"].values())
    assert (got["undecided"], got["errored"], got["not_run"]) == (0, 0, 0)
    # an open review is invisible: nothing may be read before the lock
    store._conn.execute(
        "INSERT INTO packets (packet_id, packet_json, sampled, received_at) VALUES ('px', '{}', 1, 't')"
    )
    run_id = store._conn.execute(
        "INSERT INTO runs (packet_id, rules_version, commit_sha, taxonomy_version, created_at) "
        "VALUES ('px', 'r', 'c', ?, 't')", (TAXONOMY.taxonomy_version,)
    ).lastrowid
    store._conn.execute(
        "INSERT INTO flags (run_id, code, evidence, rules_version) VALUES (?, 'D7', 'e', 'r')", (run_id,)
    )
    rid = store.open_review("px", "rev1", TAXONOMY)
    add_note(store, rid, "ok", "typo")
    assert metrics.llm_label_acceptance(store)["by_label"]["typo"] == empty


def notes_on_all_d7(store, rid, labels):
    """One ok note per D7 flag of the review, with these labels in flag order."""
    fids = [r[0] for r in store._conn.execute(
        "SELECT f.flag_id FROM flags f JOIN reviews r USING (run_id) "
        "WHERE r.review_id = ? AND f.code = 'D7' ORDER BY f.flag_id", (rid,))]
    for fid, label in zip(fids, labels):
        store._conn.execute(
            "INSERT INTO annotations (flag_id, status, label, reason, error, trace_json, created_at) "
            "VALUES (?, 'ok', ?, 'why', NULL, '{}', 't')", (fid, label)
        )
    return fids


def test_acceptance_counts_one_unit_per_review_and_label(store):
    # three typo flags on one packet must not count as three observations
    rid = add_packet(store, "p1", ["D7", "D7", "D7"], set())
    fids = notes_on_all_d7(store, rid, ["typo", "typo", "typo"])
    for fid in fids:
        store.record_reveal_decision(rid, fid, "confirm")
    # a second review where every typo flag is dismissed
    rid2 = add_packet(store, "p2", ["D7", "D7"], set())
    for fid in notes_on_all_d7(store, rid2, ["typo", "typo"]):
        store.record_reveal_decision(rid2, fid, "dismiss")
    typo = metrics.llm_label_acceptance(store)["by_label"]["typo"]
    assert (typo["confirmed"], typo["dismissed"], typo["mixed"]) == (1, 1, 0)
    assert typo["rate"] == 0.5 and typo["ci"] == metrics.clopper_pearson(1, 2)


def test_acceptance_mixed_unit_is_counted_apart_and_out_of_the_rate(store):
    # unit categories: all confirmed = accepted, all dismissed = dismissed, some each = mixed
    rid = add_packet(store, "p1", ["D7", "D7"], set())
    f1, f2 = notes_on_all_d7(store, rid, ["typo", "typo"])
    store.record_reveal_decision(rid, f1, "confirm")
    store.record_reveal_decision(rid, f2, "dismiss")
    rid2 = add_packet(store, "p2", ["D7"], set())
    (g,) = notes_on_all_d7(store, rid2, ["typo"])
    store.record_reveal_decision(rid2, g, "confirm")
    got = metrics.llm_label_acceptance(store)
    typo = got["by_label"]["typo"]
    assert (typo["confirmed"], typo["dismissed"], typo["mixed"]) == (1, 0, 1)
    assert typo["rate"] == 1.0 and typo["ci"] == metrics.clopper_pearson(1, 1)
    assert got["undecided"] == 0


def test_acceptance_mixed_only_has_no_rate(store):
    rid = add_packet(store, "p1", ["D7", "D7"], set())
    f1, f2 = notes_on_all_d7(store, rid, ["typo", "typo"])
    store.record_reveal_decision(rid, f1, "confirm")
    store.record_reveal_decision(rid, f2, "dismiss")
    typo = metrics.llm_label_acceptance(store)["by_label"]["typo"]
    assert typo["mixed"] == 1 and typo["rate"] is None and typo["ci"] is None


def test_acceptance_unit_with_an_undecided_flag_is_undecided(store):
    rid = add_packet(store, "p1", ["D7", "D7"], set())
    fids = notes_on_all_d7(store, rid, ["typo", "typo"])
    store.record_reveal_decision(rid, fids[0], "confirm")
    got = metrics.llm_label_acceptance(store)
    assert got["by_label"]["typo"]["confirmed"] == 0 and got["undecided"] == 1


def test_acceptance_skips_unknown_labels(store):
    rid = add_packet(store, "p1", ["D7"], set())
    (fid,) = notes_on_all_d7(store, rid, ["brand_new_label"])
    store.record_reveal_decision(rid, fid, "confirm")
    got = metrics.llm_label_acceptance(store)
    assert all(v["confirmed"] == 0 for v in got["by_label"].values())
