---
name: google-drive
description: 通过 Google 官方 Workspace CLI（gwscli）操作 Google Drive，仅用免费额度、最小权限；支持列出/搜索/读取/下载/上传文件，删除、覆盖、移动大量文件、改共享权限前必须先问用户。含新沙箱恢复步骤，凭证与 token 不进 Git。
---

# google-drive · 官方 gwscli 操作 Google Drive

> **铁律（任何情况下不可违反）**
> 1. **只用免费额度**：`gwscli` 无单独工具费用，请求计入 Google Cloud 项目的 Workspace 用量层级与配额。**绝不**点击 Billing / Upgrade / 开通结算 / 升级套餐，不创建付费计划。
> 2. **最小权限**：只申请下面 3 个 scope，不申请 `drive` 全盘写、不申请其他 Workspace 服务，除非用户明确要求并重新确认。
> 3. **破坏性动作先问**：删除（`trash_file`）、覆盖/上传新修订（`upload_file_revision`）、移动大量文件、改共享权限（`share_file`）、批量 `update_file`，**执行前必须逐条向用户说明影响并等待明确确认**；即使用户 earlier 授权过也不默认执行。
> 4. **用户本人操作授权**：Google Cloud 控制台创建 OAuth 客户端、同意用户数据政策、OAuth 授权页点 Continue，一律由用户本人完成，不代点、不代填、不绕过。
> 5. **凭证不落仓库**：`client_secret*.json`、`client_credentials.json`、token 文件、Cookie 一律不读取内容打印、不写入 skill 目录、不提交 GitHub。

## 已验证环境（2026-12-26 实测）

| 项 | 值 |
|---|---|
| 官方工具 | `gwscli version 1.0.24.1047115588`（`C:\Users\Administrator\bin\gwscli.exe`） |
| 客户端来源 | Google Cloud 控制台个人模式快速设置页创建的单用户 Desktop app OAuth 客户端 |
| 授权账号 | `foxmailgoo2020@gmail.com` |
| 已授予 scope | `drive.metadata.readonly`、`drive.readonly`、`drive.file` |
| 凭证位置 | `%APPDATA%\gwscli\client_credentials.json` 与同目录 token 缓存（**不在 skill 目录，不入 Git**） |
| 代理 | 必须设 `HTTP_PROXY` / `HTTPS_PROXY=http://127.0.0.1:10808`；`gwscli` 不读 Windows 注册表系统代理 |

### 3 个 scope 的含义

| Scope | 能做什么 | 不能做什么 |
|---|---|---|
| `drive.metadata.readonly` | 列出最近文件、搜索文件、看元数据/权限 | 不能读文件内容，不能改 |
| `drive.readonly` | 读取与下载文件内容 | 只读，不能写 |
| `drive.file` | 上传/创建文件，读写**本客户端创建**的文件 | 不能碰 Drive 中既有的其他文件，不含删除与改共享权限 |

> 注：Google 对 `drive.file` 的同意页文案是 "See, edit, create, and delete only the specific Google Drive files you use with this app."，这是固定描述；本 skill 仍禁止未确认的删除操作。

## 新沙箱恢复步骤（逐步执行）

若新沙箱沿用同一 Windows 用户目录（`C:\Users\Administrator`），`%APPDATA%\gwscli\` 已存在凭证与 token，只需 **R1 + R3 + R4**；若是全新环境，从 **R1** 完整走一遍。

**R1. 安装官方 gwscli（Windows x86_64）**

```powershell
New-Item -ItemType Directory -Force -Path "$HOME\bin", "$HOME\.gwscli" | Out-Null
curl.exe -fsSL "https://dl.google.com/workspace-cli/windows/gwscli.exe" -o "$HOME\bin\gwscli.exe"
curl.exe -fsSL "https://dl.google.com/workspace-cli/README.md" -o "$HOME\.gwscli\README.md"
curl.exe -fsSL "https://dl.google.com/workspace-cli/NOTICES.txt" -o "$HOME\.gwscli\NOTICES.txt"
& "$HOME\bin\gwscli.exe" version
```

Linux/macOS 用官方快速安装 `curl -fsSL https://dl.google.com/workspace-cli/install.sh | bash`，或 Node 22+ 用 `npm install -g @googleworkspace/gwscli`。
注意：官方 CLI 名为 **`gwscli`**，不是 GitHub 上社区维护的 `gws`。

**R2. 仅在无凭证时：由用户本人创建 OAuth 客户端**

用浏览器打开官方个人模式快速设置页：

```
https://console.cloud.google.com/auth/overview/personal?apis=ws,wsmcp,tasksmcp&clientType=desktop&isAgent=true
```

