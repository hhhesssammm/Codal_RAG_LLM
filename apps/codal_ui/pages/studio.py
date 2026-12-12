"""Local CodalBench review workspace. No automatic provider calls."""

import json
import sqlite3

import streamlit as st
from codal_rag.benchmark.schema import (
    STATES,
    TASKS,
    LEVELS,
    template,
    validate_question,
)
from codal_rag.benchmark.store import Studio, draft
from codal_rag.documents.canonical import span
from codal_rag.documents.ingestion import Archive, ADAPTERS, FIELDS
from codal_rag.financial.taxonomy import TAXONOMY
from codal_rag.llm.client import LLMClient
from codal_rag.storage.json_io import save_json
from ..components import intro


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2)


def upload(archive):
    with st.expander("ثبت گزارش سالانه یا اصلاحیه"):
        file = st.file_uploader("فایل اصلی گزارش", type=["md", "pdf"])
        name = st.selectbox("مسیر تبدیل", list(ADAPTERS))
        meta = {}
        labels = [
            "شناسه سند",
            "نسخه سند",
            "شناسه شرکت",
            "نام شرکت",
            "نماد",
            "صنعت",
            "سال مالی",
            "دوره مالی",
            "تاریخ انتشار",
            "شناسه اطلاعیه",
            "نشانی اصلی",
        ]
        columns = st.columns(2)
        for i, (k, label) in enumerate(zip(FIELDS, labels)):
            meta[k] = columns[i % 2].text_input(label, key="annual_" + k).strip()
        meta["aliases"] = [
            x.strip()
            for x in st.text_input("نام‌های دیگر شرکت با جداکنندهٔ |").split("|")
            if x.strip()
        ]
        meta["split"] = st.radio("بخش پیکره", ["development", "test"], horizontal=True)
        old = st.text_input("نسخهٔ قبلی در صورت اصلاحیه")
        preview = st.checkbox("فقط پیش‌نمایش تبدیل و بررسی متن", value=True)
        if st.button("پردازش سند", disabled=file is None):
            if file.name.lower().endswith(".md") != (name == "markdown-v1"):
                st.error("مبدل و نوع فایل سازگار نیستند.")
                return
            try:
                doc = archive.register(
                    file.getvalue(),
                    meta,
                    ADAPTERS[name](),
                    supersedes=old or None,
                    preview=preview,
                )
            except Exception as exc:
                st.error(
                    "ثبت یا تبدیل ناموفق بود. اطلاعات، تکراری بودن و نصب مبدل را بررسی کنید. "
                    + type(exc).__name__
                )
                return
            if preview:
                st.code(doc["markdown"], language="markdown")
            else:
                st.success("نسخهٔ گزارش ثبت شد.")


def select_document(docs, archive):
    companies = sorted({d["metadata"]["company_id"] for d in docs.values()})
    a, b = st.columns(2)
    company = a.selectbox(
        "شرکت",
        companies,
        format_func=lambda key: next(
            d["metadata"]["company"]
            for d in docs.values()
            if d["metadata"]["company_id"] == key
        ),
    )
    key = b.selectbox(
        "سال و گزارش",
        [k for k, d in docs.items() if d["metadata"]["company_id"] == company],
        format_func=lambda k: docs[k]["metadata"]["financial_year"] + " · " + k,
    )
    doc = docs[key]
    with st.expander("گزارش اصلی و Markdown"):
        data = archive.original(doc["metadata"]["source_hash"])
        if data.startswith(b"%PDF"):
            st.download_button("دریافت گزارش اصلی", data, "report.pdf")
            if hasattr(st, "pdf") and st.checkbox("نمایش PDF"):
                try:
                    st.pdf(data)
                except (ImportError, RuntimeError):
                    st.info("نمایشگر PDF در این نصب موجود نیست.")
        else:
            st.code(data.decode("utf-8-sig"), language="markdown")
        st.code(doc["markdown"], language="markdown")
    return doc


