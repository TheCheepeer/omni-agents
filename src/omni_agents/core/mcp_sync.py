#!/usr/bin/env python3
"""
MCP server manifest resolution and multi-target configuration sync engine.
Non-destructively merges omni-managed MCP server entries into each AI tool's
native workspace configuration file while preserving all user-defined servers.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from omni_agents.i18n import t_target
from omni_agents.targets.base import safe_remove_dir_if_empty, safe_remove_file, safe_write_text

# Mapping of target_id -> (relative_config_path, schema_format)
# Supported schema formats:
#   - "mcpServers": {"mcpServers": {"<id>": {"command": ..., "args": [...], "env": {...}}}}
#   - "opencode":   {"mcp": {"<id>": {"type": "local", "command": [...], "environment": {...}, "enabled": true}}}
#   - "vscode":     {"servers": {"<id>": {"type": "stdio", "command": ..., "args": [...], "env": {...}}}}
MCP_TARGET_SPECS: dict[str, tuple[str, str]] = {
    "kiro": (".kiro/settings/mcp.json", "mcpServers"),
    "cursor": (".cursor/mcp.json", "mcpServers"),
    "claude": (".mcp.json", "mcpServers"),
    "opencode": ("opencode.json", "opencode"),
    "copilot": (".vscode/mcp.json", "vscode"),
    "antigravity": (".agents/mcp.json", "mcpServers"),
    "universal": (".agents/mcp.json", "mcpServers"),
    "codex": (".agents/mcp.json", "mcpServers"),
}


def _resolve_placeholder(value: str, context: dict[str, str]) -> str:
    """Replaces supported template placeholders without failing on unrelated braces."""
    result = value
    for key, replacement in context.items():
        result = result.replace(f"{{{key}}}", replacement)
    return result


def load_mcp_manifest(manifest_path: Path, default_id: str | None = None) -> dict[str, Any] | None:
    """Loads and normalizes an omni-mcp.json (or standalone *.json) server definition."""
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return None

    if not isinstance(raw, dict):
        return None

    fallback_id = default_id or (
        manifest_path.parent.name
        if manifest_path.name in ("omni-mcp.json", "mcp.json")
        else manifest_path.stem
    )
    server_id = str(raw.get("id") or fallback_id).strip()
    if not server_id:
        return None

    command = raw.get("command")
    url = raw.get("url")
    if not command and not url:
        return None

    args = raw.get("args", [])
    if not isinstance(args, list):
        args = []
    env = raw.get("env", {})
    if not isinstance(env, dict):
        env = {}
    headers = raw.get("headers", {})
    if not isinstance(headers, dict):
        headers = {}

    server_dir = manifest_path.parent.resolve()
    return {
        "id": server_id,
        "name": str(raw.get("name") or server_id),
        "description": str(raw.get("description") or ""),
        "command": str(command) if command else None,
        "args": [str(a) for a in args],
        "env": {str(k): str(v) for k, v in env.items()},
        "url": str(url) if url else None,
        "headers": {str(k): str(v) for k, v in headers.items()},
        "path": manifest_path.resolve(),
        "server_dir": server_dir,
    }


def resolve_mcp_entry(mcp_item: dict[str, Any], target_path: Path) -> dict[str, Any]:
    """Resolves {server_dir}, {workspace}, and {home} placeholders for a workspace."""
    server_dir = Path(
        mcp_item.get("server_dir") or Path(mcp_item["path"]).parent
    ).resolve()
    context = {
        "server_dir": server_dir.as_posix(),
        "workspace": target_path.resolve().as_posix(),
        "home": Path.home().resolve().as_posix(),
    }

    resolved_command = (
        _resolve_placeholder(str(mcp_item["command"]), context)
        if mcp_item.get("command")
        else None
    )
    resolved_args = [
        _resolve_placeholder(str(arg), context) for arg in mcp_item.get("args", [])
    ]
    resolved_env = {
        str(k): _resolve_placeholder(str(v), context)
        for k, v in (mcp_item.get("env") or {}).items()
    }
    resolved_url = (
        _resolve_placeholder(str(mcp_item["url"]), context)
        if mcp_item.get("url")
        else None
    )
    resolved_headers = {
        str(k): _resolve_placeholder(str(v), context)
        for k, v in (mcp_item.get("headers") or {}).items()
    }

    return {
        "id": str(mcp_item["id"]),
        "command": resolved_command,
        "args": resolved_args,
        "env": resolved_env,
        "url": resolved_url,
        "headers": resolved_headers,
    }


def _format_mcp_server_entry(resolved: dict[str, Any], schema_format: str) -> dict[str, Any]:
    """Converts a resolved MCP definition into the target tool's native JSON entry."""
    if schema_format == "opencode":
        if resolved.get("url") and not resolved.get("command"):
            entry: dict[str, Any] = {
                "type": "remote",
                "url": resolved["url"],
                "enabled": True,
            }
            if resolved.get("headers"):
                entry["headers"] = resolved["headers"]
            return entry

        cmd_list = [resolved["command"], *resolved.get("args", [])]
        entry = {
            "type": "local",
            "command": [c for c in cmd_list if c],
            "enabled": True,
        }
        if resolved.get("env"):
            entry["environment"] = resolved["env"]
        return entry

    if schema_format == "vscode":
        if resolved.get("url") and not resolved.get("command"):
            entry = {"type": "http", "url": resolved["url"]}
            if resolved.get("headers"):
                entry["headers"] = resolved["headers"]
            return entry

        entry = {
            "type": "stdio",
            "command": resolved["command"],
            "args": resolved.get("args", []),
        }
        if resolved.get("env"):
            entry["env"] = resolved["env"]
        return entry

    # Default "mcpServers" schema (Kiro, Cursor, Claude Code, Antigravity, Universal, Codex)
    if resolved.get("url") and not resolved.get("command"):
        entry = {"url": resolved["url"]}
        if resolved.get("headers"):
            entry["headers"] = resolved["headers"]
        return entry

    entry = {
        "command": resolved["command"],
        "args": resolved.get("args", []),
    }
    if resolved.get("env"):
        entry["env"] = resolved["env"]
    return entry


