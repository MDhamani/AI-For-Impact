"""Tests for the SQLite store (ADR 0013): blindness, lock, atomicity, sampling order."""

import copy
import itertools
import json
import random
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from courtside import llm
from courtside import store as store_mod
from courtside.packet import Packet
from courtside.store import BlindPassNotLocked, MissingRun, Store, blind_codes_for
from courtside.taxonomy import load_taxonomy

FIXTURE = Path(__file__).parent / "fixtures" / "sample-clean.json"
TAXONOMY = load_taxonomy()
START = datetime(2026, 11, 13, 12, 0, tzinfo=UTC)


def make_clock():
    # each call moves one minute forward so every timestamp is different
    ticks = itertools.count()
    return lambda: START + timedelta(minutes=next(ticks))


def clean_packet(packet_id="p-clean") -> Packet:
    data = copy.deepcopy(json.loads(FIXTURE.read_text(encoding="utf-8")))
    data["packet_id"] = packet_id
    return Packet.model_validate(data)


def defective_packet(packet_id="p-bad") -> Packet:
    # no waiver in the packet, so D2 should fire
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["packet_id"] = packet_id
    data["documents"] = [d for d in data["documents"] if d["type"] != "verified_waiver"]
    return Packet.model_validate(data)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "test.db", now=make_clock())
    s.create_schema()
    return s


def all_answers(value=False) -> dict[str, bool]:
    return {c: value for c in blind_codes_for(TAXONOMY)}


def sampled_review(store, packet=None, reviewer="rev1") -> int:
    packet = packet or defective_packet()
    store.intake(packet, TAXONOMY, 1.0, random.Random(1))
    return store.open_review(packet.packet_id, reviewer, TAXONOMY)


def count(store, table) -> int:
    return store._conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# blind codes


def test_blind_codes_are_all_non_retired():
    codes = blind_codes_for(TAXONOMY)
    expected = {c.code for c in TAXONOMY.codes if c.status != "retired"}
    assert set(codes) == expected
    assert len(codes) == len(set(codes))
    assert {"A1", "C3", "D11", "ADV1"} <= set(codes)


# blindness


def test_flags_withheld_until_lock(store):
    review_id = sampled_review(store)
    with pytest.raises(BlindPassNotLocked):
        store.flags_for_review(review_id)
    store.lock_blind_pass(review_id, all_answers(), False, "")
    flags = store.flags_for_review(review_id)
    assert any(f["code"] == "D2" for f in flags)
    assert {"flag_id", "code", "superseded_by"} <= set(flags[0])


def test_lock_is_permanent(store):
    review_id = sampled_review(store)
    store.lock_blind_pass(review_id, all_answers(False), False, "first")
    before = store._conn.execute("SELECT * FROM blind_codes ORDER BY code").fetchall()
    with pytest.raises(ValueError):
        store.lock_blind_pass(review_id, all_answers(True), True, "second")
    after = store._conn.execute("SELECT * FROM blind_codes ORDER BY code").fetchall()
    assert before == after
    assert store._conn.execute("SELECT text FROM comments").fetchone()[0] == "first"


def test_failed_lock_writes_nothing(store):
    review_id = sampled_review(store)
    # an unbindable comment fails after blind_codes were already inserted
    with pytest.raises(sqlite3.Error):
        store.lock_blind_pass(review_id, all_answers(), False, object())
    assert count(store, "blind_codes") == 0
    assert count(store, "comments") == 0
    row = store._conn.execute("SELECT locked_at FROM reviews").fetchone()
    assert row[0] is None
    with pytest.raises(BlindPassNotLocked):
        store.flags_for_review(review_id)


def test_answers_must_match_blind_codes(store):
    review_id = sampled_review(store)
    missing = all_answers()
    missing.pop("D1")
    with pytest.raises(ValueError):
        store.lock_blind_pass(review_id, missing, False, "")
    extra = {**all_answers(), "ZZ9": True}
    with pytest.raises(ValueError):
        store.lock_blind_pass(review_id, extra, False, "")
    assert count(store, "blind_codes") == 0


def test_lock_unknown_review_raises(store):
    with pytest.raises(ValueError):
        store.lock_blind_pass(999, all_answers(), False, "")


# intake and sampling


def test_prescan_failure_writes_nothing(store, monkeypatch):
    def boom(packet, taxonomy):
        raise RuntimeError("scan broke")

    monkeypatch.setattr(store_mod, "run_prescan", boom)
    with pytest.raises(RuntimeError):
        store.intake(clean_packet(), TAXONOMY, 1.0, random.Random(3))
    assert count(store, "packets") == 0
    assert count(store, "runs") == 0
    assert count(store, "flags") == 0
    assert count(store, "run_codes") == 0


def test_sampling_draw_happens_before_prescan(store, monkeypatch):
    order = []

    class SpyRng(random.Random):
        def random(self):
            order.append("draw")
            return super().random()

    real = store_mod.run_prescan

    def spy(packet, taxonomy):
        order.append("scan")
        return real(packet, taxonomy)

    monkeypatch.setattr(store_mod, "run_prescan", spy)
    store.intake(clean_packet(), TAXONOMY, 0.5, SpyRng(5))
    assert order == ["draw", "scan"]


def test_rate_zero_not_sampled(store):
    assert store.intake(clean_packet(), TAXONOMY, 0.0, random.Random(1)) is False
    with pytest.raises(ValueError):
        store.open_review("p-clean", "rev1", TAXONOMY)


def test_rate_one_sampled(store):
    assert store.intake(clean_packet(), TAXONOMY, 1.0, random.Random(1)) is True
    assert isinstance(store.open_review("p-clean", "rev1", TAXONOMY), int)


