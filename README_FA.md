# ربات گرفتن ممبر رایگان smm8.com

اسکریپت پایتون با **patchright (fork امن‌شده Playwright)** که خودش سایت رو توی مرورگر باز می‌کنه، لینک تلگرامت رو میذاره، چک امنیتی رو رد می‌کنه، تایمر (تا ۲۰ دقیقه) رو صبر می‌کنه و سفارش رو ثبت می‌کنه. بعدش خودکار هر ۲ ساعت با GitHub Actions اجرا میشه.

> ⚠️ سایت smm8 اسکریپتش رو عوض کرده و حالا **Cloudflare Turnstile** داره.
> پس نسخه قدیمی با `requests` دیگه کار نمی‌کنه. حتما باید مرورگر واقعی باشه.

## فایل‌ها
- `main.py` — منطق اصلی
- `requirements.txt` — کتابخانه‌ها (فقط patchright)
- `.github/workflows/run.yml` — اجرای خودکار هر ۲ ساعت
- `README_FA.md` — همین فایل

## فلو کار
```
باز کردن صفحه
  → پر کردن لینک + کلیک Get It Now
  → کلیک روی چک‌باکس Turnstile
  → صبر تا تایمر تموم شه (۶۰۰ تا ۱۲۰۰ ثانیه)
  → صفحه Success یعنی سفارش ثبت شد
اگه Turnstile خطا بداد → کل فلو دوباره (۳ بار)
```

## حالت Notte (پیش‌فرض در GitHub Actions)
از وقتی IP رانرهای GitHub توسط Turnstile رد می‌شه، ورک‌فلو از **Notte** (مرورگر ابری با پروکسی و حل خودکار Turnstile) فقط برای گرفتن تیکت امنیتی استفاده می‌کنه:
1. `notte_flow.py` یک سشن کوتاه Notte باز می‌کنه، صفحه رو باز می‌کنه، لینک رو می‌ذاره و Get It Now رو می‌زنه.
2. Turnstile توسط Notte حل می‌شه و `api/start` تیکت امضاشده برمی‌گردونه؛ سشن بلافاصله بسته می‌شه (پلن رایگان Notte حداکثر ۱۵ دقیقه سشن می‌ده).
3. بقیه‌ی مسیر (صبر ~۲۰ دقیقه و `POST api/api`) با HTTP ساده داخل همون ورک‌فلو انجام می‌شه؛ پس به مرورگر/IP گیت‌هاب نیازی نیست.

برای فعال شدنش، در هر دو ریپو این Secret رو اضافه کن:
`Settings → Secrets and variables → Actions → New repository secret`

| اسم | مقدار |
|---|---|
| `NOTTE_API_KEY` | API Key حساب Notte (از `notte auth status` یا کنسول Notte) |

اگه `NOTTE_API_KEY` ست نشده باشه، ورک‌فلو به همون حالت قبلی (مرورگر محلی + `main.py` + پروکسی اختیاری) برمی‌گرده.

هزینه‌ی Notte: هر سشن با پروکسی حدود چند سنت (در حساب تست ~۰.۰۵ دلار)؛ با اجرا هر ۲ ساعت برای دو ریپو، روزی حدود ۱ دلار از موجودی کم می‌شه.

### اجرای دستی محلی (بدون Notte)
همون `main.py` قبلی سر جاشه و روی سیستم/گوشی با IP تمیز کار می‌کنه.

## راه‌اندازی

### قدم ۱ — ریپو توی گیتهاب
این فایل‌ها رو توی یه ریپو بذار:
```
link-timer-bot/
  main.py
  requirements.txt
  .gitignore
  .github/workflows/run.yml
```

### قدم ۲ — Secret
`Settings → Secrets and variables → Actions → New repository secret`

| اسم | مقدار |
|---|---|
| `TARGET_LINK` | لینک کانال یا گروهت، مثلا `https://t.me/mychannel` |

### قدم ۳ — فعال کردن
تب `Actions` رو Enable کن. ازین بعد هر ۲ ساعت اجرا میشه (`5 */2 * * *` به وقت UTC).

برای تست دستی: تب Actions → `run-timer-bot` → `Run workflow`.

### قدم ۴ (اختیاری) — cron-job.org
خود گیتهاب کافیه. فقط اگه خواستی دقیق‌تر باشه، از cron-job.org بزن:

- **URL:** `https://api.github.com/repos/USERNAME/REPO/actions/workflows/run.yml/dispatches`
- **Method:** `POST`
- **Headers:**
  - `Accept: application/vnd.github+json`
  - `Authorization: Bearer ghp_xxxx` (توکن با دسترسی `repo, workflow`)
  - `X-GitHub-Api-Version: 2022-11-28`
