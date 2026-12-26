#!/usr/bin/env python3
"""Google Flow text-to-image via the single already-logged-in CDP browser.

Flow free tier: 50 daily credits without a Google AI subscription.
Never clicks Upgrade / Buy credits / Subscribe, never retries on quota errors.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gm_cdp import (  # noqa: E402
    CDP,
    CDP_URL,
    OUTPUT_DIR,
    StopAndAskUser,
    check_blockers,
    dump_screenshot_on_stop,
    save_bytes,
)

FLOW_URL = "https://flow.google.com/?authuser={authuser}"
PROMPT_BOX = '[aria-label="Describe the image you want"]'
GENERATE_BTN = 'button[aria-label="Start generation"]'


def _wait_ready(cdp: CDP, timeout: int = 60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        text = cdp.page_text()
        check_blockers(text)
        if "Experience and shape AI tools for creativity" in text:
            raise StopAndAskUser(
                "Flow 出现首次欢迎/隐私确认弹窗，已从截图保存现场。请你手动点完一次，之后脚本即可复用登录态。"
            )
        if "Review our privacy policy" in text or "Things to know" in text:
            raise StopAndAskUser("Flow 出现隐私政策确认，请你手动确认一次（涉及账号设置，脚本不代点）。")
        if "Create Image" in text or "What should we create" in text or "Let's create an image" in text:
            return text
        time.sleep(2)
    raise StopAndAskUser("等待 Google Flow 主界面超时，请截图确认页面状态。")


def _result_images(cdp: CDP) -> list[str]:
    raw = cdp.evaluate(
        "(function(){return JSON.stringify([...document.querySelectorAll('img')]"
        ".filter(e=>e.naturalWidth>400 && e.src && e.src.startsWith('http'))"
        ".map(e=>e.src));})()"
    )
    return json.loads(raw or "[]")


def generate_image(prompt: str, authuser: str = "1", out_dir: Path | None = None,
                   timeout: int = 180, keep_tab: bool = False, cdp_url: str = CDP_URL):
    if not prompt or not prompt.strip():
        raise ValueError("prompt 不能为空")
    out_dir = (out_dir or OUTPUT_DIR).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    cdp = CDP(cdp_url)
    tid = cdp.new_tab(FLOW_URL.format(authuser=authuser))
    try:
        cdp.bring_to_front()
        _wait_ready(cdp)

        # Enter the "Create Image" quick action if we are on the homepage.
        if cdp.evaluate("!!document.querySelector('.quick-action-card-title')"):
            js = (
                "(function(){var t=[...document.querySelectorAll('.quick-action-card-title')]"
                ".find(e=>e.innerText.trim()==='Create Image');"
                "if(!t)return false;(t.closest('button,.quick-action-card')||t).click();return true;})()"
            )
            if not cdp.evaluate(js):
                raise StopAndAskUser("首页未找到 Create Image 入口，请手动确认页面。")
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if cdp.evaluate(f"!!document.querySelector({json.dumps(PROMPT_BOX)})"):
                    break
                check_blockers(cdp.page_text())
                time.sleep(1)
            else:
                raise StopAndAskUser("生图输入框未出现，请手动确认页面。")

        before = set(_result_images(cdp))
        cdp.evaluate(f"document.querySelector({json.dumps(PROMPT_BOX)}).focus()")
        cdp.insert_text(prompt.strip())
        typed = cdp.evaluate(f"document.querySelector({json.dumps(PROMPT_BOX)}).innerText")
        if prompt.strip() not in (typed or ""):
            raise RuntimeError("提示词未成功填入输入框")

        # Exactly ONE generation per invocation. Real mouse event required.
        if not cdp.click_selector(GENERATE_BTN):
            raise StopAndAskUser("生成按钮不可用，可能是额度或风控提示，请查看截图。")

        deadline = time.monotonic() + timeout
        ready = False
        while time.monotonic() < deadline:
            time.sleep(4)
            text = cdp.page_text()
            check_blockers(text)
            if re_download_button(cdp) and (set(_result_images(cdp)) - before):
                ready = True
                break
        if not ready:
            shot = dump_screenshot_on_stop(cdp, "image_timeout")
            raise StopAndAskUser(f"等待生图结果超时（{timeout}s）。截图: {shot}")

        # Capture screenshot of the finished result for evidence.
        time.sleep(2)
        cdp.screenshot(out_dir / f"flow_image_screen_{time.strftime('%Y%m%d-%H%M%S')}.png")

        new_srcs = [s for s in _result_images(cdp) if s not in before]
        if not new_srcs:
            raise RuntimeError("未找到新生成的图片")
        saved = []
        for idx, src in enumerate(new_srcs, 1):
            mime, b64 = cdp.fetch_as_base64(src)
            p = save_bytes(base64.b64decode(b64), mime, f"flow_image_{idx}", out_dir)
            saved.append(str(p))
        return saved
    except StopAndAskUser as e:
        shot = dump_screenshot_on_stop(cdp, "image_stop")
        if shot:
            e.args = (str(e) + f"\n现场截图: {shot}",)
        raise
    finally:
        if not keep_tab:
            cdp.close_tab(tid)


def re_download_button(cdp: CDP) -> bool:
    return bool(cdp.evaluate('!!document.querySelector(\'button[aria-label="Download"]\')'))


def main():
    ap = argparse.ArgumentParser(description="Google Flow 免费生图（一次一个任务）")
    ap.add_argument("--prompt", required=True, help="图片描述")
    ap.add_argument("--authuser", default=os.environ.get("GM_AUTHUSER", "1"))
    ap.add_argument("--out", default=str(OUTPUT_DIR))
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--keep-tab", action="store_true")
    ap.add_argument("--cdp", default=CDP_URL)
    a = ap.parse_args()
    try:
        files = generate_image(a.prompt, a.authuser, Path(a.out), a.timeout, a.keep_tab, a.cdp)
    except StopAndAskUser as e:
        print("STOP:", e, file=sys.stderr)
        return 2
    except Exception as e:
        print("ERROR:", e, file=sys.stderr)
        return 1
    for f in files:
        print("OUTPUT:", f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
