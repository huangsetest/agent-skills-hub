#!/usr/bin/env python3
"""google-media unified CLI. Exactly ONE task per invocation, free tier only."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gm_cdp import CDP_URL, OUTPUT_DIR, StopAndAskUser  # noqa: E402


def _single_instance_lock():
    """Prevent concurrent generations: one task at a time."""
    lock_path = Path(tempfile.gettempdir()) / "google_media_single_task.lock"
    f = open(lock_path, "a+")
    if os.name == "nt":
        import msvcrt
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            f.close()
            raise StopAndAskUser("已有 google-media 任务在运行；一次只生成一个任务，请等它结束。")
    else:
        import fcntl
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            raise StopAndAskUser("已有 google-media 任务在运行；一次只生成一个任务，请等它结束。")
    return f


def main():
    ap = argparse.ArgumentParser(prog="media.py", description="google-media: 免费额度生图 / 音乐 / 配音")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_img = sub.add_parser("image", help="Google Flow 生图（无头操作已登录浏览器）")
    p_img.add_argument("--prompt", required=True)
    p_img.add_argument("--authuser", default=os.environ.get("GM_AUTHUSER", "1"))
    p_img.add_argument("--out", default=str(OUTPUT_DIR))
    p_img.add_argument("--timeout", type=int, default=180)
    p_img.add_argument("--keep-tab", action="store_true")
    p_img.add_argument("--cdp", default=CDP_URL)

    p_mus = sub.add_parser("music", help="Google Flow Music 生成音乐")
    p_mus.add_argument("--prompt", required=True)
    p_mus.add_argument("--out", default=str(OUTPUT_DIR))
    p_mus.add_argument("--timeout", type=int, default=300)
    p_mus.add_argument("--keep-tab", action="store_true")
    p_mus.add_argument("--cdp", default=CDP_URL)

    p_tts = sub.add_parser("tts", help="Gemini API 免费层 TTS 配音")
    p_tts.add_argument("--text", required=True)
    p_tts.add_argument("--voice", default="Kore")
    p_tts.add_argument("--style", default=None)
    p_tts.add_argument("--language", default=None)
    p_tts.add_argument("--model", default="gemini-3.8-flash-lite-tts",
                       choices=["gemini-3.8-flash-lite-tts", "gemini-3.8-flash-tts"])
    p_tts.add_argument("--out", default=str(OUTPUT_DIR))
    p_tts.add_argument("--proxy", default=None)

    a = ap.parse_args()
    try:
        _lock = _single_instance_lock()
    except StopAndAskUser as e:
        print("STOP:", e, file=sys.stderr)
        return 2

    try:
        if a.cmd == "image":
            from flow_image import generate_image
            files = generate_image(a.prompt, a.authuser, Path(a.out), a.timeout, a.keep_tab, a.cdp)
        elif a.cmd == "music":
            from flow_music import generate_music
            files = generate_music(a.prompt, Path(a.out), a.timeout, a.keep_tab, a.cdp)
        else:
            from gemini_tts import synthesize
            files = [synthesize(a.text, a.voice, a.style, a.model, a.language, Path(a.out), a.proxy)]
    except StopAndAskUser as e:
        print("STOP:", e, file=sys.stderr)
        return 2
    except Exception as e:
        print("ERROR:", e, file=sys.stderr)
        return 1
    finally:
        _lock.close()

    for f in files:
        print("OUTPUT:", f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
