"""Private document-review mode of the existing Streamlit entry point."""

from base64 import b64encode
from html import escape
import json
from pathlib import Path

import streamlit as st
from codal_rag.benchmark.external.annotations import ISSUES, Review, parse, template
from .. import theme
from ..components import metadata

NAMES = {
    "geometry": "PDF Geometry",
    "pymupdf4llm": "PyMuPDF4LLM",
    "docling": "Docling Native",
}
STATE = {
    "pending": "در انتظار بررسی",
    "draft": "پیش‌نویس",
    "submitted": "منتظر بازبین دوم",
    "disputed": "نیازمند اصلاح",
    "reviewed": "بازبینی‌شده",
}
VIEWS = ("مقایسهٔ خروجی‌ها", "ساختار و موقعیت", "ثبت ارزیابی", "نسخه‌ها")
KINDS = {"heading": "عنوان", "paragraph": "متن", "table": "جدول"}
TYPES = {
    "table": "جدول‌محور",
    "complex": "چیدمان پیچیده",
    "text": "متن‌محور",
    "scanned": "اسکن",
}
ERROR_LABELS = dict(
    zip(
        ISSUES,
        (
            "راست‌به‌چپ",
            "نیم‌فاصله",
            "رقم‌ها",
            "علامت منفی",
            "سلول ادغام‌شده",
            "تکرار سرستون",
            "واحد",
            "تطابق دوره",
            "موقعیت صفحه",
            "عنوان",
            "ترتیب خواندن",
            "ارز",
            "مقیاس",
            "پانویس",
            "حذف محتوا",
            "محتوای اضافه",
            "سایر",
        ),
    )
)


def _html(markup):
    st.html(markup)


def _source(image, n):
    _html(
        f'<div class="qr-source"><div class="qr-label">صفحهٔ اصلی سند <bdi>PDF · {n}</bdi></div>'
        f'<img alt="PDF page {n}" src="data:image/png;base64,{b64encode(image).decode("ascii")}"></div>'
    )


def _output(doc):
    parts = []
    for b in doc["blocks"]:
        if b["kind"] == "table":
            rows = []
            for row in b["rows"]:
                if not row["cells"]:
                    continue
                tag = "th" if row.get("header_candidate") else "td"
                rows.append(
                    "<tr>"
                    + "".join(
                        f"<{tag}>{escape(c['value'])}</{tag}>" for c in row["cells"]
                    )
                    + "</tr>"
                )
            parts.append(
                '<div class="qr-scroll"><table>' + "".join(rows) + "</table></div>"
            )
        elif b["kind"] == "heading":
            parts.append(
                f"<strong>H{b['level']} · {escape(b['text'].lstrip('# '))}</strong>"
            )
        else:
            parts.append(f"<p>{escape(b['text'])}</p>")
    return "".join(parts)


def _compare(name, page, records):
    d = page["outputs"][name]
    record = records[name]
    if record["status"] != "converted":
        st.warning("خروجی قابل استفاده نیست. متن اصلی را بررسی کنید.")
        return
    line = (
        f"{d['tables']} جدول　·　{d['headings']} عنوان　·　"
        f"تطابق عددی <bdi>{d['numbers_found']} / {d['native_numbers']}</bdi>"
    )
    _html(
        f'<div class="qr-card"><div class="qr-stat">{line}</div>'
        f'<div class="qr-text" dir="ltr">{_output(record["document"])}</div></div>'
    )


