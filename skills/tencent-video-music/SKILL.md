---
name: Tencent video music
description: 微信视频号与短视频全链路工具箱——视频号下载、听歌识曲、完整版音乐拉取、MV 歌词字幕特效复刻、短视频成片复刻、视频换声音（逐句对时重配音）。当用户说「复刻这条视频」「把视频号视频做一遍」「按这个模板出片」「视频复刻」「做成同款视频」「这段 MP3/视频是什么歌」「帮我下完整版」「视频号里的 BGM 是什么」「这个 MV 的歌词字幕特效怎么做」「下载视频号原片/音频」「给这个视频换个声音」「换配音」「AI 配音这个视频」时触发。由 video-recreation + music-identify-download 合并而来。
agent_created: true
---

# Tencent video music · 视频号 / 音乐 / 短视频复刻全流程

> 合并自 `video-recreation` 与 `music-identify-download`（2026-12-24），统一覆盖「视频号下载 → 识曲/拉音乐 → 拆解 → 复刻成片」。

## 0. 场景路由

| 用户诉求 | 入口 |
| --- | --- |
| 视频号链接 → 拿视频/音频 | **Part 0 首选 wxchannels-down（3888），Part C 备选 media-parser（8051）** |
| 复刻这条视频号 / 短视频成片 | **Part D**（先下载 → 拉片 → 资产生成/程序化卡片 → 字幕 → TTS → 混音 → 校验） |
| 这段 MP3 / 视频片段是什么歌 | Part A §A.3.1 `identify`（ShazamIO，两次确认） |
| 完整版去哪下 / 帮我下下来 | Part A §A.3.2–A.3.4 `search` → `download` → `verify` |
| 视频号里的 BGM 是什么 | 先 Part 0/C 下原片 → 抽音轨 → Part A §A.3.1 |
| 这个 MV 的歌词字幕特效怎么做 / 复刻一个 | Part B §B.2 拆解 → §B.3 复刻（模板+脚本直接出片） |
| **给视频换个声音 / 换配音（画面字幕不动）** | **Part F：`replace_voice.py` 逐句对时重配音** |
| 音频转码、抽音轨、校验 | `ffmpeg` + `ffprobe` 全程解码校验 |
| **Cookie 失效 / 没有登录态 / 元宝 401** | **Part E：`node scripts/yuanbao_login.js` 拉起浏览器自行获取登录态（手机号+验证码或扫码），自动写入两处配置** |
| 多步任务执行 | **按「任务拆分 1-4」规范执行：先拆 4 步编号清单，每完成一项立即打勾输出** |

## 0.1 任务执行规范（所有任务默认适用）

1. **先拆再干**：收到任务后先输出编号清单（`⬜ 1. / 2. / 3. / 4.`），再动手第 1 步。
2. **完成即打勾**：每完成一项立即输出 `✅` 并简述验收证据；失败不打勾，说明卡点与下一步。
3. **打断细分**：中途被插话改要求时保留上层编号，细拆为 N.1/N.2 继续，不重排已完成项。
4. **登录态获取场景**（Part E）按固定 4 步走：
   - ⬜ 1 启动无头/半自动浏览器拉登录页 → ⬜ 2 用户给手机号（自动填入）→ ⬜ 3 用户给短信验证码（自动填入提交）→ ⬜ 4 抓取 hy_user/hy_token 写回 accounts.json + media-parser/.env 并接口验证

**目录结构：**

```
tencent-video-music/
├── SKILL.md
├── scripts/
│   ├── identify_and_download.py   ← Part A（识别/搜索/下载/校验）
│   ├── yuanbao_login.js           ← Part E（元宝登录态自动获取，写回两处配置）
│   ├── lyric_effect.py            ← Part B（probe/analyze/scaffold/render/compare）
│   ├── build_final.py / build_shots.py / build_voiced.py
│   ├── mix_audio.py / mk_subs_all.py / mk_tts.py   ← Part D
│   └── replace_voice.py            ← Part F（视频换声音：逐句对时重配音）
├── assets/lyric_replica_template.html             ← Part B Canvas 模板
├── examples/bai-ri-meng-xing.spec.json            ← Part B 示例 spec
└── references/
    ├── mv-lyric-effect-case.md    ← Part B 实测案例
    ├── 分镜脚本_模板.md            ← Part D 分镜模板
    └── 踩坑记录.md                ← Part D 踩坑汇总
```

Part A 依赖（⚠️ 清华源没有这些包，**必须用官方源**）：

```bash
python -m pip install shazamio pycryptodome tzdata -i https://pypi.org/simple
```

**跨机可移植配置（可选环境变量，均有本机默认回退）**：