def test_open_review_unknown_packet_raises(store):
    with pytest.raises(ValueError):
        store.open_review("nope", "rev1", TAXONOMY)


def test_intake_stores_run_and_flags(store):
    store.intake(defective_packet(), TAXONOMY, 1.0, random.Random(1))
    run = store._conn.execute("SELECT * FROM runs").fetchone()
    assert run["taxonomy_version"] == TAXONOMY.taxonomy_version
    assert count(store, "flags") >= 1
    status = store._conn.execute(
        "SELECT status FROM run_codes WHERE run_id = ? AND code = 'D2'", (run["run_id"],)
    ).fetchone()
    assert status[0] == "run"


def test_clean_packet_has_run_codes_but_no_flags(store):
    store.intake(clean_packet(), TAXONOMY, 1.0, random.Random(1))
    assert count(store, "runs") == 1
    assert count(store, "flags") == 0
    statuses = {r[0] for r in store._conn.execute("SELECT status FROM run_codes")}
    assert "run" in statuses
    assert statuses <= {"run", "not_applicable", "skipped_unregistered", "errored"}


def test_duplicate_intake_raises(store):
    store.intake(clean_packet(), TAXONOMY, 1.0, random.Random(1))
    with pytest.raises(sqlite3.IntegrityError):
        store.intake(clean_packet(), TAXONOMY, 1.0, random.Random(1))
    assert count(store, "runs") == 1


# reveal decisions


def locked_review(store):
    review_id = sampled_review(store)
    store.lock_blind_pass(review_id, all_answers(), False, "")
    return review_id


def test_reveal_decisions_append_and_leave_blind_alone(store):
    review_id = locked_review(store)
    flag_id = store.flags_for_review(review_id)[0]["flag_id"]
    before = store._conn.execute("SELECT * FROM blind_codes ORDER BY code").fetchall()
    store.record_reveal_decision(review_id, flag_id, "confirm")
    store.record_reveal_decision(review_id, flag_id, "dismiss")
    rows = store._conn.execute(
        "SELECT decision FROM reveal_decisions ORDER BY decision_id"
    ).fetchall()
    assert [r[0] for r in rows] == ["confirm", "dismiss"]
    after = store._conn.execute("SELECT * FROM blind_codes ORDER BY code").fetchall()
    assert before == after


def test_reveal_before_lock_raises(store):
    review_id = sampled_review(store)
    flag_id = store._conn.execute("SELECT flag_id FROM flags").fetchone()[0]
    with pytest.raises(BlindPassNotLocked):
        store.record_reveal_decision(review_id, flag_id, "confirm")
    assert count(store, "reveal_decisions") == 0


def test_reveal_on_foreign_flag_raises(store):
    review_id = locked_review(store)
    # a second packet's flag does not belong to this review
    store.intake(defective_packet("p-other"), TAXONOMY, 0.0, random.Random(1))
    foreign = store._conn.execute(
        "SELECT f.flag_id FROM flags f JOIN runs r USING (run_id) WHERE r.packet_id = 'p-other'"
    ).fetchone()[0]
    with pytest.raises(ValueError):
        store.record_reveal_decision(review_id, foreign, "confirm")


def test_reveal_bad_decision_raises(store):
    review_id = locked_review(store)
    flag_id = store.flags_for_review(review_id)[0]["flag_id"]
    with pytest.raises(ValueError):
        store.record_reveal_decision(review_id, flag_id, "maybe")


# clock and schema


def test_timestamps_come_from_clock(store):
    # clock calls in order: packet received_at (0), run created_at (1), open_review (2), lock (3)
    store.intake(clean_packet(), TAXONOMY, 1.0, random.Random(1))
    review_id = store.open_review("p-clean", "rev1", TAXONOMY)
    store.lock_blind_pass(review_id, all_answers(), False, "")
    received = store._conn.execute("SELECT received_at FROM packets").fetchone()[0]
    opened, locked = store._conn.execute(
        "SELECT opened_at, locked_at FROM reviews"
    ).fetchone()
    assert received == START.isoformat()
    assert opened == (START + timedelta(minutes=2)).isoformat()
    assert locked == (START + timedelta(minutes=3)).isoformat()


def test_create_schema_idempotent(store):
    store.create_schema()
    store.create_schema()
    assert count(store, "packets") == 0


def test_foreign_keys_enforced(store):
    with pytest.raises(sqlite3.IntegrityError):
        store._conn.execute(
            "INSERT INTO reviews (packet_id, reviewer, opened_at, taxonomy_version, "
            "blind_codes_json) VALUES ('x', 'r', 't', 'v', '[]')"
        )


# fix-ups: run/taxonomy tie, reads, post-reveal, race


def test_review_stores_run_taxonomy_and_blind_list(store):
    review_id = sampled_review(store)
    review = store.review(review_id)
    run_id = store._conn.execute("SELECT run_id FROM runs").fetchone()[0]
    assert review["run_id"] == run_id
    assert review["taxonomy_version"] == TAXONOMY.taxonomy_version
    assert json.loads(review["blind_codes_json"]) == blind_codes_for(TAXONOMY)
    assert "flags" not in review


def test_flags_for_review_without_run_raises(store):
    store._conn.execute(
        "INSERT INTO packets (packet_id, packet_json, sampled, received_at) "
        "VALUES ('p-norun', '{}', 1, 't')"
    )
    store._conn.execute(
        "INSERT INTO reviews (packet_id, reviewer, opened_at, locked_at, taxonomy_version, "
        "blind_codes_json) VALUES ('p-norun', 'r', 't', 't', 'v', '[]')"
    )
    with pytest.raises(MissingRun):
        store.flags_for_review(1)


