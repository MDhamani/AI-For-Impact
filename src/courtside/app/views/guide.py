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

common.page_header("guide", "Guide", "How to use Courtside Assist, screen by screen.")

GROUND_RULES = """
- **The AI never rejects a filing.** It raises flags; a person decides every outcome.
- **Completeness, not substance.** Codes ask whether something is present, missing or consistent
  across documents. Nobody codes whether the terms are fair.
- **Every code cites its source.** You'll see the rule, guideline, statute or form under each code.
- **Everything is logged:** who reviewed, which model version ran, what was flagged and decided.
- **Demo only.** Every packet is synthetic, and your login is self-declared.
"""

REVIEWER = """
Your job: decide which codes apply to a packet **before** you see what the AI flagged, then
respond to the flags you didn't expect.

#### 1. Pick a packet
On **Review**, choose a packet from **Sampled packets to review**. A yellow banner warns that a
started review can't be cancelled. Tick **I understand this review must be completed and
locked**, then press **:material/play_arrow: Start blind review**.

#### 2. Read the packet
The page switches to **Blind pass: packet demo-…**. Under a blue note saying the AI's flags are
hidden, you'll see a summary table (filing dates, support, service, representation), then each
document as a numbered section (**1. Petition**, **2. …**). Click a section to open it.

#### 3. Tick the codes that apply
Below the packet is the checklist, grouped by tier. Each code shows its title, what the defect
looks like, and its sources. Tick every one that applies.
- Ticks are saved only when you lock. If you leave the page before locking, they're lost.
- Found a problem that fits no code? Tick **A defect here doesn't fit any code** and describe it
  in **Comment (optional)**.

#### 4. Lock
Tick **I understand the lock is permanent**, then press **:material/lock: Lock blind pass**.
Your locked answers are what the study measures, so don't try to guess the AI.

#### 5. Respond to the reveal
A green banner confirms the lock. Each card below is one AI flag on a code **you left unticked**.
A card shows:
- the code title, and where the AI looked (document / field)
- the AI's evidence
- for D7 only, an **AI note** such as *typo*, with a reason. It explains the flag; it never changes it.

Press **Accept flag (this code applies)** or **Dismiss flag (this code doesn't apply)**. The card
then shows **Your decision: accepted** or **dismissed**, and you can still switch. No cards means
the AI agreed with you.

#### 6. (Optional) change your own answer
Open **Change one of your own answers (optional)**, pick the code, choose present or absent,
and press **Save answer change**. This is allowed, but it is recorded separately from your blind
answer: it shows how much the AI's flags sway reviewers.

#### 7. Finalize
**:material/task_alt: Finalize review** stays grey until every card has a decision; a yellow line
counts the ones left. After finalizing you'll see your final codes, each marked *your answer* or
*AI flag you accepted*, with a comment template for each. Hover a template and click the copy
icon to copy it. Press **Review another packet** to continue.

Past work is under **Finished reviews** at the bottom of the page. If you close the tab mid-review,
the app reopens where you left off (except unlocked ticks).
"""

ADJUDICATOR = """
Your job: settle disagreements between a reviewer and the AI **without knowing which answer is
which**.

#### 1. See what's waiting
On **Adjudication**, only packets with a disagreement appear. Packets you reviewed yourself are
never shown, so nobody grades their own work. *Nothing is waiting for you* means you're done.

#### 2. Pick the item
Choose a **Packet**, then a **Code**. Each disputed code on that packet is its own item.

#### 3. Compare A and B
The top shows the code's definition and sources, then the question *Does D… apply to this packet?*
Two boxes, **Answer A** and **Answer B**, each say *present* or *absent*. One is the reviewer's,
one is the AI's. The order is random, and stays the same if you come back.

#### 4. Check the packet
Scroll down for the packet itself, with the same summary table and numbered document sections
the reviewer saw.

#### 5. Record your choice
Under **Which answer is right?** choose **A** or **B**, then press
**:material/how_to_vote: Record my choice**. The item leaves your list.
"""

