# -*- coding: utf-8 -*-
"""最终混音：12 段配音按时间轴摆放 + BGM 压低铺底"""
import subprocess, os, json, shutil

FF   = os.environ.get("TVM_FFMPEG") or shutil.which("ffmpeg") or os.path.join(os.path.expanduser("~"), "Downloads", "ffmpeg", "bin", "ffmpeg.exe")
ROOT = os.path.dirname(os.path.abspath(__file__))
BF   = os.path.join(ROOT, "build_fig")
PROC = os.path.join(BF, "proc")
TTS  = os.path.join(BF, "tts")

plan = json.load(open(os.path.join(BF, "plan.json"), encoding="utf-8"))["plan"]
silent = os.path.join(PROC, "silent.mp4")
bgm    = os.path.join(BF, "bgm.wav")

# 每个配音用 adelay 定位 + 轻微压缩，再合并
inputs  = ["-i", silent, "-i", bgm]
filters = []
labels  = []
for i, p in enumerate(plan):
    idx = p["idx"]
    mp3 = os.path.join(TTS, f"v{idx:02d}.mp3")
    if not os.path.exists(mp3):
        print(f"缺 {mp3}"); continue
    inputs += ["-i", mp3]
    start_ms = int(p["start"] * 1000)
    # 配音音量 +0dB，轻微压缩防爆
    filters.append(f"[{i+2}:a]aresample=48000,adelay={start_ms}|{start_ms},"
                   f"acompressor=threshold=-12dB:ratio=3:attack=20:release=150:makeup=1.2[v{i}]")
    labels.append(f"[v{i}]")

# BGM：压低 + 轻微淡入淡出
n_vo = len(plan)
filters.append(f"[1:a]aresample=48000,volume=0.16,"
               f"afade=t=in:st=0:d=1.0,afade=t=out:st={p['start']+p['shot']-1.2:.2f}:d=1.2[bg]")

# 全部人声先混合
if labels:
    filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0[voicemix]")
    filters.append("[voicemix][bg]amix=inputs=2:normalize=0:duration=first[aout]")
else:
    filters.append("[bg]anull[aout]")

out = os.path.join(ROOT, "Figure复刻_成片_完整版.mp4")
cmd = [FF, "-v", "error", "-y", *inputs,
       "-filter_complex", ";".join(filters),
       "-map", "0:v", "-map", "[aout]",
       "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
       "-t", "58.90", out]

print("混音中...")
r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
if r.returncode != 0:
    print("ERR:", r.stderr[-1200:])
else:
    # 校验
    p = subprocess.run([FF, "-i", out, "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    for line in p.stderr.splitlines():
        if "Duration:" in line:
            print("OK", line.strip())
    print("输出:", out, os.path.getsize(out)//1024//1024, "MB")
