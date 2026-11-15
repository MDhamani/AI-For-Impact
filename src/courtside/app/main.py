"""Courtside Assist dashboard entry point.

    uv run streamlit run src/courtside/app/main.py

One app, role-based pages (ADR 0013). Pages a role can't use are not in the menu, and each
page also checks the role itself in case it is reached directly.
"""

import streamlit as st

from courtside.app import common

# working pages per role; the first one is where the user lands after login
ROLE_PAGES = {
    "reviewer": ["review"],
    "adjudicator": ["adjudication"],
    "admin": ["intake", "metrics", "taxonomy"],
}


def view(name: str, title: str, default: bool = False) -> st.Page:
    return st.Page(f"views/{name}.py", title=title, url_path=name, default=default)


st.set_page_config(page_title="Courtside Assist", layout="wide")
user = common.current_user()
if user:
    names = ROLE_PAGES[user["role"]]
    pages = [view(n, n.title(), default=(i == 0)) for i, n in enumerate(names)]
    pages.append(view("login", "Account"))
else:
    pages = [view("login", "Login", default=True)]
st.navigation(pages).run()
