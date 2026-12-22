"""Read-only public catalogs and local synthetic checks in the research laboratory."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import streamlit as st

from codal_rag.benchmark.catalog import codal_snapshot, open_release, context_for
from codal_rag.benchmark.integration import (
    CODAL,
    CONTEXT,
    DATASETS,
    EGAR,
    FB,
    POOLS,
    PRIMARY,
    SUPPLIED,
    Selection,
    blocked_track,
    readiness,
    unavailable,
)
from codal_rag.experiments.manager import read_record
from codal_rag.experiments.preview import (
    fixture,
    configuration,
    context_preview,
    preview,
)
from codal_rag.storage.json_io import load_json
from ..components import metadata
from ..safety import public

NAMES = {
    "codalbench": "CodalBench",
    "financebench": "FinanceBench",
    "finlfqa": "FinLFQA",
}
TRACKS = {
    "codalbench.thesis": "پروتکل اصلی پایان‌نامه",
    "financebench.shared": "بازیابی در مجموعهٔ مشترک",
    "financebench.document-restricted": "با مجوز عمومی سند",
    "finlfqa.supplied-context": "متن همراه پرسش · مسیر رسمی",
    "finlfqa.derived-passages": "بازیابی سفارشی از بندها",
    "finlfqa.full-documents": "بازیابی از پروندهٔ کامل",
    "diagnostic.oracle": "Oracle · فقط تشخیصی",
}


def _selection():
    a, b = st.columns(2)
    name = a.selectbox(
        "مجموعهٔ داده", list(DATASETS), format_func=NAMES.get, key="bm_dataset"
    )
    dataset = DATASETS[name]
    track = b.selectbox(
        "مسیر آزمایش", dataset.tracks, format_func=TRACKS.get, key="bm_track_" + name
    )
    split = a.selectbox("بخش داده", dataset.splits, key="bm_split_" + name)
    pool = (
        b.selectbox("دامنهٔ اسناد", POOLS, key="bm_pool") if name == FB.name else "none"
    )
    return Selection(name, track, split, pool)


def _catalog(cfg, s):
    if s.dataset == CODAL:
        folder = cfg.path("codalbench", "datasets")
        choices = sorted(f for f in folder.glob("*.json") if not f.is_symlink())
        if not choices:
            st.info("در کارگاه مرجع یک نسخهٔ کدال ثبت کنید.")
            return
        path = st.selectbox(
            "نسخهٔ ثبت‌شده", choices, format_func=lambda p: p.stem, key="bm_snapshot"
        )
        return codal_snapshot(load_json(path), s.split)
    root = os.environ.get("CODAL_BENCHMARK_RUNTIME")
    if not root:
        st.info("پوشهٔ عمومی runtime را با CODAL_BENCHMARK_RUNTIME مشخص کنید.")
        return
    return open_release(Path(root), s)


def _sources(view, q):
    if q.context:
        for c in context_for(view, q.original_id)["companies"]:
            with st.expander(f"{c['ticker']} · {len(c['blocks'])} بند"):
                for block in c["blocks"]:
                    st.caption(f"#{block['paragraph_index']}")
                    st.text(block["text"] if not block["blank"] else "بند خالی")
        counts = context_preview(view, q.original_id)
        if not counts["tokens"]["fits"]:
            st.warning(
                "برآورد حجمی متن از بودجهٔ نمایشی بیشتر است. هیچ بندی حذف نشده است."
            )
        st.json(counts, expanded=False)
    elif view.documents:
        docs = {doc["metadata"]["document_id"]: doc for doc in view.documents}
        with st.expander("بررسی سند و ساختار متن"):
            selected = st.selectbox(
                "سند یا بند", list(docs), key="bm_document_" + view.selection.track
            )
            doc = docs[selected]
            st.json(public(doc["metadata"]), expanded=False)
            for block in doc["blocks"]:
                st.caption(
                    block["block_id"] + " · " + " / ".join(block["heading_path"])
                )
                st.text(block["text"])


def _result(s, name, qid, only):
    # No shared caches, persistent app state, uploaded data or provider credentials.
    with TemporaryDirectory() as tmp:
        path = preview(
            s, [name], Path(tmp) / "run", original_id=qid, retrieval_only=only
        )
        run = load_json(path / "run.json")
        (entry,) = run["tasks"].values()
        record = read_record(path, entry)
    if record["response"]["status"] == "system_failure":
        st.error("بررسی آزمایشی ناموفق بود.")
        return
    st.success("بررسی مصنوعی انجام شد. امتیازی محاسبه نشد.")
    st.caption(record["stop"])
    if record.get("retrieval"):
        with st.expander("مسیر بازیابی و جست‌وجوهای تکمیلی"):
            st.json(public(record["retrieval"]))
            st.json(public(record["iterations"]), expanded=False)
    for hit in record.get("context", []):
        c = hit["chunk"]
        with st.expander(f"{hit['rank']} · {c['document_id']}"):
            st.text(c["text"])
            st.json(public(c["source_spans"]), expanded=False)


def render(cfg):
    s = _selection()
    source = st.radio(
        "منبع داده",
        ["fixture", "registered"],
        horizontal=True,
        format_func=lambda x: "نمونهٔ مصنوعی" if x == "fixture" else "دادهٔ ثبت‌شده",
        key="bm_source",
    )
    if reason := blocked_track(s):
        st.warning(reason)
        return
    if s.split == "test" or (source == "registered" and s.split == "OPEN_SOURCE"):
        st.warning("دسترسی به پرسش‌های ارزیابی و اجرای آن‌ها تا دریافت مجوز بسته است.")
        return
    mock = source == "fixture"
    if mock:
        st.info(
            "نمونهٔ مصنوعی برای آزمون مسیر پردازش است. هیچ مدل واقعی یا امتیاز پژوهشی در کار نیست."
        )
    else:
        st.info("فقط بررسی دادهٔ مجاز توسعه. اجرای مدل واقعی و امتیازدهی غیرفعال است.")
    view = fixture(s) if mock else _catalog(cfg, s)
    if not view:
        return
    metadata(
        {
            "revision": view.revision,
            "questions": len(view.questions),
            "documents": len(view.documents),
        },
        {"revision": "نسخه", "questions": "پرسش", "documents": "سند یا بند"},
    )
    with st.expander("اعتبارسنجی و محدودیت‌ها"):
        st.json(public(readiness(view)))
    qid = st.selectbox(
        "شناسهٔ اصلی پرسش",
        [q.original_id for q in view.questions],
        key=f"bm_q_{source}_{s.track}_{s.split}",
    )
    q = view.question(qid)
    st.text(q.text)
    if s.track == SUPPLIED:
        name = CONTEXT
        only = False
        st.caption(
            "همهٔ بندها به ترتیب اصلی ارائه می‌شوند. بازیابی و EGAR در این مسیر کاربرد ندارند."
        )
    else:
        group = st.radio(
            "گروه روش",
            ["primary", "EGAR"],
            horizontal=True,
            format_func=lambda k: "روش‌های اصلی" if k == "primary" else "EGAR · اکتشافی",
            key="bm_group",
        )
        name = st.selectbox(
            "روش اصلی" if group == "primary" else "روش اکتشافی",
            PRIMARY if group == "primary" else EGAR,
            key="bm_method_" + group,
        )
        only = st.checkbox("فقط بازیابی اولیه", value=True, key="bm_only")
    _sources(view, q)
    reason = unavailable(view, name)
    if reason:
        st.warning(reason)
    else:
        with st.expander("پیش‌نمایش تنظیمات آزمایش"):
            st.json(public(configuration(view, [name], only)))
    if st.button(
        "بررسی نمونهٔ مصنوعی",
        type="primary",
        key="bm_preview",
        disabled=bool(reason or not mock),
    ):
        _result(s, name, qid, only)
