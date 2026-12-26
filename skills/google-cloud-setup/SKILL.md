---
name: Google Cloud Setup Skill
description: Google Cloud Setup Skill：不安装任何 MCP，直接用 gcloud CLI 操作 Google Cloud。覆盖检查/安装 gcloud、无浏览器 OAuth 登录并安全转交授权码、列出并选择项目、describe 验证，以及只读/变更操作的分级审批、费用提示、凭据保护和报错原样返回规则。用户要求操作 GCP、gcloud、Google Cloud 项目、GCE、GCS、Cloud Run、IAM、启用 API 或结算时使用。
agent_created: true
---

# Google Cloud Setup Skill

直接用 gcloud CLI 操作 Google Cloud，不安装、不依赖任何 MCP。

## 0. 核心原则

- **只用 gcloud 命令行，不安装、不依赖任何 MCP。**
- **只读操作**（`list`、`describe`、`get`、`config get-value`、`auth list`）可以直接执行。
- **变更操作**（创建、修改、删除、部署、启用 API、改 IAM/权限、涉及结算）必须先给用户看**完整命令 + 目标项目 + 可能费用/影响**，用户回复「**确认**」后才执行。
- **不打印、不记录、不上传**任何 token、授权码、cookie、密钥或凭据文件。
- **报错原样返回**，不自行提权、不擅自启用 API、不改 IAM 绕过错误。
- 变更命令必须显式带 `--project <PROJECT_ID>`，避免误操作当前默认项目之外的资源。

## 1. 检查与安装 gcloud

### 1.1 检查

```bash
gcloud version
```

已安装则记录版本；未安装按下面步骤安装。

### 1.2 Windows

```powershell
$root = "$env:LOCALAPPDATA\Google\Cloud SDK"
New-Item -ItemType Directory -Force -Path $root | Out-Null
curl.exe -L --fail -o "$root\google-cloud-sdk.zip" https://dl.google.com/dl/cloudsdk/channels/rapid/google-cloud-sdk.zip
Expand-Archive -Force "$root\google-cloud-sdk.zip" $root
& "$root\google-cloud-sdk\install.bat" --quiet --usage-reporting=false --path-update=true --command-completion=true
```

- 如果提示自带的 Python 3.10 不再受支持，设置 `CLOUDSDK_PYTHON` 指向本机 Python 3.11+，再运行 `gcloud version`。
- 如果 `install.bat` 提示无法自动更新 PATH，把 `%LOCALAPPDATA%\Google\Cloud SDK\google-cloud-sdk\bin` 追加到**用户 PATH**（不要覆盖原 PATH）。
- 新开终端后验证 `gcloud version`；当前终端可用完整路径调用 `gcloud.cmd`。

### 1.3 macOS / Linux

```bash
curl -fsSL https://sdk.cloud.google.com | bash
exec -l "$SHELL"
gcloud version
```

或使用系统包管理器安装官方 `google-cloud-cli`。验证 `gcloud version` 成功即可。

## 2. 登录（无浏览器 OAuth）

### 2.1 发起登录

```bash
gcloud auth login --no-launch-browser
```

gcloud 会输出授权链接并等待输入 verification code。把**完整链接**发给用户，等用户回传授权码。

### 2.2 Agent 工具环境的可靠做法

工具调用通常是非交互的，不能让用户贴码时找不到等待中的进程。使用随 skill 提供的 `scripts/login_relay.py`：

```bash
python scripts/login_relay.py --work-dir <临时目录>
```

以后台任务运行，然后：

1. 等 `<临时目录>/url.txt` 出现，把其中完整链接发给用户。
2. 等用户回传授权码后，把授权码写入 `<临时目录>/code.txt`（不要打印到对话）。
3. 脚本会把授权码喂给 gcloud 并删除 `code.txt`，结果写到 `status.txt` / `done.txt`。
4. 看到 `done.txt` 中 `EXIT=0` 即登录完成。

### 2.3 关键注意事项

- **等待期间 gcloud 进程必须存活**。如果后台任务被终止或用户中途打断，旧授权码立即失效；必须重新执行登录、生成新链接、让用户重新授权。
- 授权码是**一次性、短时有效**的，且绑定发起登录那个进程的 `state` 与 `code_verifier`，不能拿去给新进程使用。
- 用户把授权码贴在对话里时，**不要在回复中复述授权码**；只写入临时文件并立即消费。
- 登录完成后清理临时目录，不保留授权码、URL、日志。
- 绝不执行 `gcloud auth print-access-token` / `print-identity-token`，也不读取 `credentials.db`、`access_tokens.db`、`application_default_credentials.json`。

