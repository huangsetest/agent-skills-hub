# -*- coding: utf-8 -*-
"""
Figure 复刻成片合成
1. 每镜裁到 5s（豆包出 10s）
2. 补帧到 30fps（豆包 24fps → 原片 30fps）
3. 叠加顶部钉子 + 底部大字
4. 拼接成 60s 成片
"""
import subprocess, os, sys, json

FF = "ffmpeg"
W, H, FPS = 720, 1280, 30
ROOT = os.path.dirname(os.path.abspath(__file__))
BF = os.path.join(ROOT, "build_fig")
SUB = os.path.join(BF, "sub")
os.makedirs(os.path.join(BF, "proc"), exist_ok=True)

LINE_TEXT = {
 1:"朋友们 太科幻了", 2:"400台集体洗碗", 3:"一台犯错 399台长记性",
 4:"全球最大强化学习中心", 5:"每台配一个小厨房", 6:"拿杯子 摆盘子",
 7:"手一滑 杯子掉了", 8:"另一台稳稳抓住", 9:"上传中央服务器",
 10:"训练共同大脑Helix", 11:"5分钟同步全机群", 12:"人类还跟得上吗？",
}

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("  ERR:", r.stderr[-600:])
        return False
    return True

def proc_shot(i):
    """单镜处理：裁5s + 补帧30fps + 叠字幕"""
    raw = os.path.join(BF, f"s{i:02d}_raw.mp4")
    out = os.path.join(BF, "proc", f"p{i:02d}.mp4")
    if not os.path.exists(raw):
        print(f"[{i}] 缺素材 {raw}")
        return None
    pin = os.path.join(SUB, "pin.png")
    line = os.path.join(SUB, f"line{i:02d}.png")

    cmd = [FF, "-v", "error", "-i", raw,
           "-i", pin, "-i", line,
           "-filter_complex",
           f"[0:v]trim=0:5,setpts=PTS-STARTPTS,fps={FPS},scale={W}:{H}[base];"
           f"[1:v]scale={W}:{H}[p];"
           f"[2:v]scale={W}:{H}[l];"
           f"[base][p]overlay=0:0[v1];"
           f"[v1][l]overlay=0:0:enable='between(t,0.2,4.8)'[vout]",
           "-map", "[vout]", "-an",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20",
           "-r", str(FPS), "-pix_fmt", "yuv420p", out, "-y"]
    if run(cmd):
        print(f"[{i}] ok -> p{i:02d}.mp4")
        return out
    return None

def concat(paths, out):
    lst = os.path.join(BF, "proc", "list.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for p in paths:
            f.write(f"file '{os.path.basename(p)}'\n")
    cmd = [FF, "-v", "error", "-f", "concat", "-safe", "0",
           "-i", lst, "-c", "copy", out, "-y"]
    return run(cmd)

if __name__ == "__main__":
    done = []
    for i in range(1, 13):
        p = proc_shot(i)
        if p: done.append(p)
    print(f"\n处理完成 {len(done)}/12")
    if len(done) == 12:
        final = os.path.join(ROOT, "Figure复刻_成片.mp4")
        if concat(done, final):
            print("成片:", final)
    json.dump(done, open(os.path.join(BF, "done.json"), "w"), indent=1)
