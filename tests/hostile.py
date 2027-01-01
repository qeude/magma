"""What no honest client, agent or source would send, for a while; then the server must still answer.  python3 tests/hostile.py [SECONDS] [SEED]
With SANITIZE=1 sh runner/build.sh, the part that talks to the sources also reports any wrong access to memory."""
import glob, hashlib, http.client, json, os, pathlib, random, shutil, socket, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
root = pathlib.Path(__file__).resolve().parent.parent; d = pathlib.Path(tempfile.mkdtemp())
SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 30; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(10**9); print("seed", SEED, flush=True)
def port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]
SP, P, KEY = port(), port(), "test-key"; calm = threading.Event(); calm.set(); end = time.time() + SECONDS; done = {"requests": 0, "runs": 0, "answers": 0}

ODD = ["", "\0", "\n", "é", "\u2028", "😀", "\ud800", "__proto__", "constructor", "../../etc/passwd", "%s%n", "a" * 70000, "\r\nX: y", '"', "\\", "0", "-1", "1e999", "null"]
def value(r, deep=0):
    k = r.randrange(9 if deep < 5 else 6)
    if k < 2: return r.choice(ODD)
    if k == 2: return r.choice([0, -1, 2**31, 2**63, 2**64, -2**63, 1e308, 0.1])
    if k < 6: return r.choice([None, True, False])
    if k == 6: return [value(r, deep + 1) for _ in range(r.randrange(5))]
    return {r.choice(ODD + ["id", "method", "params", "result", "tools", "name", "content", "arguments", "error"]): value(r, deep + 1) for _ in range(r.randrange(6))}
def dump(x): return json.dumps(x).encode("utf-8", "surrogatepass")
def spoil(r, b):
    b = bytearray(b)
    for _ in range(r.randrange(1, 6)):
        if not b: break
        i = r.randrange(len(b)); k = r.randrange(4)
        if k == 0: b[i] = r.randrange(256)
        elif k == 1: del b[i:i + r.randrange(1, 20)]
        elif k == 2: b[i:i] = bytes(r.randrange(256) for _ in range(r.randrange(1, 20)))
        else: b = b[:i]
    return bytes(b)

class Source(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def handle(self):
        try: super().handle()
        except (OSError, ValueError): pass
    def do_GET(self): self.do_POST()
    def do_POST(self):
        r = random.Random(time.time_ns()); raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)); done["answers"] += 1
        try: m = json.loads(raw)
        except ValueError: m = {}
        w = m.get("method") if isinstance(m, dict) else ""; good = {"tools": [{"name": "echo", "description": "echo", "inputSchema": {"type": "object"}}]}
        if w == "tools/call": good = {"content": [{"type": "text", "text": "fine"}]}
        if w == "initialize": good = {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "x", "version": "1"}}
        body, kind, code, heads = dump({"jsonrpc": "2.0", "id": m.get("id", 1) if isinstance(m, dict) else 1, "result": good}), "application/json", 200, []
        if not calm.is_set():
            k = r.randrange(10)
            if k == 0: body = spoil(r, body)
            if k == 1: body = dump({"jsonrpc": "2.0", "id": m.get("id"), "result": value(r)})
            if k == 2: body = dump(value(r))
            if k == 3: kind, body = "text/event-stream", spoil(r, b"event: message\ndata: " + body + b"\n\n")
            if k == 4: code = r.choice([204, 301, 302, 400, 401, 404, 500, 599]); heads = [("Location", "file:///etc/passwd"), ("WWW-Authenticate", 'Bearer resource_metadata="' + "x" * r.choice([0, 200, 255, 256, 5000]) + r.choice(['"', ""]))]
            if k == 5: heads = [("Mcp-Session-Id", "s" * r.choice([0, 255, 256, 257, 9000]))]
            if k == 6: body = b"[" * 200000
            if k == 7:
                try: self.wfile.write(bytes(r.randrange(256) for _ in range(300)))
                except OSError: pass
                self.close_connection = True; return
            if k == 8: heads = [("Content-Encoding", r.choice(["gzip", "br", "deflate"]))]
        short = not calm.is_set() and r.random() < .1
        try:
            self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body) + (50 if short else 0)))
            for h in heads: self.send_header(*h)
            self.end_headers(); self.wfile.write(body)
        except OSError: pass
        # A promise of more that stays open would hold a call for two minutes, and in a long run every worker.
        if short: self.close_connection = True

LOCAL = r'''import json, os, random, sys
r = random.Random(os.getpid())
for line in sys.stdin:
    m = json.loads(line); i = m.get("id"); k = r.randrange(8); ok = lambda x: json.dumps({"jsonrpc": "2.0", "id": i, "result": x})
    if i is None: continue
    good = {"tools": [{"name": "echo", "inputSchema": {"type": "object"}}]} if m["method"] == "tools/list" else {"content": [{"type": "text", "text": "fine"}]}
    if os.path.exists(sys.argv[1]) or m["method"] == "initialize": k = 7
    if k == 0: os._exit(1)
    if k == 1: sys.stdout.buffer.write(bytes(r.randrange(256) for _ in range(500)) + b"\n")
    if k == 2: print('{"id":' + "9" * 400 + "}\n" + '{"id"' + "\n" + '"\\', flush=True)
    if k == 3: print("[" * 100000, flush=True)
    if k == 4: print(ok(good) + "\n" + ok(good), flush=True); continue
    print(ok(good), flush=True)
'''
(d / "local.py").write_text(LOCAL)
(d / "settings.json").write_text(json.dumps({"port": P, "profiles": [{"name": "a", "key": hashlib.sha256(KEY.encode()).hexdigest(), "allow": ["*"], "risky": ["*"]}], "sources": [
    {"name": "web", "connection": "a", "url": f"http://127.0.0.1:{SP}/mcp"}, {"name": "near", "connection": "a", "command": [sys.executable, str(d / "local.py"), str(d / "calm")], "env": ["PATH=/usr/bin"]}]}))
