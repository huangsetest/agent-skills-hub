# MCP 索引

本目录只放自研 MCP 服务的说明与部署入口，**不放凭证**。详细部署约定见 `mcp/README.md`，地址模板见根目录 `mcp.json.example`。

| 服务名 | 用途 | 公网 HTTPS 端点 | 说明 |
| --- | --- | --- | --- |
| （暂无登记） | — | — | 新增服务时在此登记；代码按服务单独建仓库，密钥走平台 Secrets 或本机环境变量，绝不写入本仓库 |

## 约定

- 端点必须是公网可达的 HTTPS（Streamable HTTP）；Muse 运行在 Meta 云上，访问不到 `127.0.0.1` 或局域网地址。
- 鉴权用 Bearer Token / OAuth；Token 通过平台 Secrets 或本机环境变量注入，不写进本仓库。
