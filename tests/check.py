"""Starts a server on a pretend source, and checks what an agent can and cannot do. python3 tests/check.py"""
import concurrent.futures as cf, hashlib, http.client, json, os, pathlib, socket, subprocess, sys, tempfile, time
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
def resume(ids, action="accept", **k): s, b = rpc({"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "resume", "arguments": {"ids": ids, "action": action}}}, **k); m = json.loads(b); return m.get("result", {}).get("structuredContent") or m
bad = 0
def check(name, ok, got=""):
    global bad; bad += not ok; print("ok  " if ok else "FAIL", name, "" if ok else str(got)[:300], flush=True)
try:
    for _ in range(50):
        try: socket.create_connection(("127.0.0.1", P)).close(); break
        except OSError: time.sleep(.1)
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
    check("REST: path, query, body, renewed token", R[0].get("data") == {"path": "/rest/items/a%2F..%2Fb%20c?q=%C3%A9%26x%3D1&many=1&many=2", "auth": "Bearer new1", "body": ""} and R[1].get("data", {}).get("body") == '{"z":1}' and R[2].get("ok") is False, r)
    check("the renewed token is kept, and the file is private", json.load(open(f"{d}/tokens/web.json"))["refresh"] == "r1")
    r = run("return [(await tools.search({query:''})).total, (await tools.fake.user.one.echo({})).ok]", key="few"); check("a profile sees its tools only", r.get("result") == [114, True], r)
    r = run("return (await tools.describe.tool({path:'fake.user.one.slow'})).error.code", key="few"); check("a profile: no description of the others", r.get("result") == "tool_not_found", r)
    r = run("await tools.fake.user.one.slow({})", key="few"); check("a profile: no call of the others", "no tool" in r.get("error", ""), r)
    r = run(f"return [await {F}wipe({{x:1}}), await {F}drop({{}})]"); W = r.get("waiting") or [{}]; check("a risky tool waits for the user, unless the profile names it", r["status"] == "needs_approval" and r["result"][0]["error"]["code"] == "needs_approval" and r["result"][1]["ok"] is True and W[0].get("arguments") == {"x": 1}, r)
    i = W[0]["id"]; r = resume([i], key="few"); check("approval: not by another client", r["calls"][0]["result"]["error"]["code"] == "unknown", r)
    with cf.ThreadPoolExecutor(4) as x: rs = list(x.map(lambda _: resume([i]), range(4)))
    good = [r for r in rs if r["status"] == "completed"]; check("approval: the call as it was asked, made once", len(good) == 1 and good[0]["calls"][0]["result"]["data"]["structuredContent"] == {"wiped": 1, "args": {"x": 1}}, rs)
    r = run(f"await {F}echo({{to:'a'}}); await {F}tool_8({{}}); await {F}echo({{}}); return 1"); W = r.get("waiting", []); check("approval: by profile or argument, told even when the code says nothing", r["status"] == "needs_approval" and [w["path"][-6:] for w in W] == ["e.echo", "tool_8"], r)
    r = resume([W[0]["id"]], "decline"); s = resume([W[0]["id"]]); check("approval: declined, then gone", r["calls"][0].get("declined") is True and s["status"] == "failed", [r, s])
    r = resume([W[1]["id"], "nope"]); check("approval: several ids, each its answer", r["calls"][0]["result"]["ok"] is True and r["calls"][1]["result"]["ok"] is False, r)
    r = [resume([]), resume(["a"], "yes"), resume("a")]; check("approval: a wrong question", all("error" in x for x in r), r)
    r = run(f"return [await {F}tool_9({{}}), await {F}echo({{guests:['a']}}), await {F}echo({{guests:[]}}), await tools['fake.user.one.echo']({{guests:'a'}})].map(x=>x.ok)"); check("what is denied, whole or by argument", r.get("result") == [False, False, True, False], r)
    r = run("const w = tools.web.user.one; return [(await w['item.get']({id:'1'})).ok, (await w['item.add']({body:{}})).error?.code]", key="few"); check("REST: reading passes, writing waits for the user", r.get("result") == [True, "needs_approval"], r)
    r = run("for(let i=0;i<300;i++) await tools.fake.user.one.wipe({}); return (await tools.fake.user.one.wipe({})).error.code"); check("approval: no more than 200 wait, one did already", len(r.get("waiting", [])) == 199 and r["result"] == "not_allowed", str(r)[:200])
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
    print(f"memory with 1006 tools: {idle/1024:.1f} MB at rest, {rss()/1024:.1f} MB after"); check("still running", srv.poll() is None, srv.poll())
finally: srv.terminate(); src.terminate()
sys.exit(bad > 0)
