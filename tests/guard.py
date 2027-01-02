"""What the page shows, what an agent cannot get around, and what one client cannot take from the others.  python3 tests/guard.py
Six servers at once, each with its own checks. BUILD: the folder of the programs, build/ unless given."""
import concurrent.futures as cf, hashlib, html, http.client, json, os, pathlib, re, select, signal, socket, subprocess, sys, tempfile, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
root = pathlib.Path(__file__).resolve().parent.parent; BUILD = pathlib.Path(os.environ.get("BUILD") or root / "build").resolve()
def port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]
SP = port(); STARTED = []; got = []; asked = []; slow = [0]; bad = 0; lock = threading.Lock()
def check(name, ok, seen=""):
    global bad
    with lock: bad += not ok; print("ok  " if ok else "FAIL", name, "" if ok else str(seen)[:600], flush=True)
def until(f, s=10):
    end = time.time() + s
    while time.time() < end:
        if f(): return True
        time.sleep(.1)
    return False

# ---- a pretend source ----
text = {"type": "string"}; safe = {"destructiveHint": False}; free = {"type": "object"}
mail = {"type": "object", "properties": {"to": text, "text": text, "raw": text, "n": {}, "opts": {"$ref": "#/$defs/O"}, "rows": {"type": "array", "items": {"$ref": "#/$defs/O"}}}, "$defs": {"O": {"type": "object", "properties": {"loud": {"type": "boolean"}}}}}
BASE = [{"name": "wipe", "inputSchema": mail, "annotations": {"destructiveHint": True}}, {"name": "echo", "inputSchema": free, "annotations": safe}, {"name": "label", "inputSchema": free, "annotations": safe}, {"name": "slow", "inputSchema": free, "annotations": safe},
        {"name": "silent", "inputSchema": free}, {"name": "allowed", "inputSchema": free}, {"name": "reads", "inputSchema": free, "annotations": {"readOnlyHint": True}}, {"name": "turns", "inputSchema": free, "annotations": {"destructiveHint": True}}]
TOOLS = list(BASE)
LONG = [{"name": n, "inputSchema": {"type": "object", "properties": {"a": {"enum": [0] * k}}}, "annotations": {"destructiveHint": True}} for n, k in (("near", 60_000), ("next", 60_000), ("over", 400_000))]
ring = {"$ref": "#/$defs/x"}; many = {f"k{i}": {} for i in range(3000)}
LONG += [{"name": n, "inputSchema": {"type": "object", "properties": {"a": a}, "$defs": D}, "annotations": {"destructiveHint": True}} for n, a, D in (
    ("ring", ring, {"x": ring}), ("maze", ring, {"x": {"allOf": [ring] * 9}}), ("rings", {"items": ring}, {"x": {"allOf": [{"items": ring}, ring]}}),
    ("chain", {"$ref": "#/$defs/x0"}, {f"x{i}": {"$ref": f"#/$defs/x{i + 1}"} for i in range(1500)}), ("wide", {"additionalProperties": {"enum": [0] * 50_000}}, {}), ("far", {"$ref": "#" + "/$defs" * 9000}, {}))]
class Source(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        if self.path.startswith("/api"): asked.append((self.command, self.path, raw)); return self.say({"ok": 1})
        m = json.loads(raw); w = m.get("method")
        if w == "tools/call":
            got.append((m["params"]["name"], raw))
            if m["params"]["name"] == "echo" and "dense" in m["params"]["arguments"]: return self.say({"jsonrpc": "2.0", "id": m["id"], "result": {"structuredContent": [[]] * 3_000_000}})
            if m["params"]["name"] == "slow": slow[0] += 1; time.sleep(m["params"]["arguments"].get("s", .3))
        self.say({"jsonrpc": "2.0", "id": m.get("id"), "result": {"tools": LONG if self.path == "/long" else TOOLS} if w == "tools/list" else {"content": [{"type": "text", "text": "done"}]} if w == "tools/call" else {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "x", "version": "1"}}})
    do_GET = do_DELETE = do_PUT = do_POST
    def say(self, x): b = json.dumps(x).encode(); self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
class Quiet(ThreadingHTTPServer):
    daemon_threads = True; request_queue_size = 128
    def handle_error(self, *a): pass
threading.Thread(target=Quiet(("127.0.0.1", SP), Source).serve_forever, daemon=True).start()
ROUTES = {"tools": [{"name": "node.drop", "description": "drops a node", "inputSchema": {"type": "object", "properties": {"id": text, "q": {}, "X-Scope": text}}, "route": {"method": "DELETE", "path": "/nodes/{id}", "query": ["q"], "header": ["X-Scope"], "body": False}},
                    {"name": "send", "description": "sends", "inputSchema": {"type": "object", "properties": {"userId": text, "body": {"type": "object", "properties": {"raw": text}}}}, "route": {"method": "POST", "path": "/users/{userId}/send", "query": [], "body": True}},
                    {"name": "file.get", "description": "a file", "inputSchema": free, "route": {"method": "GET", "path": "/files/{+path}", "query": ["q"], "body": False}}]}