- **Body:** `{"ref":"main"}`
- **Schedule:** هر ۲ ساعت

## اجرای محلی
```bash
pip install -r requirements.txt
patchright install --with-deps chromium

TARGET_LINK="https://t.me/mychannel" python main.py

# لینوکس بدون مانیتور:
TARGET_LINK="https://t.me/mychannel" xvfb-run -a python main.py
```

متغیرهای محیطی اختیاری:

| متغیر | پیش‌فرض | معنی |
|---|---|---|
| `TARGET_LINK` | — | لینک کانال (الزامی) |
| `ATTEMPTS` | `3` | چند بار کل فلو رو تکرار کنه |
| `CAPTCHA_WAIT` | `75` | حداکثر صبر برای Turnstile (ثانیه) |
| `TIMER_MAX` | `1500` | حداکثر صبر برای تایمر (ثانیه) |
| `HEADLESS` | `0` | `1` = بدون مانیتور (بدون xvfb) |
| `PROXY_SERVER` | — | اختیاری؛ آدرس پروکسی مثل `http://1.2.3.4:8080` یا `socks5://...` |
| `PROXY_USERNAME` | — | اختیاری؛ یوزر پروکسی |
| `PROXY_PASSWORD` | — | اختیاری؛ پسورد پروکسی |

## عیب‌یابی
اگه اجرا ناموفق باشه، توی پوشه `debug/` اسکرین‌شات ذخیره میشه و روی گیتهاب به‌صورت Artifact آپلود میشه (`debug-screenshots`). بگیر و ببین دقیقاً کجا گیر کرده.

پیام‌های رایج:
- `Security check failed` — خود ویجت Turnstile توکن نداد (error-callback). معمولاً یعنی IP رانر گیت‌هاب (Azure/دیتاسنتر) از نظر Cloudflare مشکوکه، یا مرورگر لو رفته. کد فعلی با `patchright` + Chrome واقعی + پروفایل پایدار اجرا میشه؛ اگه بازم تکرار شد یعنی IP رانر فیل شده: یا پروکسی مسکونی/موبایل تنظیم کن (`PROXY_SERVER`) یا با self-hosted runner روی سیستم خودت اجرا کن. نسخه‌ی قدیمی (`playwright` ساده) هم همین خطا را دائمی می‌کرد — حتماً کد جدید push شده باشه.
- `captcha timeout` — چک امنیتی جواب نداد.
- `Daily Limit ...` / `Not enough funds` — سقف روزانه یا شارژ سایت تمومه. کد درسته، چند ساعت بعد دوباره میاد.
- `30 Minutes` — سفارش قبلی هنوز کامل نشده. سایت میگه هر ۳۰ دقیقه یه سفارش و روزی ۳ تا. کد روی این پیام دیگه بی‌فایده retry نمی‌کنه و همون تلاش اول تموم می‌شه.

## اگه روی GitHub Actions همیشه `Security check failed` می‌ده
1. مطمئن شو همین فایل‌ها (patchright + ورک‌فلو جدید) روی هر دو ریپو push شده‌اند. نسخه‌ی قبلی با `playwright` ساده بود و Turnstile راحت لو می‌بردش.
2. IP رانرهای GitHub (Azure) ممکنه از طرف Cloudflare فیل باشه. راه‌حل قطعی: توی `Settings → Secrets and variables → Actions` سه تا Secret بساز:
   - `PROXY_SERVER` (مثلاً `http://user:pass@host:port` یا `socks5://...` — برای پروکسی با یوزر/پسورد جدا، از `PROXY_USERNAME` و `PROXY_PASSWORD` هم استفاده کن)
   - `PROXY_USERNAME` (اختیاری)
   - `PROXY_PASSWORD` (اختیاری)
   پروکسی مسکونی/موبایل بگیر (پروکسی دیتاسنتری جواب نمی‌ده).
3. یا یه self-hosted runner روی سیستم خودت (اینترنت خانگی/موبایل) وصل کن تا از IP تمیز اجرا بشه.
4. چون هر دو ریپو کپی هم‌اند، cronـهاشون رو یکی کن `5 */2 * * *` و اون یکی رو `35 */2 * * *` تا با هم تداخل نکنن (خصوصاً اگه هر دو از یک پروکسی استفاده می‌کنن، چون سایت هر ۳۰ دقیقه فقط یه سفارش به هر IP می‌ده).
