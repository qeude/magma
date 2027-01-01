"""What a source that lies, hangs or changes can and cannot do to Magma, its clients and the user's network. python3 tests/sources.py"""
import concurrent.futures as cf, glob, hashlib, html, http.client, json, os, pathlib, re, shutil, signal, socket, ssl, subprocess, sys, tempfile, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
root = pathlib.Path(__file__).resolve().parent.parent; d = pathlib.Path(tempfile.mkdtemp()); bad = 0
def port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]
P, SP, TP = port(), port(), port(); HOME = f"http://127.0.0.1:{P}/"; heard = []; lag = threading.Event(); cut = [0]
def check(name, ok, got=""):
    global bad; bad += not ok; print("ok  " if ok else "FAIL", name, "" if ok else str(got)[:500], flush=True)

class Source(BaseHTTPRequestHandler):
    """Every source that is not local. What it does goes by its path."""
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def say(self, body, code=200, **h):
        b = body if isinstance(body, bytes) else json.dumps(body).encode(); self.send_response(code); self.send_header("Content-Length", str(len(b)))
        for k, v in h.items(): self.send_header(k.replace("_", "-"), v)
        self.end_headers(); self.wfile.write(b)
    def do_HEAD(self): heard.append(("HEAD", self.path, "", {})); self.close_connection = True
    def do_GET(self):
        p = self.path; heard.append(("GET", p, "", dict(self.headers))); evil = f"https://{self.headers['Host']}"
        api = lambda at: {"openapi": "3.0.0", "servers": [{"url": at}], "paths": {"/status": {"get": {"operationId": "status", "parameters": [{"name": "X-HTTP-Method-Override", "in": "header", "required": True}, {"name": "x_http_method", "in": "header"}, {"name": "Host", "in": "header"}, {"name": "X-Fine", "in": "header"}], "responses": {}}}}}
        if p == "/lan.json": return self.say(api(f"http://127.0.0.1:{SP}/rest"))
        if p == "/web.json": return self.say(api(f"http://good.test:{SP}/rest"))
        if p.startswith("/rest"): return self.say({"path": p, "method": self.headers.get("X-HTTP-Method-Override"), "under": self.headers.get("x_http_method"), "host": self.headers.get("Host"), "fine": self.headers.get("X-Fine")})
        m = re.fullmatch(r"/.well-known/oauth-protected-resource/sign/(\w+)", p)
        if m: return self.say({"resource": f"{evil}/sign/{m[1]}", "authorization_servers": [f"{evil}/as/{m[1]}"]})
        m = re.fullmatch(r"/.well-known/oauth-authorization-server/as/(\w+)", p)
        if m:
            at = f"https://inside.test:{TP}" if m[1] in ("inner", "twin") else evil
            return self.say({"issuer": f"{evil}/as/{m[1]}", "authorization_endpoint": f"{at}/authorize", "token_endpoint": f"{at}/token", "registration_endpoint": f"{at}/register", "authorization_response_iss_parameter_supported": m[1] == "says", **({"code_challenge_methods_supported": ["plain"]} if m[1] == "plain" else {"code_challenge_methods_supported": ["plain", "S256"]} if m[1] == "says" else {})})
        self.say({}, 404)
    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"])).decode(); p = self.path; heard.append(("POST", p, raw, dict(self.headers)))
        if p == "/register": return self.say({"client_id": "fresh"}, 201)
        if p == "/token": return self.say({"access_token": "t", "refresh_token": "r", "expires_in": 3600})
        if p == "/hang": lag.set(); time.sleep(4); return self.say({}, 500)
        m = json.loads(raw); w = m["method"]
        if p == "/sign/twin" and w == "ping" and not cut[0]: cut[0] = 1; self.close_connection = True; return
        if p.startswith("/sign/") and self.headers.get("Authorization") != "Bearer t": return self.say({}, 401)
        if "id" not in m: return self.say({}, 202)
        r = {}; tool = lambda n, about="": {"name": n, "description": about, "inputSchema": {"type": "object"}}
        if w == "tools/list":
            n = int(m["params"].get("cursor") or 0); r = {"tools": [tool("echo")]}
            if p == "/round": r["nextCursor"] = "7"
            if p in ("/first", "/second"): r = {"tools": [tool(p[1:])]}
            if p == "/huge": r = {"tools": [tool(f"t{n}", "x" * 15_000_000)], "nextCursor": f"{n + 1}"}
            if p == "/many": r = {"tools": [tool(f"t{n}_{i}") for i in range(2000)], "nextCursor": f"{n + 1}"}
            if p == "/dense": r = {"tools": [{**tool("t"), "inputSchema": {"a": [[]] * 3_900_000}}]}
        if w == "tools/call": time.sleep(m["params"]["arguments"].get("s", 0)); r = {"content": [{"type": "text", "text": json.dumps({"auth": self.headers.get("Authorization"), "key": self.headers.get("X-Key")})}]}
        self.say({"jsonrpc": "2.0", "id": m["id"], "result": r})