ADMIN = """
Your job: bring packets in, read the numbers, and keep the taxonomy current. You have three
pages: **Intake**, **Metrics** and **Taxonomy**.

#### Intake: bring packets in
1. **Check the AI status line at the top.**
   - A blue *LLM: not configured* box means D7 flags will arrive without an AI note. Nothing else
     changes.
   - A grey line naming the model means the note is on.
2. **Set the Sampling rate.** It's the share of incoming packets sent to audit, drawn at random on
   arrival, before the AI runs. *0.50* is about half; use *1.00* in a demo so every packet can be
   reviewed.
3. **Repeating a demo exactly?** Open **Advanced (reproducible demo)** and tick **Use a fixed
   seed**. Leave it off for real runs.
4. **Load packets.** Drag JSON files into **Packet JSON files** and press
   **:material/upload_file: Load uploaded files**, or press **:material/folder_open: Load demo
   samples**.
5. **Read the result.**
   - A green box lists which packets were sampled for audit and which weren't.
   - Yellow lists packets already stored, which were skipped.
   - Red names any file that isn't a valid packet.
   - **Stored packets** shows everything loaded, with a tick for sampled.

#### Metrics: read the numbers
Three tabs:
- **Phase B (reviews):** live results from the reviews. Starts empty until a review is locked.
  - **Pending adjudications:** disagreements nobody has settled yet. They're left out of every
    number until settled.
  - **Recall by code:** how much of what reviewers found the AI also flagged (*caught* vs
    *missed*). Shown as *0.83 (0.52 to 0.98)*, a rate with its 95% confidence interval.
  - **Precision by code:** how often an AI flag was right.
  - **Field miss rate, Not checked by AI, Automation bias, AI note labels (D7), Comment box:**
    where the AI missed, where it couldn't check, how often reviewers changed answers after the
    reveal, and what reviewers wrote.
- **Phase A (benchmark):** recall on the synthetic benchmark. Empty until the benchmark is run.
- **Accountability log:** one row per review, covering who reviewed, which model version, what
  was flagged and what was decided.

#### Taxonomy: keep the codes current
1. **Edit a code.** Pick it from **Code**, then edit the title, defect, outcome, comment template,
   status or sources. A box underneath tells you the impact **before** you save:
   - **Blue, patch:** wording only. The study continues.
   - **Yellow, minor:** a definition changed. That code's count, and the overall miss rate, restart.
   - **Red, major:** not allowed here. Ask a developer.
2. **Save.** Fill **Reason for the change (required)** and press **:material/save: Save changes**.
   A green line confirms the new version number.
3. **Add a code.** Use the form under **Add a code**. New codes are reviewer-only (the AI never
   raises them) and need a source and a reason. Press **Add code**.
4. **Watch the bottom of the page.** **Edit log** lists every change. **Reviews that say a
   defect doesn't fit a code** shows where reviewers hit a gap, so it's the place to look for
   new codes.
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
    welcome = f"{intro}\n\n**Ground rules for everyone**\n{GROUND_RULES}"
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
        st.markdown("**Ground rules for everyone**")
        st.markdown(GROUND_RULES)
    with st.container(horizontal=True, vertical_alignment="bottom"):
        # your own role first; the others are readable too, since none of this is secret
        role = st.segmented_control(
            "Guide for",
            list(GUIDES),
            default=user["role"],
            format_func=common.ROLE_LABELS.get,
            key="guide-role",
        )
        st.space("stretch")
        if st.button("Replay walkthrough", icon=":material/replay:"):
            st.session_state["walkthrough"] = True
            st.session_state["walkthrough-step"] = 0
            st.rerun()
    st.markdown(GUIDES[role or user["role"]])


if st.session_state.get("walkthrough"):
    show_walkthrough()
else:
    show_reference()
