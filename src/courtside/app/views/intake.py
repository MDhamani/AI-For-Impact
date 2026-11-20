"""Intake page (admin): load packets, sample at receipt, run the pre-scan, store it all."""

import functools
import random
import secrets

import streamlit as st

from courtside import llm
from courtside.app import common

common.require_role("admin")
common.page_header(
    "intake",
    "Intake",
    "Each packet is sampled for audit at receipt, at the rate below, before the pre-scan runs. "
    "Synthetic packets only."
)

tax = common.taxonomy()
# the D7 LLM note (ADR 0010); with no URL set the annotator records "not run" and the rules carry on
try:
    llm_settings = llm.LLMSettings.from_env()
except ValueError as exc:
    st.error(f"{exc}. The LLM check is off until this is fixed.")
    llm_settings = None
if llm_settings is None:
    st.info("LLM: not configured (set COURTSIDE_LLM_URL). D7 flags will have no AI note.")
else:
    st.caption(
        f"LLM: {llm_settings.model or 'server default model'} at {llm_settings.url}. "
        "Sampled packets only; it explains D7 flags and never changes them."
    )
    if not llm_settings.runtime_note:
        st.warning(
            "COURTSIDE_RUNTIME_NOTE is not set. Record the vLLM-Metal version and model revision "
            "there, so each AI note can be traced."
        )
annotate = functools.partial(llm.annotate_d7, settings=llm_settings)
rate = st.number_input("Sampling rate", min_value=0.0, max_value=1.0, value=0.5, step=0.05)
with st.expander("Advanced (reproducible demo)"):
    st.caption("By default each batch draws its own random seed. Fix one only to repeat a demo.")
    use_fixed = st.checkbox("Use a fixed seed", key="fixed-seed")
    fixed_seed = st.number_input("Seed", min_value=0, value=1, step=1)
uploads = st.file_uploader("Packet JSON files", type="json", accept_multiple_files=True)
with st.container(horizontal=True):
    run_upload = st.button(
        "Load uploaded files", type="primary", icon=":material/upload_file:", disabled=not uploads
    )
    load_demo = st.button("Load demo samples", icon=":material/folder_open:")

candidates: list[tuple[str, bytes]] = []
if load_demo:
    candidates = [(p.name, p.read_bytes()) for p in sorted(common.SAMPLES_DIR.glob("*.json"))]
elif run_upload:
    candidates = [(u.name, u.getvalue()) for u in uploads]

if candidates:
    # one seed per batch, drawn here and stored with every packet it sampled
    seed = int(fixed_seed) if use_fixed else secrets.randbits(32)
    rng = random.Random(seed)
    # one summary per batch instead of a box per packet; errors still get their own line
    picked, passed, skipped = [], [], []
    with common.open_store() as store:
        known = {p["packet_id"] for p in store.list_packets()}
        for name, raw in candidates:
            packet, error = common.parse_packet(name, raw)
            if error:
                st.error(error)
            elif packet.packet_id in known:
                skipped.append(packet.packet_id)
            else:
                ok, sampled = common.attempt(
                    store.intake, packet, tax, float(rate), rng, seed, annotate=annotate
                )
                if ok:
                    known.add(packet.packet_id)
                    (picked if sampled else passed).append(packet.packet_id)
    if skipped:
        st.warning(f"Already stored, so skipped: {', '.join(skipped)}.")
    if picked or passed:
        st.success(
            f"Loaded {len(picked) + len(passed)} packets (rate {rate:.2f}, seed {seed}). "
            f"Sampled for audit: {', '.join(picked) or 'none'}. "
            f"Not sampled: {', '.join(passed) or 'none'}.",
            icon=":material/check_circle:",
        )

with common.open_store() as store:
    stored = store.list_packets()
st.subheader("Stored packets")
if stored:
    st.dataframe(
        [
            {
                "packet": p["packet_id"], "sampled": p["sampled"], "received": p["received_at"],
                "rate": p["sample_rate"], "seed": p["sample_seed"],
            }
            for p in stored
        ],
        width="stretch",
    )
else:
    st.info("No packets yet.", icon=common.EMPTY_ICON)
