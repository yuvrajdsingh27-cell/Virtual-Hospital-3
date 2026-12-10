"""Small navigation registry so pages can link to each other by a stable key."""
from __future__ import annotations

import streamlit as st

_KEY = "_pages"


def register(pages: dict) -> None:
    st.session_state[_KEY] = pages


def page(key: str):
    return st.session_state.get(_KEY, {}).get(key)


def go(key: str, **state) -> None:
    """Switch to a registered page, optionally passing values through session_state."""
    for k, v in state.items():
        st.session_state[k] = v
    target = page(key)
    if target is not None:
        st.switch_page(target)
    else:
        st.rerun()


def link(key: str, label: str, icon: str | None = None) -> None:
    target = page(key)
    if target is not None:
        st.page_link(target, label=label, icon=icon)


def require_user(*roles: str) -> dict:
    """Stop the page unless someone is signed in (and, if roles are given, has one of them)."""
    from core_auth import current_user

    user = current_user()
    if not user:
        st.warning("Please sign in to continue.")
        st.stop()
    if roles and user["role"] not in roles:
        st.error("You don't have access to this page.")
        st.stop()
    return user
