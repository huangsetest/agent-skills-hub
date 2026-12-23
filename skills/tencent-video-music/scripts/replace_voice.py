#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""replace_voice.py - 视频换声音（画面/烧录字幕不动，逐句对时重配音）

原理：视频号短视频的字幕是烧在画面上的，跟着原声逐句出现。
整条重配必然错位，必须按原声逐句时间轴把新配音贴回原位。

流程：
  1. 提取 16k 单声道 WAV（带通滤波助识别）
  2. whisper-cli -osrt 出逐句 SRT（→ 建议人工修正识别错字后重跑）
  3. edge-tts 逐句合成
  4. atempo 压缩对齐时间槽（cap 防过度变声）+ adelay 贴回原时间轴
  5. 原声 60-180Hz 低通留 BGM 铺底，amix 混音
  6. 混流 + 解码/音量校验

用法（两段式，推荐）：
  python replace_voice.py original.mp4 --extract-srt          # 第一步：出 SRT
  # 人工修正 SRT 里的识别错字（如 杀风了→杀疯了），同名保存
  python replace_voice.py original.mp4 -o output.mp4          # 第二步：正式合成

一步到位（SRT 文本不修正，识别错字会照着念）：
  python replace_voice.py original.mp4 -o output.mp4 --voice zh-CN-YunxiNeural
