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
    "Check first, then compare with the AI. You judge the flags, never the divorce.",
)


def blind_pass(store, review: dict) -> None:
    rid = review["review_id"]
    st.subheader(f"Step 1 of 2: your own check, packet {review['packet_id']}")
    st.info("The AI's flags stay hidden until you submit.", icon=":material/visibility_off:")
    common.render_packet(store.packet(review["packet_id"]))
    wanted = blind_codes_for(tax)
    with st.form(f"blind-{rid}"):
        # one visible pointer, so nobody assumes the problems have no source
        st.markdown("Tick every problem you find. Each line ends with its court rule; point at **?** for details.")
        for tier, members in common.codes_by_tier(tax, wanted):
            st.markdown(f"**{common.tier_label(tier)}**")
            for c in members:
                # definition and source on hover: the list stays scannable, the detail stays one step away
                # the rule stays visible on the line; the full definition sits behind the ?
                st.checkbox(
                    f"{c.code}: {c.title} — {common.short_source(c)}", key=f"blind-{rid}-{c.code}",
                    help=f"{c.defect}\n\nComes from: {common.sources_line(c)}",
                )
        doesnt_fit = st.checkbox("I found a problem that no reason code covers", key=f"fit-{rid}")
        comment = st.text_area("Notes (optional)", key=f"comment-{rid}")
        confirmed = st.checkbox("My answers are final once submitted", key=f"confirm-{rid}")
        submitted = st.form_submit_button("Submit my answers", type="primary", icon=":material/lock:")
    if submitted:
        if not confirmed:
            st.error("Tick the box first: answers are final once submitted.")
            return
        answers = {c: bool(st.session_state.get(f"blind-{rid}-{c}")) for c in wanted}
        ok, _ = common.attempt(store.lock_blind_pass, rid, answers, doesnt_fit, comment)
        if ok:
            st.rerun()


def reveal(store, review: dict) -> None:
    rid = review["review_id"]
    st.subheader(f"Step 2 of 2: compare with the AI, packet {review['packet_id']}")
    differing = store.differing_flags(rid)
    decisions = store.reveal_decisions(rid)
    # LLM notes are read here, after the lock, and never in the blind pass (ADR 0010)
    notes = {n["flag_id"]: n for n in store.annotations_for_review(rid)}
    if differing:
        st.success("Submitted. Decide on each problem the AI flagged that you didn't tick.")
    else:
        st.success("Submitted. The AI flagged nothing you missed.")
    # the other direction: what this reviewer found that the AI didn't (their own flags, post-lock)
    flagged = {f["code"] for f in store.flags_for_review(rid) if f["superseded_by"] is None}
    found_alone = [c for c, present in store.blind_answers(rid).items() if present and c not in flagged]
    if found_alone:
        # only promise a referee when one is actually waiting on this packet and code
        waiting = {(p["packet_id"], p["code"]) for p in store.pending_adjudications()}
        for c in found_alone:
            next_step = " A referee will settle it." if (review["packet_id"], c) in waiting else ""
            st.info(f"You found something the AI didn't flag: {common.code_title(tax, c)}.{next_step}")
    for flag in differing:
        fid = flag["flag_id"]
        with st.container(border=True):
            st.markdown(f"**{common.code_title(tax, flag['code'])}**")
            where = ", ".join(
                x for x in (common.doc_label(flag["document"]), common.field_label(flag["field"])) if x
            )
            if where:
                st.markdown(f"**Where:** {where}")
            st.write(flag["evidence"])
            note = notes.get(fid)
            if note and note["status"] == "ok":
                # underscores out of the label, so markdown can't read them as emphasis
                st.markdown(f"**AI explanation:** {note['label'].replace('_', ' ')} — {note['reason']}")
            elif note and note["status"] == "errored":
                st.caption("AI explanation unavailable (it failed to run).")
            now = decisions.get(fid)
            st.markdown(
                {"confirm": "Your decision: agreed, the problem is there.",
                 "dismiss": "Your decision: disagreed, the problem isn't there."}.get(
                    now, "No decision yet."
                )
            )
            # same style and size for both, so the screen never nudges toward agreeing
            accept, dismiss = st.columns(2)
            if accept.button("Agree: the problem is there", key=f"acc-{fid}", width="stretch"):
                ok, _ = common.attempt(store.record_reveal_decision, rid, fid, "confirm")
                if ok:
                    st.rerun()
            if dismiss.button("Disagree: the problem isn't there", key=f"dis-{fid}", width="stretch"):
                ok, _ = common.attempt(store.record_reveal_decision, rid, fid, "dismiss")
                if ok:
                    st.rerun()

    current = store.current_answers(rid)
    with st.expander("Change my answers (optional)"):
        st.caption("Recorded apart from your first answers, to measure how much the AI sways people.")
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
    st.markdown("**You've marked:** " + (", ".join(marked) if marked else "none"))

    undecided = [f for f in differing if f["flag_id"] not in decisions]
    if st.button("Finish review", type="primary", icon=":material/task_alt:", key=f"fin-{rid}"):
        if undecided:
            st.error(f"Agree or disagree with every flag first ({len(undecided)} left).")
            st.stop()
        ok, _ = common.attempt(store.finalize_review, rid, tax)
        if ok:
            st.session_state["just_finalized"] = rid
            st.rerun()


def show_final(store, review_id: int, where: str) -> None:
    """Final codes with comment wording; `where` keeps widget keys unique when shown twice."""
    codes = store.final_codes(review_id)
    if not codes:
        st.write("No problems found by you or the AI.")
    for item in codes:
        code = by_code.get(item["code"])
        source = "your own answer" if item["source"] == "reviewer" else "AI flag you agreed with"
        st.markdown(f"**{common.code_title(tax, item['code'])}** ({source})")
        if code and code.comment_template:
            # dark, selectable text in a box with a visible Copy button beside it
            with st.container(border=True, horizontal=True, vertical_alignment="center"):
                st.markdown(code.comment_template, width="stretch")
                common.copy_button(code.comment_template, key=f"copy-{where}-{review_id}-{item['code']}")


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
        st.success("Review finished. Here's what to send the filer.")
        show_final(store, just, "just")
        if st.button("Review another packet"):
            del st.session_state["just_finalized"]
            st.rerun()
    else:
        options = store.reviewable_packets(user["name"])
        if options:
            choice = st.selectbox("Packets waiting for review", options)
            if st.button(
                "Start review", type="primary", icon=":material/play_arrow:",
                help="Once started, a review has to be finished.",
            ):
                ok, _ = common.attempt(store.open_review, choice, user["name"], tax)
                if ok:
                    st.rerun()
        else:
            st.info("No packets waiting. An admin loads them on Load packets.", icon=common.EMPTY_ICON)

    if finished and not active:
        with st.expander(f"My finished reviews ({len(finished)})"):
            for r in finished:
                st.markdown(f"Packet {r['packet_id']}, finished {common.fmt_date(r['finalized_at'])}")
                show_final(store, r["review_id"], "past")
