from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
from collections import deque
from pathlib import Path
from typing import Any, TextIO

EXPECTED_TOOLS = {
    "list-session-recordings",
    "query-analytics-dashboard",
    "query-documentation-resources",
}


class McpDiscoveryError(RuntimeError):
    """Raised when the local MCP process cannot complete discovery."""


def _read_stdout(stream: TextIO, messages: queue.Queue[str]) -> None:
    for line in stream:
        messages.put(line)


def _read_stderr(stream: TextIO, lines: deque[str]) -> None:
    for line in stream:
        lines.append(line.rstrip())


def run_mcp_discovery(config_file: Path, *, timeout_seconds: float = 25.0) -> dict[str, Any]:
    if timeout_seconds <= 0:
        raise McpDiscoveryError("Discovery timeout must be greater than zero.")
    command = [
        sys.executable,
        "-m",
        "ms_clarity_cli",
        "--config",
        str(config_file),
        "mcp",
    ]
    process = subprocess.Popen(  # noqa: S603
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    if process.stdin is None or process.stdout is None or process.stderr is None:
        process.kill()
        raise McpDiscoveryError("Unable to open MCP subprocess pipes.")

    messages: queue.Queue[str] = queue.Queue()
    stderr_lines: deque[str] = deque(maxlen=20)
    threading.Thread(target=_read_stdout, args=(process.stdout, messages), daemon=True).start()
    threading.Thread(target=_read_stderr, args=(process.stderr, stderr_lines), daemon=True).start()

    def send(payload: dict[str, Any]) -> None:
        process.stdin.write(json.dumps(payload) + "\n")
        process.stdin.flush()

    def receive(expected_id: int) -> dict[str, Any]:
        while True:
            try:
                line = messages.get(timeout=timeout_seconds)
            except queue.Empty as exc:
                stderr = "\n".join(stderr_lines)
                raise McpDiscoveryError(
                    f"Timed out waiting for MCP response {expected_id}. Recent stderr: {stderr or '[none]'}"
                ) from exc
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if payload.get("id") == expected_id:
                return payload

    try:
        send(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "ms-clarity-check", "version": "1.0"},
                },
            }
        )
        initialized = receive(1)
        if "error" in initialized:
            raise McpDiscoveryError(f"MCP initialize failed: {initialized['error']}")
        send({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools_response = receive(2)
        if "error" in tools_response:
            raise McpDiscoveryError(f"MCP tools/list failed: {tools_response['error']}")
        tools = tools_response.get("result", {}).get("tools", [])
        names = {str(item.get("name")) for item in tools if isinstance(item, dict)}
        missing = sorted(EXPECTED_TOOLS - names)
        if missing:
            raise McpDiscoveryError(f"MCP discovery is missing expected tools: {', '.join(missing)}")
        return {
            "mcp_discovery": "passed",
            "tools": sorted(names),
            "protocol_version": initialized.get("result", {}).get("protocolVersion"),
        }
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