"""
import argparse
import os
import re
import subprocess
import sys

EDGE_TTS_CANDIDATES = [c for c in [
    os.environ.get("TVM_EDGE_TTS"),
    r"C:/sd-webui-aki-v4.6/python/Scripts/edge-tts.exe",
    "edge-tts",
] if c]
WHISPER_CLI_CANDIDATES = [c for c in [
    os.environ.get("TVM_WHISPER_CLI"),
    r"C:/whisper-server/Release/whisper-cli.exe",
] if c]
WHISPER_MODEL_CANDIDATES = [c for c in [
    os.environ.get("TVM_WHISPER_MODEL"),
    r"C:/whisper-server/ggml-medium-q5_0.bin",
] if c]


def which_first(cands):
    for c in cands:
        if os.path.isabs(c) and os.path.exists(c):
            return c
        if not os.path.isabs(c):
            r = subprocess.run(["where", c], capture_output=True, text=True)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip().splitlines()[0]
    return None


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    if r.returncode != 0:
        sys.exit(f"[FAIL] {' '.join(map(str, cmd[:4]))}...\n{r.stderr[-2000:]}")
    return r


def ffprobe_duration(path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path])
    return float(r.stdout.strip())


def extract_wav(video, wav):
    run(["ffmpeg", "-y", "-v", "error", "-i", video, "-vn", "-ac", "1", "-ar", "16000",
         "-af", "highpass=f=200,lowpass=f=3500", wav])


def whisper_srt(wav, srt_prefix, cli, model):
    run([cli, "-m", model, "-l", "zh", "-f", wav, "-osrt", "-of", srt_prefix, "-sow"])
    return srt_prefix + ".srt"


TIME_RE = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")


def parse_srt(path):
    segs = []
    block = []
    for line in open(path, encoding="utf-8-sig"):
        line = line.rstrip("\n")
        if line.strip():
            block.append(line.strip())
        elif block:
            segs.append(block)
            block = []
    if block:
        segs.append(block)
    out = []
    for b in segs:
        m = TIME_RE.search(" ".join(b))
        if not m:
            continue
        g = list(map(int, m.groups()))
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        text = "".join(b[b.index([x for x in b if TIME_RE.search(x)][0]) + 1:]).strip()
        if not text:
            text = b[-1]
            idx_time = next(i for i, x in enumerate(b) if TIME_RE.search(x))
            text = "".join(b[idx_time + 1:]).strip()
        if text:
            out.append({"start": start, "end": end, "text": text})
    return out


def synth_segment(edge, text, voice, rate, out_mp3):
    run([edge, "--voice", voice, f"--rate={rate}", "--text", text, "--write-media", out_mp3])


def build_and_mix(video, segs, clips, tempos, out_path, bgm_volume, tempo_cap, total):
    inputs = ["-i", video]
    filters = []
    n = len(segs)
    for i, seg in enumerate(segs):
        inputs += ["-i", clips[i]]
        delay = int(seg["start"] * 1000)
        slot = seg["end"] - seg["start"]
        t = min(tempos[i], tempo_cap)
        tail = slot + 0.10
        filters.append(
            f"[{i+1}:a]atempo={t},aresample=48000,"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"apad=whole_dur={tail:.3f},atrim=0:{tail:.3f},"
            f"adelay={delay}|{delay}[a{i}]")
    filters.append(
        f"[0:a]aresample=48000,highpass=f=60,lowpass=f=180,volume={bgm_volume}[bgm]"
        f";[bgm]{''.join(f'[a{i}]' for i in range(n))}"
        f"amix=inputs={n+1}:duration=longest:normalize=0,alimiter=limit=0.92[outa]")
    run(["ffmpeg", "-y", "-v", "error"] + inputs +
        ["-filter_complex", ";".join(filters),
         "-map", "0:v", "-map", "[outa]", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", out_path])


def verify(path):
    run(["ffmpeg", "-v", "error", "-i", path, "-f", "null", "-"])
    r = subprocess.run(["ffmpeg", "-i", path, "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    mean = re.search(r"mean_volume: ([-\d.]+) dB", r.stderr)
    peak = re.search(r"max_volume: ([-\d.]+) dB", r.stderr)
    print(f"[VERIFY] decode OK | duration={ffprobe_duration(path):.2f}s | "
          f"mean={mean.group(1)}dB max={peak.group(1)}dB" if mean and peak else "[VERIFY] decode OK")


def main():
    ap = argparse.ArgumentParser(description="视频换声音：逐句对时重配音，画面字幕不动")
    ap.add_argument("video")
    ap.add_argument("-o", "--out", default="output_revoiced.mp4")
    ap.add_argument("--srt", help="已有 SRT（跳过 whisper）；不传则自动转写")
    ap.add_argument("--extract-srt", action="store_true", help="只提取 SRT 后退出")
    ap.add_argument("--voice", default="zh-CN-YunyangNeural")
    ap.add_argument("--rate", default="+8%", help="传法：--rate=+8%%（等号连写）")
    ap.add_argument("--bgm-volume", type=float, default=0.5)
    ap.add_argument("--tempo-cap", type=float, default=1.55)
    ap.add_argument("--workdir", default="_revoice_work")
    args = ap.parse_args()

    os.makedirs(args.workdir, exist_ok=True)
    total = ffprobe_duration(args.video)

    # 1) 时间轴
    if args.srt:
        srt_path = args.srt
        print(f"[SRT] 使用现有 {srt_path}")
    else:
        edge = which_first(EDGE_TTS_CANDIDATES)
        wav = os.path.join(args.workdir, "audio16k.wav")
        print("[ASR] 提取音频并 whisper 转写…")
        extract_wav(args.video, wav)
        srt_path = whisper_srt(wav, os.path.join(args.workdir, "timeline"),
                               which_first(WHISPER_CLI_CANDIDATES),
                               which_first(WHISPER_MODEL_CANDIDATES))
        print(f"[ASR] 完成 → {srt_path}（建议人工修正识别错字后用 --srt 重跑）")
    if args.extract_srt:
        print(f"[DONE] SRT 已生成：{srt_path}")
        return

    segs = parse_srt(srt_path)
    if not segs:
        sys.exit("[FAIL] SRT 解析为空")
    print(f"[SRT] {len(segs)} 句，总时长 {total:.2f}s")

    # 2) 逐句合成 + 压缩系数
    edge = which_first(EDGE_TTS_CANDIDATES)
    clips, tempos = [], []
    for i, seg in enumerate(segs):
        mp3 = os.path.join(args.workdir, f"seg{i:02d}.mp3")
        synth_segment(edge, seg["text"], args.voice, args.rate, mp3)
        d = ffprobe_duration(mp3)
        slot = seg["end"] - seg["start"]
        tempo = max(1.0, d / max(slot - 0.08, 0.2))
        flag = "COMPRESS" if tempo > 1 else "ok"
        print(f"  {i:02d} slot={slot:5.2f} clip={d:5.2f} tempo={tempo:5.3f} {flag}  {seg['text'][:20]}")
        clips.append(mp3)
        tempos.append(tempo)

    # 3) 混流
    print("[MIX] 对时贴回 + BGM 铺底…")
    build_and_mix(args.video, segs, clips, tempos, args.out,
                  args.bgm_volume, args.tempo_cap, total)
    verify(args.out)
    print(f"[DONE] {args.out}")


if __name__ == "__main__":
    main()
