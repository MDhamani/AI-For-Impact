"""Review page (reviewer): blind pass, lock, reveal the differing flags, finalize (ADR 0007).

Where a review stands comes from the store (open, locked, finalized), so a rerun or a new
browser session picks up where the reviewer left off. Ticks in an unlocked checklist are the
exception: they are only saved at the lock, all or nothing.
"""

import streamlit as st

from courtside.app import common
from courtside.store import blind_codes_for

user = common.require_role("reviewer")
tax = common.taxonomy()
by_code = {c.code: c for c in tax.codes}

common.page_header(
    "review",
    common.PAGE_TITLES["review"],
    "Check a packet yourself first, then compare your answers with the AI's. You're judging the "
    "AI's flags, never the divorce itself; a person makes every decision.",
)


def blind_pass(store, review: dict) -> None:
    rid = review["review_id"]
    st.subheader(f"Step 1 of 2: your own check, packet {review['packet_id']}")
    st.info(
        "Read the packet below and tick every problem you find. The AI's flags stay hidden until "
        "you submit, so your answers are your own."
    )
    common.render_packet(store.packet(review["packet_id"]))
    wanted = blind_codes_for(tax)
    with st.form(f"blind-{rid}"):
        for tier, members in common.codes_by_tier(tax, wanted):
            st.markdown(f"**{common.tier_label(tier)}**")
            for c in members:
                st.checkbox(f"{c.code}: {c.title}", key=f"blind-{rid}-{c.code}")
                st.caption(f"{c.defect} Comes from: {common.sources_line(c)}")
        doesnt_fit = st.checkbox("I found a problem that no reason code covers", key=f"fit-{rid}")
        comment = st.text_area("Notes (optional)", key=f"comment-{rid}")
        confirmed = st.checkbox("I understand I can't change these answers after submitting", key=f"confirm-{rid}")
        submitted = st.form_submit_button("Submit my answers", type="primary", icon=":material/lock:")
    if submitted:
        if not confirmed:
            st.error("Tick the box to confirm: you can't change these answers after submitting.")
            return
        answers = {c: bool(st.session_state.get(f"blind-{rid}-{c}")) for c in wanted}
        ok, _ = common.attempt(store.lock_blind_pass, rid, answers, doesnt_fit, comment)
        if ok:
            st.rerun()


def reveal(store, review: dict) -> None:
    rid = review["review_id"]
    st.subheader(f"Step 2 of 2: compare with the AI, packet {review['packet_id']}")
    st.success(
        "Answers submitted. Below are the problems the AI flagged that you didn't tick. "
        "Decide on each one."
    )
    differing = store.differing_flags(rid)
    decisions = store.reveal_decisions(rid)
    # LLM notes are read here, after the lock, and never in the blind pass (ADR 0010)
    notes = {n["flag_id"]: n for n in store.annotations_for_review(rid)}
    if not differing:
        st.info("The AI didn't flag anything you missed. Nothing to decide here.", icon=common.EMPTY_ICON)
    for flag in differing:
        fid = flag["flag_id"]
        with st.container(border=True):
            st.markdown(f"**{common.code_title(tax, flag['code'])}**")
            where = ", ".join(
                x for x in (common.doc_label(flag["document"]), common.field_label(flag["field"])) if x
            )
            if where:
                st.caption(f"Where: {where}")
            st.write(flag["evidence"])
            note = notes.get(fid)
            if note and note["status"] == "ok":
                # underscores out of the label, so markdown can't read them as emphasis
                st.caption(f"AI explanation: {note['label'].replace('_', ' ')} — {note['reason']}")
            elif note and note["status"] == "errored":
                st.caption("AI explanation unavailable (it failed to run).")
            now = decisions.get(fid)
            st.caption(
                {"confirm": "Your decision: agreed, the problem is there.",
                 "dismiss": "Your decision: disagreed, the problem isn't there."}.get(
                    now, "No decision yet."
                )
            )
            accept, dismiss = st.columns(2)
            if accept.button("Agree: the problem is there", key=f"acc-{fid}"):
                ok, _ = common.attempt(store.record_reveal_decision, rid, fid, "confirm")
                if ok:
                    st.rerun()
            if dismiss.button("Disagree: the problem isn't there", key=f"dis-{fid}"):
                ok, _ = common.attempt(store.record_reveal_decision, rid, fid, "dismiss")
                if ok:
                    st.rerun()

    current = store.current_answers(rid)
    with st.expander("Change one of my answers (optional)"):
        st.caption(
            "Changed your mind about one of your own answers? You can, but the change is recorded "
            "separately from your first answer, so the study can see how much the AI sways people."
        )
        code = st.selectbox(
            "Reason code", list(current), format_func=lambda c: common.code_title(tax, c), key=f"chg-{rid}"
        )
        present = st.radio(
            "Is this problem in the packet?",
            ["present", "absent"],
            format_func={"present": "Yes", "absent": "No"}.get,
            index=0 if current[code] else 1,
            key=f"chg-val-{rid}-{code}",
            horizontal=True,
        )
        if st.button("Save change", key=f"chg-save-{rid}"):
            ok, _ = common.attempt(store.record_post_reveal_answer, rid, code, present == "present")
            if ok:
                st.rerun()
    marked = [common.code_title(tax, c) for c, p in current.items() if p]
    st.caption("Problems you've marked so far: " + (", ".join(marked) if marked else "none"))

    undecided = [f for f in differing if f["flag_id"] not in decisions]
    if undecided:
        st.warning(f"{len(undecided)} flag(s) still need a decision: agree or disagree.")
    if st.button("Finish review", type="primary", icon=":material/task_alt:", disabled=bool(undecided), key=f"fin-{rid}"):
        ok, _ = common.attempt(store.finalize_review, rid, tax)
        if ok:
            st.session_state["just_finalized"] = rid
            st.rerun()