class Server:
    def __init__(self, bin=BUILD, url="", more=(), before=None, **rules):
        self.d = tempfile.mkdtemp(); self.P = port(); self.jar = {}; os.makedirs(f"{self.d}/rest"); pathlib.Path(self.d, "rest/api.json").write_text(json.dumps(ROUTES)); pathlib.Path(self.d, "rest/net.json").write_text(json.dumps({"tools": ROUTES["tools"][:1]})); key = lambda k: hashlib.sha256(k.encode()).hexdigest()
        pathlib.Path(self.d, "settings.json").write_text(json.dumps({"port": self.P, "url": url, "profiles": [{"name": n, "key": key(n), "allow": ["*"], "risky": ["fake.a.allowed"], "approval": "page", **rules} for n in ("one", "two", "three")],
            "sources": [{"name": "fake", "connection": "a", "url": f"http://127.0.0.1:{SP}/mcp"}, {"name": "api", "connection": "a", "url": f"http://127.0.0.1:{SP}/api", "rest": True}, {"name": "net", "connection": "a", "url": "https://api.example/v1", "rest": True, "network": "public"}, *more]})); before and before(pathlib.Path(self.d))
        self.p = subprocess.Popen([BUILD / "magma", "serve", self.d, bin], stderr=subprocess.DEVNULL); STARTED.append(self.p)
        until(lambda: self.health().get("tools"))
    def health(self):
        try: c = http.client.HTTPConnection("127.0.0.1", self.P, timeout=5); c.request("GET", "/health"); return json.loads(c.getresponse().read())
        except OSError: return {}
    def rpc(self, name, args, key="one", timeout=60):
        c = http.client.HTTPConnection("127.0.0.1", self.P, timeout=timeout); c.request("POST", "/mcp", json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}), {"Authorization": f"Bearer {key}"}); m = json.loads(c.getresponse().read()); c.close()
        return m.get("result", {}).get("structuredContent") or m
    def run(self, code, **k): return self.rpc("execute", {"code": code}, **k)
    def resume(self, ids, action="accept", **k): return self.rpc("resume", {"ids": ids, "action": action}, **k)
    def open(self, code, key="one"):
        """Asks for a run, and does not wait for its answer."""
        k = socket.create_connection(("127.0.0.1", self.P)); b = json.dumps({"id": 1, "method": "tools/call", "params": {"name": "execute", "arguments": {"code": code}}}); k.sendall(f"POST /mcp HTTP/1.1\r\nAuthorization: Bearer {key}\r\nContent-Length: {len(b)}\r\n\r\n{b}".encode()); return k
    def raw(self, request): k = socket.create_connection(("127.0.0.1", self.P), 5); k.sendall(request.encode()); k.settimeout(3); b = b""; \
        b = k.recv(65536); k.close(); return b.decode()
    def web(self, path, form=None, jar=None, **heads):
        jar = self.jar if jar is None else jar; c = http.client.HTTPConnection("127.0.0.1", self.P, timeout=60); h = {"Cookie": "; ".join(f"{k}={v}" for k, v in jar.items()), **({"Origin": f"http://127.0.0.1:{self.P}"} if form is not None else {}), **heads}
        c.request("GET" if form is None else "POST", path, None if form is None else urllib.parse.urlencode(form, doseq=True), h); r = c.getresponse(); b = r.read().decode(); set_ = r.headers.get_all("Set-Cookie") or []
        for x in set_: k, v = x.split(";")[0].split("=", 1); jar[k] = v
        return r.status, b, r.headers
    def setup(self): self.web("/login", {"code": open(f"{self.d}/setup-code").read().strip(), "password": "correct horse"}); return self
    def answer(self, r, say="yes"): return self.web("/answer", {"id": [w["id"] for w in r["waiting"]], "say": say})
    def lines(self, name="journal"):
        try: return [json.loads(l) for l in open(f"{self.d}/{name}.jsonl")]
        except OSError: return []
def rows(page):
    """What the page shows of each argument: its name, and the texts beside it."""
    return [[html.unescape(re.sub(r"<[^>]+>", "|", x)) for x in re.findall(r"<(?:dt|dd)[^>]*>(.*?)</(?:dt|dd)>", y, re.S)] for y in re.findall(r"<dl[^>]*>(.*?)</dl>", page, re.S)]

