<img src="icon/icon-192.png" width="96" alt="">

# Magma

[![check](https://github.com/qeude/magma/actions/workflows/check.yml/badge.svg)](https://github.com/qeude/magma/actions/workflows/check.yml)

A small gateway between AI agents and their tools, written in [Blood](https://blood-lang.org).

An agent connects to Magma as one MCP server and gets `execute`. It sends a few lines of TypeScript, which find and call the tools of every source behind it. The agent's context holds two small tools instead of hundreds, and the keys of the sources never reach the agent.

At rest the whole takes about 4 MB of memory with 1000 tools. What needs more starts at the first question and leaves after 90 seconds of rest.

**This is a young personal project.** Nobody else has audited it.

## Start

With Docker, on a PC or an ARM machine (64 bits):

```sh
docker run -d --name magma --restart unless-stopped -p 127.0.0.1:4790:4790 -v magma:/data ghcr.io/qeude/magma
docker logs magma
```

The log gives a setup code. Open `http://127.0.0.1:4790/`, give the code and choose a password. Then, on the page:

1. Add a source, such as `https://docs.mcp.cloudflare.com/mcp`, which needs no key.
2. Add a profile. Its key is shown once.

Give both to your agent. For Claude Code:

```sh
claude mcp add --transport http magma http://127.0.0.1:4790/mcp --header "Authorization: Bearer KEY"
```

Any other agent that speaks MCP over HTTP takes the same address and the same header. Ask it: "With magma, search the Cloudflare docs for the limits of Workers."

Inside the container, `127.0.0.1` is the container itself: a source that runs on your machine is at `host.docker.internal` with `--add-host host.docker.internal:host-gateway`.

## What it does

- **Few tokens.** The agent sees two tools, `execute` and `resume`, whatever the number of sources. It searches for the others when it needs them.
- **Keys stay home.** The agent's code runs in a closed process without network, files or keys. Magma makes the calls.
- **You approve what matters.** A call that destroys or sends something stops and waits for you, on a web page that shows all of it. [Profiles and approval](docs/profiles.md).
- **Rights for each profile.** What it sees, what it may do alone, what it must ask, and what it may never do.
- **A journal.** Each call leaves a line: when, which profile, which tool, and how it ended.
- **Pages.** An agent can keep a report or a chart for you, shown in a frame without scripts or network.

<img src="web/approvals.png" alt="Three calls that wait for approval, each with everything it would send">

## Documentation

| | |
|---|---|
| [Install](docs/install.md) | without Docker, from other machines, updates, backups |
| [Sources](docs/sources.md) | MCP servers, sign-ins, local servers, HTTP APIs |
| [Profiles and approval](docs/profiles.md) | rights, approval, keys, journal |
| [What an agent writes](docs/sandbox.md) | the sandbox, its functions and its limits |
| [How it works](docs/how-it-works.md) | the processes, a call from end to end, what protects what |
| [When something is wrong](docs/troubleshooting.md) | what you see, and what to do |

## Security

Magma listens on 127.0.0.1 and speaks plain HTTP. Put HTTPS in front of it, and do not open it to the internet. A source may forget to mark a tool as destructive: keep `allow` short. [SECURITY.md](SECURITY.md) says what it protects and how to report a problem.

## Take part

[CONTRIBUTING.md](CONTRIBUTING.md) says how to build and check it. Questions go to the [discussions](https://github.com/qeude/magma/discussions).

## Licence

[MIT](LICENSE). The build includes [QuickJS](https://bellard.org/quickjs/) and [sucrase](https://github.com/alangpierce/sucrase), both MIT too, and [yaml](https://github.com/eemeli/yaml), ISC.
