"""Dashboard smoke tests with Streamlit's AppTest: each page, role guards and one full walk-through."""

import json
import random
import secrets
import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from courtside import taxonomy_edit
from courtside.app import common
from courtside.packet import load_packet
from courtside.prescan import run_prescan
from courtside.store import Store, blind_codes_for
from courtside.taxonomy import DEFAULT_PATH, load_taxonomy

APP = Path(__file__).resolve().parents[1] / "src" / "courtside" / "app"
SAMPLES = Path(__file__).resolve().parents[1] / "samples"
TAXONOMY = load_taxonomy()
TIMEOUT = 30


@pytest.fixture
def env(tmp_path, monkeypatch):
    """A temp database, results folder and working directory for one test."""
    monkeypatch.setenv("COURTSIDE_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("COURTSIDE_RESULTS", str(tmp_path / "results"))
    # a copy of the taxonomy, so editing tests never write into the repo's taxonomy folder
    (tmp_path / "taxonomy").mkdir()
    shutil.copy(DEFAULT_PATH, tmp_path / "taxonomy" / DEFAULT_PATH.name)
    monkeypatch.setenv("COURTSIDE_TAXONOMY_DIR", str(tmp_path / "taxonomy"))
    monkeypatch.chdir(tmp_path)
    return tmp_path


def open_store(env) -> Store:
    store = Store(env / "t.db")
    store.create_schema()
    return store


def load_samples(env, names=None, rate=1.0):
    store = open_store(env)
    for p in sorted(SAMPLES.glob("*.json")):
        if names is None or p.stem in names:
            store.intake(load_packet(p), TAXONOMY, rate, random.Random(1))
    store.close()


def page(name, role=None, user="Dana") -> AppTest:
    at = AppTest.from_file(str(APP / "views" / f"{name}.py"), default_timeout=TIMEOUT)
    if role:
        at.session_state["user"] = {"name": user, "role": role}
    return at


def press(at, label):
    """Click the button (or form submit button) with this label, then rerun."""
    button = next(b for b in list(at.button) + list(at.get("form_submit_button")) if b.label == label)
    button.click().run()
    return at


def page_text(at) -> str:
    """Every string anywhere in the rendered page: values, labels and bodies, nested blocks too."""
    out = []

    def walk(node):
        for child in node.children.values():
            if hasattr(child, "children") and child.children:
                walk(child)
            for attr in ("value", "label", "body"):
                got = getattr(child, attr, None)
                if isinstance(got, str):
                    out.append(got)

    walk(at.main)
    walk(at.sidebar)
    return "\n".join(out)


def labels(at):
    return [b.label for b in list(at.button) + list(at.get("form_submit_button"))]


# login and navigation


def test_login_and_logout(env):
    at = AppTest.from_file(str(APP / "views" / "login.py"), default_timeout=TIMEOUT).run()
    assert not at.exception
    press(at, "Log in")
    assert at.error and "user" not in at.session_state
    at.text_input[0].set_value("  Dana   Lee ")
    at.selectbox[0].select("adjudicator")
    press(at, "Log in")
    assert at.session_state["user"] == {"name": "Dana Lee", "role": "adjudicator"}
    assert at.session_state["just_logged_in"]
    press(at, "Log out")
    assert "user" not in at.session_state


def test_main_runs_for_each_role(env):
    for role in common.ROLES:
        at = AppTest.from_file(str(APP / "main.py"), default_timeout=TIMEOUT)
        at.session_state["user"] = {"name": "Dana", "role": role}
        at.run()
        assert not at.exception, role
    at = AppTest.from_file(str(APP / "main.py"), default_timeout=TIMEOUT).run()
    assert not at.exception


@pytest.mark.parametrize(
    "name, role",
    [("intake", "admin"), ("metrics", "admin"), ("taxonomy", "admin"), ("review", "reviewer"), ("adjudication", "adjudicator")],
)
def test_pages_guard_themselves(env, name, role):
    wrong = next(r for r in common.ROLES if r != role)
    for user_role in (None, wrong):
        at = page(name, user_role).run()
        assert not at.exception
        assert at.error
        assert not at.button
    ok = page(name, role).run()
    assert not ok.exception and not ok.error


def test_role_pages_map_matches_views(env):
    source = (APP / "main.py").read_text(encoding="utf-8")
    assert '"reviewer": ["review"]' in source and '"admin": ["intake", "metrics", "taxonomy"]' in source
    for name in ("intake", "metrics", "taxonomy", "review", "adjudication", "login"):
        assert (APP / "views" / f"{name}.py").exists()


# guide


@pytest.mark.parametrize("role", common.ROLES)
def test_guide_opens_on_your_own_role(env, role):
    at = page("guide", role).run()
    assert not at.exception and not at.error
    assert at.session_state["guide-role"] == role


def just_logged_in(name="Alice", role="reviewer") -> AppTest:
    """main.py as it runs right after the login button."""
    at = AppTest.from_file(str(APP / "main.py"), default_timeout=TIMEOUT)
    at.session_state["user"] = {"name": name, "role": role}
    at.session_state["just_logged_in"] = True
    return at.run()


def progress_text(at) -> str:
    return at.get("progress")[0].proto.text if at.get("progress") else ""


def test_first_login_opens_the_walkthrough_then_skip_lands_on_work(env):
    at = just_logged_in()
    assert not at.exception
    assert progress_text(at).startswith("Step 1 of")
    assert "Back" in labels(at) and next(b for b in at.button if b.label == "Back").disabled
    press(at, "Next")
    assert progress_text(at).startswith("Step 2 of")
    press(at, "Back")
    assert progress_text(at).startswith("Step 1 of")
    press(at, "Skip guide")
    assert not at.exception and "walkthrough" not in at.session_state
    assert at.title[0].value == "Review"
    store = open_store(env)
    assert store.has_seen_guide("Alice", "reviewer") and not store.has_seen_guide("Alice", "admin")
    store.close()


def test_walkthrough_finish_marks_seen_and_next_login_skips_it(env):
    at = just_logged_in(role="admin")
    while "Finish" not in labels(at):
        press(at, "Next")
    press(at, "Finish")
    assert not at.exception and at.title[0].value == "Load packets"
    again = just_logged_in(role="admin")
    assert not again.exception and not progress_text(again) and again.title[0].value == "Load packets"


def test_walkthrough_steps_cover_every_role_heading():
    text = (APP / "views" / "guide.py").read_text(encoding="utf-8")
    # each role guide's '#### ' headings become steps, after one welcome step
    for name in ("REVIEWER", "ADJUDICATOR", "ADMIN"):
        block = text.split(f'{name} = """', 1)[1].split('"""', 1)[0]
        assert block.count("\n#### ") >= 3, name


def test_replay_walkthrough_from_the_guide_page(env):
    at = page("guide", "reviewer").run()
    press(at, "Replay the tour")
    assert not at.exception and progress_text(at).startswith("Step 1 of")


def test_leaving_the_walkthrough_counts_as_skipping(env):
    at = just_logged_in()
    assert progress_text(at).startswith("Step 1 of")
    at.switch_page("views/review.py").run()
    assert not at.exception and "walkthrough" not in at.session_state
    store = open_store(env)
    assert store.has_seen_guide("Alice", "reviewer")
    store.close()


def test_login_survives_a_store_error_in_the_guide_check(env, monkeypatch):
    import sqlite3

    def boom(self, name, role):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(Store, "has_seen_guide", boom)
    at = just_logged_in()
    assert not at.exception and at.title[0].value == "Review"


def test_newest_phase_a_uses_created_not_mtime(tmp_path):
    import os

    old = tmp_path / "phase-a-0.1.0-bbb.json"
    new = tmp_path / "phase-a-0.1.0-aaa.json"
    old.write_text(json.dumps({"created": "2026-11-01T00:00:00+00:00"}), encoding="utf-8")
    new.write_text(json.dumps({"created": "2026-12-01T00:00:00+00:00"}), encoding="utf-8")
    # a clone gives every file the same mtime; make the older one look newer on disk
    os.utime(new, (1, 1))
    assert common.newest_phase_a(tmp_path) == new


def test_guide_needs_login(env):
    at = page("guide").run()
    assert not at.exception and at.error


# labels the guide quotes; each must still exist in a page, or the guide is lying
GUIDE_QUOTES = [
    "Packets waiting for review", "I understand I must finish this review once I start",
    "Start review", "Step 1 of 2: your own check", "I found a problem that no reason code covers",
    "Notes (optional)", "I understand I can't change these answers after submitting",
    "Submit my answers", "Step 2 of 2: compare with the AI", "AI explanation",
    "Agree: the problem is there", "Disagree: the problem isn't there",
    "Change one of my answers (optional)", "Is this problem in the packet?", "Save change",
    "Finish review", "your own answer", "AI flag you agreed with", "Review another packet",
    "My finished reviews", "Nothing is waiting for you", "Problem is there", "Problem isn't there",
    "Which answer is right?", "Record my choice", "Answer A", "AI explanations are off",
    "AI explanations are on", "Technical details", "Share of packets to review (%)",
    "Repeat an earlier demo exactly", "Use the same random picks every time", "Random seed number",
    "Packet files (.json)", "Load my files", "Load the 10 demo packets", "Packets loaded so far",
    "Live reviews", "Test set results", "Review log", "Disagreements waiting for a referee",
    "How much the AI caught, by reason code", "How often AI flags were right, by reason code",
    "Small wording fix", "Meaning change", "Reason for the change (required)", "Save changes",
    "Add a reason code", "Add reason code", "Change history",
    "Problems reviewers found that no reason code covers", "Group D: the decree packet is incomplete",
]


def test_guide_quotes_match_the_pages():
    # the guide wraps long lines, so compare with whitespace collapsed
    guide = " ".join((APP / "views" / "guide.py").read_text(encoding="utf-8").split())
    # shared labels (group names, key terms) live in common.py, so it counts as a page here
    sources = [p for p in (APP / "views").glob("*.py") if p.name != "guide.py"] + [APP / "common.py"]
    pages = "".join(p.read_text(encoding="utf-8") for p in sources)
    for quote in GUIDE_QUOTES:
        assert quote in guide, f"guide no longer mentions {quote!r}"
        assert quote in pages, f"no page shows {quote!r}; update the guide"


# intake


def test_intake_loads_demo_samples(env):
    at = page("intake", "admin").run()
    at.number_input[0].set_value(100)
    press(at, "Load the 10 demo packets")
    assert not at.exception
    # one summary for the batch, not a box per packet
    assert len(at.success) == 1
    assert f"Loaded {len(list(SAMPLES.glob('*.json')))} packets" in at.success[0].value
    store = open_store(env)
    assert {p["sampled"] for p in store.list_packets()} == {True}
    store.close()
    # a second load skips what is stored, with no error
    press(at, "Load the 10 demo packets")
    assert not at.exception and not at.error and at.warning


def test_intake_rate_zero_samples_nothing(env):
    at = page("intake", "admin").run()
    at.number_input[0].set_value(0)
    press(at, "Load the 10 demo packets")
    store = open_store(env)
    assert not any(p["sampled"] for p in store.list_packets())
    store.close()


def test_parse_packet_gives_plain_errors():
    packet, error = common.parse_packet("x.json", (SAMPLES / "demo-01.json").read_bytes())
    assert packet and error is None
    for raw in (b"not json", b'{"packet_id": "x"}', b"[]"):
        packet, error = common.parse_packet("bad.json", raw)
        assert packet is None and error.startswith("bad.json isn't a packet file this app can read")
        assert "Traceback" not in error


def test_intake_upload_invalid_shows_error_not_traceback(env):
    at = page("intake", "admin").run()
    at.number_input[0].set_value(100)
    at.file_uploader[0].upload("bad.json", b'{"packet_id": "x"}', "application/json")
    at.file_uploader[0].upload(
        "good.json", (SAMPLES / "demo-01.json").read_bytes(), "application/json"
    )
    at.run()
    press(at, "Load my files")
    assert not at.exception
    assert len(at.error) == 1 and "bad.json isn't a packet file this app can read" in at.error[0].value
    assert any("demo-01" in s.value for s in at.success)
    store = open_store(env)
    assert [p["packet_id"] for p in store.list_packets()] == ["demo-01"]
    store.close()


def test_intake_default_seed_is_random_and_recorded(env, monkeypatch):
    monkeypatch.setattr(secrets, "randbits", lambda k: 4242)
    at = page("intake", "admin").run()
    at.number_input[0].set_value(50)
    press(at, "Load the 10 demo packets")
    assert not at.exception
    store = open_store(env)
    rows = store.list_packets()
    store.close()
    assert {(r["sample_rate"], r["sample_seed"]) for r in rows} == {(0.5, 4242)}
    assert "50% chance" in at.success[0].value
    assert any("Random seed for this batch: 4242" in c.value for c in at.caption)


def test_intake_fixed_seed_only_when_asked(env, monkeypatch):
    monkeypatch.setattr(secrets, "randbits", lambda k: 4242)
    at = page("intake", "admin").run()
    # a seed typed in without ticking the box is ignored
    at.number_input[1].set_value(7)
    press(at, "Load the 10 demo packets")
    store = open_store(env)
    assert {r["sample_seed"] for r in store.list_packets()} == {4242}
    store.close()
    monkeypatch.setenv("COURTSIDE_DB", str(env / "t2.db"))  # a fresh store, nothing stored yet
    at = page("intake", "admin").run()
    checkbox(at, "fixed-seed").check()
    at.number_input[1].set_value(7)
    press(at, "Load the 10 demo packets")
    store = Store(env / "t2.db")
    assert {r["sample_seed"] for r in store.list_packets()} == {7}
    store.close()


# review: resume, blind lock, reveal, finalize


def checkbox(at, key):
    return at.get_by_key(key)


def start_review(env, packet="demo-04", user="Dana"):
    load_samples(env, {packet})
    at = page("review", "reviewer", user).run()
    at.selectbox[0].select(packet)
    checkbox(at, "start-confirm").check()
    press(at, "Start review")
    return at


def test_review_picker_lists_only_sampled_unreviewed(env):
    load_samples(env, {"demo-01"}, rate=0.0)
    at = page("review", "reviewer").run()
    assert not at.exception and at.info and not at.selectbox
    load_samples(env, {"demo-04"})
    at = page("review", "reviewer").run()
    assert list(at.selectbox[0].options) == ["demo-04"]


@pytest.mark.parametrize("n", [3, 4, 5, 6, 7, 8])
def test_blind_page_shows_no_flag_evidence_anywhere(env, n):
    name = f"demo-0{n}"
    at = start_review(env, name)
    assert not at.exception
    flags, _ = run_prescan(load_packet(SAMPLES / f"{name}.json"), TAXONOMY)
    assert flags
    text = page_text(at)
    assert "your own check" in text
    for flag in flags:
        assert flag.evidence not in text
    assert "Agree: the problem" not in " ".join(labels(at))
    # every non-retired code is on the checklist
    assert len(at.checkbox) >= len(blind_codes_for(TAXONOMY))


def test_start_review_needs_confirmation(env):
    load_samples(env, {"demo-04"})
    at = page("review", "reviewer").run()
    press(at, "Start review")
    assert at.error and "has to be finished" in at.error[0].value
    store = open_store(env)
    assert store.reviews() == []
    store.close()


def test_picker_and_blind_page_show_opaque_ids_only(env):
    load_samples(env)
    at = page("review", "reviewer").run()
    assert all(o.startswith("demo-") for o in at.selectbox[0].options)


def refuse(monkeypatch, name, exc=None):
    """Make one store write refuse, as it would if another tab got there between read and write."""

    def boom(self, *args, **kwargs):
        raise exc or ValueError(f"{name} refused: already done")

    monkeypatch.setattr(Store, name, boom)


def allow(monkeypatch, name, original):
    monkeypatch.setattr(Store, name, original)


def test_lock_refused_shows_error_not_traceback(env, monkeypatch):
    at = start_review(env)
    refuse(monkeypatch, "lock_blind_pass", ValueError("Review 1 is already locked"))
    checkbox(at, "confirm-1").check()
    press(at, "Submit my answers")
    assert not at.exception
    assert at.error and "already locked" in at.error[0].value


def test_lock_when_blindness_error_shows_plain_error(env, monkeypatch):
    from courtside.store import BlindPassNotLocked

    at = start_review(env)
    refuse(monkeypatch, "lock_blind_pass", BlindPassNotLocked("Review 1 is not locked yet"))
    checkbox(at, "confirm-1").check()
    press(at, "Submit my answers")
    assert not at.exception and at.error


def test_reveal_writes_refused_show_errors_not_tracebacks(env, monkeypatch):
    at = start_review(env)
    checkbox(at, "confirm-1").check()
    press(at, "Submit my answers")
    originals = {n: getattr(Store, n) for n in ("record_reveal_decision", "record_post_reveal_answer")}
    for name, label in (
        ("record_reveal_decision", "Disagree: the problem isn't there"),
        ("record_reveal_decision", "Agree: the problem is there"),
        ("record_post_reveal_answer", "Save change"),
    ):
        refuse(monkeypatch, name)
        press(at, label)
        assert not at.exception, label
        assert at.error, label
    # and finalize, once a decision exists
    allow(monkeypatch, "record_reveal_decision", originals["record_reveal_decision"])
    press(at, "Agree: the problem is there")
    refuse(monkeypatch, "finalize_review", ValueError("Review 1 is already finalized"))
    press(at, "Finish review")
    assert not at.exception and at.error and "already finalized" in at.error[0].value


def test_open_review_and_intake_refused_show_errors(env, monkeypatch):
    load_samples(env, {"demo-04"})
    at = page("review", "reviewer").run()
    original = Store.open_review
    refuse(monkeypatch, "open_review", ValueError("Dana already reviewed packet demo-04"))
    checkbox(at, "start-confirm").check()
    press(at, "Start review")
    assert not at.exception and at.error and "already reviewed" in at.error[0].value
    allow(monkeypatch, "open_review", original)
    admin = page("intake", "admin").run()
    refuse(monkeypatch, "intake", ValueError("Packet is already stored"))
    press(admin, "Load the 10 demo packets")
    assert not admin.exception and admin.error


def test_lock_needs_confirmation_then_is_permanent(env):
    at = start_review(env)
    press(at, "Submit my answers")
    assert at.error and "can't change these answers" in at.error[0].value
    store = open_store(env)
    assert store.reviews()[0]["status"] == "open"
    store.close()


def test_review_resumes_from_store_in_a_new_session(env):
    at = start_review(env)
    rid = 1
    checkbox(at, f"confirm-{rid}").check()
    press(at, "Submit my answers")
    assert not at.exception
    assert any("compare with the AI" in s.value for s in at.subheader)
    # a brand new session (no session_state beyond login) lands in the reveal, not the picker
    fresh = page("review", "reviewer").run()
    assert any("compare with the AI" in s.value for s in fresh.subheader)
    # and another reviewer sees nothing of it
    other = page("review", "reviewer", user="Eli").run()
    assert not any("compare with the AI" in s.value for s in other.subheader)


def test_reveal_shows_only_differing_flags_and_finalize_needs_decisions(env):
    at = start_review(env)
    rid = 1
    # blind pass marks D2 present, so the AI's D2 flag agrees and nothing differs
    checkbox(at, f"blind-{rid}-D2").check()
    checkbox(at, f"confirm-{rid}").check()
    press(at, "Submit my answers")
    assert at.info and "didn't flag anything you missed" in " ".join(i.value for i in at.info)
    assert not any("Agree: the problem" in l for l in labels(at))
    press(at, "Finish review")
    assert not at.exception
    assert "final reason codes" in at.success[0].value


def test_full_review_walkthrough_accept_and_finalize(env):
    at = start_review(env)
    rid = 1
    checkbox(at, f"confirm-{rid}").check()
    checkbox(at, f"comment-{rid}").set_value("hard to tell")
    press(at, "Submit my answers")
    # D2 differs: the reviewer marked it absent
    assert any("Agree: the problem" in l for l in labels(at))
    assert "No Verified Waiver" in " ".join(m.value for m in at.markdown)
    finalize = next(b for b in at.button if b.label == "Finish review")
    assert finalize.disabled
    press(at, "Agree: the problem is there")
    assert not next(b for b in at.button if b.label == "Finish review").disabled
    press(at, "Finish review")
    assert not at.exception
    assert "Review finished" in at.success[0].value
    assert any(c.value == next(c2.comment_template for c2 in TAXONOMY.codes if c2.code == "D2")
               for c in at.code)
    store = open_store(env)
    assert store.final_codes(1) == [{"code": "D2", "source": "ai_accepted"}]
    assert store.comment(1)["text"] == "hard to tell"
    store.close()


def test_final_codes_never_shown_to_another_reviewer(env):
    # bug from the class demo: Ben logged in after Alice and saw her final codes
    at = start_review(env, user="Alice")
    checkbox(at, "confirm-1").check()
    press(at, "Submit my answers")
    press(at, "Agree: the problem is there")
    press(at, "Finish review")
    assert "Review finished" in at.success[0].value
    # same browser session, different reviewer, stale page state left behind
    at.session_state["user"] = {"name": "Ben", "role": "reviewer"}
    at.run()
    assert not at.exception
    assert not at.success and "Review another packet" not in labels(at)
    assert "No Verified Waiver" not in page_text(at)


def test_login_and_logout_clear_page_state(env):
    at = AppTest.from_file(str(APP / "views" / "login.py"), default_timeout=TIMEOUT)
    at.session_state["user"] = {"name": "Alice", "role": "reviewer"}
    at.session_state["just_finalized"] = 1
    at.run()
    press(at, "Log out")
    assert "just_finalized" not in at.session_state
    at.session_state["just_finalized"] = 1
    at.text_input[0].set_value("Ben")
    press(at, "Log in")
    assert "just_finalized" not in at.session_state
    assert at.session_state["user"] == {"name": "Ben", "role": "reviewer"}


def test_reject_flag_and_post_reveal_change(env):
    at = start_review(env)
    checkbox(at, "confirm-1").check()
    press(at, "Submit my answers")
    press(at, "Disagree: the problem isn't there")
    at.selectbox[0].select("C1").run()  # a new code, so a new radio
    at.radio[0].set_value("present")
    press(at, "Save change")
    press(at, "Finish review")
    store = open_store(env)
    assert store.final_codes(1) == [{"code": "C1", "source": "reviewer"}]
    store.close()


# adjudication


def disagreement(env):
    """demo-04: the reviewer says D2 absent, the AI flags it. One pending disagreement."""
    at = start_review(env)
    checkbox(at, "confirm-1").check()
    press(at, "Submit my answers")


def test_adjudication_page_hides_ai_side_and_records(env):
    disagreement(env)
    # the reviewer who locked is not allowed to adjudicate their own packet
    own = page("adjudication", "adjudicator", user="Dana").run()
    assert own.info and not own.button
    at = page("adjudication", "adjudicator", user="Ada").run()
    assert not at.exception
    assert [m.label for m in at.metric] == ["Answer A", "Answer B"]
    assert sorted(m.value for m in at.metric) == ["Problem is there", "Problem isn't there"]
    assert "AI" not in " ".join(m.label + m.value for m in at.metric)
    # D2 reference answer: the adjudicator sides with whichever answer says "present"
    side = "A" if at.metric[0].value == "Problem is there" else "B"
    at.radio[0].set_value(side)
    press(at, "Record my choice")
    assert not at.exception
    store = open_store(env)
    assert store.awaiting_adjudication("Ada") == []
    assert [c["adjudicated"] for c in store.cells() if c["code"] == "D2"] == [True]
    store.close()


def test_adjudication_refused_shows_error_not_traceback(env, monkeypatch):
    disagreement(env)
    at = page("adjudication", "adjudicator", user="Ada").run()
    refuse(monkeypatch, "record_adjudication", ValueError("D2 on packet demo-04 is already adjudicated"))
    press(at, "Record my choice")
    assert not at.exception
    assert at.error and "already adjudicated" in at.error[0].value


def test_adjudicate_twice_the_second_tab_sees_nothing_left(env):
    disagreement(env)
    one = page("adjudication", "adjudicator", user="Ada").run()
    two = page("adjudication", "adjudicator", user="Bo").run()
    press(one, "Record my choice")
    press(two, "Record my choice")  # the page re-reads the store, so there is nothing to submit
    assert not two.exception
    assert two.info and not two.metric


def test_adjudicator_with_reviewers_name_in_other_case_is_excluded(env):
    disagreement(env)  # reviewed by "Dana"
    at = page("adjudication", "adjudicator", user="dana").run()
    assert not at.exception and at.info and not at.metric


def test_adjudication_page_empty_before_any_lock(env):
    load_samples(env, {"demo-04"})
    at = page("adjudication", "adjudicator", user="Ada").run()
    assert at.info and not at.metric


# metrics


def test_metrics_empty_and_with_phase_a_file(env):
    at = page("metrics", "admin").run()
    assert not at.exception
    out = Path(env / "results")
    out.mkdir()
    (out / "phase-a-0.1.0-abc.json").write_text(
        json.dumps(
            {
                "rules_version": "0.1.0", "commit_sha": "abc", "taxonomy_version": "0.1.0",
                "benchmark_version": "0.1.0", "created": "2026-11-13T00:00:00+00:00",
                "warnings": ["D3: not checked on 5 of 5 packets (no rule registered on 5)"],
                "per_code": {
                    "D1": {
                        "tp": 3, "fn": 1, "fp": 0, "tn": 4,
                        "recall": {"k": 3, "n": 4, "rate": 0.75, "ci": [0.19, 0.99]},
                        "precision": {"k": 3, "n": 3, "rate": 1.0, "ci": [0.29, 1.0]},
                        "held_out_recall": {"k": 0, "n": 0, "rate": None, "ci": None},
                        "right_document": {"k": 0, "n": 0, "rate": None, "ci": None},
                        "not_checked": 0,
                    }
                },
                "pooled": {
                    "tp": 3, "fn": 1, "fp": 0, "not_checked": 5,
                    "recall": {"k": 3, "n": 4, "rate": 0.75, "ci": [0.19, 0.99]},
                    "precision": {"k": 3, "n": 3, "rate": 1.0, "ci": [0.29, 1.0]},
                },
            }
        ),
        encoding="utf-8",
    )
    at = page("metrics", "admin").run()
    assert not at.exception
    assert any("D3: not checked" in w.value for w in at.warning)


def test_metrics_and_log_show_no_ai_codes_for_unlocked_review(env):
    start_review(env, "demo-04")  # open review; the AI flagged D2 on this packet
    at = page("metrics", "admin").run()
    assert not at.exception
    assert "Nothing to measure yet" in page_text(at)
    # the log and its technical details; no recall or precision tables yet
    assert len(at.dataframe) == 2
    assert all("D2" not in df.value.to_string() for df in at.dataframe)
    log = at.dataframe[0].value
    assert list(log["reviewer"]) == ["Dana"]
    assert log["AI flagged"].isna().all()
    assert "D2" not in log.to_string()
    assert "D2" not in page_text(at)


def test_metrics_malformed_phase_a_file_shows_error(env):
    out = Path(env / "results")
    out.mkdir()
    (out / "phase-a-bad.json").write_text("{not json", encoding="utf-8")
    at = page("metrics", "admin").run()
    assert not at.exception and any("phase-a-bad.json" in e.value for e in at.error)
    (out / "phase-a-bad.json").write_text('{"rules_version": "0.1.0"}', encoding="utf-8")
    at = page("metrics", "admin").run()
    assert not at.exception and any("phase-a-bad.json" in e.value for e in at.error)


# end to end through the pages


def test_end_to_end_intake_to_metrics(env):
    admin = page("intake", "admin").run()
    admin.number_input[0].set_value(100)
    press(admin, "Load the 10 demo packets")
    assert not admin.exception

    # the reviewer locks a clean pass on demo-09 (a defect the rules miss): marks D13 present
    review = page("review", "reviewer", user="Dana").run()
    review.selectbox[0].select("demo-09")
    checkbox(review, "start-confirm").check()
    press(review, "Start review")
    checkbox(review, "blind-1-D13").check()
    checkbox(review, "confirm-1").check()
    press(review, "Submit my answers")
    # AI is silent on D13, the reviewer says present: a disagreement but no flag to decide
    press(review, "Finish review")
    assert not review.exception

    adj = page("adjudication", "adjudicator", user="Ada").run()
    assert [m.label for m in adj.metric] == ["Answer A", "Answer B"]
    side = "A" if adj.metric[0].value == "Problem is there" else "B"
    adj.radio[0].set_value(side)
    press(adj, "Record my choice")

    admin = page("metrics", "admin").run()
    assert not admin.exception
    store = open_store(env)
    log = store.accountability_log()
    store.close()
    assert log[0]["final_codes"] == ["D13"] and log[0]["ai_flagged_codes"] == []


# taxonomy page (ADR 0011)


def tax_dir(env) -> Path:
    return env / "taxonomy"


def pick_code(at, code):
    at.selectbox(key="tax-code").select(common.code_title(TAXONOMY, code)).run()


def test_taxonomy_page_wording_edit_writes_patch_file_and_log(env):
    at = page("taxonomy", "admin").run()
    assert not at.exception
    pick_code(at, "D4")
    at.get_by_key("edit-D4-title").set_value("A clearer title").run()
    text = page_text(at)
    assert "Small wording fix" in text and "0.1.1" in text
    at.get_by_key("edit-reason").set_value("Plainer wording").run()
    press(at, "Save changes")
    assert not at.exception and not at.error
    assert "0.1.1" in " ".join(s.value for s in at.success)
    written = load_taxonomy(tax_dir(env) / "reason-codes-v0.1.1.json")
    assert next(c for c in written.codes if c.code == "D4").title == "A clearer title"
    store = open_store(env)
    rows = store.taxonomy_edits()
    store.close()
    assert [(r["editor"], r["code"], r["field"], r["reason"]) for r in rows] == [
        ("Dana", "D4", "title", "Plainer wording")
    ]
    # the edit log table shows it
    assert at.dataframe and "Plainer wording" in str(at.dataframe[-1].value)


def test_taxonomy_page_definition_edit_shows_minor_bump(env):
    at = page("taxonomy", "admin").run()
    pick_code(at, "D4")
    at.get_by_key("edit-D4-defect").set_value("A narrower definition.").run()
    text = page_text(at)
    assert "Meaning change" in text and "0.2.0" in text and "Counting restarts" in text


def test_taxonomy_page_needs_a_reason(env):
    at = page("taxonomy", "admin").run()
    pick_code(at, "D4")
    at.get_by_key("edit-D4-title").set_value("A clearer title").run()
    press(at, "Save changes")
    assert at.error and "reason" in at.error[0].value
    assert [p.name for p in tax_dir(env).iterdir()] == ["reason-codes-v0.1.json"]


def test_taxonomy_page_nothing_changed_cannot_save(env):
    at = page("taxonomy", "admin").run()
    pick_code(at, "D4")
    at.get_by_key("edit-reason").set_value("why").run()
    press(at, "Save changes")
    assert at.error and "No changes" in at.error[0].value
    assert [p.name for p in tax_dir(env).iterdir()] == ["reason-codes-v0.1.json"]


def test_taxonomy_page_removing_the_last_source_shows_plain_error(env):
    at = page("taxonomy", "admin").run()
    pick_code(at, "D4")
    sources = len(next(c for c in TAXONOMY.codes if c.code == "D4").sources)
    for i in range(sources):
        at.get_by_key(f"edit-D4-remove-{i}").check()
    at.get_by_key("edit-reason").set_value("why").run()
    press(at, "Save changes")
    assert not at.exception
    assert at.error and "at least one source" in at.error[0].value
    assert "Traceback" not in at.error[0].value
    assert [p.name for p in tax_dir(env).iterdir()] == ["reason-codes-v0.1.json"]


def test_taxonomy_page_add_source_is_minor_and_saved(env):
    at = page("taxonomy", "admin").run()
    pick_code(at, "D4")
    at.get_by_key("edit-D4-new-instrument").set_value("TR 99").run()
    assert "Meaning change" in page_text(at)
    at.get_by_key("edit-reason").set_value("Extra authority").run()
    press(at, "Save changes")
    assert not at.error
    written = load_taxonomy(taxonomy_edit.latest_taxonomy_path(tax_dir(env)))
    d4 = next(c for c in written.codes if c.code == "D4")
    assert d4.sources[-1].instrument == "TR 99" and d4.sources[-1].verified is False


def fill_add_code(at, **over):
    values = {
        "add-code-id": "B9", "add-title": "New gap", "add-defect": "A defect nobody named.",
        "add-outcome": "Deficiency notice", "add-template": "Say it this way.",
        "add-src-instrument": "TR 3.1", "add-reason": "Reviewers keep meeting this",
        **over,
    }
    for key, value in values.items():
        at.get_by_key(key).set_value(value)
    at.get_by_key("add-tier").select("B")
    return at


def test_taxonomy_page_add_code_appears_in_new_reviewers_checklist(env):
    at = page("taxonomy", "admin").run()
    fill_add_code(at)
    press(at, "Add reason code")
    assert not at.exception and not at.error
    latest = load_taxonomy(taxonomy_edit.latest_taxonomy_path(tax_dir(env)))
    assert latest.taxonomy_version == "0.2.0"
    added = next(c for c in latest.codes if c.code == "B9")
    assert (added.method.value, added.prescan_may_raise, added.critical) == ("manual", False, False)
    # a reviewer who starts after the edit sees it, on the blind checklist
    load_samples(env, {"demo-04"})
    review = page("review", "reviewer", user="Eli").run()
    review.selectbox[0].select("demo-04")
    checkbox(review, "start-confirm").check()
    press(review, "Start review")
    assert any(c.label.startswith("B9: New gap") for c in review.checkbox)
    store = open_store(env)
    assert store.review(1)["taxonomy_version"] == "0.2.0"
    store.close()


def test_taxonomy_page_add_code_without_source_shows_plain_error(env):
    at = page("taxonomy", "admin").run()
    fill_add_code(at, **{"add-src-instrument": ""})
    press(at, "Add reason code")
    assert not at.exception
    assert at.error and "source" in at.error[0].value
    assert [p.name for p in tax_dir(env).iterdir()] == ["reason-codes-v0.1.json"]


def test_taxonomy_page_add_code_duplicate_id_shows_plain_error(env):
    at = page("taxonomy", "admin").run()
    fill_add_code(at, **{"add-code-id": "D4"})
    press(at, "Add reason code")
    assert at.error and "Duplicate" in at.error[0].value


def test_taxonomy_page_shows_comment_count(env):
    at = page("taxonomy", "admin").run()
    assert "0 of 0" in page_text(at)


def test_pages_use_the_latest_taxonomy_version(env):
    old = load_taxonomy(tax_dir(env) / "reason-codes-v0.1.json")
    new = old.model_copy(update={"codes": [
        c.model_copy(update={"title": "Edited"}) if c.code == "D4" else c for c in old.codes
    ]})
    store = open_store(env)
    taxonomy_edit.apply_edit(old, new, "Dana", "r", tax_dir(env), store)
    store.close()
    assert common.taxonomy().taxonomy_version == "0.1.1"
    at = page("intake", "admin").run()
    at.number_input[0].set_value(100)
    press(at, "Load the 10 demo packets")
    store = open_store(env)
    versions = {r[0] for r in store._conn.execute("SELECT taxonomy_version FROM runs")}
    store.close()
    assert versions == {"0.1.1"}


def test_metrics_page_shows_counting_since(env):
    disagreement(env)  # demo-04 reviewed under 0.1.0: AI flagged D2, reviewer said absent
    store = open_store(env)
    store.record_adjudication("demo-04", "D2", "Ada", True)
    old = load_taxonomy(tax_dir(env) / "reason-codes-v0.1.json")
    new = old.model_copy(update={"codes": [
        c.model_copy(update={"defect": "A narrower definition."}) if c.code == "D4" else c
        for c in old.codes
    ]})
    taxonomy_edit.apply_edit(old, new, "Dana", "Tighten D4", tax_dir(env), store)
    store.close()
    at = page("metrics", "admin").run()
    assert not at.exception
    # D2 is untouched so the 0.1.0 review still counts, labeled since 0.1.0
    recall = next(df.value for df in at.dataframe if "share caught" in df.value.columns)
    row = recall[recall["reason code"].str.startswith("D2:")].iloc[0]
    assert row["counted since list version"] == "0.1.0" and row["caught"] == 1
    # the miss rate restarted at 0.2.0, so the 0.1.0 review is out of it
    text = page_text(at)
    assert "Counted since reason code list version 0.2.0" in text
    assert "0 missed out of 0 problems found" in text


def test_taxonomy_page_lists_notes_for_problems_no_code_covers(env):
    load_samples(env, {"demo-04"})
    store = open_store(env)
    rid = store.open_review("demo-04", "Dana", TAXONOMY)
    store.lock_blind_pass(rid, {c: False for c in blind_codes_for(TAXONOMY)}, True, "Odd page order")
    store.close()
    at = page("taxonomy", "admin").run()
    assert not at.exception
    notes = next(df.value for df in at.dataframe if "note" in df.value.columns)
    assert list(notes["note"]) == ["Odd page order"] and list(notes["reviewer"]) == ["Dana"]


def test_taxonomy_page_warns_about_unlogged_version(env):
    old = load_taxonomy(tax_dir(env) / "reason-codes-v0.1.json")
    dropped = old.model_copy(update={"taxonomy_version": "0.1.1"})
    (tax_dir(env) / "reason-codes-v0.1.1.json").write_text(dropped.model_dump_json(indent=2))
    at = page("taxonomy", "admin").run()
    assert not at.exception
    assert any("0.1.1" in w.value and "no change history" in w.value for w in at.warning)


def test_taxonomy_page_add_code_preview_shows_next_minor(env):
    at = page("taxonomy", "admin").run()
    assert "from version 0.1.0 to 0.2.0" in page_text(at)


def test_metrics_page_notes_pooled_numbers_span_versions(env):
    disagreement(env)
    at = page("metrics", "admin").run()
    assert "count every version of the reason code list" in page_text(at)


# D7 LLM notes (ADR 0010): written at intake, shown only in the reveal


NOTE = "One letter differs, so it looks like a typing slip."


@pytest.fixture
def llm_on(env, fake, monkeypatch):
    monkeypatch.setenv("COURTSIDE_LLM_URL", fake.url)
    monkeypatch.setenv("COURTSIDE_LLM_MODEL", "gemma-test")
    return fake


def chat_posts(fake):
    return [r for r in fake.requests if r["path"] == "/v1/chat/completions"]


def intake_samples(rate=1.0):
    at = page("intake", "admin").run()
    at.number_input[0].set_value(round(rate * 100))
    press(at, "Load the 10 demo packets")
    assert not at.exception
    return at


def intake_typo(env):
    """Store a sampled packet whose decree has a petitioner-name typo, annotated through the real client.

    demo-07 only differs in the case number, which the LLM check doesn't explain (prompt v2).
    """
    import copy
    from functools import partial

    from courtside import llm
    from courtside.packet import Packet

    data = copy.deepcopy(json.loads((Path(__file__).parent / "fixtures" / "sample-clean.json").read_text()))
    data["packet_id"] = "demo-typo"
    for d in data["documents"]:
        if d["type"] == "settlement_agreement_and_decree":
            d["caption"]["petitioner"] = "Dana Exampel"
    store = open_store(env)
    store.intake(
        Packet.model_validate(data), TAXONOMY, 1.0, random.Random(1),
        annotate=partial(llm.annotate_d7, settings=llm.LLMSettings.from_env()),
    )
    store.close()


def review_demo_07(env, user="Dana"):
    """Start a review of demo-typo (a D7 name flag); the checklist stays all absent until locked."""
    at = page("review", "reviewer", user).run()
    at.selectbox[0].select("demo-typo")
    checkbox(at, "start-confirm").check()
    press(at, "Start review")
    return at


def lock(at, rid=1):
    checkbox(at, f"confirm-{rid}").check()
    press(at, "Submit my answers")
    assert not at.exception


def test_intake_says_when_the_llm_is_not_configured(env, monkeypatch):
    monkeypatch.delenv("COURTSIDE_LLM_URL", raising=False)
    at = page("intake", "admin").run()
    assert any("AI explanations are off" in i.value for i in at.info)
    intake_samples()
    store = open_store(env)
    rows = store._conn.execute("SELECT status, label FROM annotations").fetchall()
    store.close()
    # demo-07 and demo-10 are the samples with a D7 flag
    assert [(r["status"], r["label"]) for r in rows] == [("not_run", None)] * 2


def test_intake_with_llm_annotates_sampled_d7_flags_only(env, llm_on):
    at = page("intake", "admin").run()
    assert not any("AI explanations are off" in i.value for i in at.info)
    intake_samples(rate=0.0)
    assert chat_posts(llm_on) == []  # nothing sampled, so nothing sent to the model
    store = open_store(env)
    assert store._conn.execute("SELECT COUNT(*) FROM annotations").fetchone()[0] == 0
    store.close()


def test_intake_sends_name_flags_and_not_the_case_number_flag(env, llm_on):
    intake_samples()
    # demo-07's flag is a case number (not sent); demo-10's is a petitioner-name typo (sent)
    assert len(chat_posts(llm_on)) == 1
    store = open_store(env)
    rows = store._conn.execute(
        "SELECT a.status, a.error, f.field FROM annotations a JOIN flags f USING (flag_id) "
        "ORDER BY f.field"
    ).fetchall()
    store.close()
    assert [(r["status"], r["field"]) for r in rows] == [
        ("not_run", "caption.case_number"), ("ok", "caption.petitioner")]
    assert rows[0]["error"].startswith("not sent: ")


def test_intake_llm_requests_carry_only_the_flag_data(env, llm_on):
    intake_typo(env)
    (post,) = chat_posts(llm_on)
    raw = json.dumps(post["body"]["messages"][1:])
    assert "demo-typo" not in raw
    assert json.loads(post["body"]["messages"][1]["content"]).keys() == {"field", "document", "evidence"}
    store = open_store(env)
    row = store._conn.execute("SELECT status, label, reason, trace_json FROM annotations").fetchone()
    store.close()
    assert (row["status"], row["label"], row["reason"]) == ("ok", "typo", NOTE)
    trace = json.loads(row["trace_json"])
    assert trace["model"] == "fake-gemma" and trace["requested_model"] == "gemma-test"


def test_intake_warns_when_runtime_note_is_missing(env, llm_on, monkeypatch):
    monkeypatch.delenv("COURTSIDE_RUNTIME_NOTE", raising=False)
    at = page("intake", "admin").run()
    assert any("traced" in w.value for w in at.warning)
    monkeypatch.setenv("COURTSIDE_RUNTIME_NOTE", "vLLM-Metal 0.1, gemma rev abc")
    at = page("intake", "admin").run()
    assert not any("traced" in w.value for w in at.warning)


def test_intake_rejects_a_remote_llm_url(env, monkeypatch):
    monkeypatch.setenv("COURTSIDE_LLM_URL", "https://api.example.com")
    at = page("intake", "admin").run()
    assert not at.exception
    assert at.error and "hard rule" in at.error[0].value


def test_intake_bad_llm_settings_show_plain_error(env, monkeypatch):
    monkeypatch.setenv("COURTSIDE_LLM_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("COURTSIDE_LLM_TIMEOUT", "soon")
    at = page("intake", "admin").run()
    assert not at.exception
    assert at.error and "COURTSIDE_LLM_TIMEOUT" in at.error[0].value


def test_blind_page_shows_no_ai_note(env, llm_on):
    intake_typo(env)
    at = review_demo_07(env)
    text = page_text(at)
    assert "your own check" in text
    assert "AI explanation" not in text and NOTE not in text and "fake-gemma" not in text
    flags, _ = run_prescan(load_packet(SAMPLES / "demo-07.json"), TAXONOMY)
    assert flags[0].evidence not in text  # the packet itself may show; the flag text may not


def test_reveal_shows_the_ai_note_next_to_the_d7_flag(env, llm_on):
    intake_typo(env)
    at = review_demo_07(env)
    lock(at)
    text = page_text(at)
    assert f"AI explanation: typo — {NOTE}" in text
    assert "Agree: the problem" in " ".join(labels(at))


def test_reveal_humanizes_multiword_labels(env, fake, monkeypatch):
    fake.chat = (200, {"model": "m", "choices": [{"message": {"content": json.dumps(
        {"label": "middle_name_or_initial", "reason": "Initial only."})}}]})
    monkeypatch.setenv("COURTSIDE_LLM_URL", fake.url)
    intake_typo(env)
    at = review_demo_07(env)
    lock(at)
    assert "AI explanation: middle name or initial — Initial only." in page_text(at)


def test_reveal_says_when_the_note_errored(env, fake, monkeypatch):
    fake.chat = (500, {"error": "boom"})
    monkeypatch.setenv("COURTSIDE_LLM_URL", fake.url)
    intake_typo(env)
    at = review_demo_07(env)
    lock(at)
    text = page_text(at)
    assert "AI explanation unavailable" in text
    assert "Agree: the problem" in " ".join(labels(at))  # the rule's flag stands


def test_reveal_shows_nothing_extra_when_not_run(env, monkeypatch):
    monkeypatch.delenv("COURTSIDE_LLM_URL", raising=False)
    intake_typo(env)
    at = review_demo_07(env)
    lock(at)
    assert "AI explanation" not in page_text(at)
    assert "Agree: the problem" in " ".join(labels(at))


def test_metrics_page_shows_label_acceptance(env, llm_on):
    intake_typo(env)
    at = review_demo_07(env)
    lock(at)
    press(at, "Agree: the problem is there")
    admin = page("metrics", "admin").run()
    assert not admin.exception
    text = page_text(admin)
    assert "never changes a flag" in text and "isn't part of the test set score" in text
    table = next(
        df.value for df in admin.dataframe if "explanation type" in df.value.columns
    )
    typo = table[table["explanation type"] == "typo"].iloc[0]
    assert (typo["agreed"], typo["disagreed"]) == (1, 0)
    assert typo["share agreed"].startswith("100%")


def test_log_shows_llm_summary_after_lock_only(env, llm_on):
    intake_typo(env)
    at = review_demo_07(env)
    admin = page("metrics", "admin").run()
    assert "fake-gemma" not in page_text(admin) and "fake-gemma" not in admin.dataframe[0].value.to_string()
    lock(at)
    admin = page("metrics", "admin").run()
    tech = next(df.value for df in admin.dataframe if "AI explanations" in df.value.columns)
    assert "fake-gemma" in tech["AI explanations"].iloc[0] and "d7-explain-v2" in tech["AI explanations"].iloc[0]
