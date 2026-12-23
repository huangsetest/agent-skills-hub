# -*- coding: utf-8 -*-
"""
《红棉颂》深圳版复刻 - 合成脚本
按原片实测的 6 段结构，用深圳素材 + Ken Burns 运镜 + 原音轨合成
"""
import subprocess, os, json, sys

FF = "ffmpeg"
W, H, FPS = 1920, 1080, 30
ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, "assets", "raw")
BUILD = os.path.join(ROOT, "build")
os.makedirs(BUILD, exist_ok=True)

# 6 镜：对应原片实测时间轴
# (输出名, 素材文件, 起, 止, 运镜方式, 色调参数)
SHOTS = [
    # 1 0-6.7 暖调开场 亮度117-121 → 福田街景偏暖那张(L154偏亮,压一点)
    ("s1", "FUTIAN_XINSHA_ROAD,_SHENZHEN_(19).jpg.jpg", 0.0, 6.7,
     "in", "eq=brightness=-0.06:saturation=1.05,colorbalance=rm=0.04:gm=0.01:bm=-0.03"),
    # 2 6.7-13.4 中性延续 亮度120 → 福田街景(L103更接近原片121)
    ("s2", "FUTIAN_XINSHA_ROAD,_SHENZHEN_(9).jpg.jpg", 6.7, 13.4,
     "out", "eq=brightness=0.10:saturation=0.92:contrast=0.98,colorbalance=rm=0.02:gm=0.00:bm=0.03"),
    # 3 13.4-19.3 转向红 → 簕杜鹃特写(红29%绿56%)
    ("s3", "Bougainvillea_spectabilis_DSC_4556.jpg.jpg", 13.4, 19.3,
     "in", "eq=brightness=0.02:saturation=1.15,colorbalance=rm=0.08:gm=-0.02:bm=-0.06"),
    # 4 19.3-30.4 深红高潮 → 另一张簕杜鹃,压深压红
    ("s4", "Bougainvillea_spectabilis_01.JPG.jpg", 19.3, 30.4,
     "pan", "eq=brightness=-0.04:saturation=1.20:contrast=1.08,colorbalance=rm=0.12:gm=-0.04:bm=-0.10"),
    # 5 30.4-43.8 纯蓝硬切 → 深圳天际线(蓝65%),强力压红抬蓝做到"干净的蓝"
    ("s5", "Skyline_in_Shenzhen_(20250327).jpg.jpg", 30.4, 43.8,
     "out", "eq=brightness=-0.02:saturation=1.25:contrast=1.10,colorbalance=rs=-0.25:rm=-0.20:bs=0.28:bm=0.22:bh=0.10"),
    # 6 43.8-55.2 中性收尾 → 红树林(中性L117) 天际线全景
    ("s6", "Mangrove_Tree_Park_Shenzhen_China_(32897488193).jpg.jpg", 43.8, 55.2,
     "in", "eq=brightness=-0.01:saturation=0.95:contrast=0.98"),
]

def build_shot(name, src, t0, t1, move, grade):
    dur = round(t1 - t0, 3)
    frames = int(round(dur * FPS))
    srcpath = os.path.join(RAW, src)
    out = os.path.join(BUILD, f"{name}.mp4")

    # 先等比放大覆盖 16:9 画布，再居中裁切（保证任何原图尺寸都不越界）
    pre = "scale=2560:1440:force_original_aspect_ratio=increase:flags=lanczos,crop=2560:1440"

    if move == "in":
        z = f"zoompan=z='min(zoom+0.0012,1.22)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}"
    elif move == "out":
        z = f"zoompan=z='if(eq(on,1),1.22,max(zoom-0.0012,1.0))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}"
    elif move == "pan":
        # 从左向右横移
        z = f"zoompan=z='1.15':x='(iw-iw/zoom)*on/{frames}':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}"
    else:
        z = f"zoompan=z='1.1':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}"

    vf = f"{pre},{z},{grade},format=yuv420p"

    cmd = [FF, "-v", "error", "-loop", "1", "-i", srcpath,
           "-t", str(dur), "-vf", vf,
           "-c:v", "libx264", "-preset", "medium", "-crf", "19",
           "-pix_fmt", "yuv420p", "-r", str(FPS), out, "-y"]
    print(f"[{name}] {t0}-{t1} ({dur}s) <- {src[:40]} [{move}]")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("  ERR:", r.stderr[-800:])
        return None
    return out

if __name__ == "__main__":
    outs = []
    for s in SHOTS:
        o = build_shot(*s)
        if o: outs.append(o)
    json.dump(outs, open(os.path.join(BUILD, "shots.json"), "w"), indent=1)
    print(f"\n完成 {len(outs)}/{len(SHOTS)} 镜")
