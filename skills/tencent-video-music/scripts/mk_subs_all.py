# -*- coding: utf-8 -*-
"""12镜字幕：顶部双行钉子 + 底部逐句大字，统一 720x1280"""
from PIL import Image, ImageDraw, ImageFont
import os
OUT = "build_fig/sub"
os.makedirs(OUT, exist_ok=True)
W, H = 720, 1280
_FONTS = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")
F_BOLD = os.environ.get("TVM_FONT_BOLD") or os.path.join(_FONTS, "msyhbd.ttc")
F_REG  = os.environ.get("TVM_FONT_REG") or os.path.join(_FONTS, "msyh.ttc")

def center(d, txt, font, y, fill=(255,255,255,255), stroke=2):
    bb = d.textbbox((0,0), txt, font=font)
    tw = bb[2]-bb[0]
    x = (W-tw)//2 - bb[0]
    for dx in range(-stroke, stroke+1):
        for dy in range(-stroke, stroke+1):
            if dx*dx+dy*dy <= stroke*stroke+1:
                d.text((x+dx,y+dy), txt, font=font, fill=(0,0,0,235))
    d.text((x,y), txt, font=font, fill=fill)

# 顶部钉子（全片共用一张）
pin = Image.new("RGBA",(W,H),(0,0,0,0))
d = ImageDraw.Draw(pin)
d.rectangle([0,70, W,200], fill=(0,0,0,110))
center(d, "400台人形机器人集体洗碗!", ImageFont.truetype(F_BOLD,31), 88, stroke=2)
center(d, "一台犯错，另外399台跟着长记性", ImageFont.truetype(F_REG,23), 145, fill=(255,232,170,255), stroke=2)
pin.save(f"{OUT}/pin.png")
print("pin ok")

LINES = {
 1:"朋友们 太科幻了", 2:"400台集体洗碗", 3:"一台犯错 399台长记性",
 4:"全球最大强化学习中心", 5:"每台配一个小厨房", 6:"拿杯子 摆盘子",
 7:"手一滑 杯子掉了", 8:"另一台稳稳抓住", 9:"上传中央服务器",
 10:"训练共同大脑Helix", 11:"5分钟同步全机群", 12:"人类还跟得上吗？",
}
f_main = ImageFont.truetype(F_BOLD, 54)
for k,txt in LINES.items():
    img = Image.new("RGBA",(W,H),(0,0,0,0))
    dd = ImageDraw.Draw(img)
    center(dd, txt, f_main, H-260, stroke=3)
    img.save(f"{OUT}/line{k:02d}.png")
    print(f"line{k:02d}: {txt}")
