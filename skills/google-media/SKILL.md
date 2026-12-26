---
name: google-media
description: 仅用免费额度生成图片、音乐与配音：Google Flow 生图、Google Flow Music 音乐（复用已登录 Google 浏览器，单实例多标签页），Gemini API 免费层 TTS 配音。遇验证码/二次验证/风控或额度用尽即停，绝不开通结算、不订阅、不购买积分。
---

# google-media · 免费额度媒体生成

> **铁律（任何情况下不可违反）**
> 1. **只用免费额度**：绝不点击 Upgrade / Buy credits / Subscribe / 开通会员 / 购买积分，绝不引导结算。
> 2. **遇验证码、二次验证、风控、OAuth 授权、登录态失效** → 立即停下，把现场截图交给用户本人处理，**不尝试绕过、不代填、不代授权**。
> 3. **免费额度用完或触发限额** → 立即停下并告知用户，**不重试、不刷量、不换号刷量**。
> 4. **一次只生成一个任务**：CLI 每次仅一个 prompt，带进程锁，不并发、不批量循环。
> 5. **不泄露凭据**：只读环境变量 `GEMINI_API_KEY`；不打印 Cookie、Key、Token；不写入 Git、不上传 GitHub。
> 6. **复用一个浏览器实例**：只通过 CDP 连接已登录的调试浏览器，按任务新开标签页，用完只关自己开的标签页，**绝不启动第二个浏览器、不 kill 现有 Chrome**。

## 前置条件

| 依赖 | 要求 |
|---|---|
| 浏览器实例 | 唯一 CDP 端点 `http://127.0.0.1:9222`（默认；可用 `GM_CDP_URL` 覆盖）。Windows 本机为 `C:\ChromeDebugTmp` 的已登录 Chrome；Linux 沙箱先执行 `google-browser` skill 的 `bash scripts/gb.sh start` 并 `check google` |
| 登录态 | 浏览器内已有 Google 登录态。Flow 使用有效 profile（可用 `GM_AUTHUSER` 指定，默认 `1`）。Flow Music 首次需用户本人完成 Google OAuth 授权一次 |
| 网络出口 | Google Flow 按地区开放；若报 "not available in your country"，请用户自行启用自己的代理（本机 v2rayN `127.0.0.1:10808`，可用 `GM_PROXY` 覆盖）。脚本不自动修改系统设置 |
| 配音 Key | 环境变量 `GEMINI_API_KEY`（Gemini API 免费层 key）。未设置时脚本停下提示，不索取、不代填 |
| Python | 3.10+，仅标准库（CDP WebSocket 自实现，无需 playwright / websocket-client） |

## 用法

统一入口：`python scripts/media.py <image|music|tts> ...`（输出均写入当前目录 `outputs/`，可用 `--out` 或 `GM_OUTPUT_DIR` 覆盖；完成后打印绝对路径）。

### 1. 生图（Google Flow）

```bash
python scripts/media.py image --prompt "A small red fox sitting on a mossy rock in a sunlit forest"
```

实测（2026-12-26）：免费层无订阅账号可用（官方每日 50 credits）；Nano Banana 3 一次任务产出 2 张 1344×756 图，约 24 秒；支持自动下载到 `outputs/`。
关键实现：`Create Image` 卡片 → `[aria-label="Describe the image you want"]` 输入 → `button[aria-label="Start generation"]` **真实鼠标事件**（Angular 忽略合成 `.click()`）→ 页面会话 fetch 图片直链。

### 2. 音乐（Google Flow Music）

```bash
python scripts/media.py music --prompt "A warm lo-fi jazz instrumental with soft piano and brushed drums"
```

入口 `https://flowmusic.google` → `https://www.flowmusic.app/`，官方支持免费每日 creation credits + 无限导出。
**状态：登录前页面已实测，登录后 UI 待用户本人完成 Google OAuth 授权后校准**，脚本会在授权页主动停下，绝不代点授权。

### 3. 配音（Gemini API 免费层 TTS）

```bash
export GEMINI_API_KEY=<你的免费层 key>
python scripts/media.py tts --text "你好，欢迎使用免费配音" --voice Kore --language zh-CN
```

官方模型（2026-12-26，免费层，API 版本 `v1beta`）：
- `gemini-3.8-flash-lite-tts`（默认，高吞吐低延迟）
- `gemini-3.8-flash-tts`（高保真）

旧 `gemini-2.5-flash-preview-tts` 将于 2027-01-30 下线，不在白名单。默认返回带 RIFF 头的完整 `audio/wav`（24 kHz / 16-bit / 单声道）。无重试逻辑。

## 安全护栏实现

`scripts/gm_cdp.py` 的 `check_blockers()` 在每轮等待中检查：验证码/二次验证/登录态、额度用尽/限流、付费升级提示、地区封锁；命中即抛 `StopAndAskUser` 并保存 `outputs/STOP_*.png` 现场截图。退出码 `2` 表示需用户介入，`1` 为其他错误，`0` 为成功并打印 `OUTPUT: <绝对路径>`。

## 文件结构

```
SKILL.md
.gitignore
scripts/
  media.py         # 统一 CLI + 单任务锁
  gm_cdp.py        # 纯标准库 CDP 客户端 + 护栏 + 输出工具
  flow_image.py    # Google Flow 生图（已实测）
  flow_music.py    # Google Flow Music（待授权后实测校准）
  gemini_tts.py    # Gemini 免费层 TTS（REST v1beta）
```