def picker(doc):
    blocks = doc["blocks"]
    b = blocks[
        st.selectbox(
            "بخش شاهد",
            range(len(blocks)),
            format_func=lambda i: f"{i + 1} · " + blocks[i]["text"][:65],
        )
    ]
    st.caption(
        " / ".join(b["heading_path"]) + " · صفحه " + str(b["page_number"] or "نامشخص")
    )
    st.code(b["text"], language=None)
    if b["kind"] == "table":
        rows = {r["row_id"]: r for r in b["rows"] if r["cells"]}
        row = st.selectbox(
            "ردیف",
            list(rows),
            format_func=lambda r: (
                r + " · " + " | ".join(x["value"] for x in rows[r]["cells"])
            ),
        )
        cells = {c["column_id"]: c["value"] for c in rows[row]["cells"]}
        column = st.selectbox(
            "ستون",
            [None, *cells],
            format_func=lambda c: "تمام ردیف" if c is None else c + " · " + cells[c],
        )
        if column and not cells[column]:
            return None
        return span(doc, b, row_id=row, column_id=column)
    start, end = st.slider(
        "بازهٔ متن شاهد",
        0,
        len(b["text"]),
        (0, len(b["text"])),
        key="select_" + b["block_id"],
    )
    if not b["text"][start:end].strip():
        return None
    s = span(doc, b, start, end)
    st.text(s["text"])
    return s


def bench(db, docs, root, actor):
    items = db.latest()
    invalid = []
    for q in items:
        try:
            validate_question(q, docs)
        except (ValueError, TypeError, KeyError, AttributeError):
            invalid.append(q["question_id"])
    frozen = sum(q["annotation_status"] == "frozen" for q in items)
    for col, name, count in zip(
        st.columns(4),
        ["گزارش فعال", "پرسش", "ناقص", "قفل شده"],
        [len(docs), len(items), len(invalid), frozen],
    ):
        col.metric(name, count)
    st.progress(min(1.0, frozen / 260), text="پیشرفت نسبت به هدف ۲۶۰ پرسش")
    if invalid:
        st.warning("نمونه‌های ناقص · " + "، ".join(invalid))
    st.download_button("خروجی پیش‌نویس‌ها", dump(items), "annotations.json")
    file = st.file_uploader("ورود JSON به صورت پیش‌نویس", type="json")
    if st.button("ورود گروهی", disabled=not (file and actor)):
        obj = json.loads(file.getvalue())
        db.import_drafts(obj["questions"] if isinstance(obj, dict) else obj, actor)
        st.rerun()
    st.subheader("ثبت نسخهٔ ثابت")
    mode = st.radio("طرح پژوهش", ["custom", "proposal"], horizontal=True)
    if mode == "custom":
        st.caption(
            "نسخهٔ سفارشی می‌تواند شامل نمونه‌های موقت باشد. وضعیت بازبینی هر نمونه حفظ می‌شود."
        )
    name = st.text_input("نام نسخهٔ داده")
    corpus = st.text_input("نسخهٔ پیکره")
    if st.button("ثبت نسخه", disabled=not (items and name and corpus) or bool(invalid)):
        data = db.freeze(list(docs.values()), name, corpus, mode)
        save_json(data, root / "datasets" / (name + ".json"))
        st.success(data["dataset_hash"])
    versions = sorted((root / "datasets").glob("*.json"))
    if versions:
        file = st.selectbox("نسخه‌های ثابت", versions, format_func=lambda p: p.stem)
        st.download_button(
            "دریافت مجموعه همراه با شواهد خصوصی", file.read_bytes(), file.name
        )


def replace_editor(value):
    st.session_state["studio_pending"] = value
    st.session_state["revision_key"] = st.session_state.get("revision_key", 0) + 1
    st.rerun()


