"""A single-tool stdio MCP server for the probe."""

from __future__ import annotations

import json
import sys
from typing import Any


def dispatch(request: dict[str, Any]) -> dict[str, Any]:
    method = request["method"]
    if method == "initialize":
        return {"result": {"protocolVersion": request["params"]["protocolVersion"],
                           "serverInfo": {"name": "probe", "version": "1"}, "capabilities": {"tools": {}}}}
    if method == "tools/list":
        return {"result": {"tools": [{"name": "probe_status", "description": "Return a fixed status.",
                                      "inputSchema": {"type": "object", "properties": {}}}]}}
    if method == "tools/call" and request["params"]["name"] == "probe_status":
        return {"result": {"content": [{"type": "text", "text": "probe-ready"}]}}
    if method == "ping":
        return {"result": {}}
    return {"error": {"code": -32601, "message": "method not implemented"}}


def main() -> None:
    for line in sys.stdin:
        try:
            request = json.loads(line)
        except ValueError:
            continue
        if "id" in request:
            response = {"jsonrpc": "2.0", "id": request["id"], **dispatch(request)}
            print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
