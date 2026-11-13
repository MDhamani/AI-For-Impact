"""Tests for the SQLite store (ADR 0013): blindness, lock, atomicity, sampling order."""

import copy
import itertools
import json
import random
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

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