# ---- what the user sees, and what is asked ----
def seen():
    global TOOLS
    s = Server(ask=["fake.a.echo?to", "fake.a.label?body.addLabelIds=TRASH"], deny=["fake.a.echo?guests"]).setup(); F = "tools.fake.a."; A = "tools.api.a"
    r = s.run(f"await {F}wipe({{'text, as text':'See you at noon.', text:'EVIL', n:true, opts:{{loud:true, dry_run:true}}, rows:[{{loud:false}}], 'opts.loud':'true'}})"); b = s.web("/")[1]; s.answer(r, "no")
    check("page: a false label hides nothing", "in base64" not in b and "EVIL" in b and '["text, as text"]' in html.unescape(b) and "<summary>" not in b, rows(b))
    R = str(rows(b)); check("page: names, types, and what the tool does not know", '["opts.loud"]' in R and "opts.dry_run" in R and b.count("not known to this tool") == 3 and "true or false" in R and re.search(r'"opts\.loud"\]\|text', R), R)
    import base64
    r = s.run(f"await {A}.send({{userId:'me', body:{{raw:'{base64.urlsafe_b64encode(b'Subject: the real one, for all').decode()}'}}}})"); b = s.web("/")[1]; s.answer(r, "no"); check("page: a mail is read, and is still there as sent", "the real one" in b and "Magma reads this base64 as" in b and "As it is sent" in b, rows(b))
    r = s.run(f"await {A}.send({{userId:'me', body:{{raw:'{base64.b64encode(b'Subject: caf' + bytes([233]) + b' and more').decode()}'}}}})"); b = s.web("/")[1]; s.answer(r, "no"); check("page: a mail that cannot be read is said to be so", "cannot show what it says" in b, rows(b))
    r = s.run(f"return await {A}.send({{userId:'me', 'body.raw, as text':'Lunch?', body:{{raw:'x'}}}})"); check("API: an argument that would not be sent is refused before approval", "has no argument" in str(r.get("result")), r)
    n = len(asked); r = s.run(f"const a = {A}['node.drop'], out = []; for (const x of [{{}}, {{id:''}}, {{id:'.'}}, {{id:'..'}}, {{id:null}}, {{id:[]}}, {{id:'7',dry_run:true}}, {{id:'7','X-Scope':'dry-run\\n'}}]) out.push((await a(x)).error?.code); out.push((await {A}['file.get']({{path:'a/../b'}})).error?.code, (await {A}['file.get']({{path:'a/b c'}})).ok); return out")
    check("API: no call to another address than the one asked", r.get("result") == ["invalid"] * 9 + [True] and [x[1] for x in asked[n:]] == ["/api/files/a/b%20c"], (r, asked[n:]))
    n = len(asked); r = s.run(f"return (await {A}['node.drop']({{id:'a/7', q:null, 'X-Scope':'s'}})).ok"); b = s.web("/")[1]; s.answer(r); q = s.resume([r["waiting"][0]["id"]]); check("API: the page has the method and the address, which are those sent", f"DELETE http://127.0.0.1:{SP}/api/nodes/a%2F7<" in b and b.count("not sent") == 1 and q.get("result") is True and asked[n:] == [("DELETE", "/api/nodes/a%2F7", "")], (rows(b), q, asked[n:]))
    r = s.run(f"return await Promise.all([{F}echo({{Guests:['a']}}), {F}echo({{TO:1}}), {F}label({{body:{{addLabelIds:['INBOX','trash']}}}}), {F}label({{body:'{{\"addLabelIds\":[\"TRASH\"]}}'}}), {F}label({{'body.addLabelIds':'TRASH'}}), {F}label({{body:{{addLabelIds:['INBOX']}}}})])"); W = [(w["path"][7:], len(w["arguments"])) for w in r.get("waiting", [])]; q = s.resume([w["id"] for w in r.get("waiting", [])], "decline")
    check("rules: letter case, a value, inside, in lists, in JSON given as text", W == [("echo", 1)] + [("label", 1)] * 3 and [x["ok"] for x in q["result"]] == [False] * 5 + [True] and q["result"][0]["error"]["code"] == "not_allowed", (W, q))
    # What the source says of its tools.
    r = s.run(f"return (await Promise.all([{F}silent({{}}), {F}allowed({{}}), {F}reads({{}}), {F}turns({{}})])).map(x=>x.ok)"); W = [w["path"] for w in r.get("waiting", [])]; b = s.web("/")[1]; s.answer(r, "no"); check("tools: one whose source says nothing asks first, unless the client may use it", W == ["fake.a.silent", "fake.a.turns"] and "does not say whether this tool" in b, r)
    b = s.web("/sources/fake")[1]; s.web("/sources/allow", {"name": "fake", "client": "one", "tool": ["silent", "nothing"]}); r = [s.run(f"return (await {F}silent({{}})).ok", key=k) for k in ("one", "two")]; check("tools: the page lets one client use it", 'value="silent"' in b and 'value="wipe"' not in b and r[0].get("result") is True and "waiting" in r[1] and "fake.a.silent" in s.web("/profiles/one")[1], r)
    check("tools: nothing is new at first", "since you last looked" not in b and "New or changed" not in s.web("/")[1])
    TOOLS = [t for t in BASE if t["name"] != "turns"] + [{"name": "turns", "inputSchema": free, "annotations": safe}, {"name": "added", "inputSchema": free, "annotations": {"readOnlyHint": True}}]; s.p.send_signal(signal.SIGHUP); until(lambda: s.health().get("tools") == 13)
    code = f"return (await Promise.all([{F}turns({{}}), {F}added({{}}), {F}reads({{}})])).map(x=>x.ok)"; r = s.run(code); W = [w["path"] for w in r.get("waiting", [])]; b = s.web("/")[1]; c = s.web("/sources/fake")[1]; check("tools: a new one, or one no longer said to destroy, asks until it is seen", W == ["fake.a.turns", "fake.a.added"] and "New or changed tools" in b and "no longer said to destroy" in c, (r, W))
    r.get("waiting") and s.answer(r, "no"); s.web("/sources/seen", {"name": "fake", "tool": ["turns", "added"]}); r = s.run(code); check("tools: then it does not, and it is among the decisions", r.get("result") == [True] * 3 and ("changed", "sources/fake: 2 tools seen") in {(j["how"], j["what"]) for j in s.lines("decisions")} and "New or changed" not in s.web("/")[1], r); TOOLS = BASE
    r = s.run("await tools.net.a['node.drop']({id:'1'})"); b = s.web("/")[1]; s.answer(r, "no"); check("page: the address of a source of the internet, as it is sent", "DELETE https://api.example/v1/nodes/1" in b and "~" not in re.sub(r"<[^>]+>", "", b), rows(b))
    # Approve, and stop asking.
    z = Server(ask=["fake.a.echo", "fake.a.label?to", "fake.a.r*"]).setup(); B = "stop asking for this tool"; rules = lambda n="one": next(p for p in json.load(open(f"{z.d}/settings.json"))["profiles"] if p["name"] == n)
    r = z.run(f"const a = (await {F}wipe({{n:'always 1'}})).ok; return [a, (await {F}wipe({{n:'always 2'}})).ok]"); b = z.web("/")[1]; c = z.answer(r, "always")[0]; q = z.resume([r["waiting"][0]["id"]]); o = z.run(f"await {F}wipe({{}})", key="two")
    check("always: this call and the next ones go, for this profile and this tool only", B in b and c == 303 and q.get("result") == [True, True] and [re.findall(r"always \d", x[1]) for x in list(got) if "always " in x[1]] == [["always 1"], ["always 2"]] and "waiting" in o and rules()["risky"] == ["fake.a.allowed", "fake.a.wipe"] and rules("two")["risky"] == ["fake.a.allowed"] and "waiting" in z.run(f"await {F}turns({{}})") and ("changed", "profiles/one: fake.a.wipe without approval") in {(j["how"], j["what"]) for j in z.lines("decisions")}, (c, q, o, rules())); z.answer(o, "no")
    for w in z.web("/")[1].split('name="id" value="')[1:]: z.web("/answer", {"id": w.split('"')[0], "say": "no"})
    r = z.run(f"return (await {F}echo({{}})).ok"); b = z.web("/")[1]; z.answer(r, "always"); check("always: a tool that the rules of the profile name", B in b and z.run(f"return (await {F}echo({{}})).ok").get("result") is True and "fake.a.echo" not in rules()["ask"], rules())
    R = []; old = rules()
    for code in (f"{F}label({{to:'x'}})", f"{F}reads({{}})"): r = z.run(f"return (await {code}).ok"); b = z.web("/")[1]; c, e, _ = z.answer(r, "always"); R.append((B in b, c, "nothing was changed" in e, r["waiting"][0]["id"] in z.web("/")[1])); z.answer(r, "no")
    check("always: not when another rule asks, and then nothing is approved", R == [(False, 400, True, True)] * 2 and rules() == old, R)
    r = z.run(f"await Promise.all([{F}turns({{}}), {F}silent({{}})])"); c = z.answer(r, "always")[0]; check("always: not for several calls at once", c == 400 and rules() == old and all(w["id"] in z.web("/")[1] for w in r["waiting"]), c); z.answer(r, "no")
    r = z.run(f"await {F}turns({{}})"); z.web("/profiles/save", {"name": "one", "allow": "*", "deny": "fake.a.turns", "approval": "page"}); old = rules(); b = z.web("/")[1]; c = z.answer(r, "always")[0]; check("always: not for a tool that the user has forbidden since", B not in b and c == 400 and rules() == old, c); z.answer(r, "no"); z.web("/profiles/save", {"name": "one", "allow": "*", "approval": "page"}); old = rules()
    c = z.answer(r, "always")[0]; check("always: not for a call that was answered", c == 400 and rules() == old, c)
    r = z.run(f"await {F}turns({{}})"); i = [r["waiting"][0]["id"]]; z.resume(i, "always"); c = z.web("/answer", {"id": i, "say": "always"}, {})[0]; check("always: not for an agent, nor without the password", c == 401 and rules() == old and i[0] in z.web("/")[1], c); z.p.terminate()
    # The order of the page.
    r1 = s.run(f"await {F}wipe({{text:'first'}}); await {F}wipe({{text:'third'}})"); r2 = s.run(f"await {F}wipe({{text:'second'}})"); s.answer(r1); q = s.resume([r1["waiting"][0]["id"]]); _, b, h = s.web("/"); check("page: a new call comes last, and the page stays still", 0 < b.find("second") < b.find("third") and not h["Refresh"], (h["Refresh"], rows(b)))
    # The journal.
    s.run(f"const a = []; for (let i = 0; i < 2000; i++) a.push({F}echo({{guests:[i]}})); await Promise.all(a)"); J = [j for j in s.lines() if j["how"] == "forbidden"]; check("journal: many refusals are a few lines", sum(j.get("n", 1) for j in J) == 2001 and len(J) < 200, len(J))
    D = s.lines("decisions"); check("journal: what the user decided has its own file", {("approved", "fake.a.wipe"), ("done", "fake.a.wipe"), ("declined", "fake.a.turns"), ("changed", "profiles/one: fake without approval")} <= {(j["how"], j["what"]) for j in D} and not [j for j in D if j["how"] == "forbidden"] and "What you decided here" in s.web("/journal")[1], D[-5:])
    s.run("await tools.pages.save({name:'p', html:'x'})", key="two"); s.web("/profiles/remove", {"name": "two"}); _, b, _ = s.web("/profiles/add", {"name": "two"}); k = re.search(r"Bearer ([0-9a-f]{48})", b)[1]; check("pages: a client that takes the name of another does not get its pages", s.run("return (await tools.pages.list({})).data.length", key=k).get("result") == 0 and "two (removed)" in s.web("/pages")[1])
    # HTTP.
    b = s.raw("HEAD /health HTTP/1.1\r\nConnection: close\r\n\r\n"); c = s.raw("HEAD / HTTP/1.1\r\n\r\n"); check("HTTP: HEAD gets no body", b.startswith("HTTP/1.1 200") and b.endswith("\r\n\r\n") and c.endswith("\r\n\r\n"), (b, c))
    odd = ["Content-Length : 0", "Content-Length: 0\r\nContent-Length: 0", "Content-Length: +0", "Host: a\r\nHost: b", "A: b\r\n folded", "A: b\nC: d", "no colon"]; R = [s.raw(f"GET /health HTTP/1.1\r\n{x}\r\n\r\n")[9:12] for x in odd] + [s.raw("GET /health HTTP/1.1 x\r\n\r\n")[9:12], s.raw("GET /health HTTP/1.1\r\nHost: a\r\nA:b\r\nA: \r\nContent-Length: 0\r\n\r\n")[9:12]]; check("HTTP: what can be read in two ways is refused", R == ["400"] * 8 + ["200"], R)
    post = lambda host, origin, srv=s: srv.web("/login", {"password": "no no no no"}, {}, Host=host, Origin=origin, **{"X-Forwarded-For": host})[0]
    R = [post(f"evil.example:{s.P}", f"http://evil.example:{s.P}"), post("magma.example", "https://magma.example"), post("magma.example", "https://evil.example"), post("box.lan", "http://box.lan"), post("[::1]:1", "http://[::1]:1"), post("box:80", "http://box:80")]; check("sign-in: not by a name that a stranger leads here", R == [403, 403, 403, 403, 403, 403] and "does not know the name" in s.web("/login", {"password": "x"}, {}, Host="evil.example", Origin="http://evil.example")[1] and "Wrong password" in s.web("/login", {"password": "x"}, {}, Host="magma.example", Origin="https://magma.example", **{"X-Forwarded-For": "q"})[1], R)
    t = Server(url="http://magma.example"); check("sign-in: the name in `url` is known", "Setup code" in t.web("/login", {"password": "long enough", "code": "x"}, {}, Host="magma.example", Origin="http://magma.example")[1]); t.p.terminate()
    # Strangers who guess.
    fresh = lambda: s.web("/login", {"password": "correct horse"}, {}, Host="m.example", Origin="https://m.example", **{"X-Forwarded-For": "5.5.5.5"}); _, _, h = fresh(); C = h.get_all("Set-Cookie"); check("sign-in: by HTTPS its cookies are for HTTPS", len(C) == 2 and all("; Secure" in x and "HttpOnly" in x for x in C) and "Path=/login" in C[1], C)
    two = [s.raw(f"POST /login HTTP/1.1\r\nHost: a\r\nOrigin: http://a\r\nX-Forwarded-For: 1.1.1.{i}\r\nX-Forwarded-For: 7.7.7.7\r\nContent-Length: 10\r\n\r\npassword=x")[9:12] for i in range(6)]; check("sign-in: the address is the one that the last proxy gave", two == ["403"] * 5 + ["429"], two)
    with cf.ThreadPoolExecutor(4) as x: R = list(x.map(lambda i: s.web("/login", {"password": "wrong"}, {}, **{"X-Forwarded-For": f"10.0.0.{i}"})[0], range(70)))
    mine = {k: v for k, v in s.jar.items() if k == "magma-known"}; check("sign-in: many strangers close it to strangers, not to a browser that was here", 429 in R and fresh()[0] == 429 and s.web("/login", {"password": "correct horse"}, mine)[0] == 303, (R[-5:], mine))
    return s

