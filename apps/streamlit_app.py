"""Launch from the checkout with python -m streamlit run apps/streamlit_app.py."""
import streamlit as st

from codal_ui import theme
from codal_ui.components import error_box
from codal_ui.configuration import config_for
from codal_ui.jobs import collect
from codal_ui.pages import assistant, comparison, documents, evaluation, settings, studio, laboratory
from codal_ui.safety import problem
from codal_ui.state import PAGES, initialize

RENDER = {"studio": studio.render, "laboratory": laboratory.render, "assistant": assistant.render, "comparison": comparison.render, "documents": documents.render,
          "evaluation": evaluation.render, "settings": settings.render}


def main():
    st.set_page_config(page_title="Codal Intelligence", page_icon="📑", layout="wide")
    state = st.session_state
    initialize(state)
    theme.apply(state.theme)
    with st.sidebar:
        theme.brand()
        page = st.radio("فضای کار", list(PAGES), format_func=PAGES.get, key="ci_navigation")
        st.divider()
        st.caption("نمای فعال · " + state.mode)
    research = state.mode == "پژوهشگر"
    try:
        cfg = config_for(state.profiles, state.overrides)
    except (ValueError, OSError) as exc:
        error_box(problem(exc), research)
        settings.render(None, research)
        return
    try:
        collect(state)
        RENDER[page](cfg, research)
    except (ValueError, OSError, TypeError, KeyError, AttributeError, IndexError, RecursionError, StopIteration) as exc:
        error_box(problem(exc, "page"), research)


if __name__ == "__main__":
    main()
