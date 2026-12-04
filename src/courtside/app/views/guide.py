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

common.page_header(
    "guide",
    common.PAGE_TITLES["guide"],
    "How to use Courtside Assist, screen by screen. Button names are written exactly as they appear.",
)

GROUND_RULES = """
- **The AI never rejects a filing.** It only flags possible problems; a person decides every outcome.
- **Paperwork, not fairness.** A reason code asks whether something is there, missing, or
  consistent across documents. Nobody judges whether the divorce terms are fair.
- **Every reason code cites its source.** Under each one you'll see the court rule, guideline,
  law or form it comes from.
- **Everything is recorded:** who reviewed, which version of the AI ran, what it flagged and what
  was decided.
- **This is a demo.** Every packet is made up, and anyone can log in with any name.
"""

REVIEWER = """
Your job: check a packet yourself **before** you see what the AI flagged, then decide on any
problems the AI flagged that you didn't.

#### 1. Pick a packet
On **Review**, choose a packet from **Packets waiting for review**. A yellow banner warns that a
started review can't be cancelled. Tick **I understand I must finish this review once I start**,
then press **:material/play_arrow: Start review**.

#### 2. Read the packet
The page now says **Step 1 of 2: your own check**. A blue note reminds you the AI's flags are
hidden. Below it is a summary table (filing dates, child support, how the respondent was served,
lawyers), then each document as a numbered section (**1. Petition**, **2. …**). Click a section to
open it. Each document shows its caption (the heading with the names and case number), who signed
it, and its text.

#### 3. Tick the problems you find
Below the packet is the list of reason codes, in groups (for example, **Group D: the decree packet
is incomplete**). Each code shows its title, what the problem looks like, and where it comes from.
Tick every one you find in this packet.
- Ticks are saved only when you submit. If you leave the page before that, they're lost.
- Found a problem no code covers? Tick **I found a problem that no reason code covers** and
  describe it in **Notes (optional)**.

#### 4. Submit
Tick **I understand I can't change these answers after submitting**, then press
**:material/lock: Submit my answers**. These first answers are what the study measures, so answer
honestly rather than guessing what the AI will say.

#### 5. Compare with the AI
The page now says **Step 2 of 2: compare with the AI**. Each card is one problem the AI flagged
that **you didn't tick**. A card shows:
- the reason code, and where the AI looked (which document, which part)
- what the AI found
- for name and case-number problems (D7) only, an **AI explanation** such as *typo*, with a reason.
  It helps you decide; it never changes the flag.

Press **Agree: the problem is there** or **Disagree: the problem isn't there**. The card then
shows your decision, and you can still switch. No cards means the AI didn't flag anything you
missed.

#### 6. (Optional) change one of your own answers
Open **Change one of my answers (optional)**, pick the reason code, answer **Is this problem in the
packet?**, and press **Save change**. This is allowed, but it's recorded separately from your
first answer, so the study can see how much the AI sways people.

#### 7. Finish
**:material/task_alt: Finish review** stays grey until every card has a decision; a yellow line
counts the ones left. After finishing you'll see your final reason codes, each marked *your own
answer* or *AI flag you agreed with*, with comment wording you can copy into a note to the filer
(hover over it and click the copy icon). Press **Review another packet** to continue.

Past work is under **My finished reviews** at the bottom of the page. If you close the tab in the
middle of a review, the app reopens where you left off (except ticks you hadn't submitted).
"""

ADJUDICATOR = """
Your job, as referee: settle disagreements between a reviewer and the AI, **without knowing which
answer came from the AI**.

#### 1. See what's waiting
On **Settle disagreements**, only packets with a disagreement appear. Packets you reviewed yourself
are never shown to you, so nobody judges their own work. *Nothing is waiting for you* means you're
done for now.

#### 2. Pick the disagreement
Choose a **Packet**, then a **Reason code**. Each reason code in dispute on that packet is a separate
decision.

#### 3. Compare A and B
At the top is what the reason code means and where it comes from, then the question *Is this
problem in the packet?* Two boxes, **Answer A** and **Answer B**, say *Problem is there* or
*Problem isn't there*. One is the reviewer's answer and one is the AI's. The order is random, and
stays the same if you come back.

#### 4. Check the packet
Scroll down to read the packet, with the same summary table and numbered documents the reviewer saw.

#### 5. Record your choice
Under **Which answer is right?** choose **A** or **B**, then press
**:material/how_to_vote: Record my choice**. That disagreement leaves your list.
"""

