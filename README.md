# agent-skills-hub · 平台外的唯一正本

> 把 **Skill 与 MCP 配置放在平台外**，让 WorkBuddy 与 Meta Muse AI 各自来取，而不是维护两份拷贝。

## 为什么不放进某个平台内部

| 做法 | 问题 |
| --- | --- |
| Skill 只存 WorkBuddy `~/.workbuddy/skills/` | Muse 拿不到；换沙箱要手工搬 |
| Skill 只存 Muse workspace skill | WorkBuddy 拿不到；平台格式私有 |
| **GitHub 仓库作唯一正本** | 两边同步同一份文件；有版本、diff、回滚、secret scanning |

## 仓库结构

```
agent-skills-hub/
├── skills/                 # 唯一正本，每个技能一个目录（标准 SKILL.md 规范）
│   └── tencent-video-music/
├── mcp/                    # 自研 MCP 服务的说明与部署指引（代码按服务拆仓库）
├── mcp.json.example        # MCP 地址模板：只放 URL 与环境变量占位，绝不放密钥
├── AGENTS.md               # 平台无关的通用规则
├── install.sh              # macOS / Linux / Git Bash 一键安装
└── install.ps1             # Windows PowerShell 一键安装
```

## Skill 接入

### WorkBuddy（本机执行）

```powershell
# Windows
.\install.ps1
# 或 Git Bash
./install.sh
```

脚本把 `skills/*` 复制到 `%USERPROFILE%\.workbuddy\skills\`（macOS/Linux 为 `~/.workbuddy/skills/`），不覆盖仓库外文件。也可只装单个技能：

```powershell
Copy-Item -Recurse skills\tencent-video-music "$env:USERPROFILE\.workbuddy\skills\"
```

### Meta Muse AI（云端执行）

1. Muse → **Settings → Connectors → Add custom connector**，填入 MCP 地址（Muse **有** 自定义连接器设置页）。
2. 若用 AnythingMCP 的 **Agent Skills Finder** 连接器，可让 Muse 按仓库 URL 读取 `SKILL.md` 并保存为 workspace skill；读取时可 pin 到具体 commit / tag。
3. **关键限制**：该连接器只读文件、**不执行脚本**。依赖终端、本机服务或登录态的技能（例如本仓库的 `tencent-video-music`：需要本地 3888/8051 服务、ffmpeg、元宝 cookie）在 Muse 云沙箱里**跑不起来**，只能作为方法参考；真正执行须落在本机 WorkBuddy 或由你自己的公网 MCP 服务代理执行。

## MCP 接入

MCP 不能「两边共用本机端口」：Muse 跑在 Meta 云上，访问不到 `127.0.0.1`。正解是把 MCP 部署成**公网 HTTPS（Streamable HTTP）**，两个平台都连同一个地址。

- WorkBuddy：把 `mcp.json.example` 复制为 `~/.workbuddy/mcp.json`，填地址；密钥放环境变量或本地文件，**不要提交到本仓库**。
- Muse：Settings → Connectors 添加同一个 HTTPS 地址并授权；密钥走 Muse 的 Secrets 输入。
- 已有 Cloudflare 账号可直接用 Workers / Pages 部署，无需另买域名。

## 安全约定

- 本仓库**公开**，严禁出现真实 token / cookie / 账号密码 / `accounts.json` / `.env`。
- `.github/workflows/validate.yml` 在每次 push 时检查技能 frontmatter 与常见密钥模式。
- 需要密钥的配置一律使用 `.example` 模板 + 本地 `.env`（已加入 `.gitignore`）。
