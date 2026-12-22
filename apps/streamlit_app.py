"""Launch from the checkout with python -m streamlit run apps/streamlit_app.py."""
import sys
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
    args = sys.argv[1:]
    if "--env-file" in args:
        from codal_rag.config import load_local_env, ConfigurationError

        if len(args) != 2 or args[0] != "--env-file":
            st.error("گزینه‌های راه‌اندازی معتبر نیستند.")
            return
        try:
            load_local_env(args[1])
        except ConfigurationError:
            st.error("پروندهٔ تنظیمات محلی معتبر نیست.")
            return
    if "--review-dir" in sys.argv or "--packet-hash" in sys.argv:
        # Process-scoped only. Never initialize app jobs, answering state or settings.
        if (st.get_option("server.address") not in {"127.0.0.1","::1","localhost"}
                or len(sys.argv)!=5 or sys.argv[1]!="--review-dir" or sys.argv[3]!="--packet-hash"):
            st.error("بازبینی فقط در اجرای خصوصی و محلی مجاز است.")
            return
        try:
            documents.review(sys.argv[2],sys.argv[4])
        except (ValueError,TypeError,KeyError,OSError,IndexError,AttributeError,RecursionError):
            st.error("بستهٔ بازبینی یا تاریخچهٔ آن معتبر نیست.")
        return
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
