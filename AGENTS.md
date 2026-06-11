# claude-to-opencode

将 Claude Code 的 MCP 配置迁移到 OpenCode，并初始化 OpenCode 全局配置的 CLI 工具。

## 项目目的

在 Linux 环境（WSL / 虚拟机）上，把已有的 Claude Code MCP 服务配置一键转换成 OpenCode 格式，同时完成全局配置的初始化（provider 端点等）。

安装后可在任意机器上通过单条命令完成迁移，无需手动编辑 JSON 文件。

## 安装

```bash
pipx install git+https://github.com/<your-username>/opencode_migrate
```

## 使用

```bash
# 迁移 MCP + 初始化全局配置（指定自定义 API 端点）
claude2opencode --base-url "http://172.22.x.x:8317/v1"

# 仅迁移 MCP，不修改端点
claude2opencode
```

## 行为说明

| 操作 | 写入位置 |
|------|---------|
| `$schema` + `provider.anthropic.options.baseURL` | `~/.config/opencode/opencode.json`（全局，不存在则创建） |
| MCP 服务配置 | 运行命令的当前目录下的 `opencode.json`（项目级） |

- `--base-url` 指定的端点若已存在则跳过，不覆盖。
- MCP 同名条目若已存在则覆盖（带警告）。
- 写入前自动备份原文件为 `*.json.bak`。

## MCP 配置读取来源

按优先级从高到低：

1. `~/.claude.json`（`claude mcp add -s user` 写入的用户级配置）
2. `~/.claude/settings.json`（全局配置）
3. `~/.claude/projects/*/settings.local.json`（项目级缓存）

同名服务以最高优先级的为准。

## 文件结构

```
claude_to_opencode.py   # 主逻辑
pyproject.toml          # Python 包配置，定义 claude2opencode 命令
migration-analysis.md   # 迁移分析文档
```