| 变量 | 用途 |
| --- | --- |
| `TVM_FFMPEG` | ffmpeg 可执行文件路径（默认 PATH → `~/Downloads/ffmpeg/bin/ffmpeg.exe`） |
| `TVM_EDGE_TTS` | edge-tts 可执行文件路径 |
| `TVM_WHISPER_CLI` / `TVM_WHISPER_MODEL` | whisper-cli 与模型路径 |
| `TVM_WXCHANNELS_DIR` | wxchannels-down 服务目录（含 `accounts.json`） |
| `TVM_MEDIA_PARSER_DIR` | media-parser 服务目录（含 `.env`） |
| `TVM_FONT_BOLD` / `TVM_FONT_REG` | 字幕粗/常规字体路径 |

> 凭证红线：`accounts.json`、`.env`（`YUANBAO_COOKIE`）、浏览器 Cookies 副本均为明文个人凭证，**只能留在本机，永不入库**。

---

## Part 0 · 视频号下载（双通道，优先 wxchannels-down）

视频号 `https://weixin.qq.com/sph/{id}` 短链重定向到 `channels.weixin.qq.com/finder-preview/pages/sph?id=`，**无公开下载 API**，yt-dlp 报 `Unsupported URL`。两条本地通道均已实测打通：

### 0.1 首选：wxchannels-down（端口 3888，本机已常备）

目录：`%TVM_WXCHANNELS_DIR%`（默认 `~/WorkBuddy/2026-12-23-20-23-23/wxchannels-down`）
（核心依赖腾讯元宝 `yuanbao.tencent.com/api/weixin/get_parse_result` + 账号池 cookie，需先在本机配好 `accounts.json`）

```bash
cd "$TVM_WXCHANNELS_DIR"   # Windows PowerShell: cd $env:TVM_WXCHANNELS_DIR
node server.js                      # 后台常驻
curl -s http://127.0.0.1:3888/api/status   # {"ready":true,"totalAccounts":1,"activeAccounts":1}
curl -s -X POST http://127.0.0.1:3888/api/parse -H "Content-Type: application/json" \
  -d '{"url":"https://weixin.qq.com/sph/xxxx"}' -o parse.json
python -c "import json;open('vurl.txt','w').write(json.load(open('parse.json'))['data']['feed']['videoUrl'])"
curl -s -G "http://127.0.0.1:3888/api/download" --data-urlencode "url@vurl.txt" -o original.mp4
```

- 路由：`POST /api/parse`（解析）+ `GET /api/download`（流式代理下载）+ `GET /api/status`
- 返回字段：`feed.description`（标题）、`author.nickname`、`feed.videoUrl` / `rawVideoUrl` / `previewVideoUrl`、`originSizeText`
- 坑：
  - cookie 在 **`.tencent.com` 域**（不是 `yuanbao.tencent.com` 域），从已登录浏览器按 `.tencent.com` 过滤取 `hy_user`/`hy_token`
  - `accounts.json` **不热加载**，改完必须 `taskkill //F //IM node.exe` 重启服务
  - 下载后的 mp4 可能是加密流（XOR + WASM key / ISAAC-64），直链播放器打不开，但 ffmpeg 可正常处理；2026-12-24 实测一遍过，ffprobe 正常识别 HEVC/AAC
- 官方识别稿：`WebFetch https://weixin.qq.com/sph/{id}` 可拿到机器识别的口播稿 + 屏幕文字，是模型看不了图时的关键素材

### 0.2 备选：media-parser（端口 8051，纯链接解析）

详见 Part C。适合 wxchannels-down 账号池失效时顶上；不装证书、不开微信客户端。

### 0.3 拿到原片后抽音轨

```bash
ffmpeg -y -v error -i original.mp4 -vn -c:a copy audio.m4a
ffmpeg -y -v error -i audio.m4a -c:a libmp3lame -b:a 320k -ar 44100 out.mp3
```

---

## Part A · 听歌识曲与完整版音乐拉取

### A.1 能力范围

| 用户诉求 | 做法 |
| --- | --- |
| 这段 MP3 叫什么名字 | ShazamIO 听歌识曲（免密钥），至少识别 2 次（整段 + 中段）确认 |
| 完整版去哪下载 | 优先开源 `musicdl` 从正规平台拉取；同时给出 QQ音乐/酷我/Shazam 官方页 |
| 把完整版拉下来 | `musicdl` 精确匹配歌名+歌手下载，FLAC 源转 320 kbps MP3 并写 ID3 标签 |
| 音频转码、抽音轨、校验 | ffmpeg + ffprobe 全程解码校验 |

### A.2 依赖

- `pip3 install shazamio musicdl`（走代理，见底部「网络」）
- `ffmpeg` / `ffprobe`
- ShazamIO 基于逆向 Shazam API，**无需 API Key**

