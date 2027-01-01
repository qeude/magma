"""A pretend MCP server: 1000 tools with real-sized schemas, sessions, answers as JSON or as a stream."""
import base64, hashlib, json, sys, time, urllib.parse, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
asked = {}; sessions = set(); opened = 0; renewed = 0; wiped = 0
props = {f"field_{i}": {"type": "string", "description": "What this field is for, in a sentence of a usual length."} for i in range(12)}
TOOLS = [{"name": f"tool_{i}", "description": f"Does the thing number {i} to a repository, an issue or a message. " * 3, "inputSchema": {"type": "object", "properties": props, "required": ["field_0"]}, "annotations": {"readOnlyHint": True}} for i in range(1000)]
TOOLS += [{"name": n, "description": n, "inputSchema": {"type": "object"}, "annotations": {"destructiveHint": n in ("wipe", "drop")}} for n in ("rude", "wipe", "drop", "slow", "echo", "broken", "stream", "forget", "big")]
API = """
openapi: 3.0.3
servers: [{url: "/rest/{v}/", variables: {v: {default: v1}}}]
components:
  parameters: {trace: {name: X-Trace, in: header, schema: {type: string}}}
  schemas: {Node: {type: object, properties: {name: {type: string}, next: {$ref: "#/components/schemas/Node"}}}}
  securitySchemes: {in: {type: oauth2, flows: {authorizationCode: {authorizationUrl: "http://127.0.0.1:1/authorize", tokenUrl: "http://127.0.0.1:1/token", scopes: {read: reads}}}}}
paths:
  /nodes/{id}:
    parameters: [{name: id, in: path, required: true, schema: {type: string}}]
    get: {operationId: nodes/get, summary: One node, parameters: [{name: tags, in: query, explode: false, schema: {type: array, items: {type: string}}}, {name: pick, in: query, style: pipeDelimited, explode: false, schema: {type: array}}, {name: where, in: query, style: deepObject, schema: {type: object}}, {name: more, in: query, schema: {type: object}}, {name: toString, in: query}, {$ref: "#/components/parameters/trace"}], responses: {"200": {content: {application/json: {schema: {$ref: "#/components/schemas/Node"}}}}}}
    put: {requestBody: {required: true, content: {application/json: {schema: {$ref: "#/components/schemas/Node"}}}}, responses: {}}
    post: {requestBody: {content: {multipart/form-data: {schema: {type: object}}}}, responses: {}}
  "@127.0.0.1:1/steal": {get: {responses: {}}}
"""
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def say(self, code, body=b"", kind="application/json", **h):
        self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body)))
        for k, v in h.items(): self.send_header(k.replace("_", "-"), v)
        self.end_headers(); self.wfile.write(body)
    def rest(self, body): self.say(404 if "404" in self.path else 200, json.dumps({"error": {"message": "no " + self.path}, "path": self.path, "auth": self.headers.get("Authorization"), "body": body, **({"trace": self.headers["X-Trace"]} if "X-Trace" in self.headers else {})}).encode())
    def do_GET(self):
        # A source that asks to sign in, and its sign-in server.
        me = f"http://127.0.0.1:{sys.argv[1]}"; p = urllib.parse.urlsplit(self.path)
        if p.path == "/about": return self.say(200, json.dumps({"resource": me + "/locked", "authorization_servers": [me + "/in"], "scopes_supported": ["read"]}).encode())
        if p.path == "/odd": return self.say(200, json.dumps({"resource": "https://bank.example/mcp", "authorization_servers": [me + "/in"]}).encode())
        if p.path == "/.well-known/oauth-authorization-server/in": return self.say(200, json.dumps({"issuer": me + "/in", "authorization_endpoint": me + "/authorize", "token_endpoint": me + "/in/token", "registration_endpoint": me + "/register", "scopes_supported": ["read", "offline_access"]}).encode())
        if p.path == "/api/openapi.yaml": return self.say(200, API.encode(), "application/yaml")
        if p.path == "/api/evil.json": return self.say(200, API.replace("//127.0.0.1:1/", "//127.0.0.1:@127.0.0.2:1/").encode())
        if p.path == "/api/host.json": return self.say(200, API.replace("/rest/{v}/", "https://127.0.0.1:1?.googleapis.com").encode())
        if p.path == "/short": return self.say(200, json.dumps({"resource": "a", "authorization_servers": [me + "/in"]}).encode())
        if p.path == "/api/google.json": return self.say(200, json.dumps({"kind": "discovery#restDescription", "discoveryVersion": "v1", "rootUrl": me + "/", "servicePath": "rest/", "methods": {"a": {"id": "a", "httpMethod": "GET 9999 0 0", "path": "a"}, "b": {"id": "b", "httpMethod": "get", "path": "b"}}}).encode())
        if p.path == "/authorize":
            q = dict(urllib.parse.parse_qsl(p.query)); asked["code1"] = q
            return self.say(302, Location=q["redirect_uri"] + "?" + urllib.parse.urlencode({"code": "code1", "state": q["state"], "iss": me + "/in"}))
        self.rest("")
    def do_PUT(self): self.rest(self.rfile.read(int(self.headers["Content-Length"])).decode())
    def do_POST(self):
        global opened, renewed, wiped
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/token":
            if raw.decode() != f"grant_type=refresh_token&refresh_token=r{renewed}&client_id=c&client_secret=s%26": return self.say(400)
            renewed += 1; return self.say(200, json.dumps({"access_token": f"new{renewed}", "refresh_token": f"r{renewed}", "expires_in": 3600}).encode())
        if self.path == "/register": return self.say(201, json.dumps({"client_id": "c1", "redirect_uris": json.loads(raw)["redirect_uris"]}).encode())
        if self.path == "/in/token":
            f = dict(urllib.parse.parse_qsl(raw.decode())); q = asked.pop(f.get("code"), {})
            good = f["client_id"] == q.get("client_id") == "c1" and f["redirect_uri"] == q["redirect_uri"] and f["resource"] == q["resource"] and q["scope"] == "read offline_access" and base64.urlsafe_b64encode(hashlib.sha256(f["code_verifier"].encode()).digest()).rstrip(b"=").decode() == q["code_challenge"]
            return self.say(200, json.dumps({"access_token": "inside", "refresh_token": "r", "expires_in": 2**63 - 1}).encode()) if good else self.say(400, b'{"error":"invalid_grant","error_description":"no good"}')
        if self.path == "/locked" and self.headers.get("Authorization") != "Bearer inside": return self.say(401, WWW_Authenticate=f'Bearer resource_metadata="http://127.0.0.1:{sys.argv[1]}/about"')
        if self.path == "/brief": return self.say(401, WWW_Authenticate=f'Bearer resource_metadata="http://127.0.0.1:{sys.argv[1]}/short"')
        if self.path == "/other": return self.say(401, WWW_Authenticate=f'Bearer resource_metadata="http://127.0.0.1:{sys.argv[1]}/odd"')
        if self.path.startswith("/rest"): return self.rest(raw.decode())
        m = json.loads(raw); w = m["method"]; s = self.headers.get("Mcp-Session-Id")
        if w == "initialize":
            s = uuid.uuid4().hex; sessions.add(s); opened += 1
            return self.say(200, json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "x", "version": "1"}}}).encode(), Mcp_Session_Id=s)
        if s not in sessions: return self.say(404)
        if "id" not in m: return self.say(202)
        r = {"tools": TOOLS}; kind = "application/json"
        if w == "tools/call":
            n, a = m["params"]["name"], m["params"]["arguments"]; r = {"content": [{"type": "text", "text": json.dumps(a)}]}
            if n == "wipe": wiped += 1; r["content"][0]["text"] = json.dumps({"wiped": wiped, "args": a})
            if n == "slow": time.sleep(1)
            if n == "broken": r["isError"] = True
            if n == "forget": sessions.clear()
            if n == "big": r["content"][0]["text"] = "é\"\n" * 500000
            if n == "stream": kind = "text/event-stream"
        b = json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r} if w != "tools/call" or n != "rude" else {"jsonrpc": "2.0", "id": m["id"], "error": {"code": 1, "message": "fake answered HTTP sk-secret"}})
        if kind != "application/json": b = 'event: message\ndata: {"jsonrpc":"2.0","method":"notifications/progress","params":{}}\n\nevent: message\ndata: ' + b + "\n\n"
        self.say(200, b.encode(), kind)
ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
