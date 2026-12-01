"""SQLite store for the dashboard (ADR 0013).

Holds packets, pre-scan runs, reviews and the audit trail. The blind pass stays
blind here, not in the UI: flags_for_review refuses until the review is locked.
"""

import json
import random
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from courtside.llm import AnnotationResult
from courtside.packet import Packet
from courtside.prescan import Flag, run_prescan
from courtside.taxonomy import Status, Taxonomy

SCHEMA = """
CREATE TABLE IF NOT EXISTS packets (
    packet_id TEXT PRIMARY KEY,
    packet_json TEXT NOT NULL,
    sampled INTEGER NOT NULL CHECK (sampled IN (0, 1)),
    received_at TEXT NOT NULL,
    sample_rate REAL,
    sample_seed INTEGER
);
CREATE TABLE IF NOT EXISTS runs (
    run_id INTEGER PRIMARY KEY,
    packet_id TEXT NOT NULL REFERENCES packets(packet_id),
    rules_version TEXT NOT NULL,
    commit_sha TEXT NOT NULL,
    taxonomy_version TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_codes (
    run_id INTEGER NOT NULL REFERENCES runs(run_id),
    code TEXT NOT NULL,
    status TEXT NOT NULL
        CHECK (status IN ('run', 'not_applicable', 'skipped_unregistered', 'errored')),
    detail TEXT,
    PRIMARY KEY (run_id, code)
);
CREATE TABLE IF NOT EXISTS flags (
    flag_id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES runs(run_id),
    code TEXT NOT NULL,
    document TEXT,
    field TEXT,
    evidence TEXT NOT NULL,
    rules_version TEXT NOT NULL,
    superseded_by TEXT
);
CREATE TABLE IF NOT EXISTS annotations (
    annotation_id INTEGER PRIMARY KEY,
    flag_id INTEGER NOT NULL REFERENCES flags(flag_id),
    status TEXT NOT NULL CHECK (status IN ('ok', 'errored', 'not_run')),
    label TEXT,
    reason TEXT,
    error TEXT,
    trace_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
    review_id INTEGER PRIMARY KEY,
    packet_id TEXT NOT NULL REFERENCES packets(packet_id),
    run_id INTEGER REFERENCES runs(run_id),
    reviewer TEXT NOT NULL,
    taxonomy_version TEXT NOT NULL,
    blind_codes_json TEXT NOT NULL,
    opened_at TEXT NOT NULL,
    locked_at TEXT,
    finalized_at TEXT,
    UNIQUE (packet_id, reviewer)
);
CREATE TABLE IF NOT EXISTS blind_codes (
    review_id INTEGER NOT NULL REFERENCES reviews(review_id),
    code TEXT NOT NULL,
    present INTEGER NOT NULL CHECK (present IN (0, 1)),
    PRIMARY KEY (review_id, code)
);
CREATE TABLE IF NOT EXISTS post_reveal_answers (
    answer_id INTEGER PRIMARY KEY,
    review_id INTEGER NOT NULL REFERENCES reviews(review_id),
    code TEXT NOT NULL,
    present INTEGER NOT NULL CHECK (present IN (0, 1)),
    decided_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS comments (
    review_id INTEGER NOT NULL UNIQUE REFERENCES reviews(review_id),
    doesnt_fit INTEGER NOT NULL CHECK (doesnt_fit IN (0, 1)),
    text TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reveal_decisions (
    decision_id INTEGER PRIMARY KEY,
    review_id INTEGER NOT NULL REFERENCES reviews(review_id),
    flag_id INTEGER NOT NULL REFERENCES flags(flag_id),
    decision TEXT NOT NULL CHECK (decision IN ('confirm', 'dismiss')),
    decided_at TEXT NOT NULL,
    note_shown TEXT
);
CREATE TABLE IF NOT EXISTS adjudications (
    adjudication_id INTEGER PRIMARY KEY,
    packet_id TEXT NOT NULL REFERENCES packets(packet_id),
    code TEXT NOT NULL,
    adjudicator TEXT NOT NULL,
    answer INTEGER NOT NULL CHECK (answer IN (0, 1)),
    decided_at TEXT NOT NULL,
    UNIQUE (packet_id, code)
);
CREATE TABLE IF NOT EXISTS final_codes (
    review_id INTEGER NOT NULL REFERENCES reviews(review_id),
    code TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('reviewer', 'ai_accepted')),
    PRIMARY KEY (review_id, code)
);
CREATE TABLE IF NOT EXISTS adjudication_items (
    packet_id TEXT NOT NULL REFERENCES packets(packet_id),
    code TEXT NOT NULL,
    ai_side TEXT NOT NULL CHECK (ai_side IN ('A', 'B')),
    PRIMARY KEY (packet_id, code)
);
CREATE TABLE IF NOT EXISTS taxonomy_edits (
    edit_id INTEGER PRIMARY KEY,
    editor TEXT NOT NULL,
    edited_at TEXT NOT NULL,
    old_version TEXT NOT NULL,
    new_version TEXT NOT NULL,
    code TEXT NOT NULL,
    field TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    reason TEXT
);
-- who has finished or skipped the first-login walkthrough; UI state, not study data
CREATE TABLE IF NOT EXISTS guide_seen (
    name TEXT NOT NULL,
    role TEXT NOT NULL,
    seen_at TEXT NOT NULL,
    PRIMARY KEY (name, role)
);
CREATE INDEX IF NOT EXISTS idx_runs_packet ON runs(packet_id);
CREATE INDEX IF NOT EXISTS idx_flags_run ON flags(run_id);
CREATE INDEX IF NOT EXISTS idx_annotations_flag ON annotations(flag_id);
CREATE INDEX IF NOT EXISTS idx_reviews_packet ON reviews(packet_id);
CREATE INDEX IF NOT EXISTS idx_reveal_review ON reveal_decisions(review_id);
CREATE INDEX IF NOT EXISTS idx_post_reveal_review ON post_reveal_answers(review_id);
"""

