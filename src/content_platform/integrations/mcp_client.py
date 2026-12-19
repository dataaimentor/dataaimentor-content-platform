"""Minimal open-source MCP client (JSON-RPC 2.0 over stdio, stdlib only).

Lets platform agents reach external connections (Google Drive, GitHub,
Postgres, browser, social tooling) through Model Context Protocol servers
declared in config/mcp_servers.json. Disabled by default; each server must
be explicitly enabled and its credentials supplied via environment/secrets
named in `env_keys`. No credential values ever live in the repo.

Usage:
    registry = McpRegistry.load(repo_root / "config" / "mcp_servers.json")
    with registry.connect("github") as client:
        tools = client.list_tools()
        result = client.call_tool("search_repositories", {"query": "mcp"})
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any


class McpError(RuntimeError):
    pass


class McpClient:
    """One MCP server subprocess speaking newline-delimited JSON-RPC."""

    def __init__(self, command: list[str], env: dict[str, str], timeout: int = 60) -> None:
        self.timeout = timeout
        self._id = 0
        self.proc = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, env={**os.environ, **env},
        )
        self._request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "dataaimentor-content-platform", "version": "1.0"},
        })
        self._notify("notifications/initialized", {})

    def _send(self, payload: dict[str, Any]) -> None:
        assert self.proc.stdin
        self.proc.stdin.write(json.dumps(payload) + "\n")
        self.proc.stdin.flush()

    def _notify(self, method: str, params: dict[str, Any]) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def _request(self, method: str, params: dict[str, Any]) -> Any:
        self._id += 1
        request_id = self._id
        self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
        assert self.proc.stdout
        for line in self.proc.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if message.get("id") != request_id:
                continue
            if "error" in message:
                raise McpError(f"{method}: {message['error']}")
            return message.get("result")
        raise McpError(f"MCP server closed connection during {method}")

    def list_tools(self) -> list[dict[str, Any]]:
        result = self._request("tools/list", {}) or {}
        return list(result.get("tools", []))

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        return self._request("tools/call", {"name": name, "arguments": arguments or {}})

    def list_resources(self) -> list[dict[str, Any]]:
        result = self._request("resources/list", {}) or {}
        return list(result.get("resources", []))

    def read_resource(self, uri: str) -> Any:
        return self._request("resources/read", {"uri": uri})

    def list_prompts(self) -> list[dict[str, Any]]:
        result = self._request("prompts/list", {}) or {}
        return list(result.get("prompts", []))

    def get_prompt(self, name: str,
                   arguments: dict[str, Any] | None = None) -> Any:
        return self._request("prompts/get",
                             {"name": name, "arguments": arguments or {}})

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def __enter__(self) -> "McpClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


class McpRegistry:
    """Allowlisted MCP servers from config; env-only credentials."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.enabled = bool(config.get("enabled"))
        self.servers: dict[str, dict[str, Any]] = dict(config.get("servers", {}))

    @classmethod
    def load(cls, path: Path) -> "McpRegistry":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def available(self) -> list[str]:
        if not self.enabled:
            return []
        return [name for name, cfg in self.servers.items() if cfg.get("enabled")]

    def connect(self, name: str) -> McpClient:
        if not self.enabled:
            raise McpError("MCP disabled in config/mcp_servers.json (enabled=false)")
        cfg = self.servers.get(name)
        if not cfg:
            raise McpError(f"Unknown MCP server {name!r}; allowlist: {sorted(self.servers)}")
        if not cfg.get("enabled"):
            raise McpError(f"MCP server {name!r} is disabled; enable it in config first")
        env: dict[str, str] = {}
        for key in cfg.get("env_keys", []):
            value = os.environ.get(key, "")
            if not value:
                raise McpError(f"Missing secret env var {key} for MCP server {name!r}")
            env[key] = value
        args = []
        for arg in cfg.get("args", []):
            for key, value in env.items():
                arg = arg.replace("${" + key + "}", value)
            args.append(arg)
        return McpClient([str(cfg["command"]), *args], env)