def editor(db, docs, doc, actor, cfg):
    items = {q["question_id"]: q for q in db.latest()}
    text = st.text_input("جست‌وجوی پرسش یا شناسه")
    stage = st.selectbox("فیلتر وضعیت", ["همه", *STATES])
    key = st.selectbox(
        "نمونه",
        [None]
        + [
            k
            for k, q in items.items()
            if text in k + q["question_text"]
            and (stage == "همه" or stage == q["annotation_status"])
        ],
        format_func=lambda k: "پرسش جدید" if k is None else k,
    )
    q = items.get(key) or dict(
        template(),
        **{k: doc["metadata"][k] for k in ("company_id", "industry", "split")},
    )
    if key:
        with st.expander("تاریخچه و اختلاف ارزیاب‌ها"):
            st.json(db.history(key))
    state = st.session_state
    identity = (key, q["annotation_version"])
    if state.get("studio_identity") != identity:
        state.studio_identity = identity
        state.pop("studio_pending", None)
        state.studio_json = dump(q)
    if "studio_pending" in state:
        state.studio_json = dump(state.pop("studio_pending"))
    left, right = st.columns(2)
    with left:
        st.subheader("انتخاب شاهد")
        s = picker(doc)
        st.caption("پیشنهاد مدل نیازمند ارسال متن گزارش به ارائه‌دهندهٔ تنظیم‌شده است.")
        if st.button("پیشنهاد پیش‌نویس توسط مدل", disabled=bool(key)):
            replace_editor(draft(LLMClient(cfg.llm), doc))
    with right:
        st.subheader("پرسش و پاسخ مرجع")
        try:
            row = json.loads(state.studio_json)
        except ValueError:
            row = q
        namespace = "edit_" + str(identity) + str(state.get("revision_key", 0))
        qid = st.text_input(
            "شناسه پرسش",
            value=row["question_id"],
            disabled=bool(key),
            key=namespace + "id",
        )
        prompt = st.text_area("پرسش مالی", row["question_text"], key=namespace + "q")
        task = st.selectbox(
            "نوع وظیفه",
            TASKS,
            index=TASKS.index(row["task_type"]) if row["task_type"] in TASKS else 0,
            key=namespace + "task",
        )
        kind = st.text_input("گونهٔ پرسش", row["question_type"], key=namespace + "kind")
        answerable = st.checkbox(
            "پاسخ‌پذیر", row["answerability"], key=namespace + "ans"
        )
        answer = st.text_area("پاسخ مرجع", row["reference_answer"], key=namespace + "a")
        origin = st.text_input(
            "منشأ پرسش", row["question_origin"], key=namespace + "origin"
        )
        synthetic = st.checkbox("نمونهٔ مصنوعی", row["synthetic"], key=namespace + "syn")
    st.subheader("گزاره‌های مستقل")
    st.caption(
        "هر مجموعهٔ جایگزین باید به‌تنهایی کافی باشد. برای شاهد مکمل، همان شمارهٔ مجموعه را انتخاب کنید."
    )
    claims = row["gold_claims"]
    cid = st.selectbox(
        "گزاره",
        list(range(len(claims) + 1)),
        format_func=lambda i: (
            "گزارهٔ تازه" if i == len(claims) else claims[i]["claim_text"]
        ),
    )
    current = claims[cid] if cid < len(claims) else {}
    prefix = namespace + str(cid)
    label = st.text_input(
        "متن گزاره", current.get("claim_text", ""), key=prefix + "text"
    )
    level = st.selectbox(
        "سطح استنباط",
        LEVELS,
        index=LEVELS.index(current.get("inference_level", "explicit")),
        key=prefix + "level",
    )
    concepts = st.multiselect(
        "مفهوم‌های مالی",
        list(TAXONOMY),
        default=[k for k in current.get("conceptual_labels", []) if k in TAXONOMY],
        format_func=lambda k: TAXONOMY[k]["fa"],
        key=prefix + "labels",
    )
    rationale = st.text_input(
        "دلیل مکمل بودن شواهد",
        current.get("complementarity", ""),
        key=prefix + "reason",
    )
    st.caption(
        "در قرارداد JSON برای هر گزارهٔ عددی، numeric، مرجع، واحد، دوره، عملوندها و financial_policy را مستقل ثبت کنید. برای تاریخ بدون مقدار مالی non_numeric_reason لازم است."
    )
    quantitative = st.checkbox(
        "گزارهٔ عددی",
        value=current.get("numeric", current.get("numerical_ground_truth") is not None),
        key=prefix + "numeric",
    )
    numeric = {}
    if quantitative:
        for field, title in (
            ("expected_calculation", "عملیات محاسبه"),
            ("numerical_ground_truth", "مقدار مرجع با علامت"),
            ("expected_units", "واحد مورد انتظار"),
            ("expected_financial_period", "دورهٔ مالی مرجع"),
        ):
            numeric[field] = st.text_input(
                title, str(current.get(field, "")), key=prefix + field
            )
        st.caption(
            "عملوندها را با شناسهٔ شاهد مرجع و سیاست تأییدشده وارد کنید. برای پیش‌نویس از وضعیت provisional استفاده کنید."
        )
        operands = st.text_area(
            "عملوندهای JSON", dump(current.get("operands", [])), key=prefix + "operands"
        )
        policy = st.text_area(
            "سیاست مالی JSON",
            dump(current.get("financial_policy", {})),
            key=prefix + "policy",
        )
    groups = current.get("evidence_sets", [])
    group = st.selectbox(
        "مجموعهٔ شاهد",
        range(len(groups) + 1),
        format_func=lambda i: f"مجموعهٔ {i + 1}" if i < len(groups) else "مجموعهٔ تازه",
    )

    def update(value):
        return dict(
            value,
            question_id=qid,
            question_text=prompt,
            task_type=task,
            question_type=kind,
            answerability=answerable,
            reference_answer=answer,
            question_origin=origin,
            synthetic=synthetic,
        )

    if st.button("افزودن شاهد انتخابی به گزاره", disabled=not label or s is None):
        if group == len(groups):
            groups.append([])
        if s not in groups[group]:
            groups[group].append(s)
        change = dict(
            current,
            claim_id=current.get("claim_id", f"C{cid + 1}"),
            claim_text=label,
            inference_level=level,
            conceptual_labels=concepts,
            evidence_sets=groups,
            complementarity=rationale,
        )
        change["numeric"] = quantitative
        if quantitative:
            try:
                change.update(
                    numeric,
                    operands=json.loads(operands),
                    financial_policy=json.loads(policy),
                )
            except ValueError:
                st.error("ساختار JSON عملوندها یا سیاست مالی معتبر نیست.")
                return
        else:
            for field in (
                "operands",
                "financial_policy",
                "expected_calculation",
                "expected_units",
                "expected_financial_period",
                "numerical_ground_truth",
            ):
                change.pop(field, None)
        if cid == len(claims):
            claims.append(change)
        else:
            claims[cid] = change
        replace_editor(update(row))
    st.caption(
        "برای ویرایش فرمول، مقدار، واحد، دوره، اختلاف‌ها یا حذف شاهد از قرارداد زیر استفاده کنید. فیلدهای فرم بالا بر JSON اولویت دارند."
    )
    body = st.text_area("قرارداد کامل نمونه", height=300, key="studio_json")
    notes = st.text_area(
        "یادداشت بازبینی و دلیل رفع اختلاف",
        row.get("review_notes", ""),
        key=namespace + "notes",
    )
    action = st.selectbox("ثبت مرحله", STATES)
    confirm = st.checkbox("به‌عنوان بازبین انسانی، سند و شواهد را شخصاً بررسی کردم.")
    if st.button("ذخیرهٔ نمونه", disabled=not actor):
        value = update(json.loads(body))
        value.update(annotation_version=q["annotation_version"], review_notes=notes)
        db.save(value, actor, action=action, docs=docs, human=confirm)
        state.revision_key = state.get("revision_key", 0) + 1
        state.pop("studio_identity", None)
        st.success(
            "نسخه ذخیره شد. برای ادامهٔ بررسی، شناسه را از فهرست نمونه‌ها انتخاب کنید."
        )


