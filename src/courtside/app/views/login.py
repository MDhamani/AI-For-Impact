"""Login page: pick a name and a role. Demo only; identity is self-declared (ADR 0013)."""

import streamlit as st

from courtside.app import common

st.title("Courtside Assist")
st.caption("Demo login: your name and role are self-declared and prove nothing about who you are.")

user = common.current_user()
if user:
    st.success(f"Logged in as {user['name']} ({user['role']}).")
    if st.button("Log out"):
        del st.session_state["user"]
        st.rerun()
else:
    name = st.text_input("Name")
    role = st.selectbox("Role", common.ROLES)
    if st.button("Log in"):
        cleaned = common.clean_name(name)
        if not cleaned:
            st.error("Enter a name to log in.")
        else:
            st.session_state["user"] = {"name": cleaned, "role": role}
            st.rerun()