def test_two_reviewers_can_open_same_packet(store):
    store.intake(clean_packet(), TAXONOMY, 1.0, random.Random(1))
    a = store.open_review("p-clean", "rev1", TAXONOMY)
    b = store.open_review("p-clean", "rev2", TAXONOMY)
    assert a != b


def test_same_reviewer_twice_raises(store):
    store.intake(clean_packet(), TAXONOMY, 1.0, random.Random(1))
    store.open_review("p-clean", "rev1", TAXONOMY)
    with pytest.raises(ValueError):
        store.open_review("p-clean", "rev1", TAXONOMY)
    assert count(store, "reviews") == 1


def test_doesnt_fit_and_comment_stored(store):
    review_id = sampled_review(store)
    assert store.comment(review_id) is None
    store.lock_blind_pass(review_id, all_answers(), True, "odd packet")
    c = store.comment(review_id)
    assert c["doesnt_fit"] == 1 and c["text"] == "odd packet" and c["created_at"]


def test_blind_answers_read(store):
    review_id = sampled_review(store)
    answers = all_answers()
    answers["D2"] = True
    store.lock_blind_pass(review_id, answers, False, "")
    assert store.blind_answers(review_id) == answers


def test_list_sampled_packets(store):
    store.intake(clean_packet("p-in"), TAXONOMY, 1.0, random.Random(1))
    store.intake(clean_packet("p-out"), TAXONOMY, 0.0, random.Random(1))
    assert store.list_sampled_packets() == ["p-in"]


def test_post_reveal_answer_stored_blind_unchanged(store):
    review_id = locked_review(store)
    before = store._conn.execute("SELECT * FROM blind_codes ORDER BY code").fetchall()
    store.record_post_reveal_answer(review_id, "D2", True)
    row = store._conn.execute("SELECT code, present FROM post_reveal_answers").fetchone()
    assert tuple(row) == ("D2", 1)
    after = store._conn.execute("SELECT * FROM blind_codes ORDER BY code").fetchall()
    assert before == after


def test_post_reveal_answer_before_lock_raises(store):
    review_id = sampled_review(store)
    with pytest.raises(BlindPassNotLocked):
        store.record_post_reveal_answer(review_id, "D2", True)
    assert count(store, "post_reveal_answers") == 0


def test_post_reveal_answer_unknown_code_raises(store):
    review_id = locked_review(store)
    with pytest.raises(ValueError):
        store.record_post_reveal_answer(review_id, "ZZ9", True)


def test_lock_twice_raises_value_error(store):
    review_id = sampled_review(store)
    store.lock_blind_pass(review_id, all_answers(), False, "")
    with pytest.raises(ValueError):
        store.lock_blind_pass(review_id, all_answers(), False, "")


def test_lock_unknown_review_leaves_no_open_transaction(store):
    with pytest.raises(ValueError):
        store.lock_blind_pass(999, all_answers(), False, "")
    assert not store._conn.in_transaction


# reveal shows only differing flags, finalize, adjudication


def seed(store, packet_id, flagged=(), checked=("D1", "D2", "D4"), superseded=()):
    """Insert a packet, a run and hand-picked flags, so tests don't depend on the rules."""
    c = store._conn
    c.execute(
        "INSERT INTO packets (packet_id, packet_json, sampled, received_at) "
        "VALUES (?, '{}', 1, 't')",
        (packet_id,),
    )
    run_id = c.execute(
        "INSERT INTO runs (packet_id, rules_version, commit_sha, taxonomy_version, created_at) "
        "VALUES (?, 'r', 'c', ?, 't')",
        (packet_id, TAXONOMY.taxonomy_version),
    ).lastrowid
    for code in checked:
        c.execute("INSERT INTO run_codes (run_id, code, status) VALUES (?, ?, 'run')", (run_id, code))
    for code in flagged:
        c.execute(
            "INSERT INTO flags (run_id, code, document, field, evidence, rules_version) "
            "VALUES (?, ?, 'decree', 'f', 'ev', 'r')",
            (run_id, code),
        )
    for code in superseded:
        c.execute(
            "INSERT INTO flags (run_id, code, evidence, rules_version, superseded_by) "
            "VALUES (?, ?, 'ev', 'r', 'other')",
            (run_id, code),
        )


def seeded_review(store, packet_id, present=(), flagged=(), reviewer="rev1", **kw):
    seed(store, packet_id, flagged, **kw)
    review_id = store.open_review(packet_id, reviewer, TAXONOMY)
    answers = {c: c in present for c in blind_codes_for(TAXONOMY)}
    store.lock_blind_pass(review_id, answers, False, "")
    return review_id


def flag_id_for(store, review_id, code):
    return next(f["flag_id"] for f in store.differing_flags(review_id) if f["code"] == code)


def test_differing_flags_only_blind_absent(store):
    rid = seeded_review(
        store, "p1", present={"D1"}, flagged=["D1", "D2", "D4"], superseded=["D5"]
    )
    flags = store.differing_flags(rid)
    assert sorted(f["code"] for f in flags) == ["D2", "D4"]
    assert {"flag_id", "code", "document", "field", "evidence"} <= set(flags[0])
    # the all-flags read still has the agreed and superseded ones
    assert {"D1", "D5"} <= {f["code"] for f in store.flags_for_review(rid)}


def test_differing_flags_before_lock_raises(store):
    seed(store, "p1", flagged=["D2"])
    rid = store.open_review("p1", "rev1", TAXONOMY)
    with pytest.raises(BlindPassNotLocked):
        store.differing_flags(rid)


