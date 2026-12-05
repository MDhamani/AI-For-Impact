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
    "Pick the right answer. You won't know which one is the AI's.",
)

ANSWER_WORDS = {"present": "Problem is there", "absent": "Problem isn't there"}

with common.open_store() as store:
    waiting = store.awaiting_adjudication(user["name"])
    if not waiting:
        st.info(
            "Nothing is waiting for you. Packets you reviewed never appear here.",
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
            st.markdown(f"**Comes from:** {common.sources_line(info)}")
        st.write(f"Is this problem (**{code}**) in the packet?")
        for col, side in zip(st.columns(2), "AB"):
            with col.container(border=True):
                st.markdown(f"**Answer {side}**  \n{ANSWER_WORDS[item[side]]}")
        # nothing preselected, so a choice is always a deliberate one
        pick = st.radio(
            "Which answer is right?", ["A", "B"], index=None, horizontal=True, key=f"pick-{packet_id}-{code}"
        )
        # never greyed out: a pale button reads as a frozen screen; say what's missing instead
        if st.button("Record my choice", type="primary", icon=":material/how_to_vote:"):
            if pick is None:
                st.error("Pick A or B first.")
                st.stop()
            ok, _ = common.attempt(
                store.record_adjudication, packet_id, code, user["name"], item[pick] == "present"
            )
            if ok:
                st.rerun()
        common.render_packet(store.packet(packet_id))
