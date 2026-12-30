#!/usr/bin/env python3
"""Get an smm8 free-order ticket via Notte cloud browser, then wait and submit it.

Turnstile blocks GitHub runner IPs, so a short Notte session (proxy + captcha
solver) is used only to pass the security check and obtain the signed ticket.
The 20-minute wait and final submit happen over plain HTTP.
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.request
from urllib.parse import urlsplit

SITE = os.getenv("SITE_URL", "https://smm8.com/free-telegram-members")
TARGET_LINK = os.getenv("TARGET_LINK", "").strip()
ATTEMPTS = int(os.getenv("ATTEMPTS", "3"))
CAPTCHA_WAIT = int(os.getenv("CAPTCHA_WAIT", "75"))
SUBMIT_URL = os.getenv("SUBMIT_URL", "https://telegramadviser.com/api/api")
HARD_STOP = ("30 minutes", "30 Minutes", "Daily", "funds", "balance", "rate")

HOOK_JS = """() => {
  window.__net = [];
  const of = window.fetch;
  window.fetch = async (...a) => {
    const r = await of(...a);
    try {
      const c = r.clone();
      c.text().then(t => window.__net.push([r.status, String(a[0]), t]));
    } catch (e) {}
    return r;
  };
  return "ok";
}"""

STATUS_JS = """JSON.stringify({
  err: (document.querySelector(".fsc-inline-error") || {}).innerText || "",
  timer: (() => {
    const e = document.querySelector(".timer-page");
    if (!e) return false;
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  })(),
  thanks: (() => {
    const e = document.querySelector(".thanks-page");
    if (!e) return false;
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  })(),
  widget: (() => {
    const e = document.querySelector(".fsc-turnstile iframe");
    if (!e) return false;
    const r = e.getBoundingClientRect();
    return r.width > 50 && r.height > 20;
  })(),
  net: (window.__net || []).filter(x => String(x[1]).indexOf("/api/start") >= 0)
})"""


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def cli(*args, timeout=120):
    p = subprocess.run(["notte", *args], capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(
            f"notte {args[0]} {args[1] if len(args) > 1 else ''} failed "
            f"({p.returncode}): {(p.stderr or p.stdout).strip()[:300]}")
    return p.stdout.strip()


def eval_js(sid, js):
    return cli("page", "eval-js", "-o", "text", "--session-id", sid, js)


def ticket_ts(ticket):
    part = ticket.split(".")[0]
    part += "=" * (-len(part) % 4)
    data = json.loads(base64.urlsafe_b64decode(part))
    return int(data["t"])


def get_ticket():
    sid = json.loads(cli("sessions", "start", "--proxy",
                         "--idle-timeout-minutes", "10",
                         "--max-duration-minutes", "15", "-o", "json"))["session_id"]
    log(f"سشن Notte: {sid}")
    try:
        cli("page", "goto", "--session-id", sid, SITE, timeout=90)
        time.sleep(2)
        eval_js(sid, HOOK_JS)
        cli("page", "fill", "--session-id", sid, "#inputOptinLinkLoggedIn", TARGET_LINK)
        cli("page", "click", "--session-id", sid, "#btnOptinLoggedIn")
        log("دکمه Get It Now زده شد، منتظر چک امنیتی...")

        deadline = time.time() + CAPTCHA_WAIT
        solved_click = False
        while time.time() < deadline:
            try:
                st = json.loads(eval_js(sid, STATUS_JS))
            except Exception as exc:
                if "CAPTCHA" in str(exc) or "captcha" in str(exc):
                    log("حل CAPTCHA در جریانه، صبر می‌کنم...")
                    time.sleep(2)
                    continue
                raise
            for status, url, body in reversed(st.get("net", [])):
                try:
                    data = json.loads(body)
                except Exception:
                    continue
                if data.get("success") and data.get("ticket"):
                    log("تیکت گرفته شد.")
                    return data["ticket"], int(data.get("wait", 1200))
                if data.get("error"):
                    return "ERR", str(data["error"])
            if st.get("err"):
                return "ERR", st["err"]
            if st.get("timer"):
                time.sleep(1)
                try:
                    st2 = json.loads(eval_js(sid, STATUS_JS))
                except Exception:
                    time.sleep(2)
                    continue
                for status, url, body in reversed(st2.get("net", [])):
                    try:
                        data = json.loads(body)
                    except Exception:
                        continue
                    if data.get("success") and data.get("ticket"):
                        log("تیکت گرفته شد (تایمر شروع شد).")
                        return data["ticket"], int(data.get("wait", 1200))
            if st.get("widget") and not solved_click and time.time() > deadline - CAPTCHA_WAIT + 10:
                log("ویجت تعاملی دیده شد؛ حل CAPTCHA...")
                try:
                    cli("page", "captcha-solve", "--session-id", sid, "cloudflare")
                except Exception as exc:
                    log(f"captcha-solve: {str(exc)[:150]}")
                solved_click = True
            time.sleep(2)
        return "ERR", "captcha timeout"
    finally:
        try:
            cli("sessions", "stop", "--session-id", sid, "--yes", timeout=60)
        except Exception as exc:
            log(f"بستن سشن: {str(exc)[:150]}")


def submit(ticket):
    body = json.dumps({"ticket": ticket}).encode()
    u = urlsplit(SITE)
    origin = f"{u.scheme}://{u.netloc}"
    req = urllib.request.Request(
        SUBMIT_URL, data=body, method="POST",
        headers={"Content-Type": "application/json",
                 "Origin": origin,
                 "Referer": SITE,
                 "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                               "AppleWebKit/537.36 (KHTML, like Gecko) "
                               "Chrome/131.0.0.0 Safari/537.36"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            text = resp.read().decode("utf-8", "replace")
            log(f"پاسخ ثبت: HTTP {resp.status} {text[:300]}")
            data = json.loads(text)
            return bool(data.get("success")), str(data.get("error") or data.get("message") or text[:300])
    except Exception as exc:
        log(f"خطای ثبت: {exc}")
        return False, str(exc)


def main():
    if not TARGET_LINK or "YOUR" in TARGET_LINK.upper():
        log("TARGET_LINK ست نشده!")
        return 1
    if not TARGET_LINK.startswith("http"):
        log(f"TARGET_LINK باید لینک باشه: {TARGET_LINK}")
        return 1
    if not os.getenv("NOTTE_API_KEY") and "Signed in" not in cli("auth", "status"):
        log("NOTTE_API_KEY ست نشده و CLI لاگین نیست.")
        return 1

    get_only = "--get-only" in sys.argv
    log(f"هدف: {SITE}")
    log(f"لینک: {TARGET_LINK}")

    last = ""
    ticket = wait = None
    for n in range(1, ATTEMPTS + 1):
        log(f"تلاش {n}/{ATTEMPTS}: گرفتن تیکت با Notte...")
        try:
            res, val = get_ticket()
        except Exception as exc:
            res, val = "ERR", str(exc)
        if res == "ERR":
            last = val
            log(f"ناموفق: {last}")
            if any(k in last for k in HARD_STOP):
                log(f"محدودیت سایت: {last}")
                return 1
            if n < ATTEMPTS:
                time.sleep(8 * n)
            continue
        ticket, wait = res, val
        break

    if not ticket:
        log(f"بعد از {ATTEMPTS} تلاش موفق نشدیم. آخرین دلیل: {last}")
        return 1

    if get_only:
        log(f"ticket: {ticket}")
        log(f"wait: {wait}")
        return 0

    ready = ticket_ts(ticket) + wait + 3
    left = ready - time.time()
    log(f"تیکت صادر شد؛ {max(0, int(left))} ثانیه تا ثبت صبر می‌کنم...")
    last_mark = -1
    while True:
        left = ready - time.time()
        if left <= 0:
            break
        if int(left) // 60 != last_mark:
            last_mark = int(left) // 60
            log(f"... {int(left)} ثانیه مونده")
        time.sleep(min(30, left))

    ok, msg = submit(ticket)
    if ok:
        log("ثبت سفارش موفق بود.")
        return 0
    log(f"ثبت ناموفق: {msg}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
