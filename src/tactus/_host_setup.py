"""Register Tactus MCP with coding-agent CLIs without replacing existing entries.

Codex supplies structured inspection, Claude supplies effective project-aware CLI
inspection, and agy stores JSON without a single-entry inspection command. Adds
always use the host CLI; this module only reads host configuration files.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

HOSTS = ("codex", "claude", "agy")
SERVER_NAME = "tactus-mcp"
_SERVER_ARGS = ["-m", "tactus.mcp"]
_TIMEOUT = 30


def _run(command: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, check=False, timeout=_TIMEOUT)


def _agy_entries() -> list[dict]:
    paths = [Path.home() / ".gemini/config/mcp_config.json"]
    # A command run inside a project must not overlook a workspace override.
    for parent in (Path.cwd(), *Path.cwd().parents):
        candidate = parent / ".agents/mcp_config.json"
        if candidate.is_file():
            paths.append(candidate)
            break
    entries = []
    for path in paths:
        if not path.exists():
            continue
        raw = path.read_text(encoding="utf-8")
        # agy itself creates empty config files before any server is configured.
        data = json.loads(raw) if raw.strip() else {}
        if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
            raise TypeError("Invalid agy MCP configuration")
        servers = data.get("mcpServers", {})
        if SERVER_NAME in servers:
            entry = servers[SERVER_NAME]
            if not isinstance(entry, dict):
                raise ValueError("Invalid agy Tactus MCP entry")
            entries.append(entry)
    return entries


def _entries(host: str, executable: str) -> list[dict]:
    if host == "agy":
        return _agy_entries()
    command = [executable, "mcp", "get", SERVER_NAME]
    if host == "codex":
        command.append("--json")
    result = _run(command)
    if result.returncode:
        if "No MCP server named" in result.stderr + result.stdout:
            return []
        raise ValueError(f"Could not inspect {host} MCP settings (exit {result.returncode})")
    if host == "codex":
        data = json.loads(result.stdout)
        if not isinstance(data, dict) or not isinstance(data.get("transport"), dict):
            raise ValueError("Invalid Codex MCP inspection response")
        return [{**data["transport"],
                 "disabled": data.get("enabled", True) is not True,
                 "enabled_tools": data.get("enabled_tools"),
                 "disabled_tools": data.get("disabled_tools")}]
    settings = dict(line.strip().split(": ", 1) for line in result.stdout.splitlines()
                    if ": " in line)
    if not all(field in settings for field in ("Type", "Command", "Args")):
        raise ValueError("Unrecognized Claude MCP inspection response")
    return [{"type": settings["Type"], "command": settings["Command"],
             "args": settings["Args"].split(),
             "disabled": "disabled" in settings.get("Status", "").lower()}]


def _matches(entry: dict, expected_command: str) -> bool:
    return (entry.get("type", "stdio") == "stdio"
            and not any(entry.get(field) for field in ("serverUrl", "url", "httpUrl", "sseUrl"))
            and entry.get("command") == expected_command
            and entry.get("args", []) == _SERVER_ARGS
            and not entry.get("disabled", False)
            # Codex's empty allowlist hides all tools; agy's empty list does not.
            and entry.get("enabled_tools") is None
            and not any(entry.get(field) for field in
                        ("disabled_tools", "enabledTools", "disabledTools")))


def register(host: str, *, check: bool) -> dict:
    """Inspect or add a user-level entry; an existing mismatch is never replaced.

    Configured means the effective command is configured, not that a DAW is
    running. Host tool policies and live connections require separate acceptance.
    """
    if host not in HOSTS:
        raise ValueError(f"Unsupported agent host: {host}")
    report = {"name": SERVER_NAME}
    if find_spec("mcp") is None:
        return {**report, "state": "unavailable",
                "reason": "Install tactus[mcp] in this Tactus environment"}
    executable = shutil.which(host)
    if executable is None:
        return {**report, "state": "unavailable", "reason": f"{host} CLI is not installed"}
    # Resolving the symlink loses the virtualenv's Tactus and MCP installations.
    expected_command = str(Path(sys.executable).absolute())
    try:
        entries = _entries(host, executable)
        if entries:
            if all(_matches(entry, expected_command) for entry in entries):
                return {**report, "state": "configured"}
            return {**report, "state": "conflict",
                    "reason": "An existing entry differs, is disabled, or filters tools; "
                              "inspect host settings before replacing it"}
        if check:
            return {**report, "state": "not_configured"}
        command = [executable, "mcp", "add"]
        if host == "claude":
            command += ["--scope", "user"]
        command += [SERVER_NAME, "--", expected_command, *_SERVER_ARGS]
        added = _run(command)
        if added.returncode:
            raise ValueError(f"Could not register {host} MCP entry (exit {added.returncode})")
        entries = _entries(host, executable)
        if not entries or not all(_matches(entry, expected_command) for entry in entries):
            raise ValueError(f"{host} did not retain the expected MCP entry; inspect its settings")
        return {**report, "state": "configured"}
    except subprocess.TimeoutExpired:
        return {**report, "state": "error", "reason": f"{host} MCP command timed out"}
    except (OSError, TypeError, ValueError):
        # Configuration/CLI output may contain credentials; never echo raw content.
        return {**report, "state": "error",
                "reason": f"Could not inspect or register {host} MCP settings; "
                          "check the host CLI and configuration"}
