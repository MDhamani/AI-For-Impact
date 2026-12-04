"""Guide page (every role): how to use the app, written against what each screen shows.

Button names and messages are quoted exactly as they appear, so a user can match the guide to
the page. If you rename a button or message, update it here too.
"""

import streamlit as st

from courtside.app import common

user = common.current_user()
if user is None:
    st.error("Please log in first.")
    st.stop()

common.page_header("guide", common.PAGE_TITLES["guide"], "How each screen works, in a few steps.")

GROUND_RULES = """
- **Paperwork, not fairness.** Codes ask whether something is there and consistent, never whether
  the terms are fair.
- **Everything is recorded:** who reviewed, which AI version ran, what was decided.
- **Demo only:** made-up packets, no passwords.
"""

REVIEWER = """
Check packets yourself first, then decide on what the AI flagged that you didn't.

#### 1. Start a review
On **Review**, pick from **Packets waiting for review**, tick **I'll finish this review once I
start** and press **:material/play_arrow: Start review**.

#### 2. Your own check
**Step 1 of 2: your own check.** The AI's flags are hidden. Open each document, then tick every
problem you find. Something no code covers? Tick **I found a problem that no reason code covers**
and add **Notes (optional)**.

#### 3. Submit
Tick **My answers are final once submitted** and press **:material/lock: Submit my answers**.
Ticks are saved only on submit.

#### 4. Compare with the AI
**Step 2 of 2: compare with the AI** shows each problem the AI flagged that you didn't tick, and
where it looked. Name and case-number flags (D7) can carry an **AI explanation**. Press **Agree:
the problem is there** or **Disagree: the problem isn't there**. To revise your own answers, use
**Change my answers (optional)**; changes are recorded separately.

#### 5. Finish
**:material/task_alt: Finish review** unlocks once every flag is decided. Copy each comment for the
filer, then press **Review another packet**. Past work is under **My finished reviews**.
"""

ADJUDICATOR = """
Settle reviewer–AI disagreements without knowing which answer is the AI's.

#### 1. Pick a disagreement
On **Settle disagreements**, pick a **Packet** and a **Reason code**. Packets you reviewed never
appear. *Nothing is waiting for you* means you're done.

#### 2. Compare A and B
**Answer A** and **Answer B** say *Problem is there* or *Problem isn't there*, in random order.
The packet is below them.

#### 3. Decide
Under **Which answer is right?** pick A or B and press **:material/how_to_vote: Record my choice**.
"""

ADMIN = """
Load packets, track how the AI is doing, and maintain the reason codes.

#### Load packets
Set **Share of packets to review (%)** (100 for a demo), then press **Load the 10 demo packets**,
or add files to **Packet files (.json)** and press **Load my files**. *AI explanations are off* only
means D7 flags arrive without an explanation. To repeat a demo's picks, use **Repeat an earlier
demo exactly** with the seed shown after loading.

#### Results
**Live reviews:** how much the AI caught and how often its flags were right, per reason code.
**Test set results:** its score on made-up packets with known answers. **Review log:** every
review, who and what. Version details sit under **Technical details**.

#### Reason codes
Edit a code and a box shows the effect before you save: a **Small wording fix** keeps the counts; a
**Meaning change** restarts that code's count. Fill in **Reason for the change (required)** and
press **Save changes**. New codes go under **Add a reason code**; problems no code covers are
listed at the bottom.
"""

GUIDES = {"reviewer": REVIEWER, "adjudicator": ADJUDICATOR, "admin": ADMIN}


def split_steps(text: str) -> tuple[str, list[tuple[str, str]]]:
    """A role guide as (intro, [(heading, body), ...]), split on its '#### ' headings.

    The walkthrough shows one heading per screen, so the guide stays plain markdown to edit.
    """
    intro, *sections = text.split("\n#### ")
    return intro.strip(), [tuple(s.split("\n", 1)) for s in sections]


def walkthrough_steps(role: str) -> list[tuple[str, str]]:
    intro, steps = split_steps(GUIDES[role])
    welcome = f"{common.VALUE_POINTS}\n\n**Your job:** {intro}\n\n**Ground rules**\n{GROUND_RULES}"
    return [(common.TAGLINE, welcome), *steps]


def finish_walkthrough() -> None:
    """Finish or skip: remember it for this name + role, then go to the role's working page."""
    with common.open_store() as store:
        store.mark_guide_seen(user["name"], user["role"])
    st.session_state.pop("walkthrough", None)
    st.session_state.pop("walkthrough-step", None)
    st.switch_page(f"views/{st.session_state.get('home', 'login')}.py")


def show_walkthrough() -> None:
    steps = walkthrough_steps(user["role"])
    i = min(st.session_state.get("walkthrough-step", 0), len(steps) - 1)
    title, body = steps[i]
    st.progress((i + 1) / len(steps), text=f"Step {i + 1} of {len(steps)}")
    with st.container(border=True):
        st.subheader(title)
        st.markdown(body)
    with st.container(horizontal=True, vertical_alignment="center"):
        if st.button("Back", icon=":material/arrow_back:", disabled=i == 0):
            st.session_state["walkthrough-step"] = i - 1
            st.rerun()
        if i < len(steps) - 1:
            if st.button("Next", type="primary", icon=":material/arrow_forward:", icon_position="right"):
                st.session_state["walkthrough-step"] = i + 1
                st.rerun()
        elif st.button("Finish", type="primary", icon=":material/check:"):
            finish_walkthrough()
        st.space("stretch")
        # visible on every step: someone who'd rather explore shouldn't be trapped in a tour
        if st.button("Skip guide", type="tertiary"):
            finish_walkthrough()


def show_reference() -> None:
    with st.container(border=True):
        st.markdown(f"**{common.TAGLINE}**")
        common.show_value(columns=True)
    with st.container(horizontal=True, vertical_alignment="bottom"):
        # your own role first; the others are readable too, since none of this is secret
        role = st.segmented_control(
            "Show the guide for",
            list(GUIDES),
            default=user["role"],
            format_func=common.ROLE_LABELS.get,
            key="guide-role",
        )
        st.space("stretch")
        if st.button("Replay the tour", icon=":material/replay:"):
            st.session_state["walkthrough"] = True
            st.session_state["walkthrough-step"] = 0
            st.rerun()
    st.markdown(GUIDES[role or user["role"]])
    with st.expander("Key terms", icon=":material/help:"):
        st.markdown(common.KEY_TERMS)
    with st.expander("Ground rules", icon=":material/balance:"):
        st.markdown(GROUND_RULES)


if st.session_state.get("walkthrough"):
    show_walkthrough()
else:
    show_reference()
