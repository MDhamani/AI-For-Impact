"""Login page: pick a name and a role. Demo only; identity is self-declared (ADR 0013)."""

import streamlit as st

from courtside.app import common

# what each role does, shown under the role picker so a newcomer can choose
ROLE_HELP = {
    "reviewer": "Check packets yourself, then compare with the AI.",
    "adjudicator": "Settle reviewer–AI disagreements, blind.",
    "admin": "Load packets, see results, manage reason codes.",
}

# hero on the left, sign-in on the right; Streamlit stacks them on a phone
pitch, form = st.columns([1.25, 1], gap="large", vertical_alignment="center")
with pitch:
    st.image(common.themed_asset("logo"), width=260)
    st.title(common.TAGLINE)
    st.markdown(common.AUDIENCE)
    common.show_value()

with form:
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
            st.markdown(ROLE_HELP[role])
            if st.button("Log in", type="primary", icon=":material/login:", width="stretch"):
                cleaned = common.clean_name(name)
                if not cleaned:
                    st.error("Enter a name to log in.")
                else:
                    st.session_state.clear()
                    st.session_state["user"] = {"name": cleaned, "role": role}
                    st.session_state["just_logged_in"] = True
                    st.rerun()
    st.markdown("Demo: no passwords, and every packet is made up.")
    with st.expander("Key terms", icon=":material/help:"):
        st.markdown(common.KEY_TERMS)