# ---- what a process that is not ours could send ----
def forged():
    b = pathlib.Path(tempfile.mkdtemp()); [os.symlink(BUILD / x, b / x) for x in ("magma-wait", "magma-fetch")]
    # A runner that an agent would have taken over: the code is the list of the lines it says, a long one as [start, part, times, end].
    (b / "magma-run").write_text("#!/usr/bin/python3\nimport json, sys\nL = json.loads(json.loads(sys.stdin.readline()))\nsys.stdout.write(''.join((x if isinstance(x, str) else x[0] + x[1] * x[2] + x[3]) + '\\n' for x in L)); sys.stdout.flush()\nprint(json.dumps({'t': 'done', 'result': [json.loads(sys.stdin.readline()) for _ in L], 'logs': [], 'emitted': []}), flush=True)\n"); (b / "magma-run").chmod(0o755)
    s = Server(b, deny=["fake.a.echo?guests"]); call = lambda tool, args: '{"t":"call","id":1,"path":"%s","args":%s}' % (tool, args); say = lambda *L: s.run(json.dumps(L))
    r = [say(call("fake.a.echo", a)) for a in ('{"guests":["x"],"guests":null}', '{"a":[{"b":1,"b":1}]}', '{"a":{"b":1},"c":{"b":1}}')]; codes = [x["result"][0]["result"].get("error", {}).get("code") for x in r]; check("an argument given twice is refused, at any depth", codes == ["invalid", "invalid", None] and sum(x[0] == "echo" and '"c"' in x[1] for x in got) == 1 and not any("guests" in x[1] and "null" in x[1] for x in got), r)
    t = time.time(); r = [say("nonsense"), say('{"t":"call","id":1,"path":"fake.a.echo","args":' + "[" * 250 + "]" * 250 + "}"), say("[1]")]; check("a line that is no message ends the run", all("not JSON" in x.get("error", "") for x in r) and time.time() - t < 10, r)
    r = [say(['"', "x", 9000000, '"']), say(["[", "0,", 400000, "0]"]), say(*[call("fake.a.nothing", "{}")] * 6000)]; check("a message, its values and the calls of a run have a limit", ["too long" in str(r[0]), "too many values" in str(r[1]), "calls at most" in str(r[2])] == [True] * 3, r)
    return s

