# -*- coding: utf-8 -*-
"""TTS v3：自然语速（+8%），时长由画面适配，不再硬压"""
import os, subprocess, json, shutil

EDGE = os.environ.get("TVM_EDGE_TTS") or shutil.which("edge-tts") or r"C:\sd-webui-aki-v4.6\python\Scripts\edge-tts.exe"
FF   = os.environ.get("TVM_FFMPEG") or shutil.which("ffmpeg") or os.path.join(os.path.expanduser("~"), "Downloads", "ffmpeg", "bin", "ffmpeg.exe")
BASE = os.path.dirname(os.path.abspath(__file__))
OUT  = os.path.join(BASE, "build_fig", "tts")
os.makedirs(OUT, exist_ok=True)

LINES = [
    (1,  "朋友们，太科幻了。"),
    (2,  "四百台人形机器人，集体洗碗。"),
    (3,  "一台犯错，另外三百九十九台跟着长记性。"),
    (4,  "Figure 刚刚公布了，全球最大规模的机器人强化学习中心。"),
    (5,  "四百台人形机器人，每台配一个小厨房，二十四小时不停工。"),
    (6,  "自己开洗碗机、拿杯子、摆盘子。"),
    (7,  "假如这台拿杯子时手一滑，掉了。"),
    (8,  "另一台换个姿势，稳稳抓住。"),
    (9,  "每五分钟，成功和失败的经验全部上传中央服务器。"),
    (10, "训练共同大脑 Helix。"),
    (11, "再把升级后的模型，无线同步给全部四百台。"),
    (12, "它的野心，是把四百台变成数百万台。人类还跟得上吗？"),
]

VOICE = "zh-CN-YunjianNeural"
RATE  = "+8%"

def probe(path):
    r = subprocess.run([FF, "-i", path, "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    for line in r.stderr.splitlines():
        if "Duration:" in line:
            t = line.split("Duration:")[1].split(",")[0].strip()
            h, m, s = t.split(":")
            return int(h)*3600 + int(m)*60 + float(s)
    return 0.0

res = []
for idx, text in LINES:
    mp3 = os.path.join(OUT, f"v{idx:02d}.mp3")
    if os.path.exists(mp3):
        os.remove(mp3)
    subprocess.run([EDGE, "--voice", VOICE, f"--rate={RATE}",
                    "--text", text, "--write-media", mp3], check=True)
    d = probe(mp3)
    res.append({"idx": idx, "dur": round(d, 3), "text": text})
    print(f"[{idx:02d}] {d:5.2f}s  {text}")

total = sum(r["dur"] for r in res)
print(f"\n配音总长 {total:.2f}s")
with open(os.path.join(OUT, "lines.json"), "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=1)