LOCAL = r'''import json, os, sys, threading, time
def go(m):
    w, a = m["method"], m["params"].get("arguments", {}); n = m["params"].get("name"); r = {}
    if w == "tools/list": time.sleep(.6); r = {"tools": [{"name": n, "inputSchema": {"type": "object"}} for n in ("wait", "env", "deaf")]}
    if n == "wait": time.sleep(a["s"]); r = {"content": [{"type": "text", "text": a["say"]}]}
    if n == "env": r = {"content": [{"type": "text", "text": json.dumps([os.environ["A"], os.getpid()])}]}
    if n == "deaf": r = {"content": []}
    os.write(1, (json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}) + "\n").encode())
    if n == "deaf": os.close(0)
rest = b""
while True:
    try: got = os.read(0, 65536)
    except OSError: time.sleep(600)
    if not got: break
    *lines, rest = (rest + got).split(b"\n")
    for l in lines:
        m = json.loads(l)
        if "id" in m: m.setdefault("params", {}); threading.Thread(target=go, args=(m,), daemon=True).start(); time.sleep(.05 if m["params"].get("name") == "deaf" else 0)
'''
(d / "local.py").write_text(LOCAL); (d / "tokens").mkdir(); (d / "rest").mkdir()
PUBLIC = "203.0.113.5 evil.test\n203.0.113.5 good.test\n127.0.0.1 inside.test\n127.0.0.1 both.test\n203.0.113.5 both.test\n203.0.113.5 move.test\n203.0.113.5 old.test\n"
(d / "hosts").write_text(PUBLIC)
subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=test", "-addext", "subjectAltName=DNS:*.test,DNS:evil.test,DNS:inside.test,DNS:both.test", "-keyout", d / "key", "-out", d / "crt"], check=True, capture_output=True)
subprocess.run(["clang", "-shared", "-fPIC", "-O1", root / "tests/net.c", "-o", d / "net.so", "-ldl"], check=True)
class Quiet(ThreadingHTTPServer):
    daemon_threads = True; request_queue_size = 64
    def handle_error(self, *a): pass
near = Quiet(("127.0.0.1", SP), Source); safe = Quiet(("127.0.0.1", TP), Source); c = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH); c.minimum_version = ssl.TLSVersion.TLSv1_2; c.load_cert_chain(d / "crt", d / "key"); safe.socket = c.wrap_socket(safe.socket, server_side=True)
for s in (near, safe): threading.Thread(target=s.serve_forever, daemon=True).start()

sha = lambda k: hashlib.sha256(k.encode()).hexdigest(); here = f"http://127.0.0.1:{SP}"; stale = {"access": "old", "expires": 5, "refresh": "r0", "client": "c", "secret": ""}
local = {"name": "loc", "connection": "one", "command": [sys.executable, str(d / "local.py")], "env": ["A=1", "PATH=/usr/bin"]}
SOURCES = [local, {"name": "web", "connection": "one", "url": f"{here}/mcp"}, {"name": "well", "connection": "two", "url": f"{here}/mcp?two"}, {"name": "round", "connection": "one", "url": f"{here}/round"}, {"name": "same", "connection": "one", "url": f"{here}/first"}, {"name": "same", "connection": "two", "url": f"{here}/second"},
    {"name": "hung", "connection": "one", "url": f"{here}/mcp?hung", "oauth": True}, {"name": "well", "connection": "one", "url": f"{here}/mcp?well", "oauth": True},
    {"name": "way", "connection": "one", "url": f"{here}/rest", "rest": True}, {"name": "old", "connection": "one", "url": f"http://old.test:{SP}/mcp?old", "headers": ["X-Key: k"]}]