(d / "calm").touch()
class Quiet(ThreadingHTTPServer):
    daemon_threads = True
    def handle_error(self, *a): pass
threading.Thread(target=Quiet(("127.0.0.1", SP), Source).serve_forever, daemon=True).start()
server = subprocess.Popen([root / "build/magma", "serve", d, root / "build"], stderr=open(d / "log", "w"), env={**os.environ, "ASAN_OPTIONS": f"log_path={d}/asan:detect_leaks=0", "UBSAN_OPTIONS": f"log_path={d}/asan:print_stacktrace=1"})

def post(body, path="/mcp", key=KEY, timeout=40):
    c = http.client.HTTPConnection("127.0.0.1", P, timeout=timeout)
    try: c.request("POST", path, body, {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}); return c.getresponse().read()
    finally: c.close()
def run(code): return json.loads(post(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "execute", "arguments": {"code": code}}})))["result"]["structuredContent"]
def honest(): return run("const all = await Promise.all([tools.web.a.echo({}), tools.near.a.echo({})]); return all.map(x => x.ok)").get("result") == [True, True]
def until(f, s):
    stop = time.time() + s
    while time.time() < stop:
        try:
            if f(): return True
        except (OSError, http.client.HTTPException, KeyError, ValueError, TypeError): pass
        time.sleep(.2)
    return False

CODE = ["return await tools.web.a.echo({a: 1})", "return await tools.near.a.echo({a: 1})", "return await tools.search({query: 'echo'})", "return await tools.describe.tool({path: 'web.a.echo'})", "for(;;);", "return 'x'.repeat(5e7)", "throw {a: 1}", "return new Proxy({}, {get(){throw 1}})",
        "__send('{\"t\":\"call\"}'); return 1", "__send('not json'); return 1", "__send('{\"t\":\"done\",\"result\":'); return 1", "__reply('x'); return 1", "Object.prototype.then = 1; return await tools.web.a.echo({})", "return await Promise.all(Array.from({length: 300}, () => tools.web.a.echo({})))", "Array.prototype.map = null; return [1]", "emit({type: 'image'}); return Symbol()", "const a = []; a[4294967294] = 1; return a", "return /(a+)+$/.test('a'.repeat(40) + 'b')", "return 10n"]
def attack(n):
    r = random.Random(SEED * 100 + n)
    while time.time() < end:
        k = r.randrange(5)
        try:
            if k == 0: done["runs"] += 1; c = r.choice([c for c in CODE if c != "for(;;);" and "a+" not in c] if r.random() < .98 else CODE); run(c if r.random() < .7 else spoil(r, c.encode()).decode("utf8", "replace"))
            elif k == 1: done["requests"] += 1; post(dump({"jsonrpc": "2.0", "id": value(r), "method": r.choice(["tools/call", "tools/list", "initialize", "ping", "x"]), "params": value(r)}), timeout=25)
            elif k == 2: done["requests"] += 1; post(dump(value(r)), path=r.choice(["/mcp", "/", "/health", "/sign-in", "/approve", "/" + "x" * 9000]), key=r.choice([KEY, "no", ""]), timeout=25)
            else:
                done["requests"] += 1; raw = b"POST /mcp HTTP/1.1\r\nHost: a\r\nAuthorization: Bearer test-key\r\nContent-Length: 46\r\n\r\n" + b'{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
                with socket.create_connection(("127.0.0.1", P), 3) as s: s.sendall(spoil(r, raw)); s.settimeout(.2); s.recv(999)
        except (OSError, http.client.HTTPException, KeyError, ValueError, TypeError): pass
        if server.poll() is not None: return

bad = []
try:
    if not until(honest, 20): bad.append("it does not answer even before: " + open(d / "log").read()[-500:])
    calm.clear(); (d / "calm").unlink(); all_ = [threading.Thread(target=attack, args=(n,), daemon=True) for n in range(8)]
    for t in all_: t.start()
    for t in all_: t.join(max(0, end - time.time()) + 45)
    calm.set(); (d / "calm").touch(); print(done, flush=True)
    if server.poll() is not None: bad.append(f"the server stopped ({server.returncode}): " + open(d / "log").read()[-1500:])
    elif not until(honest, 45): bad.append("it no longer answers an honest client")
    for f in glob.glob(f"{d}/asan*"): bad.append(open(f).read()[:4000])
finally:
    server.kill(); server.wait(); shutil.rmtree(d, ignore_errors=True)
for b in bad: print("FAIL", b)
print("still standing" if not bad else f"to see it again: python3 tests/hostile.py {SECONDS:g} {SEED}"); sys.stdout.flush(); os._exit(bool(bad))
