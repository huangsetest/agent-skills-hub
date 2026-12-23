# MCP 服务

本目录只放**自研 MCP 服务的说明与部署入口**，不放凭证。

建议：每个独立 MCP 服务单独建仓库并部署到公网 HTTPS（Streamable HTTP），本仓库的 `mcp.json.example` 只登记地址模板，供 WorkBuddy 与 Muse AI 共同引用。

## 部署要点

- 端点必须是公网可达的 HTTPS，Muse 运行在 Meta 云上，无法访问 `127.0.0.1` 或局域网地址。
- 鉴权用 Bearer Token / OAuth；Token 通过平台 Secrets 或本机环境变量注入，不写进本仓库。
- 若服务必须访问本机文件/端口，可在自有 VPS 或家中机器上用 Cloudflare Tunnel 暴露，并加 IP/Token 白名单。
