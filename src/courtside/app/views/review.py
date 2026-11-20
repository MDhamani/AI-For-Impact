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
    "Review",
    "You decide on the AI's flags, never on the filing. A person makes every outcome."
)


def blind_pass(store, review: dict) -> None:
    rid = review["review_id"]
    st.subheader(f"Blind pass: packet {review['packet_id']}")
    st.info("Tick every code that applies to this packet. The AI's flags are hidden until you lock.")
    common.render_packet(store.packet(review["packet_id"]))
    wanted = blind_codes_for(tax)
    with st.form(f"blind-{rid}"):
        for tier, members in common.codes_by_tier(tax, wanted):
            st.markdown(f"**Tier {tier.value}**")
            for c in members:
                st.checkbox(f"{c.code}: {c.title}", key=f"blind-{rid}-{c.code}")
                st.caption(f"{c.defect} Sources: {common.sources_line(c)}")
        doesnt_fit = st.checkbox("A defect here doesn't fit any code", key=f"fit-{rid}")
        comment = st.text_area("Comment (optional)", key=f"comment-{rid}")
        confirmed = st.checkbox("I understand the lock is permanent", key=f"confirm-{rid}")
        submitted = st.form_submit_button("Lock blind pass", type="primary", icon=":material/lock:")
    if submitted:
        if not confirmed:
            st.error("The lock is permanent. Tick the box to confirm it.")
            return
        answers = {c: bool(st.session_state.get(f"blind-{rid}-{c}")) for c in wanted}
        ok, _ = common.attempt(store.lock_blind_pass, rid, answers, doesnt_fit, comment)
        if ok:
            st.rerun()


def reveal(store, review: dict) -> None:
    rid = review["review_id"]
    st.subheader(f"Reveal: packet {review['packet_id']}")
    st.success("Blind pass locked. Below are only the AI flags on codes you marked absent.")
    differing = store.differing_flags(rid)
    decisions = store.reveal_decisions(rid)
    # LLM notes are read here, after the lock, and never in the blind pass (ADR 0010)
    notes = {n["flag_id"]: n for n in store.annotations_for_review(rid)}
    if not differing:
        st.info("No differences from the AI. Nothing to accept or dismiss.", icon=common.EMPTY_ICON)
    for flag in differing:
        fid = flag["flag_id"]
        with st.container(border=True):
            st.markdown(f"**{common.code_title(tax, flag['code'])}**")
            where = " / ".join(x for x in (flag["document"], flag["field"]) if x)
            if where:
                st.caption(where)
            st.write(flag["evidence"])
            note = notes.get(fid)
            if note and note["status"] == "ok":
                # underscores out of the label, so markdown can't read them as emphasis
                st.caption(f"AI note: {note['label'].replace('_', ' ')} — {note['reason']}")
            elif note and note["status"] == "errored":
                st.caption("AI note unavailable (errored).")
            now = decisions.get(fid)
            st.caption(
                {"confirm": "Your decision: accepted.", "dismiss": "Your decision: dismissed."}.get(
                    now, "No decision yet."
                )
            )
            accept, dismiss = st.columns(2)
            if accept.button("Accept flag (this code applies)", key=f"acc-{fid}"):
                ok, _ = common.attempt(store.record_reveal_decision, rid, fid, "confirm")
                if ok:
                    st.rerun()
            if dismiss.button("Dismiss flag (this code doesn't apply)", key=f"dis-{fid}"):
                ok, _ = common.attempt(store.record_reveal_decision, rid, fid, "dismiss")
                if ok:
                    st.rerun()

    current = store.current_answers(rid)
    with st.expander("Change one of your own answers (optional)"):
        code = st.selectbox(
            "Code", list(current), format_func=lambda c: common.code_title(tax, c), key=f"chg-{rid}"
        )
        present = st.radio(
            "Applies to this packet?",
            ["present", "absent"],
            index=0 if current[code] else 1,
            key=f"chg-val-{rid}-{code}",
            horizontal=True,
        )
        if st.button("Save answer change", key=f"chg-save-{rid}"):
            ok, _ = common.attempt(store.record_post_reveal_answer, rid, code, present == "present")
            if ok:
                st.rerun()
    marked = [common.code_title(tax, c) for c, p in current.items() if p]
    st.caption("Currently marked present: " + (", ".join(marked) if marked else "none"))

    undecided = [f for f in differing if f["flag_id"] not in decisions]
    if undecided:
        st.warning(f"{len(undecided)} flag(s) still need an accept or dismiss.")
    if st.button("Finalize review", type="primary", icon=":material/task_alt:", disabled=bool(undecided), key=f"fin-{rid}"):
        ok, _ = common.attempt(store.finalize_review, rid, tax)
        if ok:
            st.session_state["just_finalized"] = rid
            st.rerun()


def show_final(store, review_id: int) -> None:
    codes = store.final_codes(review_id)
    if not codes:
        st.write("Final codes: none.")
    for item in codes:
        code = by_code.get(item["code"])
        source = "your answer" if item["source"] == "reviewer" else "AI flag you accepted"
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
        st.success("Review finalized. These are your final codes and comment templates.")
        show_final(store, just)
        if st.button("Review another packet"):
            del st.session_state["just_finalized"]
            st.rerun()
    else:
        options = store.reviewable_packets(user["name"])
        if options:
            choice = st.selectbox("Sampled packets to review", options)
            st.warning(
                "Once you start, the review must be completed and locked. "
                "There is no way to cancel or delete it."
            )
            ready = st.checkbox("I understand this review must be completed and locked", key="start-confirm")
            if st.button("Start blind review", type="primary", icon=":material/play_arrow:"):
                if not ready:
                    st.error("Tick the box first: a started review must be completed and locked.")
                else:
                    ok, _ = common.attempt(store.open_review, choice, user["name"], tax)
                    if ok:
                        st.rerun()
        else:
            st.info("No sampled packets are waiting for you.", icon=common.EMPTY_ICON)

    if finished and not active:
        with st.expander(f"Finished reviews ({len(finished)})"):
            for r in finished:
                st.markdown(f"Packet {r['packet_id']}, finalized {r['finalized_at']}")
                show_final(store, r["review_id"])
