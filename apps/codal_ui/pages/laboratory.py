"""Registry-driven batch management, dashboard and source drill-down."""

from dataclasses import asdict
import json
from uuid import uuid4

import streamlit as st
from codal_rag.documents.ingestion import Archive
from codal_rag.experiments.manager import execute, read_record, DIAGNOSTICS, make_client
from codal_rag.experiments.registry import PRIMARY, REGISTRY, Settings, PROFILES
from codal_rag.experiments.report import evaluate, export
from codal_rag.storage.json_io import load_json
from ..components import intro


def settings(cfg):
    default = Settings()
    form = asdict(default)
    form["embedding"] = st.selectbox("مدل بردارسازی", list(PROFILES))
    form["generator"] = st.text_input("مدل مولد", cfg.llm.model or default.generator)
    left, right = st.columns(2)
    for k, label in (
        ("generator_revision", "نسخهٔ مولد"),
        ("embedding_revision", "نسخهٔ بردارساز"),
        ("reranker", "بازرتبه‌بند"),
        ("reranker_revision", "نسخهٔ بازرتبه‌بند"),
        ("judge", "مدل داور"),
        ("judge_revision", "نسخهٔ داور"),
        ("verifier", "مدل اعتبارسنج"),
        ("verifier_revision", "نسخهٔ اعتبارسنج"),
    ):
        form[k] = left.text_input(label, form[k])
    for k, label in (
        ("top_k", "تعداد قطعه"),
        ("evidence_tokens", "سقف توکن شواهد"),
        ("input_tokens", "سقف ورودی"),
        ("repeats", "تکرار"),
        ("seed", "بذر تصادفی"),
        ("retries", "تلاش مجدد"),
    ):
        form[k] = right.number_input(label, min_value=0, value=form[k])
    with st.expander("تنظیمات تکمیلی و بودجه"):
        extra = {
            k: v
            for k, v in form.items()
            if v == asdict(default)[k]
            and k
            not in (
                "embedding",
                "generator",
                "embedding_revision",
                "generator_revision",
                "reranker",
                "reranker_revision",
                "judge",
                "judge_revision",
                "verifier",
                "verifier_revision",
                "top_k",
                "evidence_tokens",
                "input_tokens",
                "repeats",
                "seed",
                "retries",
                "smoke",
                "trust_reviewed_reranker_code",
            )
        }
        values = json.loads(
            st.text_area("پارامترهای JSON", json.dumps(extra, indent=2), height=260)
        )
        if not isinstance(values, dict) or set(values) - set(extra):
            raise ValueError("Invalid advanced configuration")
        form.update(values)
    return Settings(**form)


def inspect(root, run, data, archive):
    task = st.selectbox("روش، تکرار و پرسش", sorted(run["tasks"]))
    record = read_record(root, run["tasks"][task])
    q = next(q for q in data["questions"] if q["question_id"] == record["question_id"])
    st.text(q["question_text"])
    if record.get("skipped"):
        st.info("این نمونه شاهد مرجع ندارد.")
        return
    response = record["response"]
    st.caption(response["status"] + " · " + record.get("stop", ""))
    st.text(response["answer"])
    docs = {d["metadata"]["document_id"]: d for d in data["documents"]}
    claims = response["claims"]
    if claims:
        pick = st.selectbox(
            "گزاره برای ردیابی",
            range(len(claims)),
            format_func=lambda i: claims[i]["claim_text"],
        )
        c = claims[pick]
        st.json({k: v for k, v in c.items() if k != "source_locations"})
        for h in record["context"]:
            chunk = h["chunk"]
            if chunk["chunk_id"] not in c["evidence_ids"]:
                continue
            doc = docs[chunk["document_id"]]
            meta = doc["metadata"]
            st.subheader(meta["company"] + " · " + meta["financial_year"])
            st.code(chunk["text"], language=None)
            blocks = {b["block_id"]: b for b in doc["blocks"]}
            for s in chunk["source_spans"]:
                b = blocks[s["block_id"]]
                if not s.get("row_id"):
                    st.caption(
                        " / ".join(b["heading_path"])
                        + " · صفحه "
                        + str(b["page_number"] or "نامشخص")
                    )
            with st.expander("مختصات بلوک، ردیف و ستون"):
                st.json(chunk["source_spans"])
            if st.checkbox("بارگیری اصل سند", key="original_" + chunk["chunk_id"]):
                source = archive.original(meta["source_hash"])
                st.download_button(
                    "دریافت فایل گزارش",
                    source,
                    "report.pdf" if source.startswith(b"%PDF") else "report.md",
                    key="file_" + chunk["chunk_id"],
                )
    with st.expander("بازرس EGAR و بودجهٔ هر دور"):
        st.json(record.get("iterations", []))
    with st.expander("رتبه‌ها، مسیریابی و زمان‌ها"):
        st.json({k: record.get(k) for k in ("retrieval", "ranking", "operational")})


