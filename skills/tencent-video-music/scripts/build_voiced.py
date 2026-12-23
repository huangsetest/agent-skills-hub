# -*- coding: utf-8 -*-
"""
Figure 复刻成片 · 带配音完整版
1. 按每镜配音时长动态分配镜头时长（配音 + 呼吸间隙）
2. 每镜：裁切 / 补帧30fps / 叠顶部钉子 + 底部大字
3. 配音按镜头起点精确摆放，BGM 压低做床底
4. 混音输出
"""
import subprocess, os, json, math, shutil

FF   = os.environ.get("TVM_FFMPEG") or shutil.which("ffmpeg") or os.path.join(os.path.expanduser("~"), "Downloads", "ffmpeg", "bin", "ffmpeg.exe")
W, H, FPS = 720, 1280, 30
ROOT = os.path.dirname(os.path.abspath(__file__))
BF   = os.path.join(ROOT, "build_fig")
SUB  = os.path.join(BF, "sub")
TTS  = os.path.join(BF, "tts")
PROC = os.path.join(BF, "proc")
os.makedirs(PROC, exist_ok=True)

# 呼吸间隙：句间留白
GAP_HEAD = 0.30   # 配音前留白
GAP_TAIL = 0.45   # 配音后留白
# 分镜时长上下限（秒）
MIN_SHOT, MAX_SHOT = 3.2, 7.0
# 原片素材只有 10s，最多裁到 9.6s

LINE_TEXT = {
 1:"朋友们 太科幻了", 2:"400台集体洗碗", 3:"一台犯错 399台长记性",
 4:"全球最大强化学习中心", 5:"每台配一个小厨房", 6:"拿杯子 摆盘子",
 7:"手一滑 杯子掉了", 8:"另一台稳稳抓住", 9:"上传中央服务器",
 10:"训练共同大脑Helix", 11:"5分钟同步全机群", 12:"人类还跟得上吗？",
}

def run(cmd, quiet=True):
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        print("  ERR:", (r.stderr or "")[-800:])
        return False
    return True

def probe(path):
    r = subprocess.run([FF, "-i", path, "-f", "null", "-"],
                       capture_output=True, text=True,
                       encoding="utf-8", errors="ignore")
    for line in r.stderr.splitlines():
        if "Duration:" in line:
            t = line.split("Duration:")[1].split(",")[0].strip()
            h, m, s = t.split(":")
            return int(h)*3600 + int(m)*60 + float(s)
    return 0.0

# ---------- 1. 时间轴规划 ----------
lines = json.load(open(os.path.join(TTS, "lines.json"), encoding="utf-8"))
durs  = {r["idx"]: r["dur"] for r in lines}

plan = []
for r in lines:
    i, d = r["idx"], r["dur"]
    shot = max(MIN_SHOT, min(MAX_SHOT, d + GAP_HEAD + GAP_TAIL))
    plan.append({"idx": i, "vo": d, "shot": round(shot, 3)})

total = sum(p["shot"] for p in plan)
print("=== 时间轴规划 ===")
t = 0.0
for p in plan:
    p["start"] = round(t, 3)
    t += p["shot"]
    print(f"[{p['idx']:02d}] 配音{p['vo']:5.2f}s  镜头{p['shot']:5.2f}s  "
          f"起点{p['start']:6.2f}s  余量{p['shot']-p['vo']:4.2f}s")
print(f"\n画面总长 {total:.2f}s")

# ---------- 2. 单镜处理 ----------
def proc_shot(i, shot_len, vo_len):
    raw  = os.path.join(BF, f"s{i:02d}_raw.mp4")
    out  = os.path.join(PROC, f"q{i:02d}.mp4")
    pin  = os.path.join(SUB, "pin.png")
    line = os.path.join(SUB, f"line{i:02d}.png")
    if not os.path.exists(raw):
        print(f"[{i}] 缺素材"); return None

    src = probe(raw)
    take = min(shot_len, src)          # 素材不够就只能用现有长度
    # 素材比目标短时，用最后一帧冻住补足
    pad = max(0.0, shot_len - take)

    # 字幕出现窗口：配音起点到配音结束
    t0 = GAP_HEAD * 0.5
    t1 = GAP_HEAD * 0.5 + vo_len + 0.15

    vf = (f"[0:v]trim=0:{take:.3f},setpts=PTS-STARTPTS,fps={FPS},"
          f"scale={W}:{H}:force_original_aspect_ratio=increase,"
          f"crop={W}:{H},setsar=1[base0];")
    if pad > 0.02:
        vf += f"[base0]tpad=stop_mode=clone:stop_duration={pad:.3f}[base];"
    else:
        vf += "[base0]null[base];"
    vf += (f"[1:v]scale={W}:{H}[p];[2:v]scale={W}:{H}[l];"
           f"[base][p]overlay=0:0[v1];"
           f"[v1][l]overlay=0:0:enable='between(t,{t0:.2f},{t1:.2f})'[vout]")

    cmd = [FF, "-v", "error", "-i", raw, "-i", pin, "-i", line,
           "-filter_complex", vf, "-map", "[vout]", "-an",
           "-t", f"{shot_len:.3f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20",
           "-r", str(FPS), "-pix_fmt", "yuv420p", out, "-y"]
    if run(cmd):
        print(f"[{i:02d}] ok {shot_len:.2f}s -> q{i:02d}.mp4")
        return out
    return None

if __name__ == "__main__":
    segs = []
    for p in plan:
        s = proc_shot(p["idx"], p["shot"], p["vo"])
        if not s:
            raise SystemExit(f"镜{p['idx']} 处理失败")
        segs.append(s)

    # ---------- 3. 拼接 ----------
    lst = os.path.join(PROC, "qlist.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for s in segs:
            f.write(f"file '{os.path.basename(s)}'\n")
    silent = os.path.join(PROC, "silent.mp4")
    ok = run([FF, "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
              "-c", "copy", silent, "-y"])
    print("\n拼接:", ok, probe(silent) if ok else "")
    json.dump({"plan": plan, "total": total}, open(os.path.join(BF, "plan.json"), "w"),
              ensure_ascii=False, indent=1)
