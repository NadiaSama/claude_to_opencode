#!/usr/bin/env python3
"""
把 Claude Code 的 MCP 配置转换成 OpenCode 格式。

读取：~/.claude.json (用户级) + ~/.claude/settings.json (全局) + 项目级
写入：~/.config/opencode/opencode.json
"""

import argparse
import json
import sys
from pathlib import Path


def convert_mcp_server(name, server):
    """把单个 Claude Code MCP 条目转换成 OpenCode 格式。"""
    server_type = server.get("type", "stdio")

    # SSE / remote 类型
    if server_type == "sse" or "url" in server:
        result = {"type": "remote", "url": server["url"]}
        if "headers" in server:
            result["headers"] = server["headers"]
        return result

    # stdio / 本地类型
    command = server.get("command", "")
    args = server.get("args", [])
    full_command = ([command] if command else []) + list(args)

    result = {"type": "local", "command": full_command}

    # env → environment
    if "env" in server:
        result["environment"] = server["env"]

    return result


def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as e:
        print(f"  警告：{path} 解析失败：{e}", file=sys.stderr)
        return {}


def collect_claude_mcps():
    """收集所有 Claude Code 的 MCP 配置（用户级 + 全局 + 项目级）。"""
    all_mcps = {}  # name -> (server_config, source_path)

    # 1. 用户级配置（~/.claude.json，claude mcp add -s user 写入这里）
    user_config = Path.home() / ".claude.json"
    data = load_json(user_config)
    for name, server in data.get("mcpServers", {}).items():
        all_mcps[name] = (server, str(user_config))

    # 2. 全局配置（~/.claude/settings.json）
    global_settings = Path.home() / ".claude" / "settings.json"
    data = load_json(global_settings)
    for name, server in data.get("mcpServers", {}).items():
        if name not in all_mcps:
            all_mcps[name] = (server, str(global_settings))

    # 3. 项目级配置（settings.local.json）
    projects_dir = Path.home() / ".claude" / "projects"
    if projects_dir.exists():
        for project_dir in projects_dir.iterdir():
            local_settings = project_dir / "settings.local.json"
            if local_settings.exists():
                data = load_json(local_settings)
                for name, server in data.get("mcpServers", {}).items():
                    if name not in all_mcps:
                        all_mcps[name] = (server, str(local_settings))
                    else:
                        print(f"  跳过重复 MCP '{name}'（已从更高优先级配置加载）")

    return all_mcps


GLOBAL_CONFIG_PATH = Path.home() / ".config" / "opencode" / "opencode.json"
OPENCODE_SCHEMA = "https://opencode.ai/config.json"


def load_or_init_config(path, init_content=None):
    """读取 JSON 配置文件，不存在则返回 init_content（默认空字典）。"""
    if path.exists():
        return load_json(path)
    print(f"  未找到 {path}，将创建新配置。")
    return init_content if init_content is not None else {}


def apply_base_url(config, base_url):
    """将自定义端点写入 provider.anthropic.options.baseURL，已存在则跳过。"""
    existing = (
        config
        .get("provider", {})
        .get("anthropic", {})
        .get("options", {})
        .get("baseURL")
    )
    if existing:
        print(f"  baseURL 已存在（{existing}），跳过，不覆盖。")
        return config

    config.setdefault("provider", {}) \
          .setdefault("anthropic", {}) \
          .setdefault("options", {})["baseURL"] = base_url
    print(f"  已设置 provider.anthropic.options.baseURL = {base_url}")
    return config


def write_config(path, config):
    """备份并写入 JSON 配置文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.exists():
        backup = path.with_suffix(".json.bak")
        backup.write_text(path.read_text())
        print(f"  已备份原配置：{backup}")

    with open(path, "w") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"  已写入：{path}")


def main():
    parser = argparse.ArgumentParser(
        description="将 Claude Code MCP 配置迁移到 OpenCode，并初始化全局 opencode.json。"
    )
    parser.add_argument(
        "--base-url",
        metavar="URL",
        help="自定义 Anthropic 兼容 API 端点，写入全局 provider.anthropic.options.baseURL（已存在则跳过）",
    )
    args = parser.parse_args()

    print("=== Claude Code MCP → OpenCode 转换工具 ===\n")

    # 1. 处理全局配置（schema + base-url）
    print("[ 步骤 1 ] 检查全局 opencode.json")
    global_config = load_or_init_config(
        GLOBAL_CONFIG_PATH, init_content={"$schema": OPENCODE_SCHEMA}
    )

    if args.base_url:
        print("\n[ 步骤 2 ] 配置自定义 API 端点")
        global_config = apply_base_url(global_config, args.base_url)
    else:
        print("\n[ 步骤 2 ] 未指定 --base-url，跳过端点配置")

    print("\n[ 步骤 3 ] 写入全局配置")
    write_config(GLOBAL_CONFIG_PATH, global_config)

    # 2. 处理项目级 MCP 配置（写到当前目录）
    print("\n[ 步骤 4 ] 迁移 Claude Code MCP 配置 → 当前目录 opencode.json")
    claude_mcps = collect_claude_mcps()

    if not claude_mcps:
        print("  未找到任何 MCP 配置（~/.claude.json 和 ~/.claude/settings.json 均无 mcpServers）。")
        return

    print(f"  找到 {len(claude_mcps)} 个 MCP 服务：")
    for name, (_, source) in claude_mcps.items():
        print(f"    - {name}  (来自 {source})")

    converted = {name: convert_mcp_server(name, srv) for name, (srv, _) in claude_mcps.items()}

    project_config_path = Path.cwd() / "opencode.json"
    project_config = load_or_init_config(project_config_path)

    existing_mcp = project_config.get("mcp", {})
    overlap = set(existing_mcp.keys()) & set(converted.keys())
    if overlap:
        print(f"  警告：以下 MCP 已存在，将被覆盖：{overlap}")

    project_config["mcp"] = {**existing_mcp, **converted}

    print("\n  转换结果预览：")
    print(json.dumps({"mcp": converted}, indent=2, ensure_ascii=False))

    print("\n[ 步骤 5 ] 写入项目级配置")
    write_config(project_config_path, project_config)


if __name__ == "__main__":
    main()