### A.3 标准流程

#### A.3.1 识别歌名

```bash
python scripts/identify_and_download.py identify "<音频文件>"
ffmpeg -y -v error -ss 3 -t 12 -i "<音频文件>" -ac 1 -ar 44100 /tmp/clip_mid.wav
python scripts/identify_and_download.py identify /tmp/clip_mid.wav
```

两次返回同一 `title` / `subtitle` / Shazam track ID 才算确认。不要只凭视频文案猜歌名（实测：文案含「人生走上坡路」但实为 Fancy《Go West》）。

> **识别不到时怎么判断是"库中没有"还是"链路坏了"**：看原始返回是否含 `tagid`。
> - 有 `tagid` 但 `matches: []` → **API 通、曲库里没这首**。戏腔/翻唱/自录版大量属于此类（2026-12-23 实测：戏腔版《我们都挺好》在 5/30/60/105/150s 五个位置全部无匹配）。
>   此时**不要继续换位置硬试**，直接告知用户"Shazam 无此曲"，并改从画面/文案/作者名推断。
> - 返回异常或报错 → 才是网络/版本问题。

#### A.3.2 查找来源

```bash
python scripts/identify_and_download.py search "Fancy Go West"
```

默认源：`MiguMusicClient, NeteaseMusicClient, QQMusicClient, KuwoMusicClient, QianqianMusicClient`；某源 0 条就换源。

#### A.3.3 下载完整版

```bash
python scripts/identify_and_download.py download "Fancy Go West" \
  --artist "Fancy" --title "Go West" --out /workspace/downloads
```

精确匹配歌名与歌手；`musicdl` 可能拉回 FLAC，脚本自动转 320 kbps MP3 并写 `title`/`artist`/`album` 标签。

#### A.3.4 验证

`verify` 输出 `ffprobe` 元信息 + `ffmpeg -f null -` 全程解码。通过标准：时长符合预期、`DECODE_CHECK: OK`。

### A.4 坑位

| 现象 | 原因 | 解法 |
| --- | --- | --- |
| `musicdl -k "..."` 卡交互界面 | CLI 会打开选择 UI | 用 Python API / 本脚本 |
| 搜到多条翻唱/remix | 关键词过宽 | `--artist` + `--title` 精确过滤 |
| 下载的是 `.flac` | 默认最高音质 | ffmpeg 转 320k MP3，保留 FLAC 备份 |
| 片段加速/升调导致包络相关低 | 剪辑处理 | 以 ShazamIO 两次识别为准 |
| ShazamIO 报 unclosed session | 未关 session | `finally: await s.close()` |
| `pip install shazamio` 报 `No matching distribution` | **清华源没有该包** | 改用 `-i https://pypi.org/simple` |
| `musicdl` 安装卡死 >9 分钟 | 重依赖需编译 | 只要音频就直接走 Part 0 直链，别装 |
| `ModuleNotFoundError: tzdata` / 时区报错 | Windows 无时区库 | `pip install tzdata` |

### A.5 参考项目

`shazamio/ShazamIO`、`CharlesPikachu/musicdl`、`guohuiyuan/go-music-dl`、`0xHJK/music-dl`

---

## Part B · 视频号 MV 歌词字幕特效拆解复刻

> 完整案例（《白日梦醒》24.3s 竖屏 MV 的实测参数表、12 句时间轴、剪映复现步骤）见 `references/mv-lyric-effect-case.md`；可运行 spec 见 `examples/bai-ri-meng-xing.spec.json`。

### B.1 下载视频号原片

走 Part 0（wxchannels-down 3888）或 Part C（media-parser 8051）；paste2vid.com 仅作末位应急（有每日免费配额）。

### B.2 拆解（先量后做，不靠目测）

```bash
python scripts/lyric_effect.py probe   mv.mp4
python scripts/lyric_effect.py analyze mv.mp4 --out work/   # 产出 analysis.json + frames/ + sheet_*.jpg
```

`analyze` 自动产出：

| 指标 | 来源 |
| --- | --- |
| 分辨率 / fps / 时长 / 编码 | `probe` |
| 白字主行字墨高、行距、左缘 x | 每 0.5s 抽帧，阈值 >240 的白像素行带统计 |
| 闪白区间 / 峰值 α | 全帧平均亮度曲线相对中位数抬升 |
| 换句滚动窗口（≈每句起止时刻） | 白字掩膜帧间差分（已屏蔽闪白帧），阈值 `--motion-thr`（默认 0.0045） |
| 歌词文本 | 看 `work/frames/` 或 `sheet_*.jpg` 抄录（原片常机械断句，照抄不改） |

