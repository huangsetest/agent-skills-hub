#!/usr/bin/env python3
"""Gemini API free-tier text-to-speech (single request, no retries).

Official docs: https://ai.google.dev/gemini-api/docs/speech-generation
Key is read ONLY from environment variable GEMINI_API_KEY; never logged or saved.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gm_cdp import OUTPUT_DIR, StopAndAskUser, save_bytes  # noqa: E402

# Free-tier TTS models on Gemini Developer API (v1beta), per official docs 2026-12.
# gemini-2.5-flash-preview-tts is deliberately excluded (shuts down 2027-01-30).
FREE_TTS_MODELS = {
    "gemini-3.8-flash-lite-tts": "fast / cost-efficient workhorse (free tier)",
    "gemini-3.8-flash-tts": "studio-grade fidelity (free tier)",
}
DEFAULT_MODEL = "gemini-3.8-flash-lite-tts"
API_VERSION = "v1beta"


def synthesize(
    text: str,
    voice: str = "Kore",
    style: str | None = None,
    model: str = DEFAULT_MODEL,
    language_code: str | None = None,
    out_dir: Path | None = None,
    proxy: str | None = None,
) -> str:
    if not text or not text.strip():
        raise ValueError("text 不能为空")
    if model not in FREE_TTS_MODELS:
        raise StopAndAskUser(
            f"模型 {model} 不在免费层 TTS 白名单中。允许: {', '.join(FREE_TTS_MODELS)}"
        )
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise StopAndAskUser(
            "环境变量 GEMINI_API_KEY 未设置。请自行设置免费层 API key 后重试；"
            "本 skill 不索取、不代填、不保存任何 key。\n"
            "Windows PowerShell: $env:GEMINI_API_KEY = '<你的key>'"
        )
    out_dir = (out_dir or OUTPUT_DIR).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    part = {"text": text.strip()}
    if style:
        part["speechMetadata"] = {"style": style}
    speech_config = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}
    if language_code:
        speech_config["languageCode"] = language_code
    payload = {
        "contents": [{"role": "user", "parts": [part]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": speech_config,
        },
    }
    url = (
        f"https://generativelanguage.googleapis.com/{API_VERSION}/models/"
        f"{model}:generateContent"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": key,
        },
        method="POST",
    )
    handlers = []
    px = proxy or os.environ.get("GM_PROXY")
    if px:
        handlers.append(urllib.request.ProxyHandler({"http": px, "https": px}))
    opener = urllib.request.build_opener(*handlers) if handlers else urllib.request.build_opener()

    try:
        with opener.open(req, timeout=90) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")[:800]
        if e.code == 429 or "RESOURCE_EXHAUSTED" in raw or "quota" in raw.lower():
            raise StopAndAskUser(
                "Gemini API 免费额度已用完或触发速率限制，已停止。不重试、不刷量、不升级结算。\n"
                f"响应摘要: {raw[:300]}"
            )
        if e.code in (401, 403):
            raise StopAndAskUser(
                "Gemini API key 鉴权失败或当前出口地区不可用，已停止。请检查 GEMINI_API_KEY 与网络出口。"
            )
        raise RuntimeError(f"Gemini API HTTP {e.code}: {raw[:400]}")

    if "error" in body:
        detail = json.dumps(body["error"], ensure_ascii=False)[:400]
        if "RESOURCE_EXHAUSTED" in detail or "429" in detail:
            raise StopAndAskUser("Gemini API 免费额度已用完，已停止。不重试、不刷量。")
        raise RuntimeError("Gemini API 返回错误: " + detail)

    inline = None
    for cand in body.get("candidates", []):
        for p in cand.get("content", {}).get("parts", []):
            if "inlineData" in p:
                inline = p["inlineData"]
                break
        if inline:
            break
    if not inline or not inline.get("data"):
        finish = body.get("candidates", [{}])[0].get("finishReason")
        if finish == "SAFETY":
            raise StopAndAskUser("Gemini 安全策略拦截了该文本，已停止。")
        raise RuntimeError("响应中未找到音频数据（finishReason=" + str(finish) + "）")

    audio = base64.b64decode(inline["data"])
    mime = inline.get("mimeType", "audio/wav")
    path = save_bytes(audio, mime, "gemini_tts", out_dir)
    return str(path)


def main():
    ap = argparse.ArgumentParser(description="Gemini API 免费层 TTS（一次一个任务）")
    ap.add_argument("--text", required=True, help="要合成的文字")
    ap.add_argument("--voice", default="Kore", help="预置音色，默认 Kore")
    ap.add_argument("--style", default=None, help="可选语气风格，如 cheerful and friendly")
    ap.add_argument("--language", default=None, help="可选语言代码，如 zh-CN")
    ap.add_argument("--model", default=DEFAULT_MODEL, choices=sorted(FREE_TTS_MODELS))
    ap.add_argument("--out", default=str(OUTPUT_DIR))
    ap.add_argument("--proxy", default=None, help="可选代理，如 http://127.0.0.1:10808")
    a = ap.parse_args()
    try:
        path = synthesize(a.text, a.voice, a.style, a.model, a.language, Path(a.out), a.proxy)
    except StopAndAskUser as e:
        print("STOP:", e, file=sys.stderr)
        return 2
    except Exception as e:
        print("ERROR:", e, file=sys.stderr)
        return 1
    print("OUTPUT:", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
