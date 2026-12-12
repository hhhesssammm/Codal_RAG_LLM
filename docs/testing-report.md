# Verification record

## Protocol 4.0 final checks

A follow-up regression after the documentation commit reproduced a tokenizer revision override mismatch. The same test now checks the effective model and revision used at load time and rejects a floating override. The strict local suite again passed 262 tests with 3 external tests deselected. Ruff, sdist and wheel passed. See [the branch workflow history](https://github.com/hhhesssammm/Codal_RAG_LLM/actions?query=branch%3Afeat%2Fthesis-protocol-alignment) for the corresponding CI execution.

## Protocol 4.0 at 5010b54

[CI run 49013990398](https://github.com/hhhesssammm/Codal_RAG_LLM/actions/runs/49013990398) exercised the code before the documentation commit. Each CI job created a clean venv with `requirements/research.lock`, checked isolation, reran the 18 synthetic method/repeat checkpoints, ran the full default suite and built both distributions.

|Environment|Passed|Failed|Deselected|Additional checks|
|---|---:|---:|---:|---|
|Baseline 167edb6, local Linux 3.12.16|214|0|3|Before protocol changes|
|Final local Linux 3.12.16|262|0|3|200 unit, 62 integration, strict encoding and unraisable warning checks, Ruff, dependency check, sdist and wheel|
|[Ubuntu 3.12.16](https://github.com/hhhesssammm/Codal_RAG_LLM/actions/runs/49013990398/job/150759668944)|262|0|3|UTF-8 enabled, pip check, Ruff and build passed|
|[Windows 3.12.3](https://github.com/hhhesssammm/Codal_RAG_LLM/actions/runs/49013990398/job/150759669081)|262|0|3|UTF-8 enabled, pip check, Ruff and build passed|
|[Windows 3.12.10](https://github.com/hhhesssammm/Codal_RAG_LLM/actions/runs/49013990398/job/150759669533)|262|0|3|cp1252 with UTF-8 mode off, pip check, Ruff and build passed|

### Deterministic software tests

`test_freeze`, `test_claim_finance` and `test_reliability` exercise immutable inputs, registration lineage, per-claim arithmetic, rejected conflicting amounts, coincidence counts, missing votes, adjudication, two presentation orders and tamper detection. The AB/AB fixture already gave −0.5 in the baseline. Its repetition with the matrix implementation is a regression check. All command help paths for freeze, verification, conversion, experiments and scoring were exercised locally.

### Synthetic integration tests

`test_study_gate` checks a paired 60-page sample, original and converter drift, corrections, freeze, all planned contrasts, changed prompts, code inputs, cancellation, resume and supersession. Temporary contract doubles emulate the proposal counts and approval flags only inside pytest. Test services are replaced and the gate test cancels before model execution. `test_thesis` exercises nine methods twice with synthetic services. `test_egar_scope` covers E0–E3, scope conflicts, query and index drift and verifier accounting. `test_observations` covers attempted failures, missing repeats and controls. The default suite also covers the CLI, Streamlit, blind review, legacy paths and artifact exports.

The previous Windows archive was rechecked with the historical fixture schema and evaluation 3.1. Both B5 failures retain null grounded F1 in that interpretation. The v4 tests require zero when an attempted answerable request produces no output. Older source files and frozen results were left intact.

### Real data and model evaluation

The pre-existing external checks `test_cached_multilingual_e5`, `test_live_provider` and `test_converter_page_identity` were deselected. No real financial evaluation, live judge, converter selection, model selection or independent human ratings were performed. See [release gates](development-roadmap.md) and [PowerShell commands](codalbench-guide.md).

---

## Historical Windows regression and evaluation 3.1

The following archive analysis describes the prior failure semantics. Use [protocol 4.0](evaluation-protocol.md) for new runs.

## سازگاری ویندوز و بررسی رگرسیون پژوهش

مبنای بررسی `9c9f8a4` در شاخهٔ `feat/thesis-protocol-alignment` است. در اجرای گزارش‌شده روی Windows 11 با Python 3.12.3 و Streamlit 1.68.0، از ۲۰۰ تست آفلاین ۱۹۱ مورد گذشت. هشت شکست مربوط به حلقهٔ رویداد و یکی مربوط به آماده‌سازی دو تکرار B5 بود. سه تست خارجی از ابتدای کار جدا بوده‌اند. [راهنمای اجرا در PowerShell](codalbench-guide.md) برای محیط موجود و نصب تازه دستورهای جداگانه دارد.

### بازتولید قبل از اصلاح

[اجرای تشخیصی 48999864907](https://github.com/hhhesssammm/Codal_RAG_LLM/actions/runs/48999864907) کد قبلی را با گزارش جداگانهٔ ۱۸ تکرار اجرا کرد.

|محیط|نتیجهٔ تست‌های آفلاین|مشاهده|
|---|---|---|
|Windows، Python 3.12.3، UTF-8 فعال|۱۹۲ موفق، ۸ ناموفق، ۳ هشدار|اتصال داخلی در `socket.py:642` و سپس آزادسازی حلقهٔ ناقص|
|Windows، Python 3.12.10، UTF-8 غیرفعال، cp1252|۱۹۷ موفق، ۳ ناموفق|یک خطای نوشتن و دو خطای خواندن فارسی|
|Ubuntu، Python 3.12.16|۲۰۰ موفق|اجرای آفلاین با تنظیمات پیش‌فرض لینوکس|

هر سه میزبان CI در این مرحله هر ۱۸ تکرار را کامل کردند. شکست B5 در فایل‌های اجرای محلی ویندوز و در بازتولید کنترل‌شدهٔ خطای فایل مشاهده شد.

### ممیزی ۱۸ رکورد مصنوعی ویندوز

برای هر فایل، شناسهٔ روش و پرسش و هش رکورد با `run.json` کنترل شد. دادهٔ تست از همان fixture ساخته شد و هش داده پیش از امتیازدهی مجدد تطبیق یافت. تنظیمات آزمایش با بازتولید لینوکس در نسخهٔ پایه یکسان بود. نسخه‌های FAISS، NumPy، pytest و Streamlit در هر دو اجرا یکسان بودند. فایل‌های ارسالی و مسیرهای شخصی وارد مخزن نشده‌اند.

جدول نتیجهٔ هر دو تکرار را به ترتیب ۰ و ۱ نشان می‌دهد. ترتیب رتبه‌بندی و زمینهٔ نهایی در هر دو تکرار هر روش یکسان بود. شناسه‌های قطعه برای خوانایی کوتاه شده‌اند.

|روش|رتبه‌بندی و زمینهٔ نهایی|تعداد موقعیت‌ها به ترتیب رتبه|شناسهٔ استناد|درستی و کامل بودن استناد|پوشش کامل زمینه|F1 تکرار ۰|F1 تکرار ۱|شکست سیستم در ۰ و ۱|توقف و خطا|
|---|---|---|---|---|---|---|---|---|---|
|B1|984bdd1|9|984bdd1|هر دو صحیح|1|1|1|0, 0|standard|
|B2|984bdd1|9|984bdd1|هر دو صحیح|1|1|1|0, 0|standard|
|B3|984bdd1|9|984bdd1|هر دو صحیح|1|1|1|0, 0|standard|
|B4|984bdd1|9|984bdd1|هر دو صحیح|1|1|1|0, 0|standard|
|B5|خالی|0|ندارد|تعریف‌نشده|null|null|null|1, 1|preparation_or_diagnostic_failure / FileNotFoundError|
|B6|984bdd1|9|984bdd1|هر دو صحیح|1|1|1|0, 0|standard|
|P1|6a37011, 15fb2e7|1, 8|6a37011|هر دو صحیح|1|1|1|0, 0|standard|
|P2|6a37011, 15fb2e7|1, 8|6a37011|هر دو صحیح|1|1|1|0, 0|standard|
|A1|6a37011, 15fb2e7|1, 8|6a37011|هر دو صحیح|1|1|1|0, 0|standard|

در هر ۱۶ اجرای موفق، گزارهٔ مصنوعی «متن نمونه» با شناسهٔ `a` با گزارهٔ مرجع `c` تطبیق یافت. قطعهٔ مورد استناد بازهٔ نیمه‌باز `[0,9)` را از بلوک `ddcd72d8654f2a52f0c0bd1a` در سند `d` نسخهٔ `1` پوشش می‌دهد. شناسهٔ شاهد مرجع `049fe1f65358437b7d0695634bea2aed87ec592be1206e97e6f4ce88e2d3ffdf` است. هشت موقعیت دیگر مربوط به جدول‌اند. در هر ۱۶ مورد، رتبه‌بندی شامل متن، امتیاز و موقعیت‌ها، زمینه و پاسخ با خروجی لینوکس یکسان بود. در اجرای کنترل‌شدهٔ لینوکس امتیاز مساوی در خروجی Dense مشاهده نشد. معکوس کردن ترتیب نتایج Dense هم در این نمونه تغییری در F1 ایجاد نکرد.

`0-B5-q` و `1-B5-q` هر دو پیش از بازیابی با وضعیت `system_failure` متوقف شدند. هیچ گزاره یا استنادی برای داوری وجود نداشت. موتور ارزیابی مطابق قرارداد F1 را تعریف‌نشده نگه داشت. پس از تجمیع تکرارها برای تنها پرسش، نتیجهٔ B5 برابر `mean=null, n=0, missing=1` بود. نمایش ردیف اول B4 در پیام خطای قبلی گمراه‌کننده بود. اکنون تست علاوه بر شرط قبلی میانگین، تک‌تک تکرارها را می‌سنجد تا یک تکرار ناموفق در میانگین تکرارهای معتبر پنهان نشود. اجرای تست با `-s` رتبه‌ها، موقعیت‌ها، شناسه‌های شاهد، گزاره‌ها، داوری، پوشش، F1 و جزئیات توقف هر اجرا را چاپ می‌کند.

### علت و مرز شواهد

- در Python 3.12.3 اتصال داخلی مستقیماً از `socketpair` انجام شد. وابستگی قبلی به نام `_fallback_socketpair` باعث توقف ساخت self-pipe و سپس هشدار `_ssock` در پاک‌سازی شد. محافظ فعلی فقط یک اتصال به همان شنوندهٔ موقت TCP روی loopback در جریان `socket.socketpair` را می‌پذیرد. مجوز در خروج عادی و استثنا بازنشانی می‌شود. اتصال مستقیم، حتی به loopback، از طریق `connect`، `connect_ex` و `create_connection` و ارسال با `sendto` و `sendmsg` در صورت وجود مسدود است. این محافظ برای تست‌های پایتون است و جای فایروال سیستم‌عامل را نمی‌گیرد.
- در آزمایش مصنوعی، B5 تنها روش با ذخیرهٔ فرادادهٔ معنایی است. با ریشهٔ موقت ۹۴ کاراکتری، مقصد جایگزینی اتمی قبل از اصلاح ۳۰۴ کاراکتر و نام موقت ۲۵۰ کاراکتر بود. با شبیه‌سازی `FileNotFoundError` در جایگزینی مسیرهای ۲۶۰ کاراکتری و بلندتر، فقط دو تکرار B5 شکست خوردند و هش هر دو رکورد شکست با فایل‌های دریافتی برابر شد. پس از اصلاح، مسیرها ۱۷۴ و ۱۲۰ کاراکتر و هر ۱۸ تکرار موفق بودند. [محدودیت طول مسیر ویندوز](https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation) به تنظیمات سیستم و برنامه بستگی دارد. نسخهٔ قبلی نام فایل، شمارهٔ خطای سیستم و traceback را ذخیره نکرده است. نسبت دادن قطعی خطای آن لپ‌تاپ به سیاست مسیر از روی آرشیو امکان‌پذیر نیست.
- شناسه‌های کامل ارائه‌دهنده و پیکرهٔ همان بخش اکنون همراه شناسهٔ قطعه، متن، مدل، نسخه، پرامپت و تنظیمات ورودی یک هش SHA-256 هستند. خروجی در `.metadata/<digest>.json` قرار می‌گیرد. کش تودرتوی قدیمی حذف یا دستکاری نمی‌شود. اولین اجرای جدید B5 ممکن است نیازمند تولید مجدد فراداده و در حالت سرویس زنده مستلزم هزینه باشد. شکست واقعی خواندن یا نوشتن همچنان شکست سیستم است. شماره‌های `errno` و `winerror` برای خطاهای سیستم‌عامل در این مرحله بدون ذخیرهٔ پیام یا مسیر خصوصی ثبت می‌شوند.
- در اجرای cp1252، `test_intelligence_ui` نوشتن Markdown فارسی و `test_hybrid` و `test_indexing` خواندن آن را به کدگذاری پیش‌فرض واگذار کرده بودند. در ممیزی سایر فراخوانی‌ها، خواندن و نوشتن متنی تست‌ها، پیکربندی و خروجی فرایندهای متنی نیز صریح شدند. JSON با UTF-8 و CSV با UTF-8 دارای BOM آزموده شدند.
- مسیر امتیازدهی در `evaluation/unified.py`، اجتماع موقعیت‌ها در `evaluation/spans.py`، تجمیع `experiments/report.py`، رتبه‌بندی `retrieval/thesis.py` و fixture تولید پاسخ بدون تغییر ماندند. اطلاعات مرجع تنها در ارزیابی مصرف می‌شود. نتایج مصنوعی معیاری برای کیفیت مدل مالی نیستند.

### اعتبارسنجی اصلاحات

[اجرای 49000729314 روی 14a3120](https://github.com/hhhesssammm/Codal_RAG_LLM/actions/runs/49000729314) روی هر سه محیط جدول بالا ۲۱۴ موفق و ۳ تست خارجی انتخاب‌نشده داشت. گزارش تشخیصی هر ۱۸ تکرار در سه محیط یکسان بود. روی هر سه، بررسی جداسازی محیط، `pip check`، Ruff و ساخت sdist و wheel موفق بودند. هشدارهای کدگذاری ضمنی و خطاهای پاک‌سازی غیرقابل‌انتشار pytest در CI به خطا تبدیل می‌شوند.

در لینوکس، ۱۷۸ تست واحد و ۳۶ تست یکپارچه اجرا شد. مجموعهٔ متمرکز پژوهشی ۲۴ تست و چهار فایل مرتبط با UI و EGAR شامل ۱۹ تست بودند. هر هشت تست Streamlit قبلاً ناموفق جداگانه نیز گذشتند. این گروه‌ها زیرمجموعهٔ همان ۲۱۴ تست‌اند. ۱۴ تست افزوده شامل ۱۱ حالت شبکه و حلقهٔ رویداد، ۲ حالت کش و شکست B5 و ۱ آزمون رفت‌وبرگشت متن فارسی هستند. فایل‌های قفل و انتخاب سه تست خارجی تغییر نکردند. تست مبدل PDF روی نمونهٔ مصنوعی در محیط لینوکس دارای PyMuPDF4LLM جداگانه گذشت. مدل واقعی و API زنده اجرا نشدند.

## Historical results before Windows regression testing


|Scope|Observed result|Interpretation|
|---|---|---|
|Original a06f82a, Linux CPython 3.12.16|177 passed, 2 external deselected. Ruff passed|Baseline|
|Unit suite after implementation|167 passed|Deterministic software checks|
|Integration suite after implementation|33 passed, 3 external deselected|Temporary files, synthetic documents, offline UI, FAISS, fake clients and CLI|
|[GitHub Actions 48982827253](https://github.com/hhhesssammm/Codal_RAG_LLM/actions/runs/48982827253) at 2b58705|Ubuntu and Windows each passed 200 tests, 3 deselected, Ruff and package build|Python 3.12 using the lightweight lock|
|Separate targeted converter check on Linux|One passed with PyMuPDF4LLM 2.2, two-page synthetic PDF|Adapter page identity only|
|Actual Codal documents, embeddings and API evaluation|No run|No claim about quality or superiority|

Initial Windows CI exposed a scripts-directory assumption and a test guard blocking the asyncio loopback self-pipe. Both were fixed before the recorded passing run. The real PyMuPDF4LLM smoke test exposed page_number versus page and passed after the mapping fix. A lightweight lock was installed separately. The heavier optional lock was resolved without downloading weights or validating all accelerators.

## Reproduce from a configured checkout

```bash
python -m pytest -q tests/unit
python -m pytest -q tests/integration
python -m pytest -q -m external tests/integration/test_external.py::test_converter_page_identity
python -m ruff check .
python -m build
```

The converter test requires PyMuPDF4LLM. Cached encoder and live API tests are separately opt-in via `CODAL_RUN_MODEL_TESTS` and `CODAL_RUN_API_TESTS`. Live calls may incur fees. They are smoke checks, independent from the scientific study.

## Coverage map

|Risk|Checks|
|---|---|
|Normalization, signs, units, inconsistent periods/basis, division by zero|test_normalization, test_financial, test_egar|
|Source intervals, repeated blocks, versions, multi-chunk coverage, alternative sets, wrong period, invalid citations and missing support|test_documents, test_protocol, test_research|
|Wrong company, isolation, duplicate edits, draft provenance and freeze|test_studio, test_protocol|
|B4 fallback, 30-candidate cap, B5 isolation and reuse, table rows, P2/A1 identical source fields|test_methods|
|Control abstention, partial answers, complementary hits, saturation, duplicate evidence, limits, timeout and provider failure|test_research, test_egar, test_adaptive_v3|
|Checkpoints, failed attempts, hash and artifact drift, blinded packets, duplicate claims, diagnostic isolation|test_thesis|
|Existing and new UI navigation, downloadable evaluations and claim source views|test_studio_ui, test_streamlit, test_intelligence_ui, test_egar_pipeline|

These tests exercise software contracts. A stubbed provider is incapable of validating Persian entailment or a gain in financial question answering.