还需人工看帧确认的样式项（写进复刻 spec）：

- 字体形态：超粗几何黑体？圆体？→ 选开源近似体（阿里妈妈数黑体 Bold 最常用，备选抖音美好体 Bold）
- 投影：`shadowColor/Blur/Offset`（是柔和 drop-shadow 不是描边）
- 逐行缩放/透明度/景深模糊（主行 1.0，其余约 0.545×，外圈 0.6–1.3px 模糊）
- 转场：闪白（在字幕层**之下**）、开场缩放+模糊、结尾淡出到黑
- 贴纸：CD 圆片 / 气泡等，核实透明度

### B.3 复刻（模板 + 脚本，产出可交互页与成片）

```bash
cp examples/bai-ri-meng-xing.spec.json my.spec.json   # 改 LINES / SWITCH / FLASH1 / FLASH2 / 字体参数
python scripts/lyric_effect.py scaffold --spec my.spec.json --out /workspace/my-effect --video mv.mp4
python scripts/lyric_effect.py render /workspace/my-effect --out /workspace/my-effect/replica.mp4
python scripts/lyric_effect.py compare mv.mp4 /workspace/my-effect/replica.mp4 /workspace/my-effect/compare.mp4
```

`index.html` 直接双击可看：播放（原声对时）、0.25×/0.5× 慢放、时间轴分段、参考线、原片对照；
`?render=1` 只留 576×1024 舞台并暴露 `window.__seek(t)` 供逐帧出片。

**spec 关键字段**：`W/H/DUR`、`LINES[]`、`SWITCH[]`（每句开始切换的秒）、`TRANS_DUR`（实测约 0.375）、
`FLASH1/FLASH2`（`[t, alpha]` 关键帧，没有就 `[]`）、`FONT_FAMILY/FONT_PATH`、
`X_LEFT/BASE_SIZE/ADV_TARGET/X_SQUEEZE`、`BASE_Y/PITCH`（槽位基线与行距）。

### B.4 实现要点（Canvas 复刻时踩过的坑）

- **槽位**：4 个固定槽位（上一行 / 主行 / 下一行 / 下下行），间距 ≈69.5px，主行 y≈796；换句整体上移一格 + `easeOutQuad`。
- **投影**：`ctx.shadowBlur/Offset` 是设备像素，**不受 CTM 缩放影响**，按 `S=2` 超采样时参数要 ×2。
- **景深模糊**：`ctx.filter=blur(px)` 会受缩放影响，要写 `blur(px / scale)` 抵消。
- **绘制顺序**：非主行先画、主行最后画，否则主行阴影会糊住上一行的白字。
- **闪白层级**：闪白层画在背景之后、字幕之前（`drawBackground → drawFlash → drawDecor → drawLyrics`），峰值帧字幕阴影仍然深黑。
- **闪白与换句不同步**：案例里两次闪白都是剪辑卡点，不要绑到 `SWITCH` 上。
- **字距**：原片字距压紧（步进 ≈0.92×字号），模板用 `X_SQUEEZE + ADV_TARGET` 对齐整句宽度；粗黑体做 0.93 横向压缩最像原片。
- **闪白检测与换句检测冲突**：闪白会把白字掩膜差分抬高，必须先屏蔽闪白区间再找换句窗口。
- **编码**：沙箱 ffmpeg 常无 libx264，脚本自动退回 `libopenh264`（`-b:v 2500k -g 48`）。

---

## Part C · 视频号下载（media-parser 纯链接解析，备选）

> 2026-12-24 实测打通。**不装证书、不开微信客户端、不受第三方解析站配额限制**，给个链接就出直链。

### C.1 为什么用它

| 方案 | 要开微信 | 要装证书 | 有配额 | 可靠性 |
| --- | --- | --- | --- | --- |
| wxchannels-down（Part 0） | ❌ | ❌ | ❌ 本地无限 | 依赖元宝接口，接口变了会失效 |
| **media-parser（本文）** | ❌ | ❌ | ❌ 本地无限 | 依赖元宝接口，接口变了会失效 |
| paste2vid.com | ❌ | ❌ | ⚠️ 每日免费次数，用光即废 | 中 |
| ltaoo/wx_channels_download | ✅ | ✅ 系统根证书 | ❌ | 高，但需管理员 + 改系统代理 |

### C.2 部署（一次性）

```bash
git clone --depth 1 https://github.com/ucmao/media-parser.git
cd media-parser
python -m pip install -r requirements.txt -i https://pypi.org/simple
python -m pip install tzdata -i https://pypi.org/simple   # Windows 必需
```

写 `.env`（`API_ONLY=true` 免鉴权，仅监听本机）：