def test_reveal_decision_on_agreed_flag_raises(store):
    rid = seeded_review(store, "p1", present={"D1"}, flagged=["D1", "D2"])
    agreed = next(f["flag_id"] for f in store.flags_for_review(rid) if f["code"] == "D1")
    with pytest.raises(ValueError):
        store.record_reveal_decision(rid, agreed, "confirm")
    assert count(store, "reveal_decisions") == 0


def test_finalize(store):
    rid = seeded_review(store, "p1", present={"D1"}, flagged=["D1", "D2", "D4", "D5"])
    d2, d4, d5 = (flag_id_for(store, rid, c) for c in ("D2", "D4", "D5"))
    store.record_reveal_decision(rid, d2, "dismiss")
    store.record_reveal_decision(rid, d2, "confirm")  # latest wins
    store.record_reveal_decision(rid, d4, "dismiss")
    # D5 is not decided yet
    with pytest.raises(ValueError):
        store.finalize_review(rid, TAXONOMY)
    assert count(store, "final_codes") == 0
    assert store.review(rid)["finalized_at"] is None
    store.record_reveal_decision(rid, d5, "dismiss")
    store.record_post_reveal_answer(rid, "D5", True)  # reviewer changes own mind
    store.record_post_reveal_answer(rid, "C1", True)
    result = store.finalize_review(rid, TAXONOMY)
    assert [(r["code"], r["source"]) for r in result] == [
        ("C1", "reviewer"),
        ("D1", "reviewer"),
        ("D2", "ai_accepted"),
        ("D5", "reviewer"),
    ]
    templates = {c.code: c.comment_template for c in TAXONOMY.codes}
    assert all(r["comment_template"] == templates[r["code"]] for r in result)
    assert count(store, "final_codes") == 4
    assert store.review(rid)["finalized_at"] is not None
    with pytest.raises(ValueError):
        store.finalize_review(rid, TAXONOMY)


def test_finalize_before_lock_raises(store):
    seed(store, "p1")
    rid = store.open_review("p1", "rev1", TAXONOMY)
    with pytest.raises(BlindPassNotLocked):
        store.finalize_review(rid, TAXONOMY)


def test_post_reveal_back_to_absent_removes_code(store):
    rid = seeded_review(store, "p1", present={"D1"})
    store.record_post_reveal_answer(rid, "D1", False)
    assert store.finalize_review(rid, TAXONOMY) == []


def test_disagreements_both_directions(store):
    # D1 blind present, AI silent; D2 blind absent, AI flagged; D4 both agree present
    seeded_review(store, "p1", present={"D1", "D4"}, flagged=["D2", "D4"])
    assert store.disagreements("p1") == ["D1", "D2"]


def test_disagreements_ignore_superseded_and_unreviewed(store):
    seeded_review(store, "p1", flagged=[], superseded=["D2"])
    assert store.disagreements("p1") == []
    assert store.disagreements("nope") == []


def test_adjudication_item_order_is_stable_and_stored(store):
    seeded_review(store, "p1", present={"D1"}, flagged=["D2"])
    first = store.adjudication_item("p1", "D1", random.Random(1))
    assert set(first) == {"A", "B"}
    assert sorted(first.values()) == ["absent", "present"]
    # a different rng must not change a stored order
    for seed_ in range(10):
        assert store.adjudication_item("p1", "D1", random.Random(seed_)) == first
    row = store._conn.execute(
        "SELECT ai_side FROM adjudication_items WHERE packet_id='p1' AND code='D1'"
    ).fetchone()
    # D1: blind present, AI absent, so the AI's side says 'absent'
    assert first[row["ai_side"]] == "absent"
    assert count(store, "adjudication_items") == 1


def test_adjudication_item_not_a_disagreement_raises(store):
    seeded_review(store, "p1", present={"D1"}, flagged=["D2"])
    with pytest.raises(ValueError):
        store.adjudication_item("p1", "D4", random.Random(1))


def test_record_adjudication_rules(store):
    seeded_review(store, "p1", present={"D1"}, flagged=["D2"], reviewer="rev1")
    with pytest.raises(ValueError):
        store.record_adjudication("p1", "D1", "rev1", True)  # the blind reviewer
    with pytest.raises(ValueError):
        store.record_adjudication("p1", "D4", "adj", True)  # not a disagreement
    store.record_adjudication("p1", "D1", "adj", True)
    with pytest.raises(ValueError):
        store.record_adjudication("p1", "D1", "adj2", False)  # one per cell
    assert count(store, "adjudications") == 1
    assert not store._conn.in_transaction


def test_first_locked_review_is_the_one_used(store):
    # rev2 locks first, so its answers define the disagreements
    seed(store, "p1", flagged=["D2"])
    r1 = store.open_review("p1", "rev1", TAXONOMY)
    r2 = store.open_review("p1", "rev2", TAXONOMY)
    store.lock_blind_pass(r2, {c: c == "D1" for c in blind_codes_for(TAXONOMY)}, False, "")
    store.lock_blind_pass(r1, all_answers(), False, "")
    assert store.disagreements("p1") == ["D1", "D2"]
    with pytest.raises(ValueError):
        store.record_adjudication("p1", "D1", "rev2", True)
    with pytest.raises(ValueError):
        store.record_adjudication("p1", "D1", "rev1", True)  # any reviewer is barred
    store.record_adjudication("p1", "D1", "adj", True)


# review fix-ups: blindness of the item, finalize lock, later action wins, migration


