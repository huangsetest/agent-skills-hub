import sys
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright


def google_ok(u):
    return u.hostname == "myaccount.google.com"


def outlook_ok(u):
    work = {"outlook.office.com", "outlook.office365.com", "outlook.cloud.microsoft"}
    return u.path.startswith("/mail") and u.hostname in work | {"outlook.live.com"}


SITES = {
    "google": ("https://myaccount.google.com/personal-info", google_ok),
    "outlook": ("https://outlook.live.com/mail/0/", outlook_ok),
}

target = sys.argv[1] if len(sys.argv) > 1 else "all"
if target != "all" and target not in SITES:
    sys.exit("用法: check.py google|outlook|all")

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    for name in SITES if target == "all" else [target]:
        url, ok = SITES[name]
        page = browser.contexts[0].new_page()
        try:
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(6000)  # 等待跳转完成
            print(name, "LOGGED_IN" if ok(urlparse(page.url)) else "LOGGED_OUT")
        except Exception as e:
            print(name, "CHECK_FAILED", type(e).__name__)
        finally:
            page.close()