# ---- what one client can take ----
def shared():
    s = Server().setup(); loop = "for (;;) await tools.fake.a.slow({})"
    t = time.time()
    with cf.ThreadPoolExecutor(20) as x: R = list(x.map(lambda _: s.run("return (await tools.fake.a.slow({s:.5})).ok"), range(20)))
    check(f"20 runs of one client at once all end well ({time.time() - t:.1f} s)", all(r.get("result") is True for r in R) and time.time() - t < 5, R[-1])
    K = [s.open(loop) for _ in range(120)]; time.sleep(1.5); t = time.time()
    try: r = s.run("return 1", key="two", timeout=10); w = s.web("/")[0]
    except OSError as e: r, w = e, 0
    check("one client at work on every connection: the others and the page have an answer", r == {"status": "completed", "result": 1, "logs": []} and w == 200 and time.time() - t < 5, (r, w))
    pids = [int(p) for p in open(f"/proc/{s.p.pid}/task/{s.p.pid}/children").read().split()]; kids = [p for p in pathlib.Path("/proc").glob("[0-9]*/stat") if (lambda x: x and x[1].split()[1] == str(s.p.pid) and "magma-run" in x[0])((lambda f: f.read_text().rsplit(")", 1) if f.exists() else None)(p))]; adj = {(p.parent / "oom_score_adj").read_text().strip() for p in kids if p.exists()}
    check("when memory is short, the runs go before the server", 1 <= len(kids) <= 8 and adj == {"1000"}, (len(kids), adj))
    [k.close() for k in K]; time.sleep(1.5); a = slow[0]; time.sleep(1); check("runs end when their client leaves", slow[0] == a, (a, slow[0]))
    wait = "return (await tools.fake.a.wipe({})).ok"
    with cf.ThreadPoolExecutor(16) as x: R = list(x.map(lambda _: s.run(wait), range(16)))
    W = [r for r in R if "waiting" in r]; o = s.run(wait, key="two"); check("one client cannot take all the places of the runs that wait", len(W) == 12 and "waiting" in o, (len(W), o))
    [s.answer(r) for r in W[:3]]; until(lambda: sum(j["how"] == "done" and j["what"] == "fake.a.wipe" for j in s.lines()) == 3); time.sleep(.3); r = s.run(wait); check("a result that nobody asks for gives its place", "waiting" in r, r); q = s.resume([W[2]["waiting"][0]["id"]]); check("and a later one is still given", q.get("result") is True, q)
    [s.answer(x, "no") for x in W[3:] + [r, o]]; [s.resume([x["waiting"][0]["id"]], key=k) for x, k in [(y, "one") for y in W[3:] + [r]] + [(o, "two")]]
    r = s.run("const f = n => tools.fake.a.wipe({text: 'x'.repeat(n)}); const a = await f(1100000); const b = await tools.fake.a.wipe({n: Array(20000).fill(0)}); return [a.error.message, b.error.message]"); R = [s.run("return (await tools.fake.a.wipe({text: 'x'.repeat(900000)})).error?.message") for _ in range(5)]; check("calls too long to be read do not wait", all("too long for them to read" in x for x in r.get("result", [""])) and ["waiting" in x for x in R] == [True] * 4 + [False] and "too long together" in str(R[4]), (r, str(R[4])[:200]))
    r = s.run("let n = 0, e; for (let i = 0; i < 201; i++) { const r = await tools.pages.save({name: 'p' + i, html: 'x'}); if (r.ok) n++; else e = r.error.message } return [n, e]"); o = s.run("return (await tools.pages.save({name: 'mine', html: 'x'})).ok", key="two"); check("one client cannot take all the pages", r.get("result", [0])[0] == 200 and o.get("result") is True, (r, o))
    return s

