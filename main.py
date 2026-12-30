import os
import random
import re
import sys
import tempfile
import time

from patchright.sync_api import sync_playwright

SITE = os.getenv("SITE_URL", "https://smm8.com/free-telegram-members")
TARGET_LINK = os.getenv("TARGET_LINK", "").strip()
ATTEMPTS = int(os.getenv("ATTEMPTS", "3"))
CAPTCHA_WAIT = int(os.getenv("CAPTCHA_WAIT", "75"))
TIMER_MAX = int(os.getenv("TIMER_MAX", "1500"))
CLICK_DELAY = int(os.getenv("CLICK_DELAY", "8"))
HEADLESS = os.getenv("HEADLESS", "0") == "1"
PROXY_SERVER = os.getenv("PROXY_SERVER", "").strip()
PROXY_USERNAME = os.getenv("PROXY_USERNAME", "").strip()
PROXY_PASSWORD = os.getenv("PROXY_PASSWORD", "").strip()
STOP_ON = ("30 minutes", "30 Minutes", "Daily", "funds", "balance", "rate")


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)




def shot(page, n, tag):
    try:
        os.makedirs("debug", exist_ok=True)
        page.screenshot(path=f"debug/a{n}_{tag}.png")
        log(f"اسکرین‌شات: debug/a{n}_{tag}.png")
    except Exception:
        pass


def vp_h(page):
    try:
        return int(page.evaluate("window.innerHeight")) or 900
    except Exception:
        return 900


def click_human(page, x, y):
    page.mouse.move(x - 180, y - 100)
    time.sleep(random.uniform(0.2, 0.4))
    for i in range(14):
        f = (i + 1) / 14
        page.mouse.move(x - 180 + 180 * f + random.uniform(-3, 3),
                        y - 100 + 100 * f + random.uniform(-3, 3))
        time.sleep(random.uniform(0.02, 0.06))
    time.sleep(random.uniform(0.2, 0.4))
    page.mouse.down()
    time.sleep(random.uniform(0.06, 0.13))
    page.mouse.up()


def widget_box(page, timeout=45):
    end = time.time() + timeout
    while time.time() < end:
        try:
            fr = page.locator(".fsc-turnstile iframe")
            if fr.count():
                b = fr.first.bounding_box()
                if b and b["width"] > 250 and b["height"] > 50:
                    return b
        except Exception:
            pass
        time.sleep(0.5)
    return None


def click_widget(page):
    b = widget_box(page)
    if not b:
        return False
    try:
        page.locator(".fsc-turnstile").scroll_into_view_if_needed(timeout=3000)
        time.sleep(0.5)
        b = page.locator(".fsc-turnstile iframe").first.bounding_box()
    except Exception:
        pass
    if not b:
        return False
    h = vp_h(page)
    if b["y"] < 0 or b["y"] + b["height"] > h - 10:
        try:
            page.mouse.wheel(0, b["y"] - h / 2)
            time.sleep(0.6)
            b = page.locator(".fsc-turnstile iframe").first.bounding_box()
        except Exception:
            pass
        if not b:
            return False
    try:
        inp = page.frame_locator(".fsc-turnstile iframe").locator("input")
        if inp.count() > 0 and inp.first.is_visible():
            inp.first.click(timeout=4000)
            log("روی چک‌باکس واقعی (input) کلیک شد")
            return True
    except Exception as exc:
        log(f"کلیک روی input جواب نداد ({str(exc)[:60]})، میام سراغ مختصات")
    x = b["x"] + 21
    y = b["y"] + b["height"] / 2
    page.bring_to_front()
    click_human(page, x, y)
    log(f"روی چک‌باکس کلیک شد ({int(x)},{int(y)})")
    return True


def status(page):
    def vis(sel):
        loc = page.locator(sel)
        return bool(loc.count()) and loc.first.is_visible()

    st = {"timer": vis(".timer-page"), "thanks": vis(".thanks-page"),
          "err": vis(".fsc-inline-error")}
    st["err_text"] = page.locator(".fsc-inline-error").inner_text() if st["err"] else ""
    if st["thanks"]:
        st["bad"] = page.locator(".thanks-page.fsc-error").count() > 0
        st["msg"] = page.locator(".thanks-page").inner_text().replace("\n", " ")[:300]
    else:
        st["bad"] = False
        st["msg"] = ""
    return st


def proxy_cfg():
    if not PROXY_SERVER:
        return None
    cfg = {"server": PROXY_SERVER}
    if PROXY_USERNAME:
        cfg["username"] = PROXY_USERNAME
        cfg["password"] = PROXY_PASSWORD
    return cfg


def launch(p):
    args = [
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-backgrounding-occluded-windows",
        "--disable-renderer-backgrounding",
        "--disable-background-timer-throttling",
        "--window-size=1366,900",
    ]
    proxy = proxy_cfg()
    if proxy:
        log(f"پروکسی فعال: {proxy['server']}")
    last = ""
    for ch in ("chrome", "chromium"):
        tmp = os.path.join(tempfile.gettempdir(), f"tb-profile-{ch}")
        try:
            ctx = p.chromium.launch_persistent_context(
                tmp, channel=ch, headless=HEADLESS, viewport=None,
                args=args, proxy=proxy)
            log(f"مرورگر بالا اومد: {ch}")
            return ctx
        except Exception as exc:
            last = str(exc)[:200]
            log(f"channel {ch} در دسترس نیست: {last}")
    raise RuntimeError(f"مرورگر بالا نیومد: {last}")


