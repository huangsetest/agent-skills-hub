# Skills 索引

本仓库 `skills/` 下每个技能一个目录，以 `SKILL.md` 为唯一正本。安装方式见根目录 `README.md`。

| 名字 | 用途 | 何时使用 | 路径 |
| --- | --- | --- | --- |
| task-stepwise-confirm | 分步执行、拆散任务、逐步确认的元规则：先输出编号任务分解清单，每完成一步立即打勾并说明「已完成到第 X 阶段」；中途打断时保留上层编号，把当前步细拆为 `N.1`、`N.2`、`N.3`… 继续往下执行 | **所有任务默认适用**，尤其多步骤、长链路、需要阶段性确认的操作；哪怕任务很短也给出编号清单与阶段打勾，无需用户重复提醒 | `skills/task-stepwise-confirm/SKILL.md` |
| Tencent video music | 微信视频号与短视频全链路工具箱：视频号下载、听歌识曲、完整版音乐拉取、MV 歌词字幕特效复刻、短视频成片复刻、视频换声音（逐句对时重配音） | 用户说「复刻这条视频」「把视频号视频做一遍」「按这个模板出片」「视频复刻」「做成同款视频」「这段 MP3/视频是什么歌」「帮我下完整版」「视频号里的 BGM 是什么」「这个 MV 的歌词字幕特效怎么做」「下载视频号原片/音频」「给这个视频换个声音」「换配音」「AI 配音这个视频」时触发 | `skills/tencent-video-music/SKILL.md` |
| email-forward-label-manage | 把第三方邮箱（如 163、QQ）自动转发到 Gmail 统一管理，按「来自哪个邮箱」打标签归类；覆盖 Gmail POP 拉信下线后的正确做法，含标签颜色、历史会话归类、验证测试与坑修复 | 用户说「把 X 邮箱加到 Gmail 管理」「163 邮箱转发到 Gmail」「按来源邮箱打标签」「统一管理多个邮箱」时触发 | `skills/email-forward-label-manage/SKILL.md` |
| Google and Outlook Environment Setup | 在 WorkBuddy 沙箱里启动一个持久化浏览器（Xvfb + Chrome + noVNC），复用用户本人的 Google 与 Outlook（Microsoft）登录态；提供 setup/restore/start/check/login/backup 命令，登录动作始终由用户本人在浏览器里完成 | 用户说「无头浏览器」「登录 Google」「登录 Outlook/微软邮箱」「保持登录」「用我的谷歌账号打开网页」「Gmail/Drive 网页操作」时触发；需要长期复用登录态的浏览器自动化 | `skills/google-outlook-environment-setup/SKILL.md` |
| google-media | 仅用免费额度生成图片、音乐与配音：Google Flow 生图、Google Flow Music 音乐（复用已登录 Google 浏览器，单实例多标签页）、Gemini API 免费层 TTS 配音；遇验证码/二次验证/风控或额度用尽即停，绝不开通结算、不订阅、不买积分 | 用户说「用 Google Flow 生图」「Flow Music 做音乐」「Gemini 免费配音」「只用免费额度生成媒体」时触发 | `skills/google-media/SKILL.md` |
| Google Cloud Setup Skill | Google Cloud Setup Skill：不装 MCP，直接用 gcloud CLI 操作 Google Cloud；安装/登录、项目选择与验证、只读与变更操作分级、费用确认、凭据保护与报错原样返回 | 用户说「用 gcloud 操作 GCP」「列出 Google Cloud 项目」「启用 GCP API」「查看/创建 GCE、GCS、Cloud Run、IAM」时触发 | `skills/google-cloud-setup/SKILL.md` |
| google-drive | 通过 Google 官方 Workspace CLI（gwscli）操作 Google Drive，仅用免费额度、最小权限；支持列出/搜索/读取/下载/上传文件，删除、覆盖、移动大量文件、改共享权限前必须先问用户；含新沙箱恢复步骤 | 用户说「操作 Google Drive」「列 Drive 文件」「上传/下载 Drive 文件」「接 Google Drive」时触发 | `skills/google-drive/SKILL.md` |
