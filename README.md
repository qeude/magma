<img src="icon/icon-192.png" width="96" alt="">

# Magma

A small gateway between AI agents and their tools, written in [Blood](https://blood-lang.org).

An agent connects to Magma as one MCP server and gets `execute`. It sends a few lines of TypeScript, which find and call the tools of every source behind it. The agent's context holds two small tools instead of hundreds, and the keys of the sources never reach the agent.

At rest the whole takes about 4 MB of memory with 1000 tools. What needs more starts at the first question and leaves after 90 seconds of rest.

**This is a young personal project.** Nobody else has audited it. There is no web page yet: sources and clients are set in a file.

## Sources

- MCP servers over HTTP, with a key or an OAuth token that Magma renews.
- Local MCP servers, started when needed, which see only the environment you give them.
- Google APIs, from their public description (`tools/google.mjs`), and other HTTP APIs described the same way.

## Use

Build on Linux, with Blood 0.0.30, clang, libquickjs, libcurl, and bun:

```sh
sh runner/build.sh
BLOOD_CPU=generic blood build -o build/magma
build/magma serve DIR build
```

`DIR/settings.json`, which holds keys and must be readable by its user only:

```json
{
  "port": 4790,
  "profiles": [{ "name": "me", "key": "SHA-256 of the client's key, in hexadecimal", "allow": ["*"], "risky": ["files.me.write_file"] },
               { "name": "reader", "key": "...", "allow": ["docs.*", "files.me.read_file"] }],
  "sources": [{ "name": "docs", "connection": "main", "url": "https://docs.mcp.cloudflare.com/mcp" },
              { "name": "files", "connection": "me", "command": ["node", "server.js"], "env": ["PATH=/usr/bin"] }]
}
```

A client sends its key as `Authorization: Bearer KEY` to `http://127.0.0.1:4790/mcp`. A profile neither sees nor calls a tool outside its `allow`. A tool that its source marks as destructive, or that writes to an HTTP API, waits for the user's approval unless the profile also names it in `risky`. `ask` adds calls that must be approved though their source does not mark them, such as sending messages: `"mail.*"`, or `"calendar.*?attendees"` for the calls that give that argument. `deny`, written the same way, wins over everything and forbids. Magma asks the sources for their tools when it starts, every six hours, and when it receives SIGHUP, which also makes it read `settings.json` again. A source that does not answer keeps the tools it had, and is asked again within seconds, then less and less often. `http://127.0.0.1:4790/health` says how many sources are missing. `deploy/magma.service` runs it with systemd.

In the sandbox:

```ts
const { items } = await tools.search({ query: 'search documentation' });
const r = await tools[items[0].path]({ query: 'limits' });
return r.ok ? r.data : r.error;
```

### Approval

At a call that needs approval, the run stops. Magma keeps the call as it was asked and gives the agent an id. The agent shows the call to the user, then calls the second tool, `resume`, with `accept` or `decline`. Magma makes exactly the call it kept, once, and the code goes on from there. A call waits for an hour at most; a restart forgets those that wait.

Magma cannot see the user: it relies on the agent to ask, and a misled agent could approve its own call. `resume` is marked as destructive, so a client that confirms such tools will ask too. Put what must never happen in `deny`.

### Journal

`DIR/journal.jsonl` has a line for each call: when, which client, which tool, whether it was done, failed, was forbidden, approved or declined. It does not hold the arguments nor the answers.

## How it works

- `src/`: the server. One thread for the connections, thirty-two for the runs; 24 runs at most wait for the user at once.
- `runner/runner.c`: runs one piece of code with QuickJS in a process of its own, then exits. Before the code starts, seccomp leaves it only reading, writing and memory. It may use 128 MB and 20 seconds of computing.
- `runner/fetch.c`: talks to the sources with libcurl, keeps the connections open and runs the local servers. `runner/wait.c` starts it at the first question.
- `tests/check.py`: what an agent can and cannot do, on pretend sources.

Magma listens on 127.0.0.1 and speaks plain HTTP. Put HTTPS in front of it, and do not open it to the internet. A source may forget to mark a tool as destructive: keep `allow` short.

## Not there yet

OAuth sign-in (a token must come from elsewhere), OpenAPI documents, and a web page, where approval would not go through the agent.

## Licence

[MIT](LICENSE). The build includes [QuickJS](https://bellard.org/quickjs/) and [sucrase](https://github.com/alangpierce/sucrase), both MIT too.