### 2.4 验证登录

```bash
gcloud auth list --filter=status:ACTIVE --format="value(account)"
```

只输出当前活动账号并确认退出码为 `0`；不要输出完整凭据内容。

## 3. 列出项目、选择并验证

```bash
gcloud projects list --format="table(projectId,name,projectNumber,lifecycleState)"
```

把项目表格发给用户，让用户选择 **PROJECT_ID**。不要替用户猜项目。

```bash
gcloud config set project <PROJECT_ID>
gcloud config get-value project
gcloud projects describe <PROJECT_ID> --format="yaml(projectId,name,projectNumber,lifecycleState,createTime)"
```

验证 `projectId` 与用户选择一致、`lifecycleState` 正常、命令退出码为 `0`。

## 4. 操作分级与费用确认

| 级别 | 典型命令 | 执行方式 |
| --- | --- | --- |
| 只读 | `list`、`describe`、`get`、`config get-value`、`auth list` | 直接执行，展示结果 |
| 本地配置 | `config set project` / `config set ...` | 按用户明确选择执行，展示变更后的值 |
| 云端变更 | `create`、`update`、`patch`、`delete`、`deploy`、`services enable`、IAM 绑定、结算变更、配额变更 | **先展示完整命令 + 费用/影响，等用户回复「确认」后才执行** |

### 4.1 变更前必须展示

1. 目标项目（`PROJECT_ID`）和资源名/ID。
2. 将执行的**完整命令**（含所有 flag）。
3. 操作会改变什么、是否可回滚。
4. 可能的费用或计费风险：
   - 启用 API 本身可能免费，但调用 API 可能产生用量费用。
   - 创建 GCE、Cloud Run、Cloud SQL、GKE、负载均衡、公网 IP、日志/存储等资源通常会产生费用或占用配额。
   - 修改结算账号/预算/配额会影响扣费。
   - 删除操作通常不可逆。
   - 无法准确估算时明确说「无法准确估算，可能产生费用，建议先确认价格/配额」，不要编造金额。

### 4.2 确认规则

- 只有用户明确回复「**确认**」才执行。
- 用户只问问题、要求改命令、或回复其他内容时，不执行；更新命令后重新确认。
- 执行后原样展示关键输出，并用只读命令验证结果。
- 删除/覆盖类操作要再次核对资源 ID，避免误删。

## 5. 报错处理

- 把**原始错误文本和退出码**原样给用户，不吞掉 stderr。
- 不自行提升权限：不擅自加 IAM 角色、不擅自启用 API、不擅自改结算、不擅自切换账号或项目。
- 可以只用只读命令做诊断；修复方案涉及变更时，先展示命令和影响，等用户确认。
- 常见错误：
  - 登录过期：重新走第 2 节登录流程。
  - `PERMISSION_DENIED`：贴原始错误与缺失权限提示，等用户决定是否授权。
  - `SERVICE_DISABLED`：贴原始错误与启用命令，等用户确认后再 `gcloud services enable`。
  - 结算未启用：贴原始错误，不自行绑定结算账号。

## 6. 安全清单

- 不把以下内容写入对话、日志、截图、文件或 Git：
  - 授权码、access token、refresh token、ID token、cookie、API key。
  - `credentials.db`、`access_tokens.db`、`application_default_credentials.json`、服务账号 JSON key。
- 临时授权码文件用完立即删除。
- 上传 skill 或提交仓库前做密钥扫描，确认没有账号、项目 ID、token、授权码、本机绝对路径。
- 不安装 MCP，不把 gcloud 凭据交给第三方服务。

## 7. 标准执行清单

1. 检查/安装 gcloud，验证 `gcloud version`。
2. `gcloud auth login --no-launch-browser`，发链接，等授权码，提交并验证 `gcloud auth list`。
3. `gcloud projects list`，让用户选 `PROJECT_ID`，执行 `gcloud config set project`。
4. `gcloud projects describe` 验证。
5. 后续只读操作直接执行；变更操作先展示完整命令与费用，等「确认」。

## 8. 常用只读命令

```bash
gcloud config list
gcloud auth list
gcloud projects list
gcloud projects describe <PROJECT_ID>
gcloud services list --enabled --project <PROJECT_ID>
gcloud compute instances list --project <PROJECT_ID>
gcloud storage buckets list --project <PROJECT_ID>
gcloud run services list --project <PROJECT_ID>
```

以上命令仅用于查看；涉及 `create` / `update` / `delete` / `enable` / IAM / 结算时，一律按第 4 节先确认。