```ini
API_ONLY=true
WEB_PORT=8051
DATABASE_PATH=data/media_parser.db
YUANBAO_COOKIE=hy_user=xxx; hy_token=yyy; hy_source=web
```

启动：`python app.py`（常驻后台），健康检查 `GET /api/health` → `{"status":"ok"}`。

### C.3 取元宝 Cookie（关键，坑最多）

凭证在 **`.tencent.com`** 域，需要 `hy_user` / `hy_token` / `hy_source` 三个。

**① 绕过浏览器文件锁 —— 用 VSS 影子复制，不用关浏览器**

```powershell
esentutl.exe /y "<浏览器>\User Data\Default\Network\Cookies" /vss /d "<输出路径>"
```

夸克路径：`%LOCALAPPDATA%\Quark\User Data\Default\Network\Cookies`（2026-12-24 实测夸克已登录元宝，可直接用）。

**② 解密（Chromium v10 / AES-256-GCM）**

1. 读 `User Data\Local State` → `os_crypt.encrypted_key`（base64）
2. 去掉前 5 字节 `DPAPI` 字面量 → `CryptUnprotectData` 得 **32 字节主密钥**
3. Cookie 的 `encrypted_value`：`v10` + `enc[3:15]`(nonce) + `enc[15:-16]`(密文) + `enc[-16:]`(tag)
4. 明文 = **32 字节 `SHA256(host_key)` + 真实值**

> 🔴 **最容易踩的坑**：必须按**字节切片**切掉前 32 字节。
> 不要用 `isprintable()` 过滤控制字符来"清洗"——那 32 字节哈希里恰好有几个可打印字符（如 `f(ZB`）会混进值里，
> 表现为三个 Cookie 前缀完全相同、元宝接口返回 **401 `{"code":20001,"message":"token无效"}`**，极易误判为"Cookie 已失效"。
> 判别方法：三个值前缀一样 = 切片错，不是过期。

**③ 验证 Cookie 有效**

```bash
curl -X POST https://yuanbao.tencent.com/api/weixin/get_parse_result \
  -H "Content-Type: application/json" \
  -H "Origin: https://yuanbao.tencent.com" \
  -H "Referer: https://yuanbao.tencent.com/" \
  -H "Cookie: hy_user=xxx; hy_token=yyy; hy_source=web" \
  -d '{"type":"video_channel_url","url":"https://weixin.qq.com/sph/xxxx","scene":1}'
```

`{"code":0,"msg":"success"}` 即有效，返回里有 `wx_export_id`。**必须带 Origin/Referer**，否则同样 401。

### C.4 解析 → 下载 → 转码

```bash
curl -s -X POST http://127.0.0.1:8051/api/v1/parse \
  -H "Content-Type: application/json" \
  -d '{"url":"https://weixin.qq.com/sph/xxxx"}'
curl -A "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36" \
  -H "Referer: https://channels.weixin.qq.com/" "<data.video_url>" -o mv.mp4
```

返回字段：`data.title` / `data.author.nickname` / `data.cover_url` / `data.video_url` / `data.audio_url`（视频类通常为 `null`）。

### C.5 Part C 坑位

| 现象 | 原因 | 解法 |
| --- | --- | --- |
| 启动报 `ZoneInfoNotFoundError: Asia/Shanghai` | Windows 缺时区库 | `pip install tzdata` |
| 解析返回 `WECHAT_CHANNELS_COOKIE_REQUIRED` | `.env` 未加载或 Cookie 为空 | 确认 `YUANBAO_COOKIE` 写在 `.env`，改完**重启服务** |
| 元宝 401 `token无效` | ① 32 字节哈希没切掉 ② 缺 Origin/Referer ③ 真过期 | 先查前缀是否雷同，再补 header |
| `cp` Cookies 报 `Device or resource busy` | 浏览器持有文件锁 | 用 `esentutl /vss` 影子复制，不要关浏览器 |
| 拿到的仍是标清 | 发布方本身没传高清 | 换方案也拿不到，别反复折腾 |
| `musicdl` 装不上 / 卡死 | 重依赖需编译，本机常失败 | 只要音频就别装，直接用 Part 0/C 直链 |

### C.6 Cookie 维护与安全

- 有效期约 2 个月；失效后重跑 C.3。
- `.env` 是**明文凭证**：不要提交到 Git、不要放进会同步的目录、不要贴到聊天里。
- 只用自己账号，仅限个人学习研究用途。

---

## Part D · 短视频 / 视频号成片复刻（原 video-recreation）

把一条来源视频复刻成**全新成片**：保留原片结构、文案与节奏，替换画面为 AI 生成资产或程序化视觉卡片，重新配音与配乐。

