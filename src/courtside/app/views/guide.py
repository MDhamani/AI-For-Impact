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
On **Review**, pick from **Packets waiting for review** and press
**:material/play_arrow: Start review**. Once started, a review has to be finished.

#### 2. Your own check
**Step 1 of 2: your own check.** The AI's flags are hidden. Open each document and tick every
problem you find. Hover over a problem to see what it means and which rule it comes from.

#### 3. Submit
Tick **My answers are final once submitted** and press **:material/lock: Submit my answers**.

#### 4. Compare with the AI
**Step 2 of 2: compare with the AI** shows what the AI flagged that you didn't tick. Press
**Agree: the problem is there** or **Disagree: the problem isn't there**.

#### 5. Finish
Press **:material/task_alt: Finish review**, then copy the comments for the filer.
"""

ADJUDICATOR = """
Settle disagreements between a reviewer and the AI, without knowing which answer is the AI's.

#### 1. Pick a disagreement
On **Settle disagreements**, pick a **Packet** and a **Reason code**. You never see packets you
reviewed. *Nothing is waiting for you* means you're done.

#### 2. Compare
**Answer A** and **Answer B** say *Problem is there* or *Problem isn't there*. The packet is below.

#### 3. Decide
Under **Which answer is right?** pick one and press **:material/how_to_vote: Record my choice**.
"""

ADMIN = """
Load packets, see how the AI is doing, and keep the list of problems up to date.

#### Load packets
Set **Share of packets to review (%)**. Use 100 for a demo. Then press
**Load the 10 demo packets**.

#### Results
**Live reviews** shows how much the AI caught, from what reviewers found. **Test set results**
shows its score on practice packets with known answers. **Review log** lists every review.

#### Reason codes
Pick a problem to edit it. Before you save, a coloured box says whether its results start over.
Fill in **Reason for the change (required)** and press **Save changes**.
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
    # the login page already sold the product; the tour starts with the job
    return [("Your job", f"{intro}\n\n**Ground rules**\n{GROUND_RULES}"), *steps]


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
