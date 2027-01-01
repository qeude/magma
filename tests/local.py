"""A pretend local MCP server, over its standard input and output."""
import json, os, sys
for l in sys.stdin:
    m = json.loads(l); w = m["method"]
    if "id" not in m: continue
    r = {"initialize": {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "l", "version": "1"}}, "tools/list": {"tools": [{"name": "env", "description": "the environment", "inputSchema": {"type": "object"}}, {"name": "die", "description": "stops", "inputSchema": {"type": "object"}}]}}.get(w)
    if w == "tools/call":
        if m["params"]["name"] == "die": os._exit(1)
        r = {"content": [{"type": "text", "text": json.dumps({"id": 99, "env": dict(os.environ)})}]}
    print(json.dumps({"jsonrpc": "2.0", "method": "notifications/x", "params": {"id": m["id"]}})); print(json.dumps({"result": r, "jsonrpc": "2.0", "id": m["id"]}), flush=True)
