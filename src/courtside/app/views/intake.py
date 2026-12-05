"""Load packets page (admin): load packets, pick some for review at random, run the AI check, store it all."""

import functools
import random
import secrets

import streamlit as st

from courtside import llm
from courtside.app import common

common.require_role("admin")
common.page_header(
    "intake",
    common.PAGE_TITLES["intake"],
    "The AI checks each packet as it arrives; a random share goes to reviewers.",
)

tax = common.taxonomy()
# the D7 LLM note (ADR 0010); with no URL set the annotator records "not run" and the rules carry on
try:
    llm_settings = llm.LLMSettings.from_env()
    llm_problem = None
except ValueError as exc:
    llm_settings, llm_problem = None, str(exc)
if llm_problem:
    st.error(f"AI explanations are off because their setup has a problem: {llm_problem}.")
elif llm_settings is not None:
    st.caption("AI explanations are on. They never change a flag.")
    if not llm_settings.runtime_note:
        st.warning(
            "The AI explanations can't be traced to an exact model version yet. See Technical details."
        )
common.tech_details(
    {
        "AI explanation server (COURTSIDE_LLM_URL)": llm_settings.url if llm_settings else "not set",
        "model (COURTSIDE_LLM_MODEL)": (llm_settings.model or "server default") if llm_settings else "",
        "runtime note (COURTSIDE_RUNTIME_NOTE)": (llm_settings.runtime_note or "not set")
        if llm_settings else "",
        "setup problem": llm_problem or "none",
        # off is normal: name and case-number flags (D7) still appear, without the AI's explanation
        "AI explanations": "on" if llm_settings else "off (D7 flags still appear, without an explanation)",
    },
    note="Set these before starting the app. The runtime note should record the vLLM-Metal "
    "version and model revision, so each AI explanation can be traced.",
)
annotate = functools.partial(llm.annotate_d7, settings=llm_settings)

percent = st.number_input(
    "Share of packets to review (%)",
    min_value=0,
    max_value=100,
    value=50,
    step=5,
    help="Each packet's chance of going to reviewers. Use 100% for a demo.",
)
rate = percent / 100
with st.expander("Advanced: repeat an earlier batch"):
    st.caption("Enter the seed shown when that batch was loaded.")
    use_fixed = st.checkbox("Use the same random picks every time", key="fixed-seed")
    fixed_seed = st.number_input("Random seed number", min_value=0, value=1, step=1)
load_demo = st.button("Load the 10 demo packets", type="primary", icon=":material/folder_open:")
# uploading is the rare path in a demo; tucked away so a greyed-out button doesn't look broken
with st.expander("Upload your own packets"):
    uploads = st.file_uploader(
        "Your packet files",
        type="json",
        accept_multiple_files=True,
        help="One packet per file, in this app's format (see the demo packets).",
    )
    run_upload = st.button("Load my files", icon=":material/upload_file:", disabled=not uploads)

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
        st.warning(f"Already loaded, so skipped: {', '.join(skipped)}.")
    if picked or passed:
        st.success(
            f"Loaded {common.plural(len(picked) + len(passed), 'packet')}. {len(picked)} picked for review.",
            icon=":material/check_circle:",
        )

with common.open_store() as store:
    stored = store.list_packets()
st.subheader("Packets loaded so far")
if stored:
    st.dataframe(
        [
            {
                "packet": p["packet_id"],
                "picked for review": p["sampled"],
                "loaded": common.fmt_date(p["received_at"]),
            }
            for p in stored
        ],
        width="stretch",
    )
    st.caption("Picked packets appear on the Review page.")
else:
    st.info("No packets yet. Load the demo packets to start.", icon=common.EMPTY_ICON)