ADMIN = """
Your job: load packets, see how well the AI is doing, and keep the reason codes up to date. You
have three pages: **Load packets**, **Results** and **Reason codes**.

#### Load packets
1. **Check the AI explanations line at the top.**
   - A blue *AI explanations are off* box means name and case-number flags (D7) arrive without the
     AI's short explanation. Everything else works the same.
   - A grey *AI explanations are on* line means they're running.
   - **Technical details** (click to open) shows the setup behind this, for developers.
2. **Set Share of packets to review (%).** Each packet that arrives has this chance of being picked
   for people to review. At *50*, about half are picked. Use *100* in a demo, so every packet can be
   reviewed.
3. **Repeating a demo exactly?** Open **Repeat an earlier demo exactly**, tick **Use the same random
   picks every time**, and enter the **Random seed number** shown when that batch was loaded. Leave
   it off otherwise.
4. **Load packets.** Drag files into **Packet files (.json)** and press
   **:material/upload_file: Load my files**, or press **:material/folder_open: Load the 10 demo
   packets**.
5. **Read the result.**
   - A green box lists which packets were picked for review and which weren't.
   - Yellow lists packets that were already loaded, which were skipped.
   - Red names any file the app can't read.
   - **Packets loaded so far** shows everything, with a tick for the ones picked for review.

#### Results
Three tabs:
- **Live reviews:** numbers from the reviews people submit here. Empty until a reviewer submits.
  - **Disagreements waiting for a referee:** left out of every number until a referee settles them.
  - **How much the AI caught, by reason code:** of the problems reviewers found, how many the AI
    also flagged. Shown like *83% (likely 52–98%)*: the best estimate and the range the true value
    probably falls in. The range narrows as more reviews come in.
  - **How often AI flags were right, by reason code:** of the AI's flags, how many were real problems.
  - Further down: problems the AI missed overall, problems it doesn't look for, whether the AI
    swayed reviewers, how reviewers reacted to the AI explanations, and problems no reason code covers.
- **Test set results:** how the AI did on a made-up set of packets with problems planted on
  purpose, so the right answers are known. The table counts what it caught, missed, flagged by
  mistake (false alarms) and correctly left alone.
- **Review log:** one row per review: who reviewed which packet and when, what the AI flagged and
  what was decided. **Technical details** under it shows the exact versions that ran.

#### Reason codes
1. **Edit a reason code.** Pick it from **Reason code**, then edit its title, what the problem is,
   what happens to the filing, its comment wording, status or sources. A box underneath tells you
   the effect **before** you save:
   - **Blue, "Small wording fix":** all results keep counting.
   - **Yellow, "Meaning change":** counting restarts for that code, and for the overall share of
     problems the AI missed.
   - **Red, "too big to make here":** ask a developer.
2. **Save.** Fill in **Reason for the change (required)** and press **:material/save: Save changes**.
   A green line confirms the new version of the list.
3. **Add a reason code.** Use the form under **Add a reason code**. A new code is checked by
   reviewers only (the AI can't flag it yet) and needs a source and a reason. Press
   **Add reason code**.
4. **Check the bottom of the page.** **Change history** lists every saved change. **Problems
   reviewers found that no reason code covers** lists reviewers' notes, which are the place to look
   for new codes.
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
    welcome = (
        f"**Why Courtside Assist: {common.TAGLINE}**\n{common.VALUE_POINTS}\n\n**Your role**\n\n{intro}"
        f"\n\n**Key terms**\n{common.KEY_TERMS}\n\n**Ground rules for everyone**\n{GROUND_RULES}"
    )
    return [("Welcome", welcome), *steps]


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
        st.markdown(f"**Why Courtside Assist: {common.TAGLINE}**")
        st.markdown(common.VALUE_POINTS)
    with st.expander("Key terms", icon=":material/help:"):
        st.markdown(common.KEY_TERMS)
    with st.container(border=True):
        st.markdown("**Ground rules for everyone**")
        st.markdown(GROUND_RULES)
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


if st.session_state.get("walkthrough"):
    show_walkthrough()
else:
    show_reference()