```
Part 0/C 下载原片
   │
   ├─【拉片拆解】→ 场景检测 + 音量曲线 + 逐秒主色 + 官方识别稿 → 分镜脚本.md
   │
   ├─【画面路线选择】（见下方决策）
   │   ├─ A. AI 资产：storyboard MCP 生图（豆包优先）→ 图生视频（10s trim 到 5s）
   │   └─ B. 程序化卡片：PIL 720×1280 终端/数据卡片 + Ken Burns zoompan（推荐给科普/终端/数据类）
   │
   ├─【字幕】→ PIL 双区字幕图层（顶部钉子 + 底部大字）
   ├─【配音】→ edge-tts 逐句合成 → 镜头时长迁就配音
   ├─【混音】→ 人声 adelay 定位 + BGM 压低铺底
   └─【校验】→ 音量/帧亮度/流参数 → 交付
```

### D.1 拉片拆解（模型看不了图时的技术指标法）

```bash
ffmpeg -i original.mp4 -vf "select='gte(scene,0.03)',metadata=print:file=scene.txt" -f null -
ffmpeg -i original.mp4 -af "astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=rms.txt" -f null -
# 逐秒抽帧算平均 RGB / 亮度 / 暗像素占比 / 亮度标准差
ffmpeg -i original.mp4 -vf "fps=1/6,scale=320:-1" -q:v 3 frames/f_%03d.jpg
```

配合 `WebFetch <视频号短链>` 拿官方机器识别稿（口播 + 屏幕文字），比纯猜可靠得多。产出 `分镜脚本.md`（模板见 `references/分镜脚本_模板.md`）。

**实测经验（2026-12-24，《5块钱服务器伪装大肥羊》344.7s → 132.5s 成片）**：
- 长视频不必逐帧硬复刻，按「钩子 → 机制 → 数据 → 细节 → 防守 → 收尾」精炼为 12 镜最稳
- 科普/终端/日志/数据类内容**优先程序化卡片**（PIL 矢量清晰、命令数字不会乱），比 AI 生图更贴题，且绕开豆包图生视频假 running 风险；人物/实景类才走 AI 资产

### D.2 资产生成（AI 路线）

用 storyboard MCP 生图（豆包/元宝/即梦三通道）：

| 通道 | 可并行 | 备注 |
|---|---|---|
| 豆包 | ✅ | 稳定，偶发 `video 标签未加载` 重提即可 |
| 元宝 | ⚠️ | 并发会抢同一浏览器页面，切不到「视频生成」模式 |
| 即梦 | ❌ | 参考帧拖拽会失败，不可并行 |

→ 全部收敛到豆包，一条一条提，失败重提。图生视频：豆包固定出 10s → `trim=0:5` 裁切 + `fps=30` 补帧。

### D.3 兜底：Ken Burns 运镜（图生视频失败/僵死时）

豆包任务**假 running**（状态显示 running 但 13 分钟无产出）→ 查输出目录文件时间戳判定僵死 → 改 zoompan：

```bash
ffmpeg -loop 1 -framerate 30 -i asset.png -i sub.png -t 5 \
  -vf "scale=780:1387:force_original_aspect_ratio=increase,crop=780:1387,
       zoompan=z='min(1+0.00045*on,1.09)':x='iw/2-(iw/zoom/2)+12*sin(on/70)':y='ih/2-(ih/zoom/2)':d=1:s=720x1280:fps=30,
       format=yuv420p[bg];[bg][1:v]overlay=0:0:format=auto,format=yuv420p[v]" -map "[v]" shot.mp4
```

### D.4 字幕（PIL 生成图层，不用 ffmpeg drawtext）

字体路径 `C:` 冒号在 filter 语法中需转义，容易报错。改用 PIL 生成透明 PNG 再 overlay：

- 8 方向偏移描边算法（`%WINDIR%/Fonts/msyhbd.ttc` 或 `STSONG.TTF`，可用 `TVM_FONT_BOLD` 覆盖）
- 双区字幕：**顶部钉子**（全片常驻，半透明黑底）+ **底部大字**（逐句换，白字黑描边）
- 🔴 **布局红线（2026-12-24 实测踩坑）**：720×1280 竖屏下，底部字幕必须放在 **y≈1142**（底条 1126~1218），**卡片内容全部压到 y<1070**；否则字幕会盖住卡片下半部分。重排后必须重出全片，别只改单帧。

### D.5 配音（edge-tts）

**引擎**：`pyttsx3` 音质差；**edge-tts** 微软 Edge 神经网络语音接近真人。
**路径**：`%TVM_EDGE_TTS%` → `edge-tts`（PATH）→ `C:/sd-webui-aki-v4.6/python/Scripts/edge-tts.exe`（需装 `edge_tts`）。