def render(cfg, research):
    intro(
        "کارگاه مرجع کدال",
        "ثبت گزارش، انتخاب شاهد و بازبینی مستقل پیش از انتشار نسخهٔ پژوهشی",
    )
    root = cfg.path("codalbench")
    archive = Archive(root / "archive")
    db = Studio(root / "studio.sqlite3")
    try:
        section = st.radio(
            "فعالیت", ["اسناد سالانه", "برچسب‌گذاری", "مدیریت بنچمارک"], horizontal=True
        )
        if section == "اسناد سالانه":
            upload(archive)
        else:
            actor = st.text_input("شناسهٔ کاربر یا بازبین").strip()
        docs = {doc["metadata"]["document_id"]: doc for doc in archive.current()}
        if section == "مدیریت بنچمارک":
            bench(db, docs, root, actor)
        elif docs:
            doc = select_document(docs, archive)
            if section == "برچسب‌گذاری":
                editor(db, docs, doc, actor, cfg)
        else:
            st.info("ابتدا یک گزارش سالانه ثبت کنید.")
    except (ValueError, KeyError, TypeError, RuntimeError, sqlite3.Error) as exc:
        st.error("ثبت انجام نشد. قرارداد داده و مرحلهٔ بازبینی را بررسی کنید.")
        if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError):
            st.text(str(exc)[:180])
    finally:
        db.db.close()
        archive.db.close()
