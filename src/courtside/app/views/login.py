"""Login page: pick a name and a role. Demo only; identity is self-declared (ADR 0013)."""

import streamlit as st

from courtside.app import common

# what each role does, shown under the role picker so a newcomer can choose
ROLE_HELP = {
    "reviewer": "Check packets yourself first, then compare your answers with the AI's.",
    "adjudicator": "Settle disagreements between a reviewer and the AI, without knowing which is which.",
    "admin": "Load packets, see how well the AI is doing, and manage the reason codes.",
}

# a narrow centered column, so the form doesn't stretch across a wide screen
_, center, _ = st.columns([1, 1.4, 1])
with center:
    st.image(common.themed_asset("logo"), width=320)
    st.markdown(
        "**Courtside Assist checks an AI that screens divorce paperwork.** People review each "
        "packet on their own first, then compare their answers with the AI's. That shows what the "
        "AI catches and what it misses. The AI never rejects a filing; a person decides."
    )

    user = common.current_user()
    with st.container(border=True):
        if user:
            st.success(f"Logged in as {user['name']} ({common.ROLE_LABELS[user['role']]}).")
            if st.button("Log out", icon=":material/logout:"):
                # wipe everything, not just the user: page state like a just-finalized review
                # must not carry over to whoever logs in next on this browser tab
                st.session_state.clear()
                st.rerun()
        else:
            st.subheader("Sign in")
            name = st.text_input("Name", placeholder="Any name, e.g. Alex")
            role = st.selectbox("Role", common.ROLES, format_func=common.ROLE_LABELS.get)
            st.caption(ROLE_HELP[role])
            if st.button("Log in", type="primary", icon=":material/login:", width="stretch"):
                cleaned = common.clean_name(name)
                if not cleaned:
                    st.error("Enter a name to log in.")
                else:
                    st.session_state.clear()
                    st.session_state["user"] = {"name": cleaned, "role": role}
                    st.session_state["just_logged_in"] = True
                    st.rerun()
    st.caption(
        "This is a demo: there are no passwords, and you can pick any name and role. Every packet "
        "is made up; no real court cases are used."
    )
    with st.expander("Key terms", icon=":material/help:"):
        st.markdown(common.KEY_TERMS)
