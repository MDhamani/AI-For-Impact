"""Settle disagreements page (referee): pick the right answer without knowing which side is the AI."""

import random

import streamlit as st

from courtside.app import common

user = common.require_role("adjudicator")
tax = common.taxonomy()
by_code = {c.code: c for c in tax.codes}

common.page_header(
    "adjudication",
    common.PAGE_TITLES["adjudication"],
    "A reviewer and the AI disagree about whether a problem is in a packet. Their answers appear "
    "as A and B in random order, so you can't tell which came from the AI. Read the packet and "
    "pick the right answer.",
)

ANSWER_WORDS = {"present": "Problem is there", "absent": "Problem isn't there"}

with common.open_store() as store:
    waiting = store.awaiting_adjudication(user["name"])
    if not waiting:
        st.info(
            "Nothing is waiting for you. Disagreements show up here after a reviewer submits. "
            "Packets you reviewed yourself are never shown to you.",
            icon=common.EMPTY_ICON,
        )
    else:
        packet_id = st.selectbox("Packet", [w["packet_id"] for w in waiting])
        codes = next(w["codes"] for w in waiting if w["packet_id"] == packet_id)
        code = st.selectbox("Reason code", codes, format_func=lambda c: common.code_title(tax, c))
        # the side is drawn once and stored, so the order stays put on later visits
        ok, item = common.attempt(store.adjudication_item, packet_id, code, random.Random())
        if not ok:
            st.stop()
        info = by_code.get(code)
        if info:
            st.markdown(f"**{info.title}**: {info.defect}")
            st.caption(f"Comes from: {common.sources_line(info)}")
        st.write(f"Is this problem (**{code}**) in the packet?")
        side_a, side_b = st.columns(2)
        side_a.metric("Answer A", ANSWER_WORDS[item["A"]])
        side_b.metric("Answer B", ANSWER_WORDS[item["B"]])
        pick = st.radio("Which answer is right?", ["A", "B"], horizontal=True, key=f"pick-{packet_id}-{code}")
        if st.button("Record my choice", type="primary", icon=":material/how_to_vote:"):
            ok, _ = common.attempt(
                store.record_adjudication, packet_id, code, user["name"], item[pick] == "present"
            )
            if ok:
                st.rerun()
        common.render_packet(store.packet(packet_id))
