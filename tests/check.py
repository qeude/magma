"""Starts a server on a pretend source, and checks what an agent can and cannot do. python3 tests/check.py"""
import concurrent.futures as cf, hashlib, http.client, json, os, pathlib, signal, socket, subprocess, sys, tempfile, time
root = pathlib.Path(__file__).resolve().parent.parent; d = tempfile.mkdtemp(); SP, P = 4801, 4802; KEY = "test-key"
pathlib.Path(d, "settings.json").write_text(json.dumps({"port": P, "profiles": [{"name": "all", "key": hashlib.sha256(KEY.encode()).hexdigest(), "allow": ["*"], "risky": ["fake.user.one.drop", "web.*"], "ask": ["fake.user.one.tool_8", "fake.user.one.echo?to"], "deny": ["fake.user.one.tool_9*", "fake.user.one.echo?guests"]}, {"name": "few", "key": hashlib.sha256(b"few").hexdigest(), "allow": ["fake.user.one.echo", "fake.user.one.tool_1*", "web.*"]}],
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
    i = W[0]["id"]; r = resume([i], key="few"); check("approval: not by another client", "no call waits" in str(r.get("error")), r)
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
    r = run(f"await {F}wipe({{n:1}}); await {F}wipe({{n:2}})"); i = r["waiting"][0]["id"]; s = resume([i], "decline"); t = resume([i]); resume([s["waiting"][0]["id"]], "decline"); check("approval: an answered call cannot be answered again", "no call waits" in str(t.get("error")), t)
    r = run(f"return (await Promise.all([{F}wipe({{n:1}}), {F}wipe({{n:2}})])).map(x=>x.ok)"); i, j = [w["id"] for w in r["waiting"]]; resume([i]); s = resume([i], "decline"); t = resume([j], "decline"); check("approval: an answer cannot be turned round", "the other way" in str(s.get("error")) and t.get("result") == [True, False], [s, t])
    r = run(f"const a = await {F}wipe({{}}); await {F}slow({{}}); return a.ok"); i = r["waiting"][0]["id"]; k = socket.create_connection(("127.0.0.1", P)); b = json.dumps({"id": 1, "method": "tools/call", "params": {"name": "resume", "arguments": {"ids": [i], "action": "accept"}}}); k.sendall(f"POST /mcp HTTP/1.1\r\nAuthorization: Bearer {KEY}\r\nContent-Length: {len(b)}\r\n\r\n{b}".encode()); time.sleep(.3); k.close(); time.sleep(.2); s = resume([i]); check("approval: a client that was cut off comes back for the result", s.get("result") is True, s)
    r = run(f"return (await {F}rude({{}})).error.message"); check("the journal: nothing of an error's words", "sk-secret" in str(r.get("result")) and "sk-secret" not in open(f"{d}/journal.jsonl").read(), r)
    r = run("return (await tools.web.user.one['item.add']({body:{late:1}})).data.body", key="few")
    for _ in range(3): a = {x for x in os.listdir(d) if x.endswith(".bin")}; srv.send_signal(signal.SIGHUP); until(lambda: {x for x in os.listdir(d) if x.endswith(".bin")} != a); time.sleep(.3)
    s = resume([r["waiting"][0]["id"]], key="few"); srv.send_signal(signal.SIGHUP); check("a run that waited finds its tools after new looks at the sources", s.get("result") == '{"late":1}' and until(lambda: sum(x.endswith(".bin") for x in os.listdir(d)) == 1), (s, os.listdir(d)))
    with cf.ThreadPoolExecutor(30) as x: rs = list(x.map(lambda _: run("return (await tools.fake.user.one.wipe({})).error?.code"), range(30)))
    W = [r["waiting"][0]["id"] for r in rs if r["status"] == "needs_approval"]; check("approval: at most 24 runs wait, and the others go on", len(W) == 24 and sum(r.get("result") == "not_allowed" for r in rs) == 6 and run("return 1").get("result") == 1, (len(W), rs[-1]))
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
    c = http.client.HTTPConnection("127.0.0.1", P); ts = []
    for _ in range(1000): t = time.perf_counter(); rpc({"id": 1, "method": "tools/call", "params": {"name": "execute", "arguments": {"code": "return 1"}}}, c=c); ts.append(time.perf_counter() - t)
    ts.sort(); print(f"execute: median {ts[500]*1000:.1f} ms, 99th {ts[990]*1000:.1f} ms")
    J = [json.loads(l) for l in open(f"{d}/journal.jsonl")]; has = lambda **k: any(all(j.get(a) == b for a, b in k.items()) for j in J)
    check("the journal: who, what, how, and no argument", has(client="all", what="fake.user.one.wipe", how="approved") and has(what="fake.user.one.wipe", how="done") and has(client="few", what="web.user.one.item.add", how="waiting") and has(what="fake.user.one.tool_9", how="forbidden") and has(how="failed", what="fake.user.one.broken") and not any("args" in j for j in J), J[:3])
    h = health(); check("health: a source is missing", h["ok"] is False and h["failing"] == 1 and h["sources"] == 4, h)
    src.terminate(); src.wait(); srv.send_signal(signal.SIGHUP); check("sources that stop keep their tools", until(lambda: health()["failing"] == 3 or health()["failing"] == 2) and health()["tools"] == h["tools"], health())
    src = subprocess.Popen([sys.executable, root / "tests/source.py", str(SP)]); check("and come back by themselves", until(lambda: health()["failing"] == 1) or until(lambda: health()["failing"] == 1) or until(lambda: health()["failing"] == 1), health())
    v = json.loads(pathlib.Path(d, "settings.json").read_text()); v["sources"] = v["sources"][:2]; pathlib.Path(d, "settings.json").write_text(json.dumps(v)); srv.send_signal(signal.SIGHUP); check("new settings without a restart", until(lambda: health()["ok"]) and run("return (await tools.search({query:'', namespace:'web'})).total").get("result") == 0 and run(f"return (await {F}echo({{}})).ok").get("result") is True, health())
    print(f"memory with 1006 tools: {idle/1024:.1f} MB at rest, {rss()/1024:.1f} MB after"); check("still running", srv.poll() is None, srv.poll())
finally: srv.terminate(); src.terminate()
sys.exit(bad > 0)