def dashboard(root, run, data, cfg):
    mode = st.selectbox("مبنای ارزیابی", ["deterministic", "human", "llm", "hybrid"])
    file = (
        st.file_uploader("داوری مستقل JSON", type="json")
        if mode in ("human", "hybrid")
        else None
    )
    if mode in ("llm", "hybrid"):
        st.warning(
            "در این مرحله فقط برای داوری، پاسخ و شاهد مرجع به مدل داور ارسال می‌شوند."
        )
    if st.button("محاسبه و ثبت گزارش", disabled=run["state"] != "complete"):
        plan = Settings(**run["spec"]["settings"])
        judge = (
            make_client(cfg, plan, plan.judge) if mode in ("llm", "hybrid") else None
        )
        report = evaluate(
            data,
            root,
            mode=mode,
            judge=judge,
            judgments=json.loads(file.getvalue()) if file else None,
        )
        export(report, root)
    choices = sorted(
        root.glob("evaluation-*/report.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not choices:
        st.info("هنوز ارزیابی ثبت نشده است.")
        return
    file = st.selectbox("گزارش ذخیره‌شده", choices, format_func=lambda p: p.parent.name)
    report = load_json(file)
    st.caption(" · ".join((report["status"], report["mode"], report["created"])))
    if report["diagnostic"]:
        st.warning("اجرای تشخیصی با دسترسی ویژه یا بدون بازیابی")
    if report["mode"] == "deterministic":
        st.warning(
            "تطابق قطعی عبارت و موقعیت، تقریب نرم‌افزاری است. صحت معنایی مستقل داوری نشده است."
        )
    a, b = st.columns(2)
    a.download_button("گزارش کامل JSON", file.read_bytes(), "report.json")
    b.download_button(
        "جدول CSV", file.with_name("results.csv").read_bytes(), "results.csv"
    )
    import pandas as pd

    means = pd.DataFrame(
        {
            m: {k: r["mean"] for k, r in rows.items()}
            for m, rows in report["overall"].items()
        }
    ).T
    for keys in (
        ["recall@5", "recall@10", "final_context_coverage"],
        ["grounded_claim_f1", "claim_f1"],
        ["latency_seconds"],
        ["estimated_cost"],
    ):
        valid = [k for k in keys if k in means and means[k].notna().any()]
        if valid:
            st.bar_chart(means[valid])
    st.subheader("نتایج جفتی و فاصلهٔ اطمینان")
    st.json(report["paired"], expanded=False)
    method = st.selectbox("جزئیات روش", list(report["overall"]))
    st.json(report["overall"][method], expanded=False)
    by = st.selectbox("تفکیک", ["industry", "type", "question_type", "company_id"])
    st.json(report["breakdown"][method][by], expanded=False)
    st.caption(
        "بازخوانی مستند گزاره‌ها در هر سطح استنباط با نام سطح و پسوند grounded_recall ثبت می‌شود."
    )
    with st.expander("خطاها و گزاره‌های بدون پشتیبانی"):
        st.json(
            [
                r
                for r in report["rows"]
                if r["method"] == method
                and (r["error"] or any(not c["grounded"] for c in r["claims"]))
            ]
        )


def laboratory(cfg):
    base = cfg.path("codalbench")
    datasets = sorted((base / "datasets").glob("*.json"))
    if not datasets:
        st.info("در کارگاه مرجع، یک نسخهٔ ثابت از مجموعه ثبت کنید.")
        return
    file = st.selectbox("نسخهٔ داده", datasets, format_func=lambda p: p.stem)
    data = load_json(file)
    st.caption(
        " · ".join((data["mode"], data["corpus_version"], data["dataset_hash"][:16]))
    )
    tab = st.radio(
        "حالت آزمایش",
        ["تعریف اجرا", "اجراهای ثبت‌شده", "کاوش شواهد", "داشبورد پژوهش"],
        horizontal=True,
    )
    runs = base / "runs"
    if tab == "تعریف اجرا":
        diagnostic = st.checkbox("مسیر تشخیصی مستقل شامل Oracle")
        options = list(DIAGNOSTICS) if diagnostic else list(REGISTRY)
        names = st.multiselect(
            "روش‌ها", options, default=list(DIAGNOSTICS) if diagnostic else ["B2", "P2"]
        )
        if not diagnostic:
            st.caption("ماتریس پایان‌نامه · " + " · ".join(PRIMARY))
        split = st.radio("بخش پرسش‌ها", ["development", "test"], horizontal=True)
        allowed = (
            st.checkbox("تنظیمات توسعه تثبیت شده و اجرای آزمون مجاز است")
            if split == "test"
            else False
        )
        plan = settings(cfg)
        st.info(
            "اجرای واقعی از مدل‌ها و ارائه‌دهندهٔ تنظیم‌شده استفاده می‌کند و ممکن است هزینه داشته باشد."
        )
        if st.button(
            "شروع آزمایش", disabled=not names or split == "test" and not allowed
        ):
            path = execute(
                data,
                cfg,
                plan,
                names,
                runs / uuid4().hex,
                split=split,
                allow_test=allowed,
                study=base / "study",
                diagnostic=diagnostic,
            )
            st.success("اجرا ثبت شد · " + path.name)
        return
    manifests = {p.parent: load_json(p) for p in runs.glob("*/run.json")}
    choices = [
        p
        for p, r in manifests.items()
        if r["spec"]["dataset_hash"] == data["dataset_hash"]
    ]
    if not choices:
        st.info("هنوز اجرایی برای این نسخه وجود ندارد.")
        return
    path = st.selectbox(
        "اجرا",
        choices,
        format_func=lambda p: (
            manifests[p]["started"]
            + " · "
            + manifests[p]["spec"]["settings"]["generator"]
            + " · "
            + p.name[:8]
        ),
    )
    run = manifests[path]
    spec = run["spec"]
    st.progress(len(run["tasks"]) / run["total"], text=run["state"])
    if tab == "اجراهای ثبت‌شده":
        st.json({k: v for k, v in run.items() if k != "tasks"}, expanded=False)
        if run["state"] != "complete":
            if st.button("درخواست توقف پس از پرسش جاری"):
                (path / "CANCEL").touch()
            if st.button("ادامهٔ اجرای متوقف‌شده"):
                (path / "CANCEL").unlink(missing_ok=True)
                execute(
                    data,
                    cfg,
                    Settings(**spec["settings"]),
                    spec["methods"],
                    path,
                    split=spec["split"],
                    allow_test=True,
                    study=base / "study",
                    resume=True,
                    user_scopes=spec.get("user_scopes"),
                    diagnostic=spec["diagnostic"],
                )
                st.rerun()
    elif tab == "کاوش شواهد" and run["tasks"]:
        archive = Archive(base / "archive")
        try:
            inspect(path, run, data, archive)
        finally:
            archive.db.close()
    elif tab == "داشبورد پژوهش":
        dashboard(path, run, data, cfg)


def render(cfg, research):
    intro(
        "آزمایشگاه پژوهش", "اجرای نسخه‌دار، بررسی شواهد و مقایسهٔ روش‌ها روی پرسش‌های مشترک"
    )
    try:
        workspace = st.radio(
            "محیط آزمایشگاه",
            ["codal", "benchmarks"],
            horizontal=True,
            format_func=lambda x: "مطالعهٔ کدال" if x == "codal" else "مجموعه‌های پژوهشی",
            key="lab_workspace",
        )
        if workspace == "benchmarks":
            from . import benchmarks

            benchmarks.render(cfg)
        else:
            laboratory(cfg)
    except (ValueError, TypeError, RuntimeError, ImportError, OSError) as exc:
        st.error(
            "عملیات کامل نشد. نسخهٔ داده، تنظیمات مدل و دسترسی به سرویس را بررسی کنید. "
            + type(exc).__name__
        )
