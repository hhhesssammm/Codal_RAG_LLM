# راهنمای اجرایی CodalBench

نسخهٔ جدید از همان بستهٔ پایتون و همان برنامهٔ Streamlit استفاده می‌کند. مسیر پیش‌فرض کار پژوهشی `data/codalbench` است. گزارش‌ها و دادهٔ مرجع را از مخزن عمومی بیرون نگه دارید.

## ۱. نصب در PowerShell

از ریشهٔ مخزن کار کنید. اگر در شاخهٔ دیگری تغییر ذخیره‌نشده دارید، ابتدا آن را محفوظ نگه دارید.

```powershell
git fetch origin
git switch feat/thesis-protocol-alignment
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements/research.lock -e .
python -m pytest -q
python -m streamlit run apps/streamlit_app.py
```

در لینوکس برای ساخت محیط از `python3.12 -m venv .venv` و برای فعال‌سازی از `source .venv/bin/activate` استفاده کنید. برای کار با Markdown، بازبینی و تست آفلاین نیازی به وزن مدل نیست. نسخهٔ کامل شامل کتابخانه‌های مدل و تبدیل PDF سنگین‌تر است. ابتدا سازگاری PyTorch با دستگاه را بررسی کنید. نسخهٔ کامل صرفاً حل وابستگی شده و اجرای کامل آن تأیید نشده است.

```powershell
python -m pip install -r requirements/full-research.lock -e .
Copy-Item configs/thesis.json configs/thesis.private.json
```

نشانی سرویس سازگار با OpenAI را با متغیر محیطی `CODAL_LLM_BASE_URL` و کلید را با `CODAL_LLM_API_KEY` از مدیر اسرار فرایند بدهید. برای پیشنهاد پیش‌نویس داخل کارگاه، `CODAL_LLM_MODEL` را هم تنظیم کنید. نام و نسخهٔ مدل‌های آزمایش از فایل تنظیمات خصوصی خوانده می‌شود. کلید را در JSON یا Git قرار ندهید. مسیرهای زنده ممکن است متن اسناد را به ارائه‌دهنده بفرستند و هزینه داشته باشند.

## ۲. گردآوری سند و بررسی کیفیت

در «کارگاه مرجع کدال» گزارش فعالیت سالانه را وارد کنید. برای هر شرکت یک شناسهٔ ثابت و برای هر گزارش یک شناسهٔ مستقل تعیین کنید. اصلاحیه را با همان شناسهٔ گزارش، شناسهٔ اطلاعیهٔ جدید و شمارهٔ نسخهٔ قبلی ثبت کنید. نسخهٔ معتبر را پژوهشگر تعیین می‌کند. ابتدا پیش‌نمایش مبدل‌ها را روی فایل یکسان بررسی کنید. پیش‌نمایش، نسخهٔ فعال را تغییر نمی‌دهد. برای ثبت، گزینهٔ پیش‌نمایش را خاموش کنید.

برای مقایسهٔ مبدل‌ها، ۶۰ صفحهٔ متنی، جدول‌دار و اسکن‌شده را با ثبت توزیع واقعی انتخاب کنید. از هر مسیر، فهرست JSON هم‌تراز با مرجع انسانی تهیه کنید. هر رکورد شامل `source_hash`، `page_number`، `stratum`، `text`، `headings` و `cells` است. کلید هر تیتر متن و شمارهٔ وقوع آن و مقدار، سطح تیتر است. کلید سلول باید در سه فایل یکسان و مستقل از مقدار پیش‌بینی‌شده باشد. فیلدهای قابل بررسی هر سلول `value, row, column, unit, negative, period, source_location` هستند. مورد نامعلوم را null قرار دهید. مبدل‌ها خودشان مرجع دستی یا هم‌ترازی معنایی سلول‌ها را تولید نمی‌کنند. خطای جهت متن، نیم‌فاصله، ارقام، سلول ادغام‌شده و اصلاحات دستی را در دفتر حسابرسی ثبت کنید.

```powershell
python -m codal_rag conversion-audit --reference data/pages.json --predicted data/docling.json --output data/docling-audit.json
python -m codal_rag conversion-audit --reference data/pages.json --predicted data/pymupdf.json --output data/pymupdf-audit.json
```

## ۳. ایجاد مرجع و تثبیت نسخه

در «برچسب‌گذاری» کاربر، گزارش، پرسش، وظیفه و پاسخ مرجع را ثبت کنید. متن، ردیف یا سلول را انتخاب کنید. برای هر گزاره سطح استنباط، برچسب‌های مفهومی و شاهدهای مکمل یا جایگزین را تعیین کنید. برای یک کنترل بدون پاسخ، پاسخ و فهرست گزاره‌ها خالی می‌ماند. ابتدا پیش‌نویس را ذخیره کنید و سپس آن شناسه را برای بازبینی انتخاب کنید. بازبین مستقل مراحل [راهنمای برچسب‌گذاری](annotation-guidelines.md) را ثبت می‌کند. ورود گروهی از JSON همهٔ رکوردها را به پیش‌نویس تبدیل می‌کند.