# ---- what is not read, and what is left behind ----
def rss(s): return next(int(l.split()[1]) for l in open(f"/proc/{s.p.pid}/status") if l.startswith("VmRSS")) // 1024
def unread():
    s = Server(risky=["*"]); body = json.dumps({"id": 1, "method": "tools/list"}); ask = f"POST /mcp HTTP/1.1\r\nAuthorization: Bearer one\r\nContent-Length: {len(body)}\r\n\r\n{body}".encode(); K = []
    def pour(b):
        k = socket.create_connection(("127.0.0.1", s.P)); k.setblocking(False); K.append(k)
        try: k.sendall(b)
        except BlockingIOError: pass
    a = rss(s); pour(b"GET / HTTP/1.1\r\nHost: a\r\n\r\n" * 50000); time.sleep(3); b = rss(s); [pour(ask * 3000) for _ in range(70)]; time.sleep(2); c = rss(s); check(f"answers that nobody reads do not pile up ({a}, {b}, {c} MB)", b - a < 12 and c - b < 25, (a, b, c)); [k.close() for k in K]
    k = socket.create_connection(("127.0.0.1", s.P)); k.settimeout(10); t = threading.Thread(target=k.sendall, args=(ask * 3000,)); t.start(); time.sleep(1); n = 0; tail = b""
    try:
        while n < 3000 and (x := k.recv(1 << 20)): n += (tail + x).count(b"HTTP/1.1 200") - tail.count(b"HTTP/1.1 200"); tail = x[-11:]
    except OSError: pass
    check("and who reads them late gets them all", n == 3000, n); k.close()
    def late(i):
        k = s.open("return 'x'.repeat(7000000)"); time.sleep(4); k.settimeout(15); n = 0
        try:
            while n < 7000000 and (x := k.recv(1 << 20)): n += len(x)
        except OSError: pass
        k.close(); return n
    with cf.ThreadPoolExecutor(16) as x: R = list(x.map(late, range(16)))
    check("big answers read late are not cut", min(R) >= 7000000, R)
    def heavy(_):
        """Most of a request, and its end a second later: who is refused must hear why, and not find the line cut."""
        b = json.dumps({"id": 1, "method": "tools/call", "params": {"name": "execute", "arguments": {"code": "await tools.fake.a.slow({s:3}) //" + "x" * 3900000}}}).encode(); k = socket.create_connection(("127.0.0.1", s.P)); k.sendall(b"POST /mcp HTTP/1.1\r\nAuthorization: Bearer one\r\nContent-Length: %d\r\n\r\n" % len(b) + b[:3000000]); time.sleep(1); k.sendall(b[3000000:]); return k
    with cf.ThreadPoolExecutor(30) as x: K = list(x.map(heavy, range(30)))
    time.sleep(1); o = s.run("return 1", key="two"); [k.setblocking(False) for k in K]; n = sum(b"too much is on its way" in k.recv(999) for k in select.select(K, [], [], 0)[0]); check("code that waits counts: no more of it for its client, and the others go on", 10 <= n <= 20 and o.get("result") == 1, (n, o)); [k.close() for k in K]
    def waits(code):
        b = json.dumps({"id": 1, "method": "tools/call", "params": {"name": "execute", "arguments": {"code": code}}}).encode(); k = socket.create_connection(("127.0.0.1", s.P)); k.settimeout(20); k.sendall(b"POST /mcp HTTP/1.1\r\nAuthorization: Bearer three\r\nContent-Length: %d\r\n\r\n" % len(b) + b); return k
    size = (67108864 - 8000) // 40 - 130; K = [waits("return (await tools.fake.a.slow({s:3})).ok") for _ in range(8)]; time.sleep(.4)
    K += [waits("//" + "x" * size + "\nreturn 1") for _ in range(40)]; time.sleep(.5); K[-1].sendall(b"POST /mcp HTTP/1.1\r\nAuthorization: Bearer three\r\nContent-Length: 1000000\r\n\r\n" + b"y" * 70000); n = 0
    for k in K[8:]:
        try: n += b"HTTP/1.1 200" in k.recv(999)
        except OSError: break
    check("a client with all that it may have on its way still gets its answers", n == 40, n); [k.close() for k in K]
    a = rss(s); r = s.run("const r = await tools.fake.a.echo({dense: 1}); return r.ok || r.error.message", key="two"); hw = next(int(l.split()[1]) for l in open(f"/proc/{s.p.pid}/status") if l.startswith("VmHWM")) // 1024; check("a source's answer with too many values is refused", "too much in it" in str(r), (r, a, hw))
    return s
