"""Local metric viewer. Only known synthetic snapshots reach the scoring entry point."""

import json
from uuid import uuid4

import streamlit as st

from codal_rag.benchmark.integration import (
    Selection,
    CODAL,
    THESIS,
    SHARED,
    SUPPLIED,
    DERIVED,
    CONTEXT,
    POOLS,
)
from codal_rag.experiments.preview import preview
from codal_rag.experiments.report import metric_csv, rescore
from codal_rag.evaluation.standard import catalog, policy
from ..components import data_table
from .benchmarks import NAMES, TRACKS

DEMO = {
    "CodalBench": (Selection(CODAL, THESIS, "development"), ["B2", "P2", "A1", "E3"]),
    **{
        f"FinanceBench · {pool}": (
            Selection("financebench", SHARED, "OPEN_SOURCE", pool),
            ["B2", "P2", "A1", "E3"],
        )
        for pool in POOLS
    },
    "FinLFQA · supplied": (Selection("finlfqa", SUPPLIED, "validation"), [CONTEXT]),
    "FinLFQA · derived": (Selection("finlfqa", DERIVED, "validation"), ["B2", "B3"]),
}


def render(cfg):
    st.info(
        "این بخش فقط برای نمونه‌های مصنوعی است. امتیازها عملکرد واقعی مدل‌ها را نشان نمی‌دهند."
    )
    folder = cfg.path("benchmark-previews")
    choices = st.columns([2, 1])
    demo = choices[0].selectbox("نمونهٔ محلی", list(DEMO), key="metric_demo")
    if choices[1].button("ساخت اجرای مصنوعی", key="metric_create"):
        selection, methods = DEMO[demo]
        path = folder / (selection.dataset + "-" + uuid4().hex)
        preview(selection, methods, path)
        st.session_state["metric_run"] = path.name
    paths = {
        p.name: p
        for p in sorted(folder.glob("*"))
        if p.is_dir()
        and not p.is_symlink()
        and (p / "run.json").is_file()
        and not (p / "run.json").is_symlink()
    }
    if not paths:
        st.caption(
            "ابتدا یک اجرای مصنوعی بسازید یا خروجی benchmark preview را در پوشهٔ benchmark-previews قرار دهید."
        )
        return
    selected = st.selectbox("اجرای ذخیره‌شده", list(paths), key="metric_run")
    root = paths[selected]
    from codal_rag.experiments.observations import fixture_info

    view, methods, repeats = fixture_info(root)
    s = view.selection
    st.subheader(f"{NAMES[s.dataset]} · {TRACKS[s.track]}")
    st.caption(f"{s.track} · {s.split} · {s.corpus} · {view.revision}")
    left, right = st.columns(2)
    method = left.selectbox("روش", methods, key="metric_method")
    rep = right.selectbox("شمارهٔ تکرار از صفر", range(repeats), key="metric_repeat")
    defaults = [
        "exact_match",
        "normalized_exact_match",
        "token_f1",
        "rougeL",
        "amount_match",
        "sentence_cosine",
    ]
    if s.track == SUPPLIED:
        defaults += ["rougeLsum", "fl.rougeL_stemmed", "fl.evidence_f1", "fl.bertscore"]
    else:
        unit = "passage" if s.track == DERIVED else "document"
        defaults += [
            unit + ".recall@5",
            unit + ".precision@5",
            unit + ".mrr",
            unit + ".ndcg@5",
        ]
        if s.track == SHARED:
            defaults += ["span.recall@5", "fb.correct"]
    metrics = st.multiselect(
        "معیارهای ارزیابی",
        list(catalog(policy())),
        default=defaults,
        key="metric_names_" + s.track,
    )
    if not metrics:
        st.warning("یک یا چند معیار را انتخاب کنید.")
        return
    report = rescore(root, selected=metrics, method=method, repeat=rep)
    summary = report["by_repeat"][method][str(rep)]
    counts = summary["observations"]
    cells = st.columns(4)
    for c, label, n in zip(
        cells,
        ("پرسش‌ها", "بدون پیش‌بینی", "اجرای ناموفق", "بدون تولید پاسخ"),
        (
            len(report["rows"]),
            counts.get("missing", 0),
            counts.get("failed", 0),
            counts.get("not_generated", 0),
        ),
    ):
        c.metric(label, n)
    st.caption(
        "پوشش، نسبت تعداد امتیازهای معتبر به کل پرسش‌هاست. صفر یک امتیاز معتبر است. موارد فاقد داده و خارج از دامنه وارد میانگین نمی‌شوند."
    )
    st.markdown("#### نتایج تجمیعی و پوشش")
    data_table(
        [dict(metric=k, **v) for k, v in summary["metrics"].items()], "metric_summary"
    )
    st.markdown("#### نتیجهٔ هر پرسش")
    data_table(
        [
            dict(
                id=r["id"],
                prediction=r["observation"],
                metric=k,
                state=r["states"][k],
                value=v,
                reason=r["reasons"].get(k),
            )
            for r in report["rows"]
            for k, v in r["metrics"].items()
        ],
        "metric_detail",
    )
    with st.expander("تعریف معیارهای رسمی، اقتباسی، زبانی و پژوهشی"):
        st.caption(
            "تعریف رسمی یک معیار به معنی تأیید رسمی نتایج نیست. شباهت متنی به تنهایی درستی مالی را ثابت نمی‌کند."
        )
        data_table(
            [dict(metric=k, **m) for k, m in report["definitions"].items()],
            "metric_definitions",
        )
        st.json(report["configuration"], expanded=False)
    left, right = st.columns(2)
    left.download_button(
        "دریافت JSON",
        json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2).encode(),
        "synthetic-metrics.json",
        "application/json",
        key="metrics_json",
    )
    right.download_button(
        "دریافت CSV",
        metric_csv(report),
        "synthetic-metrics.csv",
        "text/csv",
        key="metrics_csv",
    )