def _inspect(page, records):
    name = st.selectbox(
        "مبدل", list(NAMES), format_func=NAMES.get, key="qr_inspect_engine"
    )
    if records[name]["status"] != "converted":
        st.warning("این مبدل برای صفحهٔ انتخاب‌شده خروجی ندارد.")
        return
    doc = records[name]["document"]
    blocks = doc["blocks"]
    available = [
        k
        for k in ("table", "heading", "paragraph")
        if any(b["kind"] == k for b in blocks)
    ]
    kind = st.radio(
        "نوع بخش", available, format_func=KINDS.get, horizontal=True, key="qr_kind"
    )
    choices = [i for i, b in enumerate(blocks) if b["kind"] == kind]
    idx = st.selectbox(
        "بخش سند",
        choices,
        format_func=lambda i: f"{i + 1} · {blocks[i]['text'][:48]}",
        key=f"qr_block_{page['slot']}_{name}_{kind}",
    )
    b = blocks[idx]
    if b["heading_path"]:
        st.text("  /  ".join(b["heading_path"]))
    _html(
        f'<div class="qr-card"><div class="qr-text" dir="ltr">{_output({"blocks": [b]})}</div></div>'
    )
    positions = b.get("source_lines", [])
    if kind == "table":
        rows = [r for r in b["rows"] if r["cells"]]
        row = st.selectbox(
            "سطر", range(len(rows)), format_func=lambda i: rows[i]["row_id"]
        )
        cells = rows[row]["cells"]
        col = st.selectbox(
            "ستون", range(len(cells)), format_func=lambda i: cells[i]["column_id"]
        )
        item = cells[col]
        positions = [
            p
            for p in positions
            if p["row_id"] == rows[row]["row_id"]
            and p["column_id"] == item["column_id"]
        ]
        if item["value"]:
            st.code(
                f"{item['value']}  ·  [{item['start']}, {item['end']})", language=None
            )
        else:
            st.caption("این خانه خالی است.")
    st.caption("شناسهٔ بخش و محدودهٔ سطرهای مارک‌داون")
    st.code(f"{b['block_id']}   ·   {b['markdown_lines']}", language=None)
    if positions:
        st.caption("مختصات صفحهٔ اصلی و بازه‌های نویسه در بخش")
        for p in positions:
            box = ", ".join(f"{n:.2f}" for n in p["bbox"])
            st.code(
                f"{p['origin']}  ·  [{p['start']}, {p['end']})  →  [{p['block_start']}, {p['block_end']})\nPDF {page['page_number']}  ·  ({box})",
                language=None,
                wrap_lines=True,
            )
    elif not b.get("source_lines"):
        st.caption("این خروجی فقط موقعیت صفحه و بخش را دارد.")
    with st.expander("نشانه‌های مالی و هشدارهای ساختاری"):
        st.json({k: b.get(k) for k in ("financial_cues", "review_flags")})
    with st.expander("متن خام مبدل"):
        st.code(doc["raw_pages"][0]["text"], language=None, wrap_lines=True)


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2)


def _entry(book, page, rows, who):
    slot = page["slot"]
    latest = rows[-1] if rows else None
    status = latest["status"] if latest else "pending"
    labels = latest["labels"] if latest else template(page)
    review = status == "submitted"
    if status == "reviewed":
        st.success("بازبینی این نسخه ثبت شده است. تأیید علمی مبدل جداگانه انجام می‌شود.")
        return
    if latest and status in ("disputed", "submitted"):
        st.text(latest["actor"] + " · " + latest["notes"])
    key = f"qr_{slot}_{len(rows)}"
    with st.form(key):
        text = st.text_area(
            "رونویسی دقیق صفحهٔ اصلی", value=labels["text"], height=125, disabled=review
        )
        with st.expander("عنوان‌ها، سلول‌ها و تطبیق خروجی هر مبدل"):
            st.caption(
                "کلید هر عنوان را به سطح آن وصل کنید. شناسهٔ سلول‌های متناظر را در همهٔ مبدل‌ها یکسان نگه دارید."
            )
            st.code(
                '{"A1":{"value":"(12)","row":"r1","column":"c1","unit":"USD","scale":"million","negative":true,"period":"FY 2022","source_location":"row 1, col 1"}}',
                language="json",
                wrap_lines=True,
            )
            heads = st.text_area(
                "عنوان‌ها و سطح هر عنوان", _json(labels["headings"]), disabled=review
            )
            cells = st.text_area(
                "سلول‌های صفحهٔ اصلی", _json(labels["cells"]), disabled=review
            )
            reason = st.text_input(
                "دلیل نبود جدول در نمونهٔ جدول‌محور",
                labels["no_table_reason"],
                disabled=review,
            )
            outputs = st.text_area(
                "برچسب‌های متناظر در خروجی مبدل‌ها",
                _json(labels["outputs"]),
                height=240,
                disabled=review,
            )
        issues = st.multiselect(
            "خطاهای مشاهده‌شده",
            list(ISSUES),
            default=latest["issues"] if latest else [],
            placeholder="انتخاب خطاها",
            format_func=ERROR_LABELS.get,
        )
        notes = st.text_area("توضیح خطا، اختلاف یا دلیل تأیید", height=75)
        if review:
            st.caption(
                "بازبین دوم باید مستقل از ثبت‌کننده باشد. برای هر تصمیم، دلیل را بنویسید."
            )
        confirmed = st.checkbox(
            "رونویسی، سلول‌ها و عنوان‌ها را با صفحهٔ اصلی تطبیق داده‌ام."
        )
        a, b = st.columns(2)
        save = a.form_submit_button("ثبت اختلاف" if review else "ذخیرهٔ پیش‌نویس")
        submit = b.form_submit_button(
            "تأیید بازبینی" if review else "ارسال برای بازبینی", type="primary"
        )
    if save or submit:
        if not who.strip() or (submit and not confirmed):
            st.error("نام بازبین و در صورت ارسال، تأیید تطبیق لازم است.")
            return
        try:
            label = dict(
                text=text,
                headings=parse(heads),
                cells=parse(cells),
                no_table_reason=reason,
                outputs=parse(outputs),
            )
            decision = (
                ("reviewed" if submit else "disputed")
                if review
                else ("submitted" if submit else "draft")
            )
            book.append(slot, rows, who, decision, label, issues, notes)
        except (ValueError, TypeError, KeyError, OSError):
            st.error(
                "ثبت انجام نشد. هویت مستقل، ساختار برچسب‌ها، دلایل و نسخهٔ جاری را بررسی کنید."
            )
        else:
            st.rerun()