DECISIONS = ("confirm", "dismiss")
# run_codes statuses where the AI really looked at the code
CHECKED_STATUSES = ("run", "not_applicable")


class BlindPassNotLocked(Exception):
    """Raised when flags are asked for before the blind pass is locked."""


class MissingRun(Exception):
    """Raised when a review has no pre-scan run to show flags from."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def blind_codes_for(taxonomy: Taxonomy) -> list[str]:
    """Codes a blind reviewer answers: every code that isn't retired."""
    # the reviewer judges the packet on its own, so tier A, advisory and manual-only
    # codes count too; only retired codes drop out
    return [c.code for c in taxonomy.codes if c.status != Status.RETIRED]


class Store:
    """Thin wrapper over one sqlite3 connection."""

    def __init__(self, path: str | Path, now: Callable[[], datetime] | None = None):
        self._now = now or _utc_now
        # isolation_level=None = autocommit, so _tx below controls BEGIN/COMMIT itself
        self._conn = sqlite3.connect(path, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")

    def _stamp(self) -> str:
        return self._now().isoformat()

    @contextmanager
    def _tx(self, immediate: bool = False) -> Iterator[None]:
        """One transaction: commit on success, roll back on any error."""
        # IMMEDIATE takes the write lock up front so check-then-write can't race
        self._conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        try:
            yield
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        self._conn.execute("COMMIT")

    def create_schema(self) -> None:
        """Create all tables; safe to call again."""
        self._conn.executescript(SCHEMA)
        # databases made before these columns existed get them added
        self._add_column("reviews", "finalized_at", "TEXT")
        self._add_column("packets", "sample_rate", "REAL")
        self._add_column("packets", "sample_seed", "INTEGER")
        self._add_column("reveal_decisions", "note_shown", "TEXT")

    def _add_column(self, table: str, column: str, ddl: str) -> None:
        cols = {r["name"] for r in self._conn.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

    def close(self) -> None:
        self._conn.close()

    def intake(
        self,
        packet: Packet,
        taxonomy: Taxonomy,
        rate: float,
        rng: random.Random,
        seed: int | None = None,
        annotate: Callable[[list[Flag]], list[AnnotationResult]] | None = None,
    ) -> bool:
        """Decide sampling, scan, annotate, then store packet, run, flags and notes together.

        Returns sampled. The rate and the seed behind `rng` (if the caller knows it) are stored
        with the packet, so the sample can be redrawn and checked later.

        `annotate` (the D7 LLM check, ADR 0010) gets the scan's flags in stored order and returns
        results whose flag_index points into that list. It runs only for sampled packets, since
        only those reach a reveal, and before the transaction opens, so a slow model never holds
        the write lock. It must not raise (annotate_d7 never does); if it does, nothing is stored.
        """
        # sampling first: no scan output may exist when the coin is flipped (ADR 0007)
        sampled = rng.random() < rate
        flags, record = run_prescan(packet, taxonomy)
        annotations = annotate(flags) if annotate is not None and sampled else []
        statuses = (
            [(c, "run", None) for c in record.codes_run]
            + [(c, "not_applicable", None) for c in record.not_applicable]
            + [(c, "skipped_unregistered", None) for c in record.skipped_unregistered]
            + [(c, "errored", msg) for c, msg in record.errored.items()]
        )
        # one transaction: if anything fails, no packet row is left behind
        with self._tx():
            self._conn.execute(
                "INSERT INTO packets (packet_id, packet_json, sampled, received_at, "
                "sample_rate, sample_seed) VALUES (?, ?, ?, ?, ?, ?)",
                (packet.packet_id, packet.model_dump_json(), int(sampled), self._stamp(), rate, seed),
            )
            cur = self._conn.execute(
                "INSERT INTO runs (packet_id, rules_version, commit_sha, taxonomy_version, "
                "created_at) VALUES (?, ?, ?, ?, ?)",
                (
                    record.packet_id,
                    record.rules_version,
                    record.commit_sha,
                    record.taxonomy_version,
                    self._stamp(),
                ),
            )
            run_id = cur.lastrowid
            self._conn.executemany(
                "INSERT INTO run_codes (run_id, code, status, detail) VALUES (?, ?, ?, ?)",
                [(run_id, code, status, detail) for code, status, detail in statuses],
            )
            # one insert per flag: the ids are needed to attach the annotations
            flag_ids = [
                self._conn.execute(
                    "INSERT INTO flags (run_id, code, document, field, evidence, rules_version, "
                    "superseded_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        run_id,
                        f.code,
                        f.document.value if f.document else None,
                        f.field,
                        f.evidence,
                        f.rules_version,
                        f.superseded_by,
                    ),
                ).lastrowid
                for f in flags
            ]
            for a in annotations:
                if not 0 <= a.flag_index < len(flag_ids):
                    # inside the transaction, so the packet and run roll back with it
                    raise ValueError(f"Annotation points at flag {a.flag_index}, which doesn't exist")
                self._conn.execute(
                    "INSERT INTO annotations (flag_id, status, label, reason, error, trace_json, "
                    "created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        flag_ids[a.flag_index],
                        a.status,
                        a.annotation.label.value if a.annotation else None,
                        a.annotation.reason if a.annotation else None,
                        a.error,
                        json.dumps(a.trace, ensure_ascii=False),
                        self._stamp(),
                    ),
                )
        return sampled

    def open_review(self, packet_id: str, reviewer: str, taxonomy: Taxonomy) -> int:
        """Start a review of a sampled packet. Returns the review id."""
        row = self._conn.execute(
            "SELECT sampled FROM packets WHERE packet_id = ?", (packet_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"Unknown packet {packet_id}")
        if not row["sampled"]:
            raise ValueError(f"Packet {packet_id} was not sampled for audit")
        run = self._conn.execute(
            "SELECT run_id FROM runs WHERE packet_id = ? ORDER BY run_id DESC LIMIT 1",
            (packet_id,),
        ).fetchone()
        if run is None:
            raise ValueError(f"Packet {packet_id} has no pre-scan run")
        try:
            with self._tx():
                cur = self._conn.execute(
                    "INSERT INTO reviews (packet_id, run_id, reviewer, taxonomy_version, "
                    "blind_codes_json, opened_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        packet_id,
                        run["run_id"],
                        reviewer,
                        taxonomy.taxonomy_version,
                        json.dumps(blind_codes_for(taxonomy)),
                        self._stamp(),
                    ),
                )
        except sqlite3.IntegrityError as exc:
            if "UNIQUE" in str(exc):
                raise ValueError(f"{reviewer} already reviewed packet {packet_id}") from exc
            raise
        return cur.lastrowid

    def _review(self, review_id: int) -> sqlite3.Row:
        row = self._conn.execute(
            "SELECT * FROM reviews WHERE review_id = ?", (review_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"Unknown review {review_id}")
        return row

    def lock_blind_pass(
        self,
        review_id: int,
        answers: dict[str, bool],
        doesnt_fit: bool,
        comment: str,
    ) -> None:
        """Save the blind answers and comment, then lock. All or nothing, and final."""
        # IMMEDIATE: the locked check and the writes happen under one write lock
        with self._tx(immediate=True):
            review = self._review(review_id)
            if review["locked_at"] is not None:
                raise ValueError(f"Review {review_id} is already locked")
            expected = set(json.loads(review["blind_codes_json"]))
            if set(answers) != expected:
                missing = sorted(expected - set(answers))
                extra = sorted(set(answers) - expected)
                raise ValueError(
                    f"Answers must cover the blind codes: missing {missing}, extra {extra}"
                )
            stamp = self._stamp()
            self._conn.executemany(
                "INSERT INTO blind_codes (review_id, code, present) VALUES (?, ?, ?)",
                [(review_id, code, int(present)) for code, present in answers.items()],
            )
            self._conn.execute(
                "INSERT INTO comments (review_id, doesnt_fit, text, created_at) "
                "VALUES (?, ?, ?, ?)",
                (review_id, int(doesnt_fit), comment, stamp),
            )
            self._conn.execute(
                "UPDATE reviews SET locked_at = ? WHERE review_id = ?", (stamp, review_id)
            )

    def _require_locked(self, review_id: int) -> sqlite3.Row:
        review = self._review(review_id)
        if review["locked_at"] is None:
            raise BlindPassNotLocked(f"Review {review_id} is not locked yet")
        return review

    def _require_open_for_writes(self, review_id: int) -> sqlite3.Row:
        """Locked but not finalized: the only state where reveal answers may be written."""
        review = self._require_locked(review_id)
        if review["finalized_at"] is not None:
            raise ValueError(f"Review {review_id} is already finalized")
        return review

    def flags_for_review(self, review_id: int) -> list[dict]:
        """Flags of the run the review was opened on. Refuses until the blind pass is locked."""
        review = self._require_locked(review_id)
        if review["run_id"] is None:
            raise MissingRun(f"Review {review_id} has no pre-scan run")
        rows = self._conn.execute(
            "SELECT * FROM flags WHERE run_id = ? ORDER BY flag_id", (review["run_id"],)
        ).fetchall()
        return [dict(r) for r in rows]

    def annotations_for_review(self, review_id: int) -> list[dict]:
        """LLM notes on the flags of the review's run. Refuses until the blind pass is locked."""
        review = self._require_locked(review_id)
        if review["run_id"] is None:
            raise MissingRun(f"Review {review_id} has no pre-scan run")
        return self._annotations_of_run(review["run_id"])

    def _annotations_of_run(self, run_id: int) -> list[dict]:
        rows = self._conn.execute(
            "SELECT a.* FROM annotations a JOIN flags f USING (flag_id) "
            "WHERE f.run_id = ? ORDER BY a.annotation_id",
            (run_id,),
        ).fetchall()
        out = []
        for r in rows:
            row = dict(r)
            row["trace"] = json.loads(row.pop("trace_json"))
            out.append(row)
        return out

    def _llm_summary(self, run_id: int | None) -> dict:
        """Status counts plus the model and prompt version the notes were made with."""
        notes = self._annotations_of_run(run_id) if run_id is not None else []
        statuses: dict[str, int] = {}
        for n in notes:
            statuses[n["status"]] = statuses.get(n["status"], 0) + 1
        # one call batch uses one setup, so the first trace that names one is the answer
        model = next((n["trace"]["model"] for n in notes if n["trace"].get("model")), None)
        version = next(
            (n["trace"]["prompt_version"] for n in notes if n["trace"].get("prompt_version")), None
        )
        return {"statuses": dict(sorted(statuses.items())), "model": model, "prompt_version": version}

    def differing_flags(self, review_id: int) -> list[dict]:
        """Flags the reviewer marked absent in the blind pass; the only ones the reveal shows."""
        self._require_locked(review_id)
        blind = self.blind_answers(review_id)
        return [
            f
            for f in self.flags_for_review(review_id)
            if f["superseded_by"] is None and blind.get(f["code"]) is False
        ]

    def record_reveal_decision(self, review_id: int, flag_id: int, decision: str) -> None:
        """Log a confirm or dismiss on a flag. Appends; the blind answers never change."""
        if decision not in DECISIONS:
            raise ValueError(f"Decision must be one of {DECISIONS}, got {decision!r}")
        # IMMEDIATE so a finalize can't slip in between the check and the insert
        with self._tx(immediate=True):
            self._require_open_for_writes(review_id)
            # the reveal only shows differing flags, so only those can be decided
            if flag_id not in {f["flag_id"] for f in self.differing_flags(review_id)}:
                raise ValueError(f"Flag {flag_id} is not a differing flag of review {review_id}")
            # what the reveal showed next to this flag, so analysis can split decisions by it
            status = next(
                (n["status"] for n in self.annotations_for_review(review_id) if n["flag_id"] == flag_id),
                None,
            )
            note_shown = status if status in ("ok", "errored") else "none"
            self._conn.execute(
                "INSERT INTO reveal_decisions (review_id, flag_id, decision, decided_at, note_shown) "
                "VALUES (?, ?, ?, ?, ?)",
                (review_id, flag_id, decision, self._stamp(), note_shown),
            )

    def record_post_reveal_answer(self, review_id: int, code: str, present: bool) -> None:
        """Log an answer given after the reveal. Separate from blind_codes, which never change."""
        with self._tx(immediate=True):
            review = self._require_open_for_writes(review_id)
            if code not in json.loads(review["blind_codes_json"]):
                raise ValueError(f"{code} is not one of review {review_id}'s blind codes")
            self._conn.execute(
                "INSERT INTO post_reveal_answers (review_id, code, present, decided_at) "
                "VALUES (?, ?, ?, ?)",
                (review_id, code, int(present), self._stamp()),
            )

    def _final_answers(self, review_id: int) -> dict[str, tuple[bool, str]]:
        """What the reviewer ended on per blind code: (present, source). One place for the rule.

        The latest action on a code wins. A post-reveal answer sets the reviewer's own
        answer. A confirm means present (taken from the AI). A dismiss rejects the AI's
        suggestion, so the answer goes back to the reviewer's own latest one.
        Events are ordered by time, then by table and id when the clock ties.
        """
        review = self._review(review_id)
        events = []  # (decided_at, kind, row id, code, value)
        for r in self._conn.execute(
            "SELECT answer_id, code, present, decided_at FROM post_reveal_answers "
            "WHERE review_id = ?",
            (review_id,),
        ):
            events.append((r["decided_at"], 0, r["answer_id"], r["code"], bool(r["present"])))
        flag_codes = {f["flag_id"]: f["code"] for f in self.differing_flags(review_id)}
        for r in self._conn.execute(
            "SELECT decision_id, flag_id, decision, decided_at FROM reveal_decisions "
            "WHERE review_id = ?",
            (review_id,),
        ):
            if r["flag_id"] in flag_codes:
                events.append(
                    (r["decided_at"], 1, r["decision_id"], flag_codes[r["flag_id"]],
                     r["decision"])
                )
        # parse the stamps so mixed formats (with or without microseconds) still sort right
        events.sort(key=lambda e: (datetime.fromisoformat(e[0]), e[1], e[2]))
        own = self.blind_answers(review_id)
        final = {code: (present, "reviewer") for code, present in own.items()}
        for _, kind, _, code, value in events:
            if kind == 0:
                own[code] = value
                final[code] = (value, "reviewer")
            elif value == "confirm":
                final[code] = (True, "ai_accepted")
            else:
                final[code] = (own[code], "reviewer")
        return {c: final[c] for c in json.loads(review["blind_codes_json"])}

    def _latest_decisions(self, review_id: int) -> dict[int, str]:
        rows = self._conn.execute(
            "SELECT flag_id, decision FROM reveal_decisions WHERE review_id = ? "
            "ORDER BY decision_id",
            (review_id,),
        ).fetchall()
        return {r["flag_id"]: r["decision"] for r in rows}

    def finalize_review(self, review_id: int, taxonomy: Taxonomy) -> list[dict]:
        """Close a review once every differing flag has a decision. Returns the final codes."""
        templates = {c.code: c.comment_template for c in taxonomy.codes}
        with self._tx(immediate=True):
            review = self._require_locked(review_id)
            if review["finalized_at"] is not None:
                raise ValueError(f"Review {review_id} is already finalized")
            differing = self.differing_flags(review_id)
            decisions = self._latest_decisions(review_id)
            undecided = sorted(f["code"] for f in differing if f["flag_id"] not in decisions)
            if undecided:
                raise ValueError(f"Undecided differing flags: {undecided}")
            final = {c: src for c, (present, src) in self._final_answers(review_id).items() if present}
            self._conn.executemany(
                "INSERT INTO final_codes (review_id, code, source) VALUES (?, ?, ?)",
                [(review_id, code, source) for code, source in final.items()],
            )
            self._conn.execute(
                "UPDATE reviews SET finalized_at = ? WHERE review_id = ?",
                (self._stamp(), review_id),
            )
            # built before COMMIT, so a taxonomy gap can't fail after the review is closed
            result = [
                {"code": code, "source": final[code], "comment_template": templates.get(code, "")}
                for code in sorted(final)
            ]
        return result

    # adjudication

    def _audited_review(self, packet_id: str) -> sqlite3.Row | None:
        # if a packet has several reviews, the first one locked is the reference blind pass
        return self._conn.execute(
            "SELECT * FROM reviews WHERE packet_id = ? AND locked_at IS NOT NULL "
            "ORDER BY locked_at, review_id LIMIT 1",
            (packet_id,),
        ).fetchone()

    def _ai_flagged_codes(self, run_id: int | None) -> set[str]:
        rows = self._conn.execute(
            "SELECT DISTINCT code FROM flags WHERE run_id = ? AND superseded_by IS NULL",
            (run_id,),
        ).fetchall()
        return {r["code"] for r in rows}

    def disagreements(self, packet_id: str) -> list[str]:
        """Codes where the locked blind answer and the AI differ, in either direction."""
        review = self._audited_review(packet_id)
        if review is None:
            return []
        blind = self.blind_answers(review["review_id"])
        flagged = self._ai_flagged_codes(review["run_id"])
        return sorted(c for c in json.loads(review["blind_codes_json"]) if blind[c] != (c in flagged))

    def adjudication_item(self, packet_id: str, code: str, rng: random.Random) -> dict:
        """The two answers as A and B, with the AI's side picked at random and then kept."""
        if code not in self.disagreements(packet_id):
            raise ValueError(f"{code} is not a disagreement on packet {packet_id}")
        review = self._audited_review(packet_id)
        blind_present = self.blind_answers(review["review_id"])[code]
        with self._tx(immediate=True):
            row = self._conn.execute(
                "SELECT ai_side FROM adjudication_items WHERE packet_id = ? AND code = ?",
                (packet_id, code),
            ).fetchone()
            if row is None:
                ai_side = rng.choice(["A", "B"])
                self._conn.execute(
                    "INSERT INTO adjudication_items (packet_id, code, ai_side) VALUES (?, ?, ?)",
                    (packet_id, code, ai_side),
                )
            else:
                ai_side = row["ai_side"]
        # it's a disagreement, so the AI's answer is the opposite of the blind one
        text = {True: "present", False: "absent"}
        sides = {ai_side: text[not blind_present], ("B" if ai_side == "A" else "A"): text[blind_present]}
        # fixed key order, so the dict itself never shows which side is the AI
        return {"A": sides["A"], "B": sides["B"]}

    def record_adjudication(
        self, packet_id: str, code: str, adjudicator: str, answer: bool
    ) -> None:
        """Save the adjudicator's answer. Not the blind reviewer; one per packet and code."""
        review = self._audited_review(packet_id)
        if review is None or code not in self.disagreements(packet_id):
            raise ValueError(f"{code} is not a disagreement on packet {packet_id}")
        reviewers = {
            r["reviewer"]
            for r in self._conn.execute(
                "SELECT reviewer FROM reviews WHERE packet_id = ?", (packet_id,)
            )
        }
        # names are compared ignoring case, so "dana" can't adjudicate Dana's review
        if adjudicator.casefold() in {r.casefold() for r in reviewers}:
            raise ValueError("The adjudicator can't be a reviewer of this packet")
        try:
            with self._tx():
                self._conn.execute(
                    "INSERT INTO adjudications (packet_id, code, adjudicator, answer, decided_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (packet_id, code, adjudicator, int(answer), self._stamp()),
                )
        except sqlite3.IntegrityError as exc:
            if "UNIQUE" in str(exc):
                raise ValueError(f"{code} on packet {packet_id} is already adjudicated") from exc
            raise

    def cells(self) -> list[dict]:
        """One row per packet and blind code, for metrics. Locked reviews only."""
        out = []
        packets = self._conn.execute(
            "SELECT DISTINCT packet_id FROM reviews WHERE locked_at IS NOT NULL ORDER BY packet_id"
        ).fetchall()
        for (packet_id,) in packets:
            review = self._audited_review(packet_id)
            rid = review["review_id"]
            blind = self.blind_answers(rid)
            flagged = self._ai_flagged_codes(review["run_id"])
            statuses = {
                r["code"]: r["status"]
                for r in self._conn.execute(
                    "SELECT code, status FROM run_codes WHERE run_id = ?", (review["run_id"],)
                )
            }
            adjudicated = {
                r["code"]: bool(r["answer"])
                for r in self._conn.execute(
                    "SELECT code, answer FROM adjudications WHERE packet_id = ?", (packet_id,)
                )
            }
            final = self._final_answers(rid)
            for code in json.loads(review["blind_codes_json"]):
                final_present, source = final[code]
                out.append(
                    {
                        "packet_id": packet_id,
                        "code": code,
                        # the taxonomy the reviewer worked under, for recounts (ADR 0011)
                        "taxonomy_version": review["taxonomy_version"],
                        "blind_present": blind[code],
                        "ai_flagged": code in flagged,
                        "adjudicated": adjudicated.get(code),
                        # not_applicable still counts: the rule ran and found nothing to flag
                        "checked": statuses.get(code) in CHECKED_STATUSES,
                        "run_status": statuses.get(code),
                        "post_reveal_changed": final_present != blind[code] and source == "reviewer",
                        "accepted_differing": source == "ai_accepted",
                        # what the reviewer ended on; the latest action wins
                        "final_present": final_present,
                    }
                )
        return out

    # narrow reads for tests and pages; none of them return flags

    def review(self, review_id: int) -> dict:
        return dict(self._review(review_id))

    def blind_answers(self, review_id: int) -> dict[str, bool]:
        rows = self._conn.execute(
            "SELECT code, present FROM blind_codes WHERE review_id = ?", (review_id,)
        ).fetchall()
        return {r["code"]: bool(r["present"]) for r in rows}

    def list_sampled_packets(self) -> list[str]:
        rows = self._conn.execute(
            "SELECT packet_id FROM packets WHERE sampled = 1 ORDER BY received_at, packet_id"
        ).fetchall()
        return [r["packet_id"] for r in rows]

    def packet(self, packet_id: str) -> Packet:
        """The packet as received. Packets carry no flags, so this is safe before the lock."""
        row = self._conn.execute(
            "SELECT packet_json FROM packets WHERE packet_id = ?", (packet_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"Unknown packet {packet_id}")
        return Packet.model_validate_json(row["packet_json"])

    def list_packets(self) -> list[dict]:
        """Every stored packet with its sampling result. Sampling is no secret to the reviewer."""
        rows = self._conn.execute(
            "SELECT packet_id, sampled, received_at, sample_rate, sample_seed FROM packets "
            "ORDER BY received_at, packet_id"
        ).fetchall()
        return [{**dict(r), "sampled": bool(r["sampled"])} for r in rows]

    def reviewable_packets(self, reviewer: str) -> list[str]:
        """Sampled packets this reviewer hasn't opened yet."""
        rows = self._conn.execute(
            "SELECT packet_id FROM packets WHERE sampled = 1 AND packet_id NOT IN "
            "(SELECT packet_id FROM reviews WHERE reviewer = ?) ORDER BY received_at, packet_id",
            (reviewer,),
        ).fetchall()
        return [r["packet_id"] for r in rows]

    def reviews(self, reviewer: str | None = None) -> list[dict]:
        """Review rows with a status (open, locked, finalized). No flag or AI fields."""
        sql = (
            "SELECT review_id, packet_id, reviewer, opened_at, locked_at, finalized_at "
            "FROM reviews"
        )
        rows = self._conn.execute(
            sql + (" WHERE reviewer = ?" if reviewer is not None else "") + " ORDER BY review_id",
            () if reviewer is None else (reviewer,),
        ).fetchall()
        out = []
        for r in rows:
            row = dict(r)
            row["status"] = (
                "finalized" if r["finalized_at"] else "locked" if r["locked_at"] else "open"
            )
            out.append(row)
        return out

    def reveal_decisions(self, review_id: int) -> dict[int, str]:
        """Latest confirm or dismiss per flag id. Flag ids are only seen after the lock."""
        self._require_locked(review_id)
        return self._latest_decisions(review_id)

    def current_answers(self, review_id: int) -> dict[str, bool]:
        """What the reviewer stands on per blind code right now (later action wins)."""
        self._require_locked(review_id)
        return {c: present for c, (present, _) in self._final_answers(review_id).items()}

    def final_codes(self, review_id: int) -> list[dict]:
        """The stored final codes of a finalized review, with where each came from."""
        if self._review(review_id)["finalized_at"] is None:
            raise ValueError(f"Review {review_id} is not finalized yet")
        rows = self._conn.execute(
            "SELECT code, source FROM final_codes WHERE review_id = ? ORDER BY code",
            (review_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def pending_adjudications(self) -> list[dict]:
        """Every disagreement nobody has adjudicated yet, as packet and code. Locked reviews only."""
        out = []
        packets = self._conn.execute(
            "SELECT DISTINCT packet_id FROM reviews WHERE locked_at IS NOT NULL ORDER BY packet_id"
        ).fetchall()
        for (packet_id,) in packets:
            done = {
                r["code"]
                for r in self._conn.execute(
                    "SELECT code FROM adjudications WHERE packet_id = ?", (packet_id,)
                )
            }
            out.extend(
                {"packet_id": packet_id, "code": c}
                for c in self.disagreements(packet_id)
                if c not in done
            )
        return out

    def awaiting_adjudication(self, adjudicator: str) -> list[dict]:
        """Packets with pending disagreements this person may adjudicate, with the codes.

        Packets they reviewed are left out. Only codes are listed, never which side is the AI.
        """
        # compared ignoring case, like record_adjudication; display names stay as entered
        reviewed_by_them = {
            r["packet_id"]
            for r in self._conn.execute("SELECT packet_id, reviewer FROM reviews")
            if r["reviewer"].casefold() == adjudicator.casefold()
        }
        by_packet: dict[str, list[str]] = {}
        for item in self.pending_adjudications():
            if item["packet_id"] not in reviewed_by_them:
                by_packet.setdefault(item["packet_id"], []).append(item["code"])
        return [{"packet_id": p, "codes": codes} for p, codes in by_packet.items()]

    def accountability_log(self) -> list[dict]:
        """One row per review for the log (protocol §9).

        Run, version and timestamp fields are always there. The AI's flagged codes, the
        reviewer's decisions on them and the LLM summary are None until the review is locked,
        so the log can't be a way round the blind pass.
        """
        rows = self._conn.execute(
            "SELECT r.review_id, r.packet_id, r.reviewer, r.opened_at, r.locked_at, "
            "r.finalized_at, r.run_id, r.taxonomy_version, u.rules_version, u.commit_sha, "
            "p.sample_rate, p.sample_seed "
            "FROM reviews r LEFT JOIN runs u USING (run_id) "
            "JOIN packets p ON p.packet_id = r.packet_id ORDER BY r.review_id"
        ).fetchall()
        out = []
        for r in rows:
            row = dict(r)
            row.update(
                ai_flagged_codes=None, accepted_codes=None, rejected_codes=None, final_codes=None,
                llm=None,
            )
            if r["locked_at"] is not None:
                rid = r["review_id"]
                row["ai_flagged_codes"] = sorted(self._ai_flagged_codes(r["run_id"]))
                row["llm"] = self._llm_summary(r["run_id"])
                codes = {f["flag_id"]: f["code"] for f in self.differing_flags(rid)}
                decisions = self._latest_decisions(rid)
                for key, wanted in (("accepted_codes", "confirm"), ("rejected_codes", "dismiss")):
                    row[key] = sorted(
                        codes[fid] for fid, d in decisions.items() if fid in codes and d == wanted
                    )
            if r["finalized_at"] is not None:
                row["final_codes"] = [c["code"] for c in self.final_codes(r["review_id"])]
            out.append(row)
        return out

    # taxonomy edit log (ADR 0011); no flag access here

    def record_taxonomy_edit(
        self,
        editor: str,
        old_version: str,
        new_version: str,
        reason: str,
        changes: list[dict],
        before_commit: Callable[[], None] | None = None,
    ) -> None:
        """Log one row per changed field, all in one transaction.

        `changes` are dicts with code, field, old and new (any JSON-able values). The optional
        `before_commit` runs after the inserts and before COMMIT, so the caller can write the
        version file inside the transaction: if it raises, no rows are kept.
        """
        stamp = self._stamp()
        rows = [
            (
                editor, stamp, old_version, new_version, c["code"], c["field"],
                None if c["old"] is None else json.dumps(c["old"], ensure_ascii=False),
                None if c["new"] is None else json.dumps(c["new"], ensure_ascii=False),
                reason,
            )
            for c in changes
        ]
        try:
            with self._tx(immediate=True):
                self._conn.executemany(
                    "INSERT INTO taxonomy_edits (editor, edited_at, old_version, new_version, "
                    "code, field, old_value, new_value, reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    rows,
                )
                if before_commit is not None:
                    before_commit()
        except sqlite3.Error:
            # a COMMIT that failed leaves the transaction open; close it so the store stays usable
            if self._conn.in_transaction:
                self._conn.execute("ROLLBACK")
            raise

    def taxonomy_edits(self) -> list[dict]:
        """The edit log, oldest first. Values are JSON text, as stored."""
        rows = self._conn.execute("SELECT * FROM taxonomy_edits ORDER BY edit_id").fetchall()
        return [dict(r) for r in rows]

    def review_comment_flags(self) -> list[bool]:
        """The doesnt_fit flag of every locked review, one per review."""
        rows = self._conn.execute(
            "SELECT c.doesnt_fit FROM reviews r JOIN comments c USING (review_id) "
            "WHERE r.locked_at IS NOT NULL ORDER BY r.review_id"
        ).fetchall()
        return [bool(r["doesnt_fit"]) for r in rows]

    def doesnt_fit_notes(self) -> list[dict]:
        """Locked reviews that said a defect fits no code, with their notes. Admin view only."""
        rows = self._conn.execute(
            "SELECT r.packet_id, r.reviewer, c.text, c.created_at FROM reviews r "
            "JOIN comments c USING (review_id) "
            "WHERE r.locked_at IS NOT NULL AND c.doesnt_fit = 1 ORDER BY c.created_at"
        ).fetchall()
        return [dict(r) for r in rows]

    def comment(self, review_id: int) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM comments WHERE review_id = ?", (review_id,)
        ).fetchone()
        return dict(row) if row else None

    # first-login walkthrough (dashboard only)

    def has_seen_guide(self, name: str, role: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM guide_seen WHERE name = ? AND role = ?", (name, role)
        ).fetchone()
        return row is not None

    def mark_guide_seen(self, name: str, role: str) -> None:
        """Record that this name + role finished or skipped the walkthrough. Repeats are no-ops."""
        with self._tx():
            self._conn.execute(
                "INSERT OR IGNORE INTO guide_seen (name, role, seen_at) VALUES (?, ?, ?)",
                (name, role, self._stamp()),
            )
