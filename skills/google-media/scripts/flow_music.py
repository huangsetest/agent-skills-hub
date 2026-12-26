#!/usr/bin/env python3
"""Google Flow Music (flowmusic.google -> www.flowmusic.app) via the one CDP browser.

STATUS: UI before login was verified 2026-12-26. Post-login generation UI is
NOT yet verified because Flow Music requires the user's own Google OAuth
consent. This script therefore stops at login/consent and never clicks it.
After the user authorizes once, re-run to calibrate selectors if needed.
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

FLOW_MUSIC_URL = "https://www.flowmusic.app/"


def _check_login_state(cdp: CDP) -> str:
    url = cdp.evaluate("location.href") or ""
    text = cdp.page_text()
    if "accounts.google.com" in url or "oauth/v3/consent" in url:
        raise StopAndAskUser(
            "Flow Music 停在 Google 授权页。请你在浏览器里本人点击「Continue/继续」完成授权；"
            "本 skill 不代为授权、不绕过。"
        )
    if any(k in text for k in ("Continue with Google", "使用 Google 继续", "Get free studio access")):
        raise StopAndAskUser(
            "Flow Music 弹出 Google 登录授权框。请本人点击「Continue with Google」并完成授权后重试。"
        )
    if any(k in text[:800] for k in ("Log in", "登录\n", "免费注册")) and "Log out" not in text:
        raise StopAndAskUser("Flow Music 尚未登录。请先本人完成一次 Google 登录授权。")
    check_blockers(text)
    return text


def _find_prompt_box(cdp: CDP) -> str | None:
    raw = cdp.evaluate(
        "(function(){var els=[...document.querySelectorAll('textarea,[contenteditable=true]')];"
        "var hit=els.find(e=>/song|music|prompt|describe|create|lyric|歌曲|音乐|创作|描述/i.test("
        "(e.getAttribute('placeholder')||'')+' '+(e.getAttribute('aria-label')||'')));"
        "if(!hit&&els.length===1)hit=els[0];"
        "return hit?JSON.stringify({sel:hit.tagName==='TEXTAREA'?'textarea':"
        "'[contenteditable=true]',ph:hit.getAttribute('placeholder'),aria:hit.getAttribute('aria-label')}):null;})()"
    )
    return json.loads(raw) if raw else None


def _send(cdp: CDP, box: dict):
    selector = box["sel"]
    if not cdp.evaluate(f"document.querySelector({json.dumps(selector)}).focus(); true"):
        raise RuntimeError("无法聚焦输入框")
    # Try explicit send button first; fall back to Enter.
    sent = cdp.evaluate(
        "(function(){var b=[...document.querySelectorAll('button')].find(e=>"
        "/send|generate|create|生成|发送/i.test((e.getAttribute('aria-label')||'')+' '+e.innerText)"
        "&&!e.disabled&&!/upgrade|buy|subscribe|购买|升级/i.test(e.innerText));"
        "return b?JSON.stringify({aria:b.getAttribute('aria-label'),txt:b.innerText.trim().slice(0,30)}):null;})()"
    )
    if sent:
        info = json.loads(sent)
        # Use real mouse event on the matched send button by index.
        idx = cdp.evaluate(
            "(function(){var b=[...document.querySelectorAll('button')].find(e=>"
            "e.getAttribute('aria-label')===" + json.dumps(info["aria"]) + "&&"
            "e.innerText.trim().slice(0,30)===" + json.dumps(info["txt"]) + ");"
            "return [...document.querySelectorAll('button')].indexOf(b);})()"
        )
        if idx is not None and idx >= 0 and cdp.click_selector("button", int(idx)):
            return
    for typ in ("rawKeyDown", "keyUp"):
        params = {"type": typ, "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13}
        if typ == "rawKeyDown":
            params["text"] = "\r"
        cdp.send("Input.dispatchKeyEvent", params)


def _collect_audio(cdp: CDP, out_dir: Path) -> list[str]:
    saved = []
    srcs = json.loads(
        cdp.evaluate(
            "(function(){return JSON.stringify([...document.querySelectorAll('audio[src],source[src]')]"
            ".map(e=>e.src).filter(Boolean));})()"
        )
        or "[]"
    )
    for src in srcs:
        if src.startswith("blob:"):
            continue
        try:
            mime, b64 = cdp.fetch_as_base64(src)
            saved.append(str(save_bytes(base64.b64decode(b64), mime, "flow_music", out_dir)))
        except Exception:
            pass
    return saved


def generate_music(prompt: str, out_dir: Path | None = None, timeout: int = 300,
                   keep_tab: bool = False, cdp_url: str = CDP_URL):
    if not prompt or not prompt.strip():
        raise ValueError("prompt 不能为空")
    out_dir = (out_dir or OUTPUT_DIR).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    cdp = CDP(cdp_url)
    tid = cdp.new_tab(FLOW_MUSIC_URL)
    try:
        cdp.bring_to_front()
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                _check_login_state(cdp)
                box = _find_prompt_box(cdp)
                if box:
                    break
            except StopAndAskUser:
                raise
            time.sleep(2)
        else:
            raise StopAndAskUser("未找到 Flow Music 创作输入框（可能需要先完成 Google 授权）。")

        cdp.insert_text(prompt.strip())
        _send(cdp, box)

        deadline = time.monotonic() + timeout
        files = []
        while time.monotonic() < deadline:
            time.sleep(5)
            _check_login_state(cdp)
            files = _collect_audio(cdp, out_dir)
            has_dl = cdp.evaluate(
                "!![...document.querySelectorAll('button')].find(e=>/download|下载/i.test("
                "(e.getAttribute('aria-label')||'')+' '+e.innerText))"
            )
            if files or has_dl:
                break
        if not files:
            shot = dump_screenshot_on_stop(cdp, "music_stop")
            raise StopAndAskUser(
                "Flow Music 生成已完成或仍需人工确认下载，未能自动取得音频直链。"
                f"请查看现场截图并手动下载，或把该 UI 反馈给我以校准选择器。截图: {shot}"
            )
        cdp.screenshot(out_dir / f"flow_music_screen_{time.strftime('%Y%m%d-%H%M%S')}.png")
        return files
    except StopAndAskUser as e:
        shot = dump_screenshot_on_stop(cdp, "music_stop")
        if shot and shot not in str(e):
            e.args = (str(e) + f"\n现场截图: {shot}",)
        raise
    finally:
        if not keep_tab:
            cdp.close_tab(tid)


def main():
    ap = argparse.ArgumentParser(description="Google Flow Music 免费额度生成（一次一个任务）")
    ap.add_argument("--prompt", required=True, help="歌曲描述")
    ap.add_argument("--out", default=str(OUTPUT_DIR))
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--keep-tab", action="store_true")
    ap.add_argument("--cdp", default=CDP_URL)
    a = ap.parse_args()
    try:
        files = generate_music(a.prompt, Path(a.out), a.timeout, a.keep_tab, a.cdp)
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
