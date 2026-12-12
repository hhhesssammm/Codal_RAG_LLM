# راهنمای اجرایی CodalBench

نسخهٔ جدید از همان بستهٔ پایتون و همان برنامهٔ Streamlit استفاده می‌کند. مسیر پیش‌فرض کار پژوهشی `data/codalbench` است. گزارش‌ها و دادهٔ مرجع را از مخزن عمومی بیرون نگه دارید.

## ۱. نصب و بررسی در PowerShell

### به‌روزرسانی محیط سالم قبلی

از ریشهٔ مخزن اجرا کنید. ابتدا خروجی وضعیت Git را ببینید و اگر تغییر محلی دارید آن را حفظ کنید. این به‌روزرسانی نسخهٔ وابستگی‌ها را عوض نمی‌کند. اگر قبلاً با `-e .` نصب کرده‌اید، همان محیط کافی است.

```powershell
git status --short --branch
if ((git branch --show-current) -ne 'feat/thesis-protocol-alignment') { throw 'Check the current branch' }
git pull --ff-only origin feat/thesis-protocol-alignment
if ($LASTEXITCODE -ne 0) { throw 'Update failed' }
git log -1 --oneline
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $py -m pip check
& $py -c "import sys, codal_rag; print(sys.executable, sys.version, codal_rag.__file__)"
```

مسیر بسته باید به `src\codal_rag` همین مخزن برسد. در صورت نصب قدیمی به صورت wheel، فقط خود بسته را با `& $py -m pip install --no-deps -e .` به‌روز کنید. مراحل ساخت محیط تازه را برای محیط موجود اجرا نکنید.

### ساخت محیط تازه، فقط برای نصب اول

PowerShell تازه‌ای خارج از محیط فعال Conda باز کنید. دستورهای زیر متغیرهای همین نشست را تنظیم می‌کنند. با `py -0p` مسیر مفسر مستقل CPython را بررسی کنید. اگر انتخاب خودکار به Anaconda می‌رسد، مقدار `$base` را به مسیر کامل مفسر مستقل ۳٫۱۲ تغییر دهید. برای بازسازی دقیق اجرای گزارش‌شده، نسخهٔ ۳٫۱۲٫۳ را انتخاب کنید.

```powershell
if (Test-Path .\.venv) { throw 'An environment already exists' }
Remove-Item Env:PYTHONPATH, Env:PYTHONHOME -ErrorAction SilentlyContinue
$env:PYTHONNOUSERSITE = '1'
py -0p
$base = py -3.12 -I -c "import sys; print(sys.executable)"
& $base -I -c "import sys; from pathlib import Path; print(sys.executable, sys.version); assert sys.version_info[:2] == (3, 12) and not (Path(sys.base_prefix) / 'conda-meta').exists()"
if ($LASTEXITCODE -ne 0) { throw 'Select standalone CPython 3.12' }
& $base -I -m venv .venv
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $py -m pip --isolated install -r requirements/research.lock -e .
if ($LASTEXITCODE -ne 0) { throw 'Installation failed' }
& $py -m pip check
```

### ممیزی جداسازی و تست آفلاین

وجود مسیر کتابخانهٔ استاندارد مفسر پایه در `sys.path` طبیعی است. مسیر `site-packages` محیط پایه یا حساب کاربر نباید وارد محیط مجازی شود. در خروجی `pyvenv.cfg` مقدار `include-system-site-packages` باید `false` باشد. بررسی زیر را با همان مفسر مورد استفاده در تست اجرا کنید. استفاده از مسیر کامل وابستگی به فعال‌سازی PowerShell را برطرف می‌کند.

```powershell
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
Get-Content .\.venv\pyvenv.cfg -Encoding UTF8
& $py -m pip --version
@'
import site, sys
from pathlib import Path
root = Path('.venv').resolve()
print(sys.executable, sys.version, sys.base_prefix)
print(*sys.path, sep='\n')
assert Path(sys.prefix).resolve() == root
assert sys.prefix != sys.base_prefix and not site.ENABLE_USER_SITE
assert 'include-system-site-packages = false' in (root / 'pyvenv.cfg').read_text(encoding='utf-8').lower().splitlines()
assert not any('site-packages' in [part.lower() for part in Path(p).parts]
               and not Path(p).resolve().is_relative_to(root) for p in sys.path)
'@ | & $py -
if ($LASTEXITCODE -ne 0) { throw 'Check virtual environment isolation' }
$env:PYTHONUTF8 = '1'
$env:OMP_NUM_THREADS = '1'
$env:HF_HUB_OFFLINE = '1'
& $py -m pip check
& $py -m pytest -q -s tests/integration/test_thesis.py::test_checkpoint_and_frozen_controls
& $py -X warn_default_encoding -m pytest -q -W error::EncodingWarning -W error::pytest.PytestUnraisableExceptionWarning
& $py -m ruff check .
& $py -m build
& $py -m streamlit run apps/streamlit_app.py
```

برای تکرار کنترل کدگذاری ویندوز می‌توانید در نشست جداگانه `PYTHONUTF8` را روی `0` بگذارید و همان تست‌ها را اجرا کنید. نصب وابستگی‌ها و ساخت ایزولهٔ بسته ممکن است به دسترسی به مخزن بسته‌ها نیاز داشته باشد. تست‌های پیش‌فرض به اینترنت، وزن مدل و کلید API نیاز ندارند.

در لینوکس از `python3.12 -I -m venv .venv` و `source .venv/bin/activate` استفاده کنید و سپس `python -m pip install -r requirements/research.lock -e .` و `python -m pip check` را اجرا کنید. در ادامهٔ راهنما، در صورت فعال نبودن محیط، به جای `python` از `& $py` در PowerShell استفاده کنید.

### وابستگی‌های اختیاری

فایل `research.lock` شامل وابستگی‌های تست، Streamlit، FAISS و کلاینت OpenAI است. فراخوانی زندهٔ API انتخابی است. برای مدل‌های واقعی و تبدیل PDF از محیطی جدا با `full-research.lock` استفاده کنید. سازگاری PyTorch با دستگاه و وزن مدل به بررسی مستقل نیاز دارد. تست‌های علامت‌خورده با `external` پیش‌فرض اجرا نمی‌شوند. جزئیات در [گزارش آزمون](testing-report.md) ثبت شده است.

```powershell
# In an activated, separate environment for real models and converters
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