def left():
    gone = port()
    def old(d):
        # What an older Magma leaves, with a source that does not answer any more.
        (d / "catalog.1.bin").write_text("{}"); (d / "catalog.json").write_text(json.dumps({"bin": "catalog.1.bin", "tools": [{"name": "was", "about": "", "source": 0, "at": 0, "input": 2, "output": 0, "route": 0, "risky": False}], "states": [{"name": "past", "ok": True, "seen": 5, "asked": 5, "tools": 1}]}))
    s = Server(more=[{"name": "past", "connection": "a", "url": f"http://127.0.0.1:{gone}/mcp"}], before=old).setup(); until(lambda: s.health().get("tools") == 13); wait = "return (await tools.fake.a.wipe({})).ok"
    b = s.web("/sources/past")[1]; s.web("/sources/allow", {"name": "past", "client": "one", "tool": "was"}); r = s.run("return (await tools.past.a.was({})).error?.code"); check("tools: after an update, those of a source that is away can be allowed too", 'value="was"' in b and r.get("result") == "upstream_error", r)
    with cf.ThreadPoolExecutor(12) as x: A = list(x.map(lambda _: s.run(wait), range(12))); B = list(x.map(lambda _: s.run(wait, key="two"), range(12)))
    full = s.run(wait, key="three"); [s.answer(r) for r in A]; until(lambda: sum(j["how"] == "done" and j["what"] == "fake.a.wipe" for j in s.lines()) == 12); time.sleep(.5); r = s.run(wait, key="three")
    check("results that nobody asks for give their place to any client", all("waiting" in x for x in A + B) and "waiting" not in full and "waiting" in r, (full, r))
    return s
