"""Courtside Assist dashboard entry point.

    uv run streamlit run src/courtside/app/main.py

One app, role-based pages (ADR 0013). Pages a role can't use are not in the menu, and each
page also checks the role itself in case it is reached directly.
"""

import sqlite3
import sys
from pathlib import Path

import streamlit as st

# Streamlit Community Cloud installs the dependencies but not always this package (src layout),
# so fall back to importing it from <repo>/src
try:
    import courtside  # noqa: F401
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from courtside.app import common  # noqa: E402

# working pages per role; the first one is where the user lands after login
ROLE_PAGES = {
    "reviewer": ["review"],
    "adjudicator": ["adjudication"],
    "admin": ["intake", "metrics", "taxonomy"],
}


def view(name: str, title: str, default: bool = False) -> st.Page:
    return st.Page(
        f"views/{name}.py", title=title, icon=common.PAGE_ICONS[name], url_path=name, default=default
    )


st.set_page_config(
    page_title="Courtside Assist", page_icon=str(common.ASSETS_DIR / "icon-light.svg"), layout="wide"
)
# the sidebar is navy in both modes, so its wordmark is always white; the corner icon (shown
# when the sidebar is collapsed) follows the theme, and gives users a landmark to click back to
st.logo(
    str(common.ASSETS_DIR / "logo-sidebar.svg"),
    icon_image=common.themed_asset("icon"),
    size="large",
)
user = common.current_user()
if user:
    names = ROLE_PAGES[user["role"]]
    pages = [view(n, common.PAGE_TITLES[n], default=(i == 0)) for i, n in enumerate(names)]
    pages.append(view("guide", common.PAGE_TITLES["guide"]))
    pages.append(view("login", common.PAGE_TITLES["login"]))
else:
    pages = [view("login", "Login", default=True)]
nav = st.navigation(pages)
if user:
    # the guide's Finish/Skip sends people here
    st.session_state["home"] = names[0]
# right after login: first time for this name + role opens the walkthrough, otherwise
# land on the role's working page instead of staying on Account
if st.session_state.pop("just_logged_in", False):
    try:
        with common.open_store() as store:
            first_time = not store.has_seen_guide(user["name"], user["role"])
    except sqlite3.Error:
        # the walkthrough is a nicety; a store problem shouldn't block login
        first_time = False
    if first_time:
        st.session_state["walkthrough"] = True
        st.session_state["walkthrough-step"] = 0
        st.switch_page("views/guide.py")
    st.switch_page(pages[0])
# leaving the walkthrough for another page counts as skipping it, so the Guide page
# shows the reference next time instead of resuming the tour
if user and st.session_state.get("walkthrough") and nav.url_path != "guide":
    st.session_state.pop("walkthrough", None)
    st.session_state.pop("walkthrough-step", None)
    try:
        with common.open_store() as store:
            store.mark_guide_seen(user["name"], user["role"])
    except sqlite3.Error:
        pass

with st.sidebar:
    if user:
        st.markdown(f":material/account_circle: **{user['name']}**")
        st.badge(common.ROLE_LABELS[user["role"]], color="primary")
    # always say what data this is; a production tool states its environment
    st.badge("Demo: all packets are made up", icon=":material/science:", color="blue")
    # Streamlit only shows the collapse button on hover, so say where it is
    st.caption(":material/keyboard_double_arrow_left: Hide this menu with « at its top right.")
nav.run()