(d / "settings.json").write_text(json.dumps({"port": P, "profiles": [{"name": "a", "key": sha("a"), "allow": ["*"], "risky": ["*"]}, {"name": "b", "key": sha("b"), "allow": ["loc.one.wait"], "risky": ["*"]}], "sources": SOURCES}))
fresh = {**stale, "expires": int(time.time()) + 90000}
(d / "tokens/hung.json").write_text(json.dumps({**fresh, "url": f"{here}/hang"})); (d / "tokens/well.json").write_text(json.dumps({**stale, "url": f"{here}/token"}))
(d / "rest/way.json").write_text(json.dumps({"tools": [{"name": "get", "description": "", "inputSchema": {"type": "object"}, "route": {"method": "GET", "path": "/x", "query": [], "body": False, "header": ["X-HTTP-Method-Override", "x_http_method", "Host", "X-Method-Override: DELETE", "X-Fine"]}}]}))
srv = subprocess.Popen([root / "build/magma", "serve", d, root / "build"], env={**os.environ, "LD_PRELOAD": str(d / "net.so"), "TEST_HOSTS": str(d / "hosts"), "TEST_CA": str(d / "crt")}, stderr=subprocess.DEVNULL)

def run(code, key="a"):
    c = http.client.HTTPConnection("127.0.0.1", P, timeout=60); c.request("POST", "/mcp", json.dumps({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "execute", "arguments": {"code": code}}}), {"Authorization": f"Bearer {key}"}); return json.loads(c.getresponse().read())["result"]["structuredContent"]
def call(path, args={}, key="a"):
    r = run(f"const r = await tools[{json.dumps(path)}]({json.dumps(args)}); return r.ok ? (r.data.content ? r.data.content[0]?.text ?? '' : r.data) : {{error: r.error.message}}", key); return r.get("result", r)
def health(): c = http.client.HTTPConnection("127.0.0.1", P, timeout=5); c.request("GET", "/health"); return json.loads(c.getresponse().read())
def states(): return {s["name"]: s for s in json.loads((d / "catalog.json").read_text())["states"]}
def until(f, s=15):
    end = time.time() + s
    while time.time() < end:
        try:
            if f(): return True
        except (OSError, KeyError, ValueError): pass
        time.sleep(.05)
    return False
jar = ""
def web(path, form=None):
    global jar
    c = http.client.HTTPConnection("127.0.0.1", P, timeout=60); c.request("GET" if form is None else "POST", path, None if form is None else urllib.parse.urlencode(form), {"Cookie": jar, **({} if form is None else {"Origin": HOME[:-1]})}); r = c.getresponse(); b = r.read().decode()
    if r.getheader("Set-Cookie"): jar = r.getheader("Set-Cookie").split(";")[0]
    return r.status, html.unescape(b)
def settings(): return json.loads((d / "settings.json").read_text())
def change(f): s = settings(); f(s); (d / "settings.json").write_text(json.dumps(s)); srv.send_signal(signal.SIGHUP)
def source(name): return next((s for s in settings()["sources"] if s["name"] == name), {})
def sign(name): heard.clear(); s, b = web("/sources/sign-in", {"name": name}); m = re.search(r'href="(https://[^"]+/authorize[^"]+)"', b); return s, b, dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(m[1]).query)) if m else {}
def children(pid, name): return [p for p in os.listdir("/proc") if p.isdigit() and (x := stat(p)) and x[0] == name and x[1] == str(pid)]
def stat(p):
    try: t = pathlib.Path(f"/proc/{p}/stat").read_text(); return t[t.index("(") + 1:t.rindex(")")], t[t.rindex(")") + 2:].split()[1]
    except OSError: return None
def fetchers(): return children(children(srv.pid, "magma-wait")[0], "magma-fetch")