def test_adjudication_item_key_order_never_leaks_ai_side(store):
    ai_sides = set()
    for i in range(12):
        pid = f"p{i}"
        seeded_review(store, pid, present={"D1"}, flagged=[])
        item = store.adjudication_item(pid, "D1", random.Random(i))
        # the dict order is the same whichever side the AI landed on
        assert list(item) == ["A", "B"]
        ai_sides.add(
            store._conn.execute(
                "SELECT ai_side FROM adjudication_items WHERE packet_id = ?", (pid,)
            ).fetchone()["ai_side"]
        )
    assert ai_sides == {"A", "B"}


def test_writes_blocked_after_finalize(store):
    rid = seeded_review(store, "p1", flagged=["D2"])
    d2 = flag_id_for(store, rid, "D2")
    store.record_reveal_decision(rid, d2, "dismiss")
    store.finalize_review(rid, TAXONOMY)
    with pytest.raises(ValueError):
        store.record_reveal_decision(rid, d2, "confirm")
    with pytest.raises(ValueError):
        store.record_post_reveal_answer(rid, "D2", True)
    with pytest.raises(ValueError):
        store.lock_blind_pass(rid, all_answers(), False, "")
    assert count(store, "reveal_decisions") == 1
    assert count(store, "post_reveal_answers") == 0
    assert not store._conn.in_transaction


def cell_for(store, packet_id, code):
    return next(c for c in store.cells() if c["packet_id"] == packet_id and c["code"] == code)


def test_confirm_then_post_reveal_absent_is_absent(store):
    rid = seeded_review(store, "p1", flagged=["D2"])
    store.record_reveal_decision(rid, flag_id_for(store, rid, "D2"), "confirm")
    store.record_post_reveal_answer(rid, "D2", False)
    assert cell_for(store, "p1", "D2")["final_present"] is False
    assert store.finalize_review(rid, TAXONOMY) == []


def test_post_reveal_absent_then_confirm_is_ai_accepted(store):
    rid = seeded_review(store, "p1", flagged=["D2"])
    store.record_post_reveal_answer(rid, "D2", False)
    store.record_reveal_decision(rid, flag_id_for(store, rid, "D2"), "confirm")
    assert cell_for(store, "p1", "D2")["final_present"] is True
    result = store.finalize_review(rid, TAXONOMY)
    assert [(r["code"], r["source"]) for r in result] == [("D2", "ai_accepted")]


def test_dismiss_after_confirm_returns_to_reviewer_answer(store):
    rid = seeded_review(store, "p1", flagged=["D2"])
    d2 = flag_id_for(store, rid, "D2")
    store.record_post_reveal_answer(rid, "D2", True)
    store.record_reveal_decision(rid, d2, "confirm")
    store.record_reveal_decision(rid, d2, "dismiss")
    # the reviewer's own latest answer was present, so it stays, as their own
    result = store.finalize_review(rid, TAXONOMY)
    assert [(r["code"], r["source"]) for r in result] == [("D2", "reviewer")]
    assert cell_for(store, "p1", "D2")["final_present"] is True


def test_adjudicator_cannot_be_any_reviewer_of_the_packet(store):
    seeded_review(store, "p1", present={"D1"}, flagged=["D2"], reviewer="rev1")
    # rev2 only opened the packet, never locked, and still can't adjudicate
    store.open_review("p1", "rev2", TAXONOMY)
    with pytest.raises(ValueError):
        store.record_adjudication("p1", "D1", "rev2", True)
    assert count(store, "adjudications") == 0
    store.record_adjudication("p1", "D1", "adj", True)


def test_finalize_missing_template_falls_back_to_empty(store):
    rid = seeded_review(store, "p1", present={"D1"})
    trimmed = TAXONOMY.model_copy(
        update={"codes": [c for c in TAXONOMY.codes if c.code != "D1"]}
    )
    result = store.finalize_review(rid, trimmed)
    assert result == [{"code": "D1", "source": "reviewer", "comment_template": ""}]
    assert store.review(rid)["finalized_at"] is not None
    assert count(store, "final_codes") == 1


