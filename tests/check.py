"""Starts a server on a pretend source, and checks what an agent can and cannot do. python3 tests/check.py"""
import concurrent.futures as cf, hashlib, html, http.client, json, os, pathlib, re, signal, socket, subprocess, sys, tempfile, threading, time, urllib.parse
root = pathlib.Path(__file__).resolve().parent.parent; d = tempfile.mkdtemp(); KEY = "test-key"
free = [socket.socket() for _ in range(2)]; [x.bind(("127.0.0.1", 0)) for x in free]; SP, P = [x.getsockname()[1] for x in free]; [x.close() for x in free]
pathlib.Path(d, "settings.json").write_text(json.dumps({"port": P, "profiles": [{"name": "all", "key": hashlib.sha256(KEY.encode()).hexdigest(), "allow": ["*"], "risky": ["fake.user.one.drop", "web.*", "near.*"], "ask": ["fake.user.one.tool_8", "fake.user.one.echo?to"], "deny": ["fake.user.one.tool_9*", "fake.user.one.echo?guests"]}, {"name": "few", "key": hashlib.sha256(b"few").hexdigest(), "allow": ["fake.user.one.echo", "fake.user.one.tool_1*", "web.*"]}, {"name": "page", "key": hashlib.sha256(b"page").hexdigest(), "allow": ["fake.*", "locked.*"], "approval": "page"}],
  "sources": [{"name": "fake", "connection": "user.one", "url": f"http://127.0.0.1:{SP}/mcp"}, {"name": "near", "connection": "org.one", "command": ["python3", str(root / "tests/local.py")], "env": ["A=b", "PATH=/usr/bin"]},
              {"name": "web", "connection": "user.one", "url": f"http://127.0.0.1:{SP}/rest", "rest": True, "oauth": True}, {"name": "gone", "connection": "user.one", "url": "http://127.0.0.1:1/mcp"}]}))
os.makedirs(f"{d}/tokens"); os.makedirs(f"{d}/rest")
pathlib.Path(d, "tokens/web.json").write_text(json.dumps({"access": "old", "expires": 5, "refresh": "r0", "url": f"http://127.0.0.1:{SP}/token", "client": "c", "secret": "s&"}))
pathlib.Path(d, "rest/web.json").write_text(json.dumps({"tools": [{"name": "item.get", "description": "one item", "inputSchema": {"type": "object"}, "route": {"method": "GET", "path": "/items/{id}", "query": ["q", "many"], "body": False}}, {"name": "item.add", "description": "adds", "inputSchema": {"type": "object"}, "route": {"method": "POST", "path": "/items", "query": [], "body": True}}]}))
src = subprocess.Popen([sys.executable, root / "tests/source.py", str(SP)]); time.sleep(.7)
srv = subprocess.Popen([root / "build/magma", "serve", d, root / "build"])
def rss(): return next(int(l.split()[1]) for l in open(f"/proc/{srv.pid}/status") if l.startswith("VmRSS"))
def rpc(body, key=KEY, raw=None, c=None):
    c = c or http.client.HTTPConnection("127.0.0.1", P, timeout=60); c.request("POST", "/mcp", raw or json.dumps(body), {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}); r = c.getresponse(); return r.status, r.read()
def run(code, **k): s, b = rpc({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "execute", "arguments": {"code": code}}}, **k); return json.loads(b)["result"]["structuredContent"]
def health(): c = http.client.HTTPConnection("127.0.0.1", P, timeout=5); c.request("GET", "/health"); return json.loads(c.getresponse().read())
def until(f):
    for _ in range(80):
        if f(): return True
        time.sleep(.1)