用户操作：登录本人 Google 账号 → 保持 `Create a new project`、`Desktop app`、`Use this client for an AI-powered agent` → 勾选 `I agree to the Google API Services: User Data Policy.` → Continue → 点 **Download JSON**。文件落在 `~/Downloads/client_secret*.json`。**不要读取、打印或上传该 JSON 内容**。

**R3. 注册客户端并删除下载副本**

```bash
export HTTP_PROXY=http://127.0.0.1:10808 HTTPS_PROXY=http://127.0.0.1:10808
printf 'Y\n' | "C:/Users/Administrator/bin/gwscli.exe" auth setup --oauth_client_file="<Downloads中最新client_secret*.json路径>"
# 成功后删除该下载副本（不要动其他旧文件）
```

**R4. 最小权限登录（需用户本人在浏览器点 Continue）**

```bash
export HTTP_PROXY=http://127.0.0.1:10808 HTTPS_PROXY=http://127.0.0.1:10808
"C:/Users/Administrator/bin/gwscli.exe" auth login \
  "drive list_recent_files" "drive get_file_metadata" "drive download_file_content" "drive create_file"
```

该命令会打印 `https://accounts.google.com/...` 授权链接并在 `127.0.0.1:<port>` 等待回调（最多 5 分钟）。把链接交给用户本人打开并确认 3 项权限。成功输出 `Successfully authorized the following scopes: ...` 后即可结束进程。

**R5. 验证**

```bash
export HTTP_PROXY=http://127.0.0.1:10808 HTTPS_PROXY=http://127.0.0.1:10808
/usr/bin/timeout 30 "C:/Users/Administrator/bin/gwscli.exe" auth status
/usr/bin/timeout 45 "C:/Users/Administrator/bin/gwscli.exe" drive list_recent_files --pageSize 5 --excludeContentSnippets
```

## 常用命令（全部为官方 gwscli 子命令）

执行前统一设置代理：

```bash
export HTTP_PROXY=http://127.0.0.1:10808 HTTPS_PROXY=http://127.0.0.1:10808
G="C:/Users/Administrator/bin/gwscli.exe"
```

| 用途 | 命令 |
|---|---|
| 列最近 5 个文件 | `/usr/bin/timeout 45 "$G" drive list_recent_files --pageSize 5 --excludeContentSnippets` |
| 按名搜索 | `/usr/bin/timeout 45 "$G" drive search_files --query="title contains '报告'" --excludeContentSnippets` |
| 看元数据 | `/usr/bin/timeout 45 "$G" drive get_file_metadata --fileId="FILE_ID"` |
| 上传本地文件 | `/usr/bin/timeout 90 "$G" drive create_file --filePath="./a.txt" --title="a.txt" --contentMimeType="text/plain" --disableConversionToGoogleType` |
| 下载文件 | `/usr/bin/timeout 60 "$G" drive download_file_content --fileId="FILE_ID" --destinationPath="./a.txt"` |
| 查命令参数与最小 scope | `"$G" drive <command> --help` / `--show-scopes` / `--schema` |
| 查已授 scope | `/usr/bin/timeout 20 "$G" auth status` |
| 手动刷新 token | `/usr/bin/timeout 30 "$G" auth refresh`（通常自动刷新，无需手动） |
| 退出登录 | `/usr/bin/timeout 30 "$G" auth logout` |

## 执行护栏与已知坑

1. **退出码 124 不等于失败**：本机 `gwscli` 输出完整 JSON 后，后台遥测/版本检查可能让进程不退出。用 `/usr/bin/timeout 45~90` 包裹，**以 stdout 内容与 `auth status` 为准**，不要因 124 自动重试写操作。
2. **动态命令发现**：官方明确 `gwscli` 命令签名在运行时动态发现，不保证向后兼容；不确定参数时先跑 `<command> --help` / `--schema`，不要在静态脚本里硬编码固定签名。
3. **代理**：`gwscli` 只读 `HTTP_PROXY` / `HTTPS_PROXY` 环境变量，不读 Windows 系统代理开关；缺失时会挂住直到超时。
4. **单账号**：每个 OS 用户只存一份 OAuth 客户端与登录态，无 `--account` 或命名 profile；切账号用 `auth logout` 后重新 `auth login`。
5. **HITL 确认**：Google 对删除/共享等敏感操作可能弹 `Approval required` 等待 stdin；此时**立即停下并把问题展示给用户**，绝不自行输入 `ALLOW_ONCE` / `ALLOW_TOOL_ALWAYS`。官方也提醒共享 shell 时 stdin 提示不足以构成信任边界，因此必须叠加上面的「先问用户」规则。
6. **推送前扫描**：任何提交到 GitHub 前，确认目录内不含 `client_secret*.json`、`client_credentials.json`、`*token*`、`.env`，且 `git status` 干净。

## 文件结构

```
SKILL.md       # 本文件（唯一正本）
.gitignore     # 排除凭证、token、下载产物
```
