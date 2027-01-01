<img src="icon/icon-192.png" width="96" alt="">

# Magma

[![check](https://github.com/qeude/magma/actions/workflows/check.yml/badge.svg)](https://github.com/qeude/magma/actions/workflows/check.yml)

A small gateway between AI agents and their tools, written in [Blood](https://blood-lang.org).

An agent connects to Magma as one MCP server and gets `execute`. It sends a few lines of TypeScript, which find and call the tools of every source behind it. The agent's context holds two small tools instead of hundreds, and the keys of the sources never reach the agent.

At rest the whole takes about 4 MB of memory with 1000 tools. What needs more starts at the first question and leaves after 90 seconds of rest.

**This is a young personal project.** Nobody else has audited it.

## Sources

- MCP servers over HTTP, with a key, or by signing in from Magma's web page (OAuth). Magma renews the token.
- Local MCP servers, started when needed, which see only the environment you give them.
- HTTP APIs, from their OpenAPI 3, Swagger 2 or Google description: each operation becomes a tool, and anything but reading waits for your approval. Give its address on the web page. Operations that take a form or a file are left out. A YAML description of several megabytes takes too long to read: give its JSON form.

## Start

With Docker, on a PC or an ARM machine (64 bits):

```sh
docker run -d --name magma --restart unless-stopped -p 127.0.0.1:4790:4790 -v magma:/data ghcr.io/qeude/magma
docker logs magma
```

The log gives a setup code. Open `http://127.0.0.1:4790/`, give the code and choose a password. Then, on the page:

1. Add a source, such as `https://docs.mcp.cloudflare.com/mcp`, which needs no key.
2. Add a client. Its key is shown once.

Give both to your agent. For Claude Code:

```sh
claude mcp add --transport http magma http://127.0.0.1:4790/mcp --header "Authorization: Bearer KEY"
```

Any other agent that speaks MCP over HTTP takes the same address and the same header. Ask it: "With magma, search the Cloudflare docs for the limits of Workers."

Inside the container, `127.0.0.1` is the container itself: a source that runs on your machine is at `host.docker.internal` with `--add-host host.docker.internal:host-gateway`.

[docs/install.md](docs/install.md) says how to run it without Docker, reach it from other machines, update it and back it up.

## Settings

Everything is kept in `DIR/settings.json`, which holds keys and must be readable by its user only. It can also be written by hand:

```json
{
  "port": 4790,
  "url": "https://magma.example.net",
  "profiles": [{ "name": "me", "key": "SHA-256 of the client's key, in hexadecimal", "allow": ["*"], "risky": ["files.me.write_file"] },
               { "name": "reader", "key": "...", "allow": ["docs.*", "files.me.read_file"] }],
  "sources": [{ "name": "docs", "connection": "main", "url": "https://docs.mcp.cloudflare.com/mcp" },
              { "name": "files", "connection": "me", "command": ["node", "server.js"], "env": ["PATH=/usr/bin"] }]
}
```

`url` is the address by which your browser reaches Magma, when something stands in front of it: sign-ins come back there.

A client sends its key as `Authorization: Bearer KEY` to `http://127.0.0.1:4790/mcp`. A profile neither sees nor calls a tool outside its `allow`. A tool that its source marks as destructive, or that writes to an HTTP API, waits for the user's approval unless the profile also names it in `risky`. `ask` adds calls that must be approved though their source does not mark them, such as sending messages: `"mail.*"`, or `"calendar.*?attendees"` for the calls that give that argument. `deny`, written the same way, wins over everything and forbids. Magma asks the sources for their tools when it starts, every six hours, and when it receives SIGHUP, which also makes it read `settings.json` again. A source that does not answer keeps the tools it had, and is asked again within seconds, then less and less often. `http://127.0.0.1:4790/health` says how many sources are missing. `deploy/magma.service` runs it with systemd.

In the sandbox:

```ts
const { items } = await tools.search({ query: 'search documentation' });
const r = await tools[items[0].path]({ query: 'limits' });
return r.ok ? r.data : r.error;
```

### Approval

At a call that needs approval, the run stops and Magma keeps the call as it was asked. Once it is approved, Magma makes exactly that call, once, and the code goes on from there. A call waits for an hour at most; a restart forgets those that wait.

Each client has one of two ways to approve, `approval` in its profile:

- `"page"`, which clients made on the web page get: only the user can approve, on the web page, where the whole call is shown. The agent gives the link, then waits with the tool `resume`.
- `"agent"`, the default for a profile written by hand: the agent shows the call in the conversation, then brings the answer with `resume`. Magma cannot see the user there, and a misled agent could approve its own call.

An agent that can read Magma's folder, or use the browser where you are signed in, can get past both. Run Magma as another user or on another machine, and put what must never happen in `deny`.

### Web page

<img src="web/approvals.png" alt="Three calls that wait for approval, each with everything it would send">

Written on the server, without JavaScript or anything from elsewhere. It shows the calls that wait, the sources with their state, the clients with their rights, and the journal. The password is kept as a PBKDF2 hash; five wrong ones in a row close the sign-in for a minute to the client that sent them, and sixty close it to all. Behind a proxy, the client is the last address of `X-Forwarded-For`. A public source cannot send Magma to an address of your own network when you sign in to it. To choose another, stop Magma, delete `DIR/admin.json` and start it again. A local server, which runs a command, can be added in `settings.json` only.

### Pages

An agent can keep an HTML page for you, such as a report or a chart, with `tools.pages.save({ name, title, html })`. You open it on the web page. It is shown in a frame without scripts, network or forms, and has no access to your session.

### Journal

`DIR/journal.jsonl` has a line for each call: when, which client, which tool, whether it was done, failed, was forbidden, approved or declined. It does not hold the arguments nor the answers.

## How it works

- `src/`: the server. One thread for the connections, thirty-two for the runs, four for the web page; 24 runs at most wait for the user at once.
- `runner/runner.c`: runs one piece of code with QuickJS in a process of its own, then exits. Before the code starts, seccomp leaves it only reading, writing and memory. It may use 128 MB and 20 seconds of computing.
- `runner/fetch.c`: talks to the sources with libcurl, keeps the connections open and runs the local servers. `runner/wait.c` starts it at the first question.
- `tests/check.py`: what an agent can and cannot do, on pretend sources. `tests/hostile.py`: what nobody honest would send.

Magma listens on 127.0.0.1 and speaks plain HTTP. Put HTTPS in front of it, and do not open it to the internet. A source may forget to mark a tool as destructive: keep `allow` short. [SECURITY.md](SECURITY.md) says what it protects and how to report a problem.

## Take part

[CONTRIBUTING.md](CONTRIBUTING.md) says how to build and check it. Questions go to the [discussions](https://github.com/qeude/magma/discussions).

## Licence

[MIT](LICENSE). The build includes [QuickJS](https://bellard.org/quickjs/) and [sucrase](https://github.com/alangpierce/sucrase), both MIT too, and [yaml](https://github.com/eemeli/yaml), ISC.