def attempt(ctx, n):
    page = ctx.new_page()
    api = []

    def on_resp(resp):
        if "challenges.cloudflare.com" in resp.url:
            log(f"Turnstile HTTP {resp.status}: {resp.url[:140]}")
        if "/api/" in resp.url and not resp.url.endswith(("style.css", ".js")):
            try:
                body = resp.text()[:200]
            except Exception:
                body = "?"
            api.append((resp.status, resp.url.rsplit("/api/", 1)[-1], body))

    def on_console(msg):
        txt = msg.text
        if txt.startswith("TS_EVT") or "urnstile" in txt.lower():
            log(f"console[{msg.type}]: {txt[:300]}")

    def on_fail(req):
        if "cloudflare" in req.url or "turnstile" in req.url.lower():
            log(f"درخواست ناموفق: {req.url[:140]} {req.failure}")

    page.on("response", on_resp)
    page.on("console", on_console)
    page.on("requestfailed", on_fail)
    try:
        log(f"تلاش {n}/{ATTEMPTS}: باز کردن صفحه...")
        page.goto(SITE, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_selector("#inputOptinLinkLoggedIn", timeout=40000)
        log(f"لینک: {TARGET_LINK}")
        page.fill("#inputOptinLinkLoggedIn", TARGET_LINK)
        page.bring_to_front()
        time.sleep(0.3)
        clicked_get = time.time()
        page.click("#btnOptinLoggedIn")
        log("دکمه Get It Now زده شد، منتظر چک امنیتی...")

        clicked = False
        end = time.time() + CAPTCHA_WAIT
        while time.time() < end:
            st = status(page)
            if st["timer"]:
                log("چک امنیتی رد شد، تایمر شروع شد.")
                break
            if st["err"]:
                log(f"خطای ویجت: {st['err_text']}")
                shot(page, n, "captcha")
                if any(k in st["err_text"] for k in STOP_ON):
                    return "done", st["err_text"]
                return "retry", st["err_text"]
            if (not clicked
                    and time.time() - clicked_get >= CLICK_DELAY
                    and widget_box(page, timeout=5)):
                log("ویجت آماده شد، دارم کلیک میکنم...")
                clicked = click_widget(page)
                time.sleep(1)
                continue
            time.sleep(1)
        else:
            log("چک امنیتی در زمان مقرر تموم نشد.")
            shot(page, n, "captcha-timeout")
            return "retry", "captcha timeout"

        if not status(page)["timer"]:
            return "retry", "timer did not start"

        raw = page.locator("#timeTimer").inner_text().strip()
        if re.match(r"^\d+:\d+:\d+$", raw):
            h, m, s = (int(v) for v in raw.split(":"))
            total = h * 3600 + m * 60 + s
        elif re.match(r"^\d+:\d+$", raw):
            m, s = (int(v) for v in raw.split(":"))
            total = m * 60 + s
        else:
            total = 0
        if total <= 0:
            total = TIMER_MAX
        wait = min(total + 5, TIMER_MAX)
        log(f"تایمر {raw} = {total} ثانیه. تا {wait} ثانیه صبر میکنم...")

        end = time.time() + wait
        last = -1
        while time.time() < end:
            left = int(end - time.time())
            if left != last and left % 60 == 0:
                log(f"... {left} ثانیه مونده")
                last = left
            st = status(page)
            if st["thanks"]:
                break
            if st["err"]:
                log(f"خطا وسط تایمر: {st['err_text']}")
                shot(page, n, "timer")
                if any(k in st["err_text"] for k in STOP_ON):
                    return "done", st["err_text"]
                return "retry", st["err_text"]
            time.sleep(1)

        res = "timeout"
        end = time.time() + 60
        while time.time() < end:
            st = status(page)
            if st["thanks"]:
                res = "error" if st["bad"] else "success"
                break
            time.sleep(1)
        st = status(page)
        for item in api[-4:]:
            log(f"  api: {item[0]} {item[1]} -> {item[2]}")
        if res == "success":
            log(f"ثبت سفارش موفق: {st['msg']}")
            return "done", "success"
        if res == "error":
            log(f"سرور خطا داد: {st['msg']}")
            shot(page, n, "submit")
            if any(k in st["msg"] for k in STOP_ON + ("Completed",)):
                return "done", st["msg"]
            return "retry", st["msg"]
        log("پاسخ ثبت سفارش نیومد.")
        shot(page, n, "no-submit")
        return "retry", "submit timeout"
    except Exception as exc:
        log(f"استثناء: {exc}")
        shot(page, n, "exception")
        return "retry", str(exc)
    finally:
        try:
            page.close()
        except Exception:
            pass


def main():
    if not TARGET_LINK or "YOUR" in TARGET_LINK.upper():
        log("TARGET_LINK ست نشده! مثال: TARGET_LINK=https://t.me/mychannel")
        return 1
    if not TARGET_LINK.startswith("http"):
        log(f"TARGET_LINK باید لینک باشه: {TARGET_LINK}")
        return 1
    log(f"هدف: {SITE}")
    log(f"لینک: {TARGET_LINK}")
    last = ""
    with sync_playwright() as p:
        ctx = launch(p)
        try:
            for n in range(1, ATTEMPTS + 1):
                out, why = attempt(ctx, n)
                last = why
                if out == "done":
                    if why == "success":
                        log("همه‌چیز موفق بود.")
                        return 0
                    log(f"تلاش متوقف شد: {why}")
                    return 1
                if n < ATTEMPTS:
                    wait = 10 * n
                    log(f"تلاش بعدی بعد از {wait} ثانیه...")
                    time.sleep(wait)
        finally:
            try:
                ctx.close()
            except Exception:
                pass
    log(f"بعد از {ATTEMPTS} تلاش موفق نشدیم. آخرین دلیل: {last}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