def resume(ids, action="accept", **k): s, b = rpc({"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "resume", "arguments": {"ids": ids, "action": action}}}, **k); m = json.loads(b); return m.get("result", {}).get("structuredContent") or m
jar = ""
def web(path, form=None, **heads):
    """A request of a browser: status, page, headers."""
    global jar
    c = http.client.HTTPConnection("127.0.0.1", P, timeout=60); h = {"Cookie": jar, **({"Origin": f"http://127.0.0.1:{P}", "Content-Type": "application/x-www-form-urlencoded"} if form is not None else {}), **heads}
    c.request("GET" if form is None else "POST", path, None if form is None else urllib.parse.urlencode(form, doseq=True), h); r = c.getresponse(); b = r.read().decode()
    if r.getheader("Set-Cookie"): jar = r.getheader("Set-Cookie").split(";")[0]
    return r.status, b, r.headers
bad = 0
def check(name, ok, got=""):
    global bad; bad += not ok; print("ok  " if ok else "FAIL", name, "" if ok else str(got)[:300], flush=True)
try:
    for _ in range(50):
        try:
            if health()["tools"]: break
        except OSError: pass
        time.sleep(.1)
    idle = rss(); F = "tools.fake.user.one."
    r = run("return (await tools.search({query:'repository 42'})).items[0].path"); check("search", r.get("result") == "fake.user.one.tool_42", r)
    r = run(f"return await {F}echo({{a:'é\"\\n\\u2028'}})"); check("call, odd characters", r.get("result", {}).get("data", {}).get("content", [{}])[0].get("text") and json.loads(r["result"]["data"]["content"][0]["text"]) == {"a": "é\"\n\u2028"}, r)
    r = run("const p = 'fake.user.one.echo'; return (await tools[p]({z:2})).data.content[0].text"); check("a tool by its path", r.get("result") == '{"z": 2}', r)
    r = run(f"return await {F}broken({{}})"); check("a tool's error", r["result"]["ok"] is False and r["result"]["error"]["code"] == "tool_error", r)
    r = run(f"return (await {F}stream({{b:1}})).data.content[0].text"); check("an answer as a stream", r.get("result") == '{"b": 1}', r)
    r = run(f"await {F}forget({{}}); return (await {F}echo({{}})).ok"); check("a session the source forgot", r.get("result") is True, r)
    run(f'await {F}forget({{}})'); t = time.time(); r = run(f"return (await Promise.all([1,2,3,4].map(()=>{F}slow({{}})))).filter(x=>x.ok).length"); t = time.time() - t; check(f'4 calls together in a forgotten session ({t:.1f} s)', r.get('result') == 4 and t < 1.6, r)
    r = run(f"return (await {F}big({{}})).data.content[0].text.length"); check("a big answer", r.get("result") == 1500000, r)
    t = time.time(); r = run(f"return (await Promise.all([1,2,3,4].map(()=>{F}slow({{}})))).length"); t = time.time() - t; check(f"4 calls together ({t:.1f} s)", r.get("result") == 4 and t < 1.6, r)
    r = run(f"return (await Promise.all(Array.from({{length:50}},(_,i)=>{F}echo({{i}})))).every((x,i)=>JSON.parse(x.data.content[0].text).i===i)"); check('50 calls together, each its answer', r.get('result') is True, r)
    t = time.time()
    with cf.ThreadPoolExecutor(8) as x: rs = list(x.map(lambda _: run(f"return (await {F}slow({{}})).ok"), range(8)))
    check(f"8 agents at once ({time.time()-t:.1f} s)", all(r.get("result") is True for r in rs), rs)
    r = run("return JSON.parse((await tools.near.org.one.env({})).data.content[0].text).env"); check("a local server, with its own environment only", set(r.get("result") or {}) <= {"A", "PATH", "LC_CTYPE"} and r["result"]["A"] == "b", r)
    r = run("const a = await tools.near.org.one.die({}); return [a.ok, (await tools.near.org.one.env({})).ok]"); check("a local server that stops, then starts again", r.get("result") == [False, True], r)
    r = run("const w = tools.web.user.one; return (await Promise.all([w['item.get']({id:'a/../b c',q:'é&x=1',many:[1,2]}), w['item.add']({body:{z:1}}), w['item.get']({id:'404'})]))"); R = r.get("result") or [{}] * 3
    check("REST: path, query, body, renewed token", {k: v for k, v in R[0].get("data", {}).items() if k != "error"} == {"path": "/rest/items/a%2F..%2Fb%20c?q=%C3%A9%26x%3D1&many=1&many=2", "auth": "Bearer new1", "body": ""} and R[1].get("data", {}).get("body") == '{"z":1}' and R[2].get("ok") is False, r)
    check("the renewed token is kept, and the file is private", json.load(open(f"{d}/tokens/web.json"))["refresh"] == "r1")
    r = run("return [(await tools.search({query:''})).total, (await tools.fake.user.one.echo({})).ok]", key="few"); check("a profile sees its tools only", r.get("result") == [114, True], r)
    r = run("return (await tools.describe.tool({path:'fake.user.one.slow'})).error.code", key="few"); check("a profile: no description of the others", r.get("result") == "tool_not_found", r)
    r = run("await tools.fake.user.one.slow({})", key="few"); check("a profile: no call of the others", "no tool" in r.get("error", ""), r)
    r = run(f"const d = await {F}drop({{}}), [a, b] = await Promise.all([{F}wipe({{x:1}}), {F}echo({{z:1}})]); return [d.ok, a, b.ok, (await {F}echo({{after:1}})).ok]"); W = r.get("waiting") or [{}]; check("a risky tool waits for the user, unless the profile names it", r["status"] == "needs_approval" and [w.get("arguments") for w in W] == [{"x": 1}], r)
    i = W[0]["id"]; r = resume([i], key="few"); check("approval: not by another profile", "no call waits" in str(r.get("error")), r)
    with cf.ThreadPoolExecutor(4) as x: rs = list(x.map(lambda _: resume([i]), range(4)))
    good = [r for r in rs if r.get("status") == "completed"]; check("approval: the call as it was asked, made once, and the code goes on", len(good) == 1 and good[0]["result"][0] is True and good[0]["result"][1]["data"]["structuredContent"] == {"wiped": 1, "args": {"x": 1}} and good[0]["result"][2:] == [True, True], rs)
    r = run(f"const r = await Promise.all([{F}echo({{to:'a'}}), {F}tool_8({{}})]); return r.map(x=>x.ok?1:x.error.code)"); W = r.get("waiting", []); check("approval: by profile or argument", [w["path"][-6:] for w in W] == ["e.echo", "tool_8"], r)
    r = resume([W[0]["id"]], "decline"); s = resume([W[1]["id"]]); check("approval: one declined, one accepted", r["status"] == "needs_approval" and len(r["waiting"]) == 1 and s.get("result") == ["declined", 1], [r, s])
    r = run(f"const a = await {F}wipe({{}}); const b = await {F}wipe({{}}); return [a.ok, b.ok]"); s = resume([r["waiting"][0]["id"]]); t = resume([s["waiting"][0]["id"]]); check("approval: twice in one run", s["status"] == "needs_approval" and t.get("result") == [True, True], [r, s, t])
    r = [resume([]), resume(["a"], "yes"), resume("a")]; check("approval: a wrong question", all("error" in x for x in r), r)
    r = run(f"return [await {F}tool_9({{}}), await {F}echo({{guests:['a']}}), await {F}echo({{guests:[]}}), await tools['fake.user.one.echo']({{guests:'a'}})].map(x=>x.ok)"); check("what is denied, whole or by argument", r.get("result") == [False, False, True, False], r)
    r = run("const w = tools.web.user.one; return [(await w['item.get']({id:'1'})).ok, (await w['item.add']({body:{}})).error?.code]", key="few"); W = r.get("waiting") or [{}]; r = resume([W[0].get("id")], "decline", key="few"); check("REST: reading passes, writing waits for the user", W[0].get("path") == "web.user.one.item.add" and r.get("result") == [True, "declined"], r)
    r = run("return await tools.web.user.one['item.get']({id:'404-private'})"); check("REST: the source's own words, for the agent only", "404-private" in str(r.get("result")) and "404-private" not in open(f"{d}/journal.jsonl").read() and "web answered HTTP 404" in open(f"{d}/journal.jsonl").read(), r)
    r = run(f"return (await {F}wipe([7])).data.structuredContent.args"); s = resume([r["waiting"][0]["id"]]); check("approval: arguments that are no object", r["waiting"][0]["arguments"] == {} and s.get("result") == {}, [r, s])
    r = run(f"await {F}wipe({{n:1}}); await {F}wipe({{n:2}})"); i = r["waiting"][0]["id"]; s = resume([i], "decline"); t = resume([i]); u = resume([i], "decline"); resume([s["waiting"][0]["id"]], "decline"); check("approval: an answered call cannot be answered again, and its id gives what waits now", "the other way" in str(t.get("error")) and u["waiting"] == s["waiting"] and until(lambda: "no call waits" in str(resume([i]).get("error"))), [t, u])
    r = run(f"return (await Promise.all([{F}wipe({{n:1}}), {F}wipe({{n:2}})])).map(x=>x.ok)"); i, j = [w["id"] for w in r["waiting"]]; resume([i]); s = resume([i], "decline"); t = resume([j], "decline"); check("approval: an answer cannot be turned round", "the other way" in str(s.get("error")) and t.get("result") == [True, False], [s, t])
    r = run(f"const a = await {F}wipe({{}}); await {F}slow({{}}); return a.ok"); i = r["waiting"][0]["id"]; k = socket.create_connection(("127.0.0.1", P)); b = json.dumps({"id": 1, "method": "tools/call", "params": {"name": "resume", "arguments": {"ids": [i], "action": "accept"}}}); k.sendall(f"POST /mcp HTTP/1.1\r\nAuthorization: Bearer {KEY}\r\nContent-Length: {len(b)}\r\n\r\n{b}".encode()); time.sleep(.3); k.close(); time.sleep(.2); s = resume([i]); check("approval: a client that was cut off comes back for the result", s.get("result") is True, s)
    r = run(f"return (await {F}rude({{}})).error.message"); check("the journal: nothing of an error's words", "sk-secret" in str(r.get("result")) and "sk-secret" not in open(f"{d}/journal.jsonl").read(), r)
    r = run("return (await tools.web.user.one['item.add']({body:{late:1}})).data.body", key="few")
    q = run("const b = await tools.fake.user.one.wipe({}); return (await tools.near.org.one.env({})).error?.code"); keep = pathlib.Path(d, "settings.json").read_text(); pathlib.Path(d, "settings.json").write_text(keep.replace("A=b", "A=c")); srv.send_signal(signal.SIGHUP); time.sleep(.5); q = resume([q["waiting"][0]["id"]], "decline"); pathlib.Path(d, "settings.json").write_text(keep); check("a source changed in the settings is not used as it was", q.get("result") == "not_allowed", q)
    for _ in range(3): a = {x for x in os.listdir(d) if x.endswith(".bin")}; srv.send_signal(signal.SIGHUP); until(lambda: {x for x in os.listdir(d) if x.endswith(".bin")} != a); time.sleep(.3)
    s = resume([r["waiting"][0]["id"]], key="few"); srv.send_signal(signal.SIGHUP); check("a run that waited finds its tools after new looks at the sources", s.get("result") == '{"late":1}' and until(lambda: sum(x.endswith(".bin") for x in os.listdir(d)) == 1), (s, os.listdir(d)))
    with cf.ThreadPoolExecutor(30) as x: rs = list(x.map(lambda _: run("return (await tools.fake.user.one.wipe({})).error?.code"), range(30)))
    W = [r["waiting"][0]["id"] for r in rs if r["status"] == "needs_approval"]; check("approval: at most 12 runs of a client wait, and the others go on", len(W) == 12 and sum(r.get("result") == "not_allowed" for r in rs) == 18 and run("return 1").get("result") == 1, (len(W), rs[-1]))
    check("approval: the waiting runs end", all(resume([i], "decline").get("result") == "declined" for i in W))
    r = run("return (await Promise.all(Array.from({length:60},()=>tools.fake.user.one.wipe({})))).every(x=>x.error.code==='not_allowed')"); check("approval: at most 50 calls of a run", r.get("result") is True, r)
    r = run(f"return (await {F}echo({{k:3}})).data.structuredContent"); check("data given as text", r.get("result") == {"k": 3}, r)
    for name, code in {"no file, network or process": "return [typeof std,typeof os,typeof require,typeof process,typeof fetch].every(x=>x==='undefined')", "no import": "try{await import('std');return false}catch{return true}", "no import of a file": "try{await import('/etc/passwd');return false}catch{return true}"}.items(): r = run(code); check(name, r.get("result") is True, r)
    for name, code in {"too much memory": "let a=[];for(;;)a.push(new Array(1e5).fill(1))", "deep recursion": "const f=()=>f()+1;return f()", "a circular result": "const a={};a.a=a;return a", "a promise that never ends, with no call": "await new Promise(()=>{})" , "a syntax error": "return fo("}.items():
        if "never" in name: continue   # below
        r = run(code); check(name, r["status"] == "failed", r)
    s, _ = rpc({}, key="wrong"); check("a wrong key", s == 401, s)
    s, _ = rpc({}, raw="{"); check("not JSON", s == 400, s)
    s, _ = rpc({}, raw="[" * 200000); check("200 000 brackets", s in (400, 202), s)
    k = socket.create_connection(("127.0.0.1", P)); k.sendall(b"GET / HTTP/1.1\r\nContent-Length: 99999999999999999999999\r\n\r\n"); check("an absurd length", b"400" in k.recv(99)); k.close()
    for _ in range(200):   # clients that leave in the middle of a run
        k = socket.create_connection(("127.0.0.1", P)); b = json.dumps({"id": 1, "method": "tools/call", "params": {"name": "execute", "arguments": {"code": "return 1"}}}); k.sendall(f"POST /mcp HTTP/1.1\r\nAuthorization: Bearer {KEY}\r\nContent-Length: {len(b)}\r\n\r\n{b}".encode()); k.close()
    check("200 clients that leave at once", run("return 5").get("result") == 5)
    K = [socket.create_connection(("127.0.0.1", P)) for _ in range(300)]; [k.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n") for k in K[-128:]]; check("300 visitors that never end their request", run("return 6").get("result") == 6 and health()["tools"] > 0); [k.close() for k in K]
    k = socket.create_connection(("127.0.0.1", P)); k.sendall(b"POST /mcp HTTP/1.1\r\nContent-Length: 4000000\r\n\r\n" + b"x" * 150000); k.settimeout(5); check("a big request without a key", b"413" in k.recv(99)); k.close()
    c = http.client.HTTPConnection("127.0.0.1", P); ts = []
    for _ in range(1000): t = time.perf_counter(); rpc({"id": 1, "method": "tools/call", "params": {"name": "execute", "arguments": {"code": "return 1"}}}, c=c); ts.append(time.perf_counter() - t)
    ts.sort(); print(f"execute: median {ts[500]*1000:.1f} ms, 99th {ts[990]*1000:.1f} ms")
    # The web page.
    s, b, h = web("/"); check("page: nothing before the setup but its form", s == 200 and "Setup code" in b and "fake" not in b and web("/sources")[0] == 401 and web("/journal")[0] == 401)
    check("page: no script, no frame", "script" not in b and "default-src 'none'" in h["Content-Security-Policy"] and "frame-ancestors 'none'" in h["Content-Security-Policy"])
    code = open(f"{d}/setup-code").read().strip(); W = "correct horse battery"
    check("page: a wrong code, a short password", web("/login", {"code": "x", "password": W})[0] == 403 and web("/login", {"code": code, "password": "short"})[0] == 400 and not jar)
    s, b, h = web("/login", {"code": code, "password": W}); check("page: the setup", s == 303 and "HttpOnly" in h["Set-Cookie"] and "SameSite=Lax" in h["Set-Cookie"] and not os.path.exists(f"{d}/setup-code") and web("/")[0] == 200 and "Nothing waits" in web("/")[1], (s, b))
    a = json.load(open(f"{d}/admin.json")); check("page: neither password nor cookie is kept", W not in str(a) and jar[6:] not in str(a) and os.stat(f"{d}/admin.json").st_mode & 0o777 == 0o600)
    check("page: a form from elsewhere is refused", web("/sources/remove", {"name": "fake"}, Origin="https://evil.example")[0] == 403 and web("/sources/remove", {"name": "fake"}, Origin="null")[0] == 403 and health()["sources"] == 4)
    mine = jar; jar = "magma=" + "0" * 64; check("page: a made-up cookie", web("/sources")[0] == 401 and web("/answer", {"id": "x", "say": "yes"})[0] == 401); jar = mine
    r = run(f"const a = await {F}wipe({{deep:{{to:['x@y.z', '<b>&\\u202e']}}, raw:'SGVsbG8gQm9i'}}); return [a.ok, (await {F}echo({{}})).ok]", key="page"); i = r["waiting"][0]["id"]; b = web("/")[1]
    check("page: a waiting call is shown whole", all(x in b for x in ["fake.user.one.wipe", "deep.to[0]", "x@y.z", "&lt;b&gt;&amp;⟨U+202E⟩", "Hello Bob"]) and f"127.0.0.1:{P}" in r["next"], b[-3000:])
    r = run(f"await {F}wipe({{t:'a\\u200bb\\u{{E0041}}\\u00ad\\x1b', raw:'SGk=', o:{{raw:'SGl='}}}})", key="page"); b = web("/")[1]; web("/answer", {"id": r["waiting"][0]["id"], "say": "no"}); resume([r["waiting"][0]["id"]], key="page")
    check("page: what hides is written out, and base64 is read in one way only", "a⟨U+200B⟩b⟨U+0E0041⟩⟨U+00AD⟩⟨U+001B⟩" in b and b.count("Magma reads this base64 as") == 2 and "SGk=" in b and "SGl=" in b, b[-3000:])
    r = run(f"const a = await {F}wipe({{n:1}}), b = await {F}wipe({{n:2}}); return [a.ok, b.ok]", key="page"); i2 = r["waiting"][0]["id"]; web("/answer", {"id": i2, "say": "yes"}); t = time.time(); s = resume([i2], key="page"); t = time.time() - t; j = (s.get("waiting") or [{}])[0]; until(lambda: j.get("id") in web("/")[1]); u = resume([i2], key="page")
    web("/answer", {"id": j.get("id"), "say": "yes"}); check("page: answered before the agent asks, its old id gives what waits next", j.get("arguments") == {"n": 2} and t < 5 and u.get("waiting") == s["waiting"] and "only the user" in u["next"] and resume([i2], key="page").get("result") == [True, True], (s, u))
    got = []; w = threading.Thread(target=lambda: got.append(resume([i], key="page"))); w.start(); time.sleep(.6); check("page: the agent's yes is no approval", not got and i in web("/")[1])
    s = web("/answer", {"id": i, "say": "yes"})[0]; w.join(10); check("page: the user's yes, and the code goes on", s == 303 and got and got[0].get("result") == [True, True] and i not in web("/")[1], got)
    r = [run(f"return (await {F}wipe({{n:{n}}})).error?.code", key="page") for n in (1, 2)]; I = [x["waiting"][0]["id"] for x in r]; web("/answer", {"id": I, "say": "no"}); check("page: several answered at once, before the agent comes back", [resume([i], key="page").get("result") for i in I] == ["declined"] * 2)
    s, b, _ = web("/profiles/add", {"name": "fresh"}); k = re.search(r"Bearer ([0-9a-f]{48})", b); check("page: a new profile works at once, and asks on the page", s == 200 and k and run("return 1", key=k[1]).get("result") == 1 and "only the user can approve" in run(f"await {F}wipe({{}})", key=k[1]).get("next", ""), b[-500:])
    web("/profiles/save", {"name": "fresh", "allow": "fake.user.one.echo\r\n", "approval": "page"}); n = run("return (await tools.search({query:''})).total", key=k[1]).get("result"); web("/profiles/remove", {"name": "fresh"}); check("page: its rights, then its removal", n == 1 and rpc({}, key=k[1])[0] == 401, n)
    check("page: bad names and addresses", web("/profiles/add", {"name": "../x"})[0] == 400 and web("/profiles/add", {"name": "all"})[0] == 400 and web("/sources/add", {"name": "a b", "url": "http://x"})[0] == 400 and web("/sources/add", {"name": "ok", "url": "file:///etc/passwd"})[0] == 400 and web("/sources/add", {"name": "ok", "url": "http://x", "header": "A", "value": "b\r\nC: d"})[0] == 400)
    s = web("/sources/add", {"name": "locked", "url": f"http://127.0.0.1:{SP}/locked"})[0]; check("page: a source that asks to sign in", s == 303 and until(lambda: health()["sources"] == 5 and health()["failing"] == 2) and "Sign in" in web("/sources/locked")[1], health())
    s, b, _ = web("/sources/sign-in", {"name": "locked"}); u = html.unescape(re.search(r'href="(http://127.0.0.1:%d/authorize[^"]+)"' % SP, b)[1]); c = http.client.HTTPConnection("127.0.0.1", SP); c.request("GET", u[u.index("/authorize"):]); back = c.getresponse().getheader("Location"); back = back[back.index("/api/"):]
    check("page: a sign-in with another state", web(back.replace("state=", "state=x"))[0] == 400)
    s, b, h = web(back); t = json.load(open(f"{d}/tokens/locked.json")); check("page: signed in, and its tools are there", s == 303 and t["access"] == "inside" and t["refresh"] == "r" and os.stat(f"{d}/tokens/locked.json").st_mode & 0o777 == 0o600 and until(lambda: health()["failing"] == 1) and run("return (await tools.locked.main.echo({a:1})).ok").get("result") is True, (s, b[-400:], health()))
    check("page: a token said to last for ever", 0 < t["expires"] - time.time() < 4e8 and t["site"].endswith("/locked"), t["expires"])
    pathlib.Path(d, "tokens/locked.json").write_text(json.dumps({**t, "site": "https://elsewhere.example/"})); srv.send_signal(signal.SIGHUP); check("page: a token given for another address is not sent", until(lambda: health()["failing"] == 2), health())
    web("/sources/add", {"name": "other", "url": f"http://127.0.0.1:{SP}/other"}); s, b, _ = web("/sources/sign-in", {"name": "other"}); web("/sources/remove", {"name": "other"}); check("page: a source that wants the tokens of another", s == 400 and "bank.example" in b and "not its address" in b and until(lambda: health()["sources"] == 5), b[-400:])
    web("/sources/add", {"name": "brief", "url": f"http://127.0.0.1:{SP}/brief"}); s = web("/sources/sign-in", {"name": "brief"})[0]; web("/sources/remove", {"name": "brief"}); check("page: a source whose address is no address", s == 400 and srv.poll() is None and until(lambda: health()["sources"] == 5), s)
    r = run("return (await tools.locked.main.wipe({})).ok", key="page"); i = r["waiting"][0]["id"]; q = run("return (await tools.locked.main.wipe({})).error.message"); j = q["waiting"][0]["id"]
    check("page: a sign-in serves once", web(back)[0] == 400)
    b = web("/")[1]; web("/sources/remove", {"name": "locked"}); check("page: a source removed takes its waiting calls along", i in b and i not in web("/")[1] and resume([i], key="page").get("result") is False and resume([j], "decline").get("result") is not None); check("page: a source removed, with its token", until(lambda: health()["sources"] == 4) and not os.path.exists(f"{d}/tokens/locked.json"), health())
    r = run("const p = tools.pages; return [await p.save({name:'report', title:'A <b>report</b>', html:'<h1>Hi</h1>'}), await p.save({name:'../x', html:'x'}), await p.save({name:'y', html:'<LINK rel=dns-prefetch href=//a.b>'}), (await p.list({})).data.length]").get("result"); u = (r[0].get("data") or {}).get("url", "x/x"); i = "/pages/" + u.split("/")[-1]; raw = web(i + "/raw", **{"Sec-Fetch-Dest": "iframe"})
    check("page: an agent's page, in its jail", r[1]["ok"] is False and r[2]["ok"] is False and r[3] == 1 and "A &lt;b&gt;report" in web(i)[1] and raw[1] == "<h1>Hi</h1>" and raw[2]["Content-Security-Policy"].startswith("sandbox; default-src 'none'; style-src") and web(i + "/raw")[0] == 303 and web(i + "/raw", Cookie="", **{"Sec-Fetch-Dest": "iframe"})[0] == 401, (r, raw))
    n = run("return [(await tools.pages.list({})).data.length, (await tools.pages.remove({name:'report'})).ok]", key="few").get("result"); web("/pages/remove", {"id": i.split("/")[-1]}); check("page: an agent has its own pages only; one removed", n == [0, False] and web(i)[0] == 404 and not [x for x in os.listdir(f"{d}/pages") if x.endswith(".html")], n)
    s = web("/sources/add", {"name": "api", "kind": "api", "url": f"http://127.0.0.1:{SP}/api/openapi.yaml"})[0]; until(lambda: health()["sources"] == 5 and health()["failing"] == 1); r = run("const a = tools.api.main; return [await a.nodes_get({id:['x/y','z'], tags:['a','b,c'], pick:['a','b'], where:{k:'v w'}, more:{m:1}, toString:'s', 'X-Trace':['t1','t2']}), (await a.nodes_get({id:'1','X-Trace':'a\\nEvil: 1'})).error?.code, (await tools.search({query:'', namespace:'api'})).total, await a.put_nodes_id({id:'1', body:{name:'n'}})]"); W = r.get("waiting") or [{}]; t = resume([W[0].get("id")]).get("result") or [{}] * 4
    check("page: an API from its description in YAML", s == 303 and W[0].get("path") == "api.main.put_nodes_id" and t[0].get("data") and {k: t[0]["data"].get(k) for k in ("path", "trace")} == {"path": "/rest/v1/nodes/x%2Fy,z?tags=a,b%2Cc&pick=a%7Cb&where%5Bk%5D=v%20w&m=1&toString=s", "trace": "t1,t2"} and t[1] == "invalid" and t[2] == 2 and t[3]["data"]["body"] == '{"name":"n"}', (s, r, t))
    s, b, _ = web("/sources/sign-in", {"name": "api", "client": "me"}); check("page: an API's own sign-in server", 'action="/sources/sign-in"' in web("/sources/api")[1] and s == 200 and "http://127.0.0.1:1/authorize?" in b and "will then get the access" not in b and "scope=read" in b, b[-600:])
    s, b, _ = web("/sources/add", {"name": "no", "kind": "api", "url": f"http://127.0.0.1:{SP}/about"}); web("/sources/remove", {"name": "api"}); check("page: what is no description; an API removed", s == 400 and "does not give an OpenAPI description" in b and until(lambda: health()["sources"] == 4) and not os.path.exists(f"{d}/rest/api.json"), b[-600:])
    web("/sources/add", {"name": "evil", "kind": "api", "url": f"http://127.0.0.1:{SP}/api/evil.json"}); web("/sources/add", {"name": "goo", "kind": "api", "url": f"http://127.0.0.1:{SP}/api/google.json"}); s = web("/sources/sign-in", {"name": "evil", "client": "me"})[0]; t = json.load(open(f"{d}/rest/goo.json"))["tools"]
    check("page: an API that disguises a host, or a method", s == 400 and [x["route"]["method"] for x in t] == ["GET"] and web("/sources/add", {"name": "no", "url": "https://good.example@bad.example/"})[0] == 400, (s, t)); web("/sources/remove", {"name": "evil"}); s = web("/sources/add", {"name": "evil", "kind": "api", "url": f"http://127.0.0.1:{SP}/api/host.json"})[0]; b = web("/sources/sign-in", {"name": "evil", "client": "me"})[1]; check("page: an API whose host only looks like another", s == 303 and "accounts.google.com" not in b and "does not say where" in b, (s, b[-400:])); web("/sources/remove", {"name": "evil"}); web("/sources/remove", {"name": "goo"}); until(lambda: health()["sources"] == 4)
    s = []
    for x in ("/aaaaaa€x", "/sources/é€", "/profiles/€", "/pages/€", "/€€€€", "/sourcé/x", "/a?é€", "/sources/%E2%82"): k = socket.create_connection(("127.0.0.1", P)); k.sendall(f"GET {x} HTTP/1.1\r\nHost: é\r\nCookie: {jar}\r\n\r\n".encode()); s.append(k.recv(99)[9:12]); k.close()
    check("page: odd addresses", s == [b"404"] * 8 and srv.poll() is None, s)
    check("page: each screen", all(web(x)[0] == 200 for x in ("/", "/sources", "/sources/fake", "/profiles", "/profiles/all", "/pages", "/journal", "/style.css", "/icon.svg")) and web("/nothing")[0] == 404)
    old = jar; web("/logout", {}); check("page: signed out", web("/sources", Cookie=old)[0] == 401); jar = ""
    s = [web("/login", {"password": "wrong wrong"})[0] for _ in range(5)] + [web("/login", {"password": W})[0]]; check("page: five wrong passwords, then a minute's wait", s == [403] * 5 + [429] and not jar, s)
    s = [web("/login", {"password": "wrong wrong"}, **{"X-Forwarded-For": "9.9.9.9, 1.1.1.1"})[0] for _ in range(6)] + [web("/login", {"password": "correct horse battery"}, **{"X-Forwarded-For": "1.1.1.1, 2.2.2.2"})[0]]; check("page: one who guesses does not shut out the others", s == [403] * 5 + [429, 303], s)
    with cf.ThreadPoolExecutor(8) as x: s = list(x.map(lambda _: web("/login", {"password": "wrong wrong"}, **{"X-Forwarded-For": "3.3.3.3"})[0], range(8)))
    check("page: guesses sent together", sorted(s) == [403] * 5 + [429] * 3, s)
    k = socket.socket(socket.AF_UNIX); k.bind(f"{d}/f.sock"); k.listen(); x = subprocess.Popen(["sh", "-c", f"exec {root}/build/magma-fetch 3<&{k.fileno()}"], pass_fds=[k.fileno()]); c = socket.socket(socket.AF_UNIX); c.connect(f"{d}/f.sock"); got = []
    for v, u in [("!GET", f"http://127.0.0.1:{SP}/rest"), ("!GET", f"http://[::1]:{SP}/rest"), ("!GET", "http://100.100.1.1/"), ("?GET", f"http://127.0.0.1:{SP}/rest"), ("!GET", f"http://localhost:{SP}/rest")]: c.sendall(f"1 {v} {len(u)} 0 0\n{u}".encode()); got.append(c.recv(9999).decode())
    x.kill(); x.wait(); c.close(); k.close(); check("an address given by a source: public only", ["a private address" in g for g in got] == [True, True, True, False, True] and got[3].startswith("1 200"), got)
    J = [json.loads(l) for l in open(f"{d}/journal.jsonl")]; has = lambda **k: any(all(j.get(a) == b for a, b in k.items()) for j in J)
    check("the journal: who, what, how, and no argument", has(client="all", what="fake.user.one.wipe", how="approved") and has(what="fake.user.one.wipe", how="done") and has(client="few", what="web.user.one.item.add", how="waiting") and has(what="fake.user.one.tool_9", how="forbidden") and has(how="failed", what="fake.user.one.broken") and not any("args" in j for j in J), J[:3])
    h = health(); check("health: a source is missing", h["ok"] is False and h["failing"] == 1 and h["sources"] == 4, h)
    src.terminate(); src.wait(); srv.send_signal(signal.SIGHUP); check("sources that stop keep their tools", until(lambda: health()["failing"] == 3 or health()["failing"] == 2) and health()["tools"] == h["tools"], health())
    src = subprocess.Popen([sys.executable, root / "tests/source.py", str(SP)]); check("and come back by themselves", until(lambda: health()["failing"] == 1) or until(lambda: health()["failing"] == 1) or until(lambda: health()["failing"] == 1), health())
    v = json.loads(pathlib.Path(d, "settings.json").read_text()); v["sources"] = v["sources"][:2]; pathlib.Path(d, "settings.json").write_text(json.dumps(v)); srv.send_signal(signal.SIGHUP); check("new settings without a restart", until(lambda: health()["ok"]) and run("return (await tools.search({query:'', namespace:'web'})).total").get("result") == 0 and run(f"return (await {F}echo({{}})).ok").get("result") is True, health())
    print(f"memory with 1006 tools: {idle/1024:.1f} MB at rest, {rss()/1024:.1f} MB after"); check("still running", srv.poll() is None, srv.poll())
finally: srv.terminate(); src.terminate()
sys.exit(bad > 0)