**音色**：`zh-CN-YunjianNeural`（男声·科技/新闻，激情有力）、`zh-CN-YunxiNeural`（阳光）、`zh-CN-YunyangNeural`（专业可靠）。

**关键坑**：
- `--rate=-5%` 会被 argparse 当选项 → **必须用等号传参**
- ffmpeg 用 `%TVM_FFMPEG%` → PATH → `~/Downloads/ffmpeg/bin/ffmpeg.exe`
- **时间轴对齐原则**：让**镜头时长迁就配音**，每镜 = 配音时长 + 0.35s 前呼吸 + 0.50s 后呼吸，人声始终落在镜头中央

### D.6 混音与校验

```python
# 人声：adelay 按时间轴定位 + acompressor 防爆
f"[{i+1}:a]aresample=48000,adelay={ms}|{ms},acompressor=threshold=-14dB:ratio=3:attack=20:release=150:makeup=1.15[v{i}]"
# BGM：可用 aevalsrc 程序化低频氛围 + 压低铺底 + 淡入淡出（免外部音源）
"aevalsrc='0.09*sin(2*PI*55*t)+0.045*sin(2*PI*82.4*t)+0.025*sin(2*PI*110*t)':s=48000:d=TOTAL,lowpass=f=420,volume=0.35[bg]"
# amix=inputs=N+1:duration=longest:normalize=0,alimiter=limit=0.92
```

**关键坑**：`-shortest` 会被 BGM 尾部截短 → 用 **`-t <画面总长>`** 显式控制；`filter_complex` 里用 `aevalsrc` 生成 BGM 时**不要**再加 `-f lavfi -i anullsrc`，否则输出格式识别失败。

校验命令：

```bash
ffprobe -v error -show_entries format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate -of default=noprint_wrappers=1 out.mp4
ffmpeg -i out.mp4 -af volumedetect -f null - 2>&1 | grep -E "mean_volume|max_volume"
ffmpeg -ss T -i out.mp4 -vf "signalstats,metadata=print:key=lavfi.signalstats.YAVG" -frames:v 1 -f null - 2>&1 | grep YAVG
```

**达标基准**：人声段均值约 -22.5dB、峰值 -3dB 左右无爆音；帧亮度 YAVG 30~200（非黑屏）。

---

## Part E · 元宝登录态自动获取（Cookie 失效时的自救）

> 2026-12-24 新增。解决「cookie 过期 / accounts.json 空 / 元宝 401」时的登录态获取，不再依赖手工从浏览器 F12 复制。

### E.1 原理

- 无头/半自动 Playwright 打开 `yuanbao.tencent.com` 登录页
- 自动尝试点出「手机号+短信验证码」入口；若元宝只给扫码，则弹出 headful 窗口人工完成
- 轮询 `.tencent.com` 域 cookie，拿到 `hy_user` + `hy_token` 即成功（上限 5 分钟）
- 一次写入两处：wxchannels-down `accounts.json`（账号池 upsert）+ media-parser `.env`（YUANBAO_COOKIE）
- 自验：带 Origin/Referer 调 `get_parse_result` 确认 cookie 有效

### E.2 用法

```bash
node scripts/yuanbao_login.js                 # 半自动（推荐）：弹小窗，人工完成登录
node scripts/yuanbao_login.js --headless      # 纯无头（手机号+验证码通道可用时才走得通）
node scripts/yuanbao_login.js --skip-verify   # 跳过接口验证
```

依赖：Node playwright（本机已装 v1.66.1 + chromium）。写完后**两个服务都要重启**才生效（accounts.json / .env 均不热加载）。

### E.3 固定 4 步打勾流程（配合 §0.1 任务规范）

1. ⬜ 启动浏览器拉登录页（脚本自动开）
2. ⬜ 用户给手机号 → 自动填入（若走扫码则提示用户扫码）
3. ⬜ 用户给短信验证码 → 自动填入提交
4. ⬜ 抓 cookie → 写回 accounts.json + .env → 接口验证 → 重启服务验证 `/api/status`

### E.4 坑位

| 现象 | 原因 | 解法 |
| --- | --- | --- |
| 无头模式卡在扫码页 | 元宝对纯无头风控更严，只放扫码 | 改半自动（headful 弹窗人工完成） |
| 拿到 cookie 但接口 401 | 32 字节哈希切片错 / 缺 Origin/Referer | 脚本已带 Origin/Referer；确认 `hy_user/hy_token/hy_source` 三个都在 |
| 写完不生效 | accounts.json / .env 不热加载 | 重启 wxchannels-down（node server.js）与 media-parser（python app.py） |

---

## Part F · 视频换声音（逐句对时重配音）