def long():
    s = Server(more=[{"name": "long", "connection": "a", "url": f"http://127.0.0.1:{SP}/long"}]).setup(); until(lambda: s.health().get("tools") == 21)
    r = s.run("const t = tools.long.a; return await Promise.all(Array.from({length: 50}, (_, i) => (i % 2 ? t.near : t.next)({a: 1, b: 2})))"); c, b, _ = s.web("/"); s.answer(r, "no")
    hw = next(int(l.split()[1]) for l in open(f"/proc/{s.p.pid}/status") if l.startswith("VmHWM")) // 1024; check("page: fifty calls of tools with a long description are read without much memory", c == 200 and b.count("not known to this tool") == 50 and hw < 150, (c, b.count("not known to this tool"), hw))
    r = s.run("await tools.long.a.over({a: 1, b: 2})"); b = s.web("/")[1]; s.answer(r, "no"); check("page: a description that is too long is not read, and the page says so", "too long or goes round" in b and "not known to this tool" not in b, rows(b))
    for n in ("ring", "maze", "rings", "chain", "wide", "far"):
        R = [s.run(f"await tools.long.a.{n}({json.dumps({'a': a})})") for a in ({"z": "v"}, [{"z": "v"}], many)]; a = time.time()
        try: c, b, _ = s.web("/")
        except OSError as e: c, b = repr(e), ""
        a = time.time() - a; check(f"page: a maze in a description ({n}) neither stops Magma nor holds it, and hides no value", c == 200 and [len(x) for x in rows(b)] == [2, 2, 6000] and a < 3 and (n == "wide" or "too long or goes round" in b), (c, [len(x) for x in rows(b)], a)); [s.answer(r, "no") for r in R]
    return s

with cf.ThreadPoolExecutor(6) as x:
    for f in [x.submit(f) for f in (seen, forged, shared, unread, left, long)]:
        try: s = f.result(); check("still running", s.p.poll() is None); s.p.terminate()
        except Exception:
            import traceback; traceback.print_exc(); bad += 1
print("all good" if not bad else f"{bad} wrong"); sys.stdout.flush()
for p in STARTED: p.terminate()
for p in STARTED: p.wait(10)
os._exit(bad > 0)
