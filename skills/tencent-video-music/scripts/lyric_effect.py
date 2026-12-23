#!/usr/bin/env python3
"""MV 歌词字幕特效工具：probe / analyze / scaffold / render / compare。

用法：
  python3 lyric_effect.py probe   <video.mp4>
  python3 lyric_effect.py analyze <video.mp4> --out <workdir> [--fps 24]
  python3 lyric_effect.py scaffold --spec <spec.json> --out <dir> [--video <video.mp4>]
  python3 lyric_effect.py render  <dir> [--out replica.mp4] [--fps 24] [--max-frames 24]
  python3 lyric_effect.py compare <orig.mp4> <replica.mp4> <out.mp4>

依赖：ffmpeg / ffprobe、numpy、Pillow（分析）；playwright + chromium（渲染）。
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
TEMPLATE = ASSETS / "lyric_replica_template.html"
DEFAULT_FONT_SRC = ASSETS / "fonts" / "AlimamaShuHeiTi-Bold.ttf"

# 默认 spec：即《白日梦醒》案例，换片子时所有字段都可覆写
DEMO_SPEC = {
    "title": "《白日梦醒》MV 歌词字幕特效 · 复刻",
    "h1": "《白日梦醒》MV 歌词字幕特效",
    "kicker": "Lyric Subtitle FX · Replica",
    "source": "https://weixin.qq.com/sph/AbY0V5Nw2C",
    "W": 576, "H": 1024, "DUR": 24.332993,
    "LINES": ["若是我等等等", "继续等盼盼", "盼你转身", "不愿白日梦醒可",
              "会再走近", "等夜夜夜泪水一", "滴滴在心", "你送我刺骨的人",
              "就让你退退退", "为旧友", "厌厌厌到负婚", "不念旧别"],
    "SWITCH": [0, 2.417, 3.833, 5.958, 8.458, 10.250, 12.750, 14.583, 17.250, 19.750, 21.083, 23.167],
    "TRANS_DUR": 0.375,
    "FLASH1": [[3.458, 0], [3.5, .2], [3.542, .51], [3.583, .51], [3.625, .46], [3.667, .41],
               [3.708, .35], [3.75, .14], [3.792, .02], [3.833, 0]],
    "FLASH2": [[5.042, 0], [5.083, .11], [5.125, .28], [5.167, .455], [5.208, .456], [5.25, .35],
               [5.292, .29], [5.333, .15], [5.375, .03], [5.417, 0]],
    "FONT_FAMILY": "ShuHei", "FONT_PATH": "fonts/AlimamaShuHeiTi-Bold.ttf",
    "X_LEFT": 56, "BASE_SIZE": 47.5, "ADV_TARGET": 44.2, "X_SQUEEZE": 0.93,
    "BASE_Y": 796, "PITCH": 69.5,
}


# ---------------------------------------------------------------- helpers
def run(cmd, **kw):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, **kw)


def ffprobe_info(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-print_format", "json",
                                   "-show_format", "-show_streams", str(path)], text=True)
    d = json.loads(out)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    a = [s for s in d["streams"] if s["codec_type"] == "audio"]
    num, den = (v.get("r_frame_rate") or "24/1").split("/")
    fps = float(num) / float(den or 1)
    return {
        "width": int(v["width"]), "height": int(v["height"]), "fps": round(fps, 3),
        "vcodec": v.get("codec_name"), "duration": round(float(d["format"]["duration"]), 3),
        "audio": bool(a), "acodec": a[0].get("codec_name") if a else None,
    }


def encode_flags():
    """沙箱 ffmpeg 常无 libx264，退回 libopenh264。"""
    enc = run(["ffmpeg", "-hide_banner", "-encoders"]).stdout
    if "libx264" in enc:
        return ["-c:v", "libx264", "-preset", "medium", "-crf", "17"]
    return ["-c:v", "libopenh264", "-b:v", "2500k", "-maxrate", "3500k", "-bufsize", "6000k", "-g", "48"]


# ---------------------------------------------------------------- probe
def cmd_probe(args):
    print(json.dumps(ffprobe_info(args.video), ensure_ascii=False, indent=2))


# ---------------------------------------------------------------- analyze
def cmd_analyze(args):
    import numpy as np
    from PIL import Image

    video = Path(args.video)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    meta = ffprobe_info(video)
    W, H, fps, dur = meta["width"], meta["height"], meta["fps"], meta["duration"]
    res = {"meta": meta, "flash": [], "layout": {}, "motion_windows": [], "notes": []}

    # 1) 全帧平均亮度 -> 闪白
    raw = out / "_bright.raw"
    run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vf", "scale=96:170",
         "-pix_fmt", "gray", "-f", "rawvideo", str(raw)])
    a = np.fromfile(raw, dtype=np.uint8)
    n = len(a) // (170 * 96)
    a = a[:n * 170 * 96].reshape(n, 170, 96).astype(float)
    m = a.mean(axis=(1, 2))
    base, sd = float(np.median(m)), float(m.std())
    hot = np.where(m > base + max(10.0, 2.5 * sd))[0]
    # 合并间隔 <=2 帧的峰
    groups, cur = [], []
    for i in hot:
        if cur and i - cur[-1] > 3:
            groups.append(cur); cur = []
        cur.append(int(i))
    if cur:
        groups.append(cur)
    for g in groups:
        pk = max(g, key=lambda i: m[i])
        t0, t1 = (g[0] - 1) / fps, (g[-1] + 1) / fps
        alpha = round(float((m[pk] - base) / max(1.0, 255.0 - base)), 3)
        res["flash"].append({"start": round(t0, 2), "end": round(t1, 2),
                             "peak_t": round(pk / fps, 2), "peak_frame": pk + 1,
                             "peak_alpha": alpha})
    raw.unlink(missing_ok=True)

    # 2) 每 0.5s 抽帧 -> 白字带位置 / 字高 / 行距
    fdir = out / "frames"
    if fdir.exists():
        shutil.rmtree(fdir)
    fdir.mkdir()
    run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vf", "fps=2",
         "-q:v", "3", str(fdir / "f_%03d.jpg")])
    files = sorted(fdir.glob("f_*.jpg"))
    roi_top = int(H * args.roi)
    heights, pitches, lefts, xs = [], [], [], []
    samples = []
    for f in files:
        im = np.asarray(Image.open(f).convert("RGB")).astype(int)
        reg = im[roi_top:, :]
        mask = (reg[:, :, 0] > 240) & (reg[:, :, 1] > 240) & (reg[:, :, 2] > 240)
        rows = mask.sum(axis=1)
        bands, inr = [], False
        for y, c in enumerate(rows):
            if c >= 6 and not inr:
                s = y; inr = True
            if c < 6 and inr:
                if y - s >= 10:
                    xs_ = np.where(mask[s:y].any(axis=0))[0]
                    bands.append({"y0": s + roi_top, "y1": y + roi_top, "h": y - s,
                                  "x0": int(xs_.min()), "x1": int(xs_.max())})
                inr = False
        if bands:
            hs = sorted(b["h"] for b in bands)
            heights.append(hs[-1])
            lefts.append(min(b["x0"] for b in bands))
            cy = sorted((b["y0"] + b["y1"]) / 2 for b in bands)
            for d in np.diff(cy):
                if 30 <= d <= 120:
                    pitches.append(float(d))
            samples.append({"file": f.name, "bands": bands})
    res["layout"] = {
        "main_text_height_px": round(float(np.median(heights)), 1) if heights else None,
        "line_pitch_px": round(float(np.median(pitches)), 1) if pitches else None,
        "x_left_px": int(np.median(lefts)) if lefts else None,
        "roi_top": roi_top,
        "sample_frames": len(files),
    }

    # 3) 逐帧运动窗口 -> 候选换句时间点（白字掩膜的帧间变化）
    mw, mh = 96, 96
    crop_h = int(H * (1 - args.roi))
    raw = out / "_mask.raw"
    run(["ffmpeg", "-y", "-v", "error", "-i", str(video),
         "-vf", f"crop={W}:{crop_h}:0:{roi_top},scale={mw}:{mh}",
         "-pix_fmt", "gray", "-f", "rawvideo", str(raw)])
    b = np.fromfile(raw, dtype=np.uint8)
    k = len(b) // (mw * mh)
    b = b[:k * mw * mh].reshape(k, mh, mw)
    mask = (b > 236).astype(float)
    diff = np.abs(np.diff(mask, axis=0)).mean(axis=(1, 2))
    # 闪白会让整帧白字掩膜暴涨，先屏蔽闪白区间，避免把闪白误判成换句
    for fl in res["flash"]:
        diff[int(fl["start"] * fps):int(fl["end"] * fps) + 2] = 0
    thr = args.motion_thr
    idx = np.where(diff > thr)[0]
    wins, cur = [], []
    for i in idx:
        if cur and i - cur[-1] > 2:
            wins.append(cur); cur = []
        cur.append(int(i))
    if cur:
        wins.append(cur)
    for g in wins:
        if len(g) < max(2, int(fps * 0.12)):
            continue
        res["motion_windows"].append({
            "start": round(g[0] / fps, 2), "end": round((g[-1] + 1) / fps, 2),
            "dur": round((g[-1] + 1 - g[0]) / fps, 2),
            "peak_diff": round(float(diff[g].max()), 3),
        })
    raw.unlink(missing_ok=True)
    res["notes"].append(
        "motion_windows 是白字掩膜帧间变化超过阈值（默认 0.0045，可用 --motion-thr 调）且已排除闪白帧的连续区间；"
        "换句滚动通常 0.25~0.5s：首帧≈开始切换、末帧≈稳定，首个窗口落在 0s 附近多半是开场动画。"
        "歌词文本本身需查看 frames/ 拼图用视觉/OCR 抄录。")

    # 4) 抽样拼图，供视觉核对文字与样式（每 0.5s 一帧）
    try:
        wrote = []
        for si in range(0, len(files), 24):
            chunk = files[si:si + 24]
            tw = 190
            th = int(H / W * tw)
            sheet = Image.new("RGB", (6 * tw, 4 * th), (18, 18, 18))
            for i, f in enumerate(chunk):
                sheet.paste(Image.open(f).resize((tw, th)), ((i % 6) * tw, (i // 6) * th))
            p = out / f"sheet_{si // 24 + 1}.jpg"
            sheet.save(p, quality=86)
            wrote.append(p.name)
        res["sheets"] = wrote
    except Exception as e:  # noqa: BLE001
        res["notes"].append(f"sheet 生成失败: {e}")

    (out / "analysis.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("layout", "flash", "motion_windows")},
                     ensure_ascii=False, indent=2))
    print("saved:", out / "analysis.json")


# ---------------------------------------------------------------- scaffold
def cmd_scaffold(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    spec = dict(DEMO_SPEC)
    if args.spec:
        spec.update(json.loads(Path(args.spec).read_text(encoding="utf-8")))

    # 字体：模板默认引用 AlimamaShuHeiTi-Bold；其他字体放 assets/fonts 后改 spec
    font_rel = spec.get("FONT_PATH", "fonts/AlimamaShuHeiTi-Bold.ttf")
    font_name = Path(font_rel).name
    (out / "fonts").mkdir(exist_ok=True)
    if (ASSETS / "fonts" / font_name).exists():
        shutil.copy2(ASSETS / "fonts" / font_name, out / "fonts" / font_name)
    elif Path(font_rel).exists():
        shutil.copy2(font_rel, out / "fonts" / font_name)
    spec["FONT_PATH"] = f"fonts/{font_name}"

    if args.video:
        video = Path(args.video)
        shutil.copy2(video, out / "original.mp4")
        meta = ffprobe_info(video)
        spec.setdefault("W", meta["width"]); spec["W"] = spec.get("W") or meta["width"]
        spec["W"], spec["H"] = meta["width"], meta["height"]
        spec["DUR"] = meta["duration"]
        spec["subtitle"] = spec.get("subtitle") or \
            f"视频号 {meta['width']}×{meta['height']} · {meta['fps']:.0f}fps · {meta['duration']:.1f}s"
        if meta.get("audio"):
            run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vn", "-c:a", "copy",
                 str(out / "audio.m4a")])

    shutil.copy2(TEMPLATE, out / "index.html")
    (out / "config.js").write_text(
        "/* 由 lyric_effect.py scaffold 生成；改歌词/时间点/闪白就改这里 */\n"
        "window.LYRIC_CFG = " + json.dumps(spec, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8")
    (out / "replica-spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    print("scaffold ok ->", out.resolve())
    print("files:", sorted(p.name for p in out.iterdir()))


# ---------------------------------------------------------------- render
def cmd_render(args):
    from playwright.sync_api import sync_playwright

    d = Path(args.dir).resolve()
    html = d / "index.html"
    if not html.exists():
        sys.exit(f"missing {html}")
    out = Path(args.out) if args.out else d / "replica.mp4"
    fps = args.fps
    frames = d / ("_frames" if not args.keep_frames else "frames_render")
    if frames.exists():
        shutil.rmtree(frames)
    frames.mkdir(parents=True)

    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox", "--allow-file-access-from-files"])
        pg = b.new_page(viewport={"width": 620, "height": 1080}, device_scale_factor=1)
        pg.goto(html.as_uri() + "?render=1")
        pg.wait_for_function("window.__ready===true", timeout=60000)
        pg.wait_for_timeout(200)
        cfg = pg.evaluate("({DUR:__CFG.DUR,W:__CFG.W,H:__CFG.H,title:__CFG.title})")
        n = args.max_frames or int(round(float(cfg["DUR"]) * fps))
        el = pg.locator("#stage")
        for i in range(n):
            pg.evaluate(f"window.__seek({i / fps:.6f})")
            el.screenshot(path=str(frames / f"f_{i:04d}.png"))
            if i % 120 == 0:
                print(f"frame {i}/{n}", flush=True)
        b.close()
    audio = Path(args.audio) if args.audio else d / "audio.m4a"
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", str(fps), "-i", str(frames / "f_%04d.png")]
    if audio.exists():
        cmd += ["-i", str(audio)]
    cmd += encode_flags() + ["-pix_fmt", "yuv420p"]
    if audio.exists():
        cmd += ["-c:a", "aac", "-b:a", "160k", "-shortest"]
    cmd += ["-movflags", "+faststart", str(out)]
    r = run(cmd)
    if r.returncode != 0:
        sys.exit("ffmpeg failed: " + r.stderr[-800:])
    if not args.keep_frames:
        shutil.rmtree(frames, ignore_errors=True)
    print("render ok ->", out.resolve(), "| frames:", n)


# ---------------------------------------------------------------- compare
def cmd_compare(args):
    f = ASSETS / "fonts" / "AlimamaShuHeiTi-Bold.ttf"
    a_txt = args.label_a or "原片"
    b_txt = args.label_b or "复刻"
    dt = (f",drawtext=fontfile={f}:text='{a_txt}':x=18:y=18:fontsize=30:fontcolor=white:borderw=3:bordercolor=black")
    vf = (f"[0:v]scale={args.w}:{args.h}:force_original_aspect_ratio=decrease,"
          f"pad={args.w}:{args.h}:(ow-iw)/2:(oh-ih)/2,setsar=1{dt}[a];"
          f"[1:v]scale={args.w}:{args.h}:force_original_aspect_ratio=decrease,"
          f"pad={args.w}:{args.h}:(ow-iw)/2:(oh-ih)/2,setsar=1{dt.replace(a_txt, b_txt)}[b];"
          f"[a][b]hstack=inputs=2[v]")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(args.orig), "-i", str(args.replica),
           "-filter_complex", vf, "-map", "[v]", "-map", "1:a?",
           "-c:v", "libopenh264", "-b:v", "4000k", "-maxrate", "6000k", "-bufsize", "8000k",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", str(args.out)]
    r = run(cmd)
    if r.returncode != 0:
        sys.exit("ffmpeg failed: " + r.stderr[-800:])
    print("compare ok ->", Path(args.out).resolve())


# ---------------------------------------------------------------- cli
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("probe"); p.add_argument("video"); p.set_defaults(fn=cmd_probe)

    p = sub.add_parser("analyze"); p.add_argument("video"); p.add_argument("--out", required=True)
    p.add_argument("--fps", type=float, default=24.0); p.add_argument("--roi", type=float, default=0.55)
    p.add_argument("--motion-thr", type=float, default=0.0045)
    p.set_defaults(fn=cmd_analyze)

    p = sub.add_parser("scaffold"); p.add_argument("--spec"); p.add_argument("--out", required=True)
    p.add_argument("--video"); p.set_defaults(fn=cmd_scaffold)

    p = sub.add_parser("render"); p.add_argument("dir"); p.add_argument("--out")
    p.add_argument("--fps", type=int, default=24); p.add_argument("--audio")
    p.add_argument("--max-frames", type=int); p.add_argument("--keep-frames", action="store_true")
    p.set_defaults(fn=cmd_render)

    p = sub.add_parser("compare"); p.add_argument("orig"); p.add_argument("replica"); p.add_argument("out")
    p.add_argument("--label-a"); p.add_argument("--label-b")
    p.add_argument("--w", type=int, default=576); p.add_argument("--h", type=int, default=1024)
    p.set_defaults(fn=cmd_compare)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