def _history(book, slot, rows):
    st.subheader("سابقهٔ ارزیابی")
    if not rows:
        st.info("هنوز ارزیابی انسانی ثبت نشده است.")
    for row in reversed(rows):
        st.text(
            f"{row['revision']} · {STATE[row['status']]} · {row['actor']} · {row['timestamp'][:19]}"
        )
        st.text(row["notes"])
        st.json(row, expanded=False)
    if st.button("خروجی نسخه‌دار", disabled=not rows):
        saved = book.export(slot)
        st.success("پرونده در پوشهٔ محلی exports ذخیره شد.")
        st.code(saved, language=None)
    incoming = st.text_area(
        "ورود تاریخچهٔ همین صفحه از فایل JSON", key=f"qr_import_{slot}"
    )
    if st.button("اعتبارسنجی و ورود", disabled=not incoming.strip()):
        try:
            book.restore(slot, parse(incoming))
        except (ValueError, KeyError, TypeError, OSError):
            st.error("نسخه نامعتبر، ناسازگار یا مربوط به صفحهٔ دیگری است.")
        else:
            st.rerun()


def render(root, expected):
    theme.apply("روشن")
    _html(
        "<style>"
        + Path(__file__).with_name("quality.css").read_text(encoding="utf-8")
        + "</style>"
    )
    book = Review(root, expected)
    histories = {p["slot"]: book.history(p["slot"]) for p in book.pages}
    done = sum(bool(h and h[-1]["status"] == "reviewed") for h in histories.values())
    with st.sidebar:
        theme.brand()
        st.subheader("بازبینی اسناد")
        who = st.text_input("شناسهٔ بازبین", key="qr_reviewer")
        doc = st.selectbox(
            "سند مالی",
            list(dict.fromkeys(p["document_id"] for p in book.pages)),
            key="qr_doc",
        )
        choices = [p for p in book.pages if p["document_id"] == doc]
        slot = st.selectbox(
            "صفحهٔ سند",
            [p["slot"] for p in choices],
            format_func=lambda i: (
                f"PDF {book.pages[i - 1]['page_number']} · {TYPES[book.pages[i - 1]['stratum']]}"
            ),
            key="qr_slot",
        )
        st.divider()
        st.caption("پیشرفت بازبینی مستقل")
        st.progress(done / 60, text=f"{done} از ۶۰ صفحه")
        st.caption("محیط خصوصی · دسترسی به بخش پاسخ‌گویی بسته است.")
    page, records, image = book.read(slot)
    rows = histories[slot]
    status = STATE[rows[-1]["status"]] if rows else STATE["pending"]
    _html(
        f'<div class="qr-top"><span>FINANCEBENCH　 /　 {slot:02} · 60</span><em>{status}</em></div>'
    )
    st.title("کیفیت تبدیل اسناد")
    metadata(
        {
            "doc": doc,
            "page": page["page_number"],
            "group": "توسعه"
            if page["group"] == "development"
            else "آزمون کنارگذاشته‌شده",
        },
        {"doc": "سند", "page": "صفحه", "group": "نمونه"},
    )
    view = st.radio(
        "نمای بازبینی",
        VIEWS,
        horizontal=True,
        key="qr_view",
        label_visibility="collapsed",
    )
    if view == VIEWS[3]:
        _history(book, slot, rows)
        return
    if view == VIEWS[0]:
        st.caption(
            "شمارش‌ها خودکارند. تطابق عددی، جای درست عدد در جدول یا حفظ واحد را تأیید نمی‌کند."
        )
        source, left, right = st.columns([1.13, 1, 1], gap="medium")
        with left:
            a = st.selectbox(
                "مبدل اول", list(NAMES), format_func=NAMES.get, key="qr_first"
            )
            _compare(a, page, records)
        with right:
            b = st.selectbox(
                "مبدل دوم",
                [n for n in NAMES if n != a],
                format_func=NAMES.get,
                key="qr_second",
            )
            _compare(b, page, records)
    else:
        source, panel = st.columns([1, 1], gap="large")
        with panel:
            if view == VIEWS[1]:
                _inspect(page, records)
            else:
                _entry(book, page, rows, who)
    with source:
        _source(image, page["page_number"])
    with st.expander("نمای بزرگ صفحهٔ اصلی"):
        _source(image, page["page_number"])