در «مدیریت بنچمارک» نمونه‌های ناقص را رفع کنید. برای مطالعهٔ مقدماتی `custom` و برای نسخهٔ کامل `proposal` را انتخاب کنید. نام نسخهٔ داده و پیکره را وارد کنید. در دستورهای زیر `pilot1` و `release1` نام‌های پیشنهادی برای نسخه‌هایی هستند که باید از دادهٔ خودتان ایجاد کنید. هیچ مجموعه یا نمرهٔ آماده‌ای در مخزن قرار ندارد.

## ۴. انتخاب مدل با دادهٔ توسعه

در `configs/thesis.private.json` مدل مولد، نام واقعی توکن‌ساز و نسخه‌ها، دستگاه، بودجه‌ها، مدل بازرتبه‌بند و در صورت نیاز داور و اعتبارسنج را مشخص کنید. خالی بودن نام توکن‌ساز یعنی استفاده از توکن‌ساز مولد. اگر سرویس از نام مستعار استفاده می‌کند، نام واقعی توکن‌ساز را جدا ثبت کنید. نسخهٔ سرویس باید توسط ارائه‌دهنده تضمین شود.

فایل `data/revisions.json` باید شیء JSON با دو کلید `intfloat/multilingual-e5-base` و `BAAI/bge-m3` و دو شناسهٔ واقعی بازبینی مدل باشد. مقایسهٔ بردارساز از مولد پاسخ استفاده نمی‌کند.

```powershell
$plan = 'configs/thesis.private.json'
$dev = 'data/codalbench/datasets/pilot1.json'
python -m codal_rag validate-benchmark --dataset $dev
python -m codal_rag compare-encoders --dataset $dev --settings $plan --revisions data/revisions.json --output data/encoder-selection.json
```

ملاک پیشنهادی میانگین Recall@5 روش‌های B1 و P1 روی پرسش‌های پاسخ‌پذیر توسعه است. در تساوی، هر دو گزینه ثبت می‌شوند. قاعدهٔ رفع تساوی، مدل نهایی، نسخه و تنظیمات را پیش از آزمون مشخص و نگهداری کنید. اگر مدل یا سخت‌افزار آماده نیست، نتیجه ثبت نکنید.

## ۵. اجرا، ادامه و داوری

```powershell
$ds = 'data/codalbench/datasets/release1.json'
$run = 'data/codalbench/runs/main01'
python -m codal_rag validate-benchmark --dataset $ds --full-protocol
python -m codal_rag thesis --dataset $ds --settings $plan --runs $run --split test --allow-test
python -m codal_rag score --dataset $ds --runs $run --basis deterministic
python -m codal_rag review-packet --dataset $ds --runs $run --output data/review01
```

هر اجرا پوشه‌ای تازه لازم دارد. توقف کنترل‌شده را از ترمینال دوم با `python -m codal_rag cancel --runs $run` درخواست کنید. پس از توقف، برای ادامه فقط نشانگر `CANCEL` را بردارید و همان دستور آزمایش را با `--resume` اجرا کنید. در صورت وقفهٔ ناگهانی به نشانگر نیازی نیست. پیش از ادامه مطمئن شوید نویسندهٔ دیگری فعال نیست.

از پوشهٔ داوری فقط `review.json` را در اختیار ارزیاب مجاز قرار دهید. کلید تطبیق باید نزد مسئول پژوهش بماند. شناسهٔ بازبین و تصمیم هر گزاره را کامل کنید. مجدداً همان بسته را به ارزیاب مستقل دوم بدهید و هر نسخهٔ تکمیل‌شده را جدا نگه دارید. برای حالت ترکیبی، فایل تصمیم‌های انسانی بر مبنای شناسهٔ کار و هش نتیجه را ارائه کنید. داور مدل فقط موارد فاقد داوری انسانی را بررسی می‌کند.

```powershell
python -m codal_rag score --dataset $ds --runs $run --basis human --judgments data/review01/review.json --review-key data/review01/private-key.json
python -m codal_rag score --dataset $ds --runs $run --basis llm
python -m codal_rag thesis --dataset $ds --settings $plan --methods E0 E1 E2 E3 --runs data/codalbench/runs/egar01 --split test --allow-test
python -m codal_rag diagnostic --dataset $ds --settings $plan --methods llm_only oracle --runs data/codalbench/runs/diagnostic01 --split test --allow-test
```

ارزیابی را برای هر پوشه جدا اجرا کنید. در «آزمایشگاه پژوهش» نسخه، اجرا و گزارش را انتخاب کنید. برای بخش «کاوش شواهد» روی گزاره کلیک کنید و متن، سند، مختصات و محاسبه را بررسی کنید. برای اعتبار علمی، گزارش وضعیت داوری، خطاهای سرویس، تعداد واقعی نمونه‌ها و فاصله‌های اطمینان را همراه نمرات نگه دارید.