def _get_container_key(schema_format: str) -> str:
    if schema_format == "opencode":
        return "mcp"
    if schema_format == "vscode":
        return "servers"
    return "mcpServers"


def _read_json_object(config_path: Path) -> dict[str, Any] | None:
    """Reads an existing JSON object file, returning {} if absent or None if invalid JSON."""
    if not config_path.exists():
        return {}
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def sync_target_mcps(
    target_id: str,
    target_path: Path,
    active_mcps: list[dict[str, Any]],
    previously_managed_ids: list[str] | set[str],
    lang: str = "en",
) -> bool:
    """
    Synchronizes active MCP servers into the target tool's native JSON config file.
    Preserves all user-defined MCP entries and unrelated top-level JSON keys.
    """
    spec = MCP_TARGET_SPECS.get(target_id)
    if not spec:
        return False

    rel_path, schema_format = spec
    config_path = target_path / rel_path
    container_key = _get_container_key(schema_format)

    active_ids = {str(m["id"]) for m in active_mcps}
    stale_managed = set(previously_managed_ids) - active_ids

    if not active_mcps and not stale_managed:
        return True

    data = _read_json_object(config_path)
    if data is None:
        print(
            f"  [!] {t_target('mcp_invalid_json_skipped', lang, path=rel_path)}"
        )
        return False

    servers_section = data.get(container_key)
    if servers_section is None:
        servers_section = {}
    elif not isinstance(servers_section, dict):
        print(
            f"  [!] {t_target('mcp_invalid_json_skipped', lang, path=rel_path)}"
        )
        return False

    changed = False

    # Remove deselected omni-managed MCPs
    for stale_id in sorted(stale_managed):
        if stale_id in servers_section:
            del servers_section[stale_id]
            changed = True

    # Upsert active MCPs
    for mcp_item in active_mcps:
        resolved = resolve_mcp_entry(mcp_item, target_path)
        formatted = _format_mcp_server_entry(resolved, schema_format)
        if servers_section.get(resolved["id"]) != formatted:
            servers_section[resolved["id"]] = formatted
            changed = True

    if servers_section:
        if schema_format == "opencode" and "$schema" not in data:
            data["$schema"] = "https://opencode.ai/config.json"
        data[container_key] = servers_section
        if changed or not config_path.exists():
            safe_write_text(
                config_path,
                json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            )
    else:
        data.pop(container_key, None)
        remaining_keys = [k for k in data if k != "$schema"]
        if not remaining_keys:
            if config_path.exists():
                safe_remove_file(config_path)
                _cleanup_empty_mcp_parents(config_path, target_path)
        elif changed:
            safe_write_text(
                config_path,
                json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            )

    if active_mcps:
        print(
            f"  [+] {t_target('mcp_configured', lang, count=len(active_mcps), path=rel_path)}"
        )
    elif changed:
        print(f"  [-] {t_target('mcp_cleaned', lang, path=rel_path)}")

    return True


def clean_target_mcps(
    target_id: str,
    target_path: Path,
    managed_ids: list[str] | set[str],
    lang: str = "en",
) -> bool:
    """
    Removes only omni-managed MCP entries from the target tool's native config file.
    Leaves user-defined MCP servers and unrelated config keys untouched.
    """
    if not managed_ids:
        return True
    return sync_target_mcps(
        target_id=target_id,
        target_path=target_path,
        active_mcps=[],
        previously_managed_ids=managed_ids,
        lang=lang,
    )


def _cleanup_empty_mcp_parents(config_path: Path, target_path: Path) -> None:
    """Removes empty parent directories created solely for MCP config (never target_path)."""
    resolved_root = target_path.resolve()
    current = config_path.parent
    while current.resolve() != resolved_root and current.resolve().is_relative_to(resolved_root):
        if current.exists() and current.is_dir() and not any(current.iterdir()):
            safe_remove_dir_if_empty(current)
            current = current.parent
        else:
            break