def show_final(store, review_id: int) -> None:
    codes = store.final_codes(review_id)
    if not codes:
        st.write("Final reason codes: none. You and the AI found no problems in this packet.")
    for item in codes:
        code = by_code.get(item["code"])
        source = "your own answer" if item["source"] == "reviewer" else "AI flag you agreed with"
        st.markdown(f"**{common.code_title(tax, item['code'])}** ({source})")
        if code and code.comment_template:
            st.code(code.comment_template, language=None, wrap_lines=True)


with common.open_store() as store:
    mine = store.reviews(reviewer=user["name"])
    active = next((r for r in mine if r["status"] != "finalized"), None)
    finished = [r for r in mine if r["status"] == "finalized"]
    just = st.session_state.get("just_finalized")
    # only ever show this user's own final codes; they include accepted AI flags,
    # so another reviewer seeing them would break blindness (ADR 0007)
    if just not in {r["review_id"] for r in finished}:
        just = None

    if active and active["status"] == "open":
        blind_pass(store, active)
    elif active:
        reveal(store, active)
    elif just is not None:
        st.success(
            "Review finished. Below are your final reason codes, each with comment wording that's "
            "ready to send to the filer: hover over it and click the copy icon. Your first answers "
            "also count toward measuring what the AI misses."
        )
        show_final(store, just)
        if st.button("Review another packet"):
            del st.session_state["just_finalized"]
            st.rerun()
    else:
        options = store.reviewable_packets(user["name"])
        if options:
            choice = st.selectbox("Packets waiting for review", options)
            st.warning(
                "Once you start, you have to finish: a started review can't be cancelled or deleted."
            )
            ready = st.checkbox("I understand I must finish this review once I start", key="start-confirm")
            if st.button("Start review", type="primary", icon=":material/play_arrow:"):
                if not ready:
                    st.error("Tick the box first: a started review has to be finished.")
                else:
                    ok, _ = common.attempt(store.open_review, choice, user["name"], tax)
                    if ok:
                        st.rerun()
        else:
            st.info(
                "No packets are waiting for you. An admin picks packets for review on the Load "
                "packets page.",
                icon=common.EMPTY_ICON,
            )

    if finished and not active:
        with st.expander(f"My finished reviews ({len(finished)})"):
            for r in finished:
                st.markdown(f"Packet {r['packet_id']}, finished {common.fmt_date(r['finalized_at'])}")
                show_final(store, r["review_id"])
