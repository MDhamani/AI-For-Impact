"""Login page: pick a name and a role. Demo only; identity is self-declared (ADR 0013)."""

import streamlit as st

from courtside.app import common

# a narrow centered column, so the form doesn't stretch across a wide screen
_, center, _ = st.columns([1, 1.4, 1])
with center:
    st.image(common.themed_asset("logo"), width=320)
    st.markdown("**Review-first audits for decree-packet pre-scans.** Every flag is checked by a person.")

    user = common.current_user()
    with st.container(border=True):
        if user:
            st.success(f"Logged in as {user['name']} ({user['role']}).")
            if st.button("Log out", icon=":material/logout:"):
                # wipe everything, not just the user: page state like a just-finalized review
                # must not carry over to whoever logs in next on this browser tab
                st.session_state.clear()
                st.rerun()
        else:
            st.subheader("Sign in")
            name = st.text_input("Name")
            role = st.selectbox("Role", common.ROLES, format_func=common.ROLE_LABELS.get)
            if st.button("Log in", type="primary", icon=":material/login:", width="stretch"):
                cleaned = common.clean_name(name)
                if not cleaned:
                    st.error("Enter a name to log in.")
                else:
                    st.session_state.clear()
                    st.session_state["user"] = {"name": cleaned, "role": role}
                    st.session_state["just_logged_in"] = True
                    st.rerun()
    st.caption("Demo login: your name and role are self-declared and prove nothing about who you are.")
