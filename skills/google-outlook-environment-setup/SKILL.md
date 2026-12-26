---
name: google-outlook-environment-setup
title: Google and Outlook Environment Setup
description: Google and Outlook Environment Setup —— 在 WorkBuddy 沙箱里启动一个持久化浏览器，复用用户本人的 Google 和 Outlook（Microsoft）登录态。当用户提到无头浏览器、登录 Google、登录 Outlook 或微软邮箱、保持登录、用我的谷歌账号打开网页、Gmail/Drive 网页操作时使用。
---

# Google and Outlook Environment Setup

脚本：`scripts/gb.sh`（在本 skill 目录下执行 `bash scripts/gb.sh <命令>`）

## 流程
1. `setup`：安装依赖（每个新沙箱一次）。
2. 有备份就先 `restore <文件>`，然后 `start`，再 `check`（可加 `google` 或 `outlook` 只查一个）。
3. `check` 返回 LOGGED_IN：直接干活。
4. 返回 LOGGED_OUT：执行 `login google` 或 `login outlook`（一次登一个），把 noVNC 访问方式告诉用户，**由用户本人**输入账号、密码和两步验证。Outlook 出现“保持登录状态？”时提醒用户选“是”。用户说登录好了，再执行 `start` 和 `check`。
5. 任务结束后执行 `backup <文件>`。

## 使用浏览器
只用一个实例，多开标签页。用 Playwright 连接，不要另起浏览器：
`browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222")`
`page = browser.contexts[0].new_page()`
用完只关自己开的 page。

## 规则
- 不向用户索要密码或验证码，不代填登录表单。
- 出现验证码或安全验证时停下，交给用户处理，不尝试绕过。
- 9222 和 VNC 端口只监听 127.0.0.1，不暴露到公网。
- profile 和备份等于账号钥匙：不明文上传，不打印 Cookie。
- 发邮件、删除、付款、改账号设置前先让用户确认。
