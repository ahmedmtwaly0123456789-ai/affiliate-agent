"""Minimal MCP-compatible JSON-RPC server for the cloud agent tool registry."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from agent_runtime import execute_tool, tool_declarations


def response(request_id: Any, result: Any = None, error: Any = None) -> dict:
    payload = {"jsonrpc": "2.0", "id": request_id}
    if error is not None:
        payload["error"] = error
    else:
        payload["result"] = result
    return payload


def handle(message: dict) -> dict | None:
    request_id = message.get("id")
    method = message.get("method")
    params = message.get("params", {})
    if method == "initialize":
        return response(request_id, {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "affiliate-agent-mcp", "version": "1.0.0"},
        })
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        tools = [
            {
                "name": declaration["name"],
                "description": declaration["description"],
                "inputSchema": declaration.get("parameters", {"type": "object", "properties": {}}),
            }
            for declaration in tool_declarations()
        ]
        return response(request_id, {"tools": tools})
    if method == "tools/call":
        name = str(params.get("name", ""))
        arguments = params.get("arguments", {})
        result = execute_tool(name, arguments, agent="affiliate-orchestrator")
        return response(request_id, {
            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
            "isError": result.get("status") == "failed",
        })
    return response(request_id, error={"code": -32601, "message": "Method not found"})


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
            payload = handle(message)
            if payload is not None:
                print(json.dumps(payload, ensure_ascii=False), flush=True)
        except json.JSONDecodeError:
            print(json.dumps({
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            }), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