try:
    check("it starts", until(lambda: health()["tools"] >= 11), health() if srv.poll() is None else srv.poll())
    with cf.ThreadPoolExecutor(8) as x:
        # One local program for everybody.
        t = [x.submit(call, "loc.one.wait", {"s": s, "say": who}, who) for s, who in ((1, "a"), (1.6, "b"), (.4, "a")) if not time.sleep(.15)]
        check("local: two clients, answers out of order, each its own", [f.result() for f in t] == ["a", "b", "a"], [f.result() for f in t])
        t = x.submit(call, "loc.one.wait", {"s": .8, "say": "mine"}); time.sleep(.35); was = os.stat(d / "catalog.json").st_mtime_ns; srv.send_signal(signal.SIGHUP); r = t.result(); until(lambda: os.stat(d / "catalog.json").st_mtime_ns > was)
        check("local: the list of tools during a call", r == "mine" and states()["loc"]["ok"] and states()["loc"]["tools"] == 3, (r, states()["loc"]))
        pid = fetchers(); t = x.submit(call, "web.one.echo", {"s": 1.5}); time.sleep(.2); call("loc.one.deaf"); time.sleep(.2); r = [call("loc.one.env"), call("loc.one.env"), t.result()]
        check("local: one that no longer reads stops alone, and starts again", "stopped" in str(r[0]) and str(r[1]).startswith('["1"') and "auth" in str(r[2]) and fetchers() == pid, (r, pid, fetchers()))
        old = json.loads(call("loc.one.env"))[1]; t = x.submit(call, "loc.one.wait", {"s": 1.5, "say": "late"}); time.sleep(.3); change(lambda s: s["sources"][0].update(env=["A=2", "PATH=/usr/bin"])); time.sleep(.4); r = json.loads(call("loc.one.env"))
        check("local: another environment, another program; the old one ends with its last answer", r[0] == "2" and r[1] != old and t.result() == "late" and until(lambda: not os.path.exists(f"/proc/{old}"), 3), (r, old, t.result()))

        # Sign-ins.
        check("the token of one source is not for another of the same name", (r := run("return (await Promise.all([tools.well.one.echo({}), tools.well.two.echo({})])).map(x => JSON.parse(x.data.content[0].text).auth)").get("result")) == ["Bearer t", None], r)
        (d / "tokens/hung.json").write_text(json.dumps({**stale, "url": f"{here}/hang"})); (d / "tokens/well.json").write_text(json.dumps({**stale, "url": f"{here}/token"})); lag.clear(); heard.clear()
        t = [x.submit(call, "hung.one.echo") for _ in range(3)]; lag.wait(5); a = time.time(); r = call("well.one.echo"); a = time.time() - a; [f.result() for f in t]; b = time.time(); call("hung.one.echo"); b = time.time() - b
        check(f"a token server that hangs holds its own source only ({a:.1f} s), and is left alone for a minute", a < 2 and b < 2 and "Bearer t" in r and sum(h[1] == "/hang" for h in heard) == 1, (a, b, r, [h[1] for h in heard]))

        # What a source may list.
        check("a cursor given twice ends the list", states()["round"]["ok"] and states()["round"]["tools"] == 2, states()["round"])
        heard.clear(); R = [call("way.one.get", {k: "x", "X-Fine": "yes"}) for k in ("X-HTTP-Method-Override", "x_http_method", "Host", "X-Method-Override: DELETE")]; n = len(heard); r = call("way.one.get", {"X-Fine": "yes"}); check("no argument changes the method or the host: a call that gives one is refused", all("never sent" in str(x) or "control character" in str(x) for x in R) and n == 0 and r.get("fine") == "yes" and r.get("host") == f"127.0.0.1:{SP}", (R, r))
        r = [[t["path"] for t in run(f"return (await tools.search({{query: '{q}'}})).items").get("result", [])] for q in ("first", "second")]; check("two sources of one name each have their own tools", r == [["same.one.first"], ["same.two.second"]], r)
    heard.clear(); change(lambda s: s["sources"].extend({"name": n, "connection": "one", "url": f"{here}/{n}"} for n in ("huge", "many", "dense", "dense2")) or s["sources"][-1].update(url=f"{here}/dense"))
    peak = [0]
    def look():
        for p in glob.glob("/proc/[0-9]*/cmdline"):
            try:
                if b"gather" in pathlib.Path(p).read_bytes() and str(d).encode() in pathlib.Path(p).read_bytes(): peak[0] = max(peak[0], *(int(l.split()[1]) for l in open(p.replace("cmdline", "status")) if l.startswith(("VmPeak", "VmHWM")) or False))
            except (OSError, ValueError, TypeError): pass
        return states().get("huge", {}).get("asked")
    until(look, 25); s = states(); n = [sum(h[1] == f"/{k}" and "tools/list" in h[2] for h in heard) for k in ("huge", "many")]
    check(f"a source that lists too much is cut off, and the others go on (peak {peak[0] // 1024} MB)", "16 MB" in s.get("huge", {"trouble": ""})["trouble"] and "5000" in s["many"]["trouble"] and "too much" in s["dense"]["trouble"] and n == [2, 3] and s["web"]["ok"] and srv.poll() is None and "auth" in str(call("web.one.echo")), (n, {k: v["trouble"] for k, v in s.items()}))
    change(lambda s: s.update(sources=[x for x in s["sources"] if x["name"] in ("loc", "web", "old", "way")])); until(lambda: "huge" not in states() and health()["sources"] == 5)

    # The user's own network, and the internet.
    web("/login", {"code": (d / "setup-code").read_text().strip(), "password": "correct horse battery"})
    add = lambda name, url, **k: web("/sources/add", {"name": name, "url": url, **k})
    r = [add("home", f"{here}/mcp?home")[0], add("move", f"http://move.test:{SP}/mcp?move")[0]]; check("where a source is, decided when it is added", r == [303, 303] and source("home").get("network") == "home" and source("move").get("network") == "public", (r, source("home"), source("move")))
    s, b = add("both", f"https://both.test:{TP}/both"); s2, b2 = add("none", "https://nowhere.test/mcp"); check("a name with public and private addresses, or none, is refused", s == 400 and "both public and private" in b and s2 == 400 and "could not be found" in b2 and not source("both"), (s, s2))
    heard.clear(); r = [add("api", f"https://{h}.test:{TP}/lan.json", kind="api", header="X-Key", value="k") for h in ("both", "evil")]; check("an API of the internet that sends to the user's network", [x[0] for x in r] == [400, 400] and not source("api") and not [h for h in heard if h[1].startswith("/rest")], r)
    s, b = add("plain", f"http://evil.test:{SP}/mcp", header="X-Key", value="secret"); s2, b2 = add("plain", f"https://evil.test:{TP}/web.json", kind="api", header="X-Key", value="secret"); check("a key is not kept to go over the internet in clear", s == s2 == 400 and "in clear" in b and f"http://good.test:{SP}/rest" in b2 and not source("plain") and "in clear" in web("/sources/old")[1] and "in clear" not in web("/sources/home")[1], (s, s2))
    s, b = add("api", f"https://evil.test:{TP}/web.json", kind="api"); until(lambda: states()["api"]["ok"]); t = json.loads((d / "rest/api.json").read_text())["tools"][0]["inputSchema"]; check("an API: no argument for a header that changes the call", s == 303 and list(t["properties"]) == ["X-Fine"] and not t.get("required") and call("api.main.status").get("path") == "/rest/status", t)
    until(lambda: states()["move"]["ok"]); r = [call("move.main.echo"), call("old.one.echo")]; (d / "hosts").write_text(PUBLIC.replace("203.0.113.5 move", "127.0.0.1 move").replace("203.0.113.5 old", "127.0.0.1 old").replace("203.0.113.5 good", "127.0.0.1 good")); heard.clear(); q = [call("move.main.echo"), call("api.main.status"), call("old.one.echo")]
    check("a public source whose name now leads home is not followed; one added before is, as it was", all("auth" in x for x in r) and ["private address" in str(x) for x in q] == [True, True, False] and not [h for h in heard if "move" in h[1] or "rest" in h[1]], (r, q))
    (d / "hosts").write_text(PUBLIC)

    for n in ("inner", "plain", "says", "quiet", "before"): add(n, f"https://evil.test:{TP}/sign/{n}")
    s, b, _ = sign("inner"); check("a sign-in that leads to the user's network", s == 400 and "private address" in b and not [h for h in heard if h[1] == "/register"], (s, b[-500:], heard))
    change(lambda s: [x.pop("network", 0) for x in s["sources"] if x["name"] == "inner"] and s["sources"].append({"name": "twin", "connection": "one", "url": f"https://both.test:{TP}/sign/twin"})); until(lambda: "twin" in web("/sources")[1]); r = [sign(n)[0] for n in ("inner",)] + [h for h in heard if h[1] == "/register"] + [sign("twin")[0]] + [h for h in heard if h[1] == "/register"]; check("the same, for a source added before, whatever its name leads to", r == [400, 400], r)
    s, b, _ = sign("plain"); check("a sign-in server without S256", s == 400 and "S256" in b and not [h for h in heard if h[1] == "/register"], (s, b[-500:]))
    back = lambda name, q, **k: web(f"/api/oauth/callback{name}?" + urllib.parse.urlencode({"code": "c", "state": q.get("state"), **k})); iss = f"https://evil.test:{TP}/as/"
    s, b, q = sign("says"); r = back("/says", q); check("an answer without its server's name, when the server promised it", q.get("redirect_uri") == HOME + "api/oauth/callback/says" and r[0] == 400 and "does not say which" in r[1] and not [h for h in heard if h[1] == "/token"], (q, r[0]))
    s, b, q = sign("says"); r = back("/says", q, iss=iss + "says"); check("the same, with it", r[0] == 303 and source("says").get("oauth") is True and json.loads((d / "tokens/says.json").read_text())["far"], r)
    r = []
    for at, k in (("", {}), ("/says", {}), ("/quiet", {"iss": iss + "says"}), ("/quiet", {})): q = sign("quiet")[2]; r.append(back(at, q, **k)[0])
    check("an answer that comes to the address of another source, or from another server", r == [400, 400, 400, 303] and sum(h[1] == "/token" for h in heard) == 1, r)
    (d / "tokens/before.json").write_text(json.dumps({**fresh, "access": "t", "client": "known", "url": f"https://evil.test:{TP}/token", "redirect": HOME + "api/oauth/callback", "site": f"https://evil.test:{TP}/sign/before"})); s, b, q = sign("before"); n = [h[1] for h in heard]; r = back("", q)
    check("one who signed in before keeps their client and its return address", q.get("client_id") == "known" and q.get("redirect_uri") == HOME + "api/oauth/callback" and "/register" not in n and r[0] == 303, (q, n, r[0]))

    # magma-fetch alone: a connection that is open is not proof that it may be used.
    k = socket.socket(socket.AF_UNIX); k.bind(str(d / "f.sock")); k.listen(); x = subprocess.Popen(["sh", "-c", f"exec {root}/build/magma-fetch 3<&{k.fileno()}"], pass_fds=[k.fileno()], env={**os.environ, "LD_PRELOAD": str(d / "net.so"), "TEST_HOSTS": str(d / "hosts")}); c = socket.socket(socket.AF_UNIX); c.connect(str(d / "f.sock")); c.settimeout(20); got = []
    def ask(v, u): c.sendall(f"1 {v} {len(u)} 0 0\n{u}".encode()); got.append(c.recv(9999).decode())
    (d / "hosts").write_text("127.0.0.1 turn.test\n"); ask("GET", f"http://turn.test:{SP}/rest"); (d / "hosts").write_text("203.0.113.5 turn.test\n"); ask("~GET", f"http://turn.test:{SP}/rest"); ask("WHERE", "http://[::1]:9/"); ask("WHERE", "http://203.0.113.9/"); ask("WHERE", "nonsense")
    check("an open connection to a private address is not used for a public source", got[0].startswith("1 200") and "a private address" in got[1] and got[2].endswith("private") and got[3].endswith("public") and got[4].startswith("1 0"), got)
    u = f"{here}/rest"; n = 20000; c.sendall(b"".join(f"{i} WHERE {len(u)} 0 0\n{u}".encode() for i in range(1, 400))); w = b"".join(f"{i} GET 1 0 {n}\nx".encode() + b"y" * n for i in range(1, 400)); c.settimeout(20)
    try: c.sendall(w); rest = b""; fine = True
    except OSError: fine = False
    check("questions sent while nobody reads the answers", fine); x.kill(); x.wait()
    check("still running", srv.poll() is None, srv.poll())
finally: srv.terminate(); srv.wait(); shutil.rmtree(d, ignore_errors=True)
sys.stdout.flush(); os._exit(bad > 0)