def test_create_schema_adds_finalized_at_to_old_database(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    # reviews as it was before finalize existed
    old.execute(
        "CREATE TABLE reviews (review_id INTEGER PRIMARY KEY, packet_id TEXT NOT NULL, "
        "run_id INTEGER, reviewer TEXT NOT NULL, taxonomy_version TEXT NOT NULL, "
        "blind_codes_json TEXT NOT NULL, opened_at TEXT NOT NULL, locked_at TEXT, "
        "UNIQUE (packet_id, reviewer))"
    )
    old.execute(
        "INSERT INTO reviews (packet_id, reviewer, taxonomy_version, blind_codes_json, opened_at) "
        "VALUES ('p-old', 'r', 'v', '[]', 't')"
    )
    old.commit()
    old.close()
    s = Store(path)
    s.create_schema()
    cols = {r["name"] for r in s._conn.execute("PRAGMA table_info(reviews)")}
    assert "finalized_at" in cols
    assert s._conn.execute("SELECT finalized_at FROM reviews").fetchone()[0] is None
    s.create_schema()  # and a second run is harmless


# narrow reads for the dashboard pages (chunk 4); none may carry flags before the lock


def flag_bearing(obj) -> str:
    """The text of a read result, to look for flag evidence or AI codes in it."""
    return json.dumps(obj, default=str)


def test_packet_read_has_no_flags(store):
    packet = defective_packet()
    store.intake(packet, TAXONOMY, 1.0, random.Random(1))
    got = store.packet(packet.packet_id)
    assert got == packet
    with pytest.raises(ValueError):
        store.packet("nope")


def test_list_packets_and_reviewable(store):
    store.intake(defective_packet("p-a"), TAXONOMY, 1.0, random.Random(1))
    store.intake(clean_packet("p-b"), TAXONOMY, 0.0, random.Random(1))
    assert [(p["packet_id"], p["sampled"]) for p in store.list_packets()] == [
        ("p-a", True),
        ("p-b", False),
    ]
    assert store.reviewable_packets("rev1") == ["p-a"]
    store.open_review("p-a", "rev1", TAXONOMY)
    assert store.reviewable_packets("rev1") == []
    assert store.reviewable_packets("rev2") == ["p-a"]


def test_reviews_list_status_and_no_flag_fields(store):
    rid = sampled_review(store)
    (row,) = store.reviews()
    assert row["status"] == "open"
    assert not {"flags", "ai_flagged_codes", "evidence"} & set(row)
    assert "Verified Waiver" not in flag_bearing(row)
    store.lock_blind_pass(rid, all_answers(), False, "")
    assert store.reviews(reviewer="rev1")[0]["status"] == "locked"
    assert store.reviews(reviewer="someone-else") == []


def test_reviews_status_finalized(store):
    rid = seeded_review(store, "p1")
    store.finalize_review(rid, TAXONOMY)
    assert store.reviews()[0]["status"] == "finalized"


def test_reveal_reads_refuse_before_lock(store):
    seed(store, "p1", flagged=["D2"])
    rid = store.open_review("p1", "rev1", TAXONOMY)
    with pytest.raises(BlindPassNotLocked):
        store.reveal_decisions(rid)
    with pytest.raises(BlindPassNotLocked):
        store.current_answers(rid)


def test_reveal_reads_after_lock(store):
    rid = seeded_review(store, "p1", present={"D1"}, flagged=["D2"])
    d2 = flag_id_for(store, rid, "D2")
    assert store.reveal_decisions(rid) == {}
    store.record_reveal_decision(rid, d2, "confirm")
    assert store.reveal_decisions(rid) == {d2: "confirm"}
    answers = store.current_answers(rid)
    assert answers["D1"] is True and answers["D2"] is True and answers["D4"] is False


def test_final_codes_needs_finalized_review(store):
    rid = seeded_review(store, "p1", present={"D1"})
    with pytest.raises(ValueError):
        store.final_codes(rid)
    store.finalize_review(rid, TAXONOMY)
    assert store.final_codes(rid) == [{"code": "D1", "source": "reviewer"}]


def test_awaiting_adjudication_blindness_and_filters(store):
    # an unlocked review: nothing is awaiting, so no code can hint at what the AI flagged
    seed(store, "p1", flagged=["D2"])
    store.open_review("p1", "rev1", TAXONOMY)
    assert store.awaiting_adjudication("adj") == []
    assert store.pending_adjudications() == []


def test_awaiting_adjudication_after_lock(store):
    seeded_review(store, "p1", present={"D1"}, flagged=["D2"])
    # a second packet reviewed by the would-be adjudicator is excluded for them
    seeded_review(store, "p2", present={"D1"}, reviewer="adj")
    assert store.awaiting_adjudication("adj") == [{"packet_id": "p1", "codes": ["D1", "D2"]}]
    assert store.awaiting_adjudication("rev1") == [{"packet_id": "p2", "codes": ["D1"]}]
    assert len(store.pending_adjudications()) == 3
    store.record_adjudication("p1", "D1", "adj", True)
    assert store.awaiting_adjudication("adj") == [{"packet_id": "p1", "codes": ["D2"]}]
    store.record_adjudication("p1", "D2", "adj", True)
    assert store.awaiting_adjudication("adj") == []


def test_accountability_log_shows_ai_codes_only_after_lock(store):
    seed(store, "p1", flagged=["D2"])
    rid = store.open_review("p1", "rev1", TAXONOMY)
    (row,) = store.accountability_log()
    assert row["reviewer"] == "rev1" and row["locked_at"] is None
    assert row["rules_version"] == "r" and row["commit_sha"] == "c"
    assert row["taxonomy_version"] == TAXONOMY.taxonomy_version
    assert row["ai_flagged_codes"] is None
    assert row["accepted_codes"] is None and row["final_codes"] is None
    assert "D2" not in flag_bearing(row)
    answers = {c: False for c in blind_codes_for(TAXONOMY)}
    store.lock_blind_pass(rid, answers, False, "")
    (row,) = store.accountability_log()
    assert row["ai_flagged_codes"] == ["D2"]
    assert row["final_codes"] is None
    store.record_reveal_decision(rid, flag_id_for(store, rid, "D2"), "confirm")
    store.finalize_review(rid, TAXONOMY)
    (row,) = store.accountability_log()
    assert row["accepted_codes"] == ["D2"] and row["rejected_codes"] == []
    assert row["final_codes"] == ["D2"] and row["finalized_at"] is not None


def test_accountability_log_review_without_run(store):
    seed(store, "p1")
    store.open_review("p1", "rev1", TAXONOMY)
    store._conn.execute("UPDATE reviews SET run_id = NULL")
    (row,) = store.accountability_log()
    assert row["run_id"] is None and row["rules_version"] is None


# adjudicator exclusion ignores case; sampling seed and rate are recorded


def test_adjudicator_exclusion_ignores_case(store):
    seeded_review(store, "p1", present={"D1"}, flagged=["D2"], reviewer="Dana")
    assert store.awaiting_adjudication("dana") == []
    with pytest.raises(ValueError):
        store.record_adjudication("p1", "D1", "dana", True)
    # the display name stays as entered
    assert store.reviews()[0]["reviewer"] == "Dana"
    assert store.awaiting_adjudication("Ada") == [{"packet_id": "p1", "codes": ["D1", "D2"]}]
    store.record_adjudication("p1", "D1", "Ada", True)


def test_intake_records_rate_and_seed(store):
    store.intake(clean_packet("p-a"), TAXONOMY, 0.25, random.Random(7), seed=7)
    store.intake(clean_packet("p-b"), TAXONOMY, 1.0, random.Random(7))
    a, b = store.list_packets()
    assert (a["sample_rate"], a["sample_seed"]) == (0.25, 7)
    assert (b["sample_rate"], b["sample_seed"]) == (1.0, None)


def test_accountability_log_has_rate_and_seed(store):
    store.intake(defective_packet("p-a"), TAXONOMY, 1.0, random.Random(5), seed=5)
    store.open_review("p-a", "rev1", TAXONOMY)
    (row,) = store.accountability_log()
    assert (row["sample_rate"], row["sample_seed"]) == (1.0, 5)


def test_create_schema_adds_sampling_columns_to_old_database(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute(
        "CREATE TABLE packets (packet_id TEXT PRIMARY KEY, packet_json TEXT NOT NULL, "
        "sampled INTEGER NOT NULL, received_at TEXT NOT NULL)"
    )
    old.execute("INSERT INTO packets VALUES ('p-old', '{}', 1, 't')")
    old.commit()
    old.close()
    s = Store(path)
    s.create_schema()
    s.create_schema()  # still safe to repeat
    (row,) = s.list_packets()
    assert row["packet_id"] == "p-old" and row["sample_rate"] is None and row["sample_seed"] is None


# D7 LLM annotations (ADR 0010): written with the run, read only after the lock


def d7_packet(packet_id="p-d7") -> Packet:
    # the decree's petitioner is a typo of the petition's, so the D7 rule fires
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["packet_id"] = packet_id
    for d in data["documents"]:
        if d["type"] == "settlement_agreement_and_decree":
            d["caption"]["petitioner"] = "Dana Exampel"
    return Packet.model_validate(data)


def ok_annotator(flags):
    """Stands in for annotate_d7: an ok result per D7 flag, with a small trace."""
    return [
        llm.AnnotationResult(
            flag_index=i, code=f.code, document=f.document.value, field=f.field, status="ok",
            annotation=llm.Annotation(label=llm.AnnotationLabel.TYPO, reason="ZZ-NOTE one letter off"),
            trace={"model": "fake-gemma", "prompt_version": "d7-explain-v1"},
        )
        for i, f in enumerate(flags)
        if f.code == "D7"
    ]


def test_annotations_table_created_and_added_to_old_database(tmp_path):
    path = tmp_path / "old.db"
    old = Store(path)
    old.create_schema()
    old._conn.execute("DROP TABLE annotations")  # a database from before annotations existed
    old.close()
    s = Store(path)
    s.create_schema()
    s.create_schema()
    cols = {r["name"] for r in s._conn.execute("PRAGMA table_info(annotations)")}
    assert {"annotation_id", "flag_id", "status", "label", "reason", "error", "trace_json",
            "created_at"} <= cols


def test_intake_stores_annotations_with_the_flags(store):
    store.intake(d7_packet(), TAXONOMY, 1.0, random.Random(1), annotate=ok_annotator)
    row = store._conn.execute(
        "SELECT a.*, f.code FROM annotations a JOIN flags f USING (flag_id)"
    ).fetchone()
    assert row["code"] == "D7" and row["status"] == "ok" and row["label"] == "typo"
    assert row["reason"] == "ZZ-NOTE one letter off" and row["error"] is None
    assert json.loads(row["trace_json"])["model"] == "fake-gemma"
    assert row["created_at"]
    assert count(store, "annotations") == 1


def test_intake_without_annotator_writes_no_annotations(store):
    store.intake(d7_packet(), TAXONOMY, 1.0, random.Random(1))
    assert count(store, "annotations") == 0 and count(store, "flags") == 1


def test_unsampled_packets_are_not_annotated(store):
    calls = []
    store.intake(d7_packet(), TAXONOMY, 0.0, random.Random(1), annotate=lambda f: calls.append(f) or [])
    assert calls == []
    assert count(store, "annotations") == 0 and count(store, "flags") == 1


def test_annotation_happens_after_the_coin_and_scan_and_before_any_write(store, monkeypatch):
    order = []
    real_scan = store_mod.run_prescan

    def scan(packet, taxonomy):
        order.append("scan")
        return real_scan(packet, taxonomy)

    def annotate(flags):
        order.append(("annotate", count(store, "packets")))  # nothing written yet
        return ok_annotator(flags)

    class Rng(random.Random):
        def random(self):
            order.append("coin")
            return 0.0

    monkeypatch.setattr(store_mod, "run_prescan", scan)
    store.intake(d7_packet(), TAXONOMY, 1.0, Rng(), annotate=annotate)
    assert order == ["coin", "scan", ("annotate", 0)]


def test_annotator_gets_the_flags_in_stored_order(store):
    seen = []
    store.intake(d7_packet(), TAXONOMY, 1.0, random.Random(1), annotate=lambda f: seen.extend(f) or [])
    assert [f.code for f in seen] == ["D7"]


def test_bad_annotation_rolls_back_the_whole_intake(store):
    def bad(flags):
        (good,) = ok_annotator(flags)
        return [good.model_copy(update={"flag_index": 5})]  # no such flag

    with pytest.raises(ValueError):
        store.intake(d7_packet(), TAXONOMY, 1.0, random.Random(1), annotate=bad)
    for table in ("packets", "runs", "flags", "annotations"):
        assert count(store, table) == 0


def test_annotator_failure_writes_nothing(store):
    def boom(flags):
        raise RuntimeError("annotator broke")

    with pytest.raises(RuntimeError):
        store.intake(d7_packet(), TAXONOMY, 1.0, random.Random(1), annotate=boom)
    assert count(store, "packets") == 0


def d7_review(store, annotate=ok_annotator, reviewer="rev1") -> int:
    packet = d7_packet()
    store.intake(packet, TAXONOMY, 1.0, random.Random(1), annotate=annotate)
    return store.open_review(packet.packet_id, reviewer, TAXONOMY)


def test_annotations_withheld_until_lock(store):
    rid = d7_review(store)
    with pytest.raises(BlindPassNotLocked):
        store.annotations_for_review(rid)
    store.lock_blind_pass(rid, all_answers(), False, "")
    (note,) = store.annotations_for_review(rid)
    flag = store.flags_for_review(rid)[0]
    assert note["flag_id"] == flag["flag_id"]
    assert (note["status"], note["label"], note["reason"]) == ("ok", "typo", "ZZ-NOTE one letter off")
    assert note["trace"]["model"] == "fake-gemma"


def test_no_unlocked_read_carries_annotation_text(store):
    rid = d7_review(store)
    for text in (
        flag_bearing(store.reviews()),
        flag_bearing(store.review(rid)),
        flag_bearing(store.list_packets()),
        flag_bearing(store.reviewable_packets("rev2")),
        flag_bearing(store.accountability_log()),
        flag_bearing(store.cells()),
    ):
        assert "ZZ-NOTE" not in text and "fake-gemma" not in text and "typo" not in text
    for read in (store.annotations_for_review, store.differing_flags, store.reveal_decisions):
        with pytest.raises(BlindPassNotLocked):
            read(rid)


def test_annotations_for_review_unknown_review_and_missing_run(store):
    with pytest.raises(ValueError):
        store.annotations_for_review(999)
    rid = d7_review(store)
    store.lock_blind_pass(rid, all_answers(), False, "")
    store._conn.execute("UPDATE reviews SET run_id = NULL")
    with pytest.raises(MissingRun):
        store.annotations_for_review(rid)


def test_accountability_log_llm_summary_only_after_lock(store):
    rid = d7_review(store)
    (row,) = store.accountability_log()
    assert row["llm"] is None
    store.lock_blind_pass(rid, all_answers(), False, "")
    (row,) = store.accountability_log()
    assert row["llm"] == {"statuses": {"ok": 1}, "model": "fake-gemma", "prompt_version": "d7-explain-v1"}


def test_accountability_log_llm_summary_without_annotations(store):
    seeded_review(store, "p1", flagged=["D2"])
    (row,) = store.accountability_log()
    assert row["llm"] == {"statuses": {}, "model": None, "prompt_version": None}


def test_accountability_log_llm_summary_counts_not_run_and_errored(store):
    def mixed(flags):
        (ok,) = ok_annotator(flags)
        base = ok.model_dump()
        return [
            ok.model_copy(update={"status": "errored", "annotation": None, "error": "Timeout",
                                  "trace": {"model": None, "prompt_version": "d7-explain-v1"}}),
            llm.AnnotationResult(**{**base, "status": "not_run", "annotation": None, "trace": {}}),
        ]

    rid = d7_review(store, annotate=mixed)
    store.lock_blind_pass(rid, all_answers(), False, "")
    (row,) = store.accountability_log()
    assert row["llm"]["statuses"] == {"errored": 1, "not_run": 1}
    assert row["llm"]["prompt_version"] == "d7-explain-v1"


# the reveal decision records what the reviewer saw (ADR 0010 analysis: note shown or not)


def decided_note(store, annotate) -> str:
    rid = d7_review(store, annotate=annotate)
    store.lock_blind_pass(rid, all_answers(), False, "")
    fid = store.flags_for_review(rid)[0]["flag_id"]
    store.record_reveal_decision(rid, fid, "confirm")
    return store._conn.execute("SELECT note_shown FROM reveal_decisions").fetchone()[0]


def test_reveal_decision_records_that_an_ok_note_was_shown(store):
    assert decided_note(store, ok_annotator) == "ok"


def test_reveal_decision_records_errored_note(store):
    def errored(flags):
        (ok,) = ok_annotator(flags)
        return [ok.model_copy(update={"status": "errored", "annotation": None, "error": "x"})]

    assert decided_note(store, errored) == "errored"


@pytest.mark.parametrize("annotate", [None, lambda flags: [
    llm.AnnotationResult(flag_index=0, code="D7", document=None, field=None, status="not_run")]])
def test_reveal_decision_records_none_when_no_note_was_shown(store, annotate):
    assert decided_note(store, annotate) == "none"


def test_create_schema_adds_note_shown_to_old_database(tmp_path):
    path = tmp_path / "old.db"
    old = Store(path)
    old.create_schema()
    old._conn.execute("DROP TABLE reveal_decisions")
    old._conn.execute(
        "CREATE TABLE reveal_decisions (decision_id INTEGER PRIMARY KEY, review_id INTEGER NOT NULL, "
        "flag_id INTEGER NOT NULL, decision TEXT NOT NULL, decided_at TEXT NOT NULL)"
    )
    old.close()
    s = Store(path)
    s.create_schema()
    cols = {r["name"] for r in s._conn.execute("PRAGMA table_info(reveal_decisions)")}
    assert "note_shown" in cols
    s.create_schema()