> 2026-12-24 实测沉淀。场景：短视频/视频号的**字幕烧在画面上**、跟着原声逐句出现，用户要求「换个声音、其他不变」。
> **整条重配必然与字幕错位**（v1 踩坑实测），必须按原声逐句时间轴把新配音贴回原位。

### F.1 一条命令

```bash
# 两段式（推荐）：先出 SRT，人工修正识别错字后正式合成
python scripts/replace_voice.py original.mp4 --extract-srt
#   → 人工改 _revoice_work/timeline.srt 里的错字（如 杀风了→杀疯了），时间轴不动
python scripts/replace_voice.py original.mp4 -o output.mp4 --srt _revoice_work/timeline.srt

# 一步到位（不修错字，whisper 认错什么就念什么）
python scripts/replace_voice.py original.mp4 -o output.mp4 --voice zh-CN-YunxiNeural
```

参数：`--voice`（默认 zh-CN-YunyangNeural）、`--rate=+8%`（等号连写）、`--bgm-volume 0.5`、`--tempo-cap 1.55`。

### F.2 原理（为什么必须逐句对时）

```
原片 ──whisper-cli -osrt──▶ 逐句 SRT（每句起止精确到 0.04s）
                               │ 人工修正错字
新文案 ──edge-tts 逐句合成──▶ 每句 mp3
                               │ atempo 压缩进时间槽（cap 1.55，防变声）
                               ▼
adelay 贴回原时间轴 + 原声 60-180Hz 低通留 BGM 铺底 ──amix──▶ 成片
```

- 每句配音 = atempo（压到槽长）+ adelay（定位到原句起点）→ **句子永远和烧录字幕同步出现**
- BGM 保留：原声经 `highpass=60,lowpass=180` 只留低频铺底（volume 0.5），人声段不重叠冲突

### F.3 踩坑表（2026-12-24 实测）

| 坑 | 现象 | 解法 |
| --- | --- | --- |
| **整条重配** | 字幕对不上，观感「声音和画面错位」 | 必须 Part F 逐句对时，没有捷径 |
| silencedetect 失效 | BGM 连续铺底，-20dB~ -35dB 都检不出句界 | 不要硬调阈值，直接上 whisper SRT |
| whisper-server 不回时间戳 | `/inference` 只回整段 `text`，无 segments | 逐段时间戳必须用 **`whisper-cli.exe -osrt`** 出 SRT |
| whisper-server 主机不可达 | 局域网 IP 请求 502 / 超时 | ① curl 必须 `--noproxy '*'`（系统代理劫持）② 主机关机就本机起一个（`C:/whisper-server/Release/whisper-server.exe`，RTX 2060 直接跑 medium-q5_0） |
| edge-tts 偶发合成失败 | 单句请求报错 | 脚本已 `check=True` 重跑即可；多试一次通常过 |
| 超时句压过头 | tempo>1.6 听感变声 | ① 先缩文案重合成（「你看这个赛车的画面啊」→「你看这赛车画面」）② `--tempo-cap` 封顶，尾音略进句间停顿（有 BGM 托底不突兀） |
| filter_complex 报 Invalid argument | 多输入 amix 失败，单句却 OK | 检查 filter 字符串：各分支之间**必须有 `;`**，`"".join()` 拼接漏分号是最阴的坑 |
| `--rate=-5%` 被 argparse 当选项 | 报错 | 必须等号连写 `--rate=-5%` |

### F.4 校验基准

```bash
ffmpeg -v error -i out.mp4 -f null -          # DECODE 无输出即通过
ffmpeg -i out.mp4 -af volumedetect -f null - 2>&1 | grep -E "mean_volume|max_volume"
```

- 时长 = 原片时长（音画逐帧对齐，无结尾定格/黑屏）
- mean ≈ -26dB、max ≥ -4dB（留了 limiter 余量）
- 抽查对时：任意切一句的槽位音频重新转写，文本应与该句一致

## 网络与合规

- 沙箱内所有外网请求（pip / curl / 视频、字体下载 / Playwright 页面）**必须先起代理并校验出口 IP**（见资料库 `VPN 代理配置`）。
- 仅用于个人学习研究与合法获取，尊重版权与平台协议；不托管、不传播盗版资源与凭证。
- 字体仅使用免费商用/开源许可（阿里妈妈数黑体：免费商用；抖音美好体：SIL OFL 1.1）。
- 复刻时背景用抽象色调/光斑代替真人肖像，不直接搬运原片画面。
- **Cookie / 凭证类文件**（`YUANBAO_COOKIE`、浏览器 Cookies 副本、`accounts.json`）属于明文个人凭证：只在本地使用，不提交 Git、不打印到对话、不外传；用完即删副本。
