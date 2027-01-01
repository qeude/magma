# Sources

A source is what Magma takes tools from. Each tool has a path of three parts, such as `docs.main.search`: the source, the connection, and the name that the source gives.

Sources are added on the web page, or in `settings.json`, in the folder of Magma. After a change by hand, send SIGHUP: `docker kill -s HUP magma`, or `systemctl --user kill -s HUP magma`.

## MCP servers over HTTP

On the page, choose a name and give the address. Three cases:

- **No key**: nothing more to do. `https://docs.mcp.cloudflare.com/mcp` is one.
- **A key**: give the header and its value, such as `Authorization` and `Bearer ...`.
- **A sign-in**: add the source, then choose Sign in. Magma sends you to the provider, keeps the token, and renews it. When the provider does not let programs make themselves known, the page asks for the client id and secret that the provider gave you, and shows the return address to give it. Each source has its own return address, `/api/oauth/callback/NAME`. A source that you signed in to before keeps the client it has, with the address `/api/oauth/callback`. A sign-in server that lists its PKCE methods must have `S256`, and one that promises to name itself in its answers (`iss`) must do so.

By hand:

```json
{
  "sources": [
    { "name": "docs", "connection": "main", "url": "https://docs.mcp.cloudflare.com/mcp" },
    { "name": "shop", "connection": "work", "url": "https://mcp.example.com/mcp", "headers": ["Authorization: Bearer KEY"] }
  ]
}
```

A source on the internet needs `https://` for its key: the page refuses to keep a key that would travel in clear. An `http://` address is fine on your own network. When a source in `settings.json` sends its key in clear over the internet, its page says so.

Two accounts of one service are two sources. On the page they have two names. By hand they can share the name and differ by `connection`.

## On your network, or on the internet

When you add a source on the page, Magma looks up where its address is, once, and keeps the answer in `settings.json` as `network`:

| `network` | |
|---|---|
| `"public"` | The source is on the internet. Nothing it says leads Magma to a private address: not its name, if it changes, nor its sign-in, nor the calls of its API |
| `"home"` | The source is on this machine, your local network or your tailnet. It may lead to addresses there, and to the internet |
| not there | The source was written by hand, or added before Magma kept this. Its tools are called wherever its name leads, as before. At a sign-in, Magma looks where it is at that moment, and holds it to public addresses unless all of its own are private |

A name that has both public and private addresses is refused on the page, and so is one that cannot be found. If it is yours, add it by hand with `"network": "home"`. To protect a source that was added before, write `"network": "public"` in its entry, or remove it and add it again.

Magma looks up names itself: behind an HTTP proxy that does it instead, add sources by hand, without `network`.

## HTTP APIs

Give the address of a description in OpenAPI 3, Swagger 2 or Google's own format. Each operation becomes a tool, and anything but reading waits for your approval. A call with an argument that the description does not have, or with a part of the address empty, is refused. A `GET` counts as reading, whatever it does: if an API has one that acts, such as `/restart`, put its tool in the client's `ask`.

Add these on the page only: Magma reads the description there, and keeps what it makes of it in the folder `rest/`. To take a new version of the description, remove the source and add it again.

Limits:

- Operations that take a form or a file are left out. The page says how many.
- The description must be in one file.
- Arguments sent as headers that would change the method, the host or the connection, such as `X-HTTP-Method-Override`, are not offered, and a call that gives one is refused.
- A YAML description of several megabytes takes too long to read: give its JSON form.

## Local servers

A local server is a program that Magma starts when it is needed. It can only be added by hand, since it runs a command:

```json
{ "name": "files", "connection": "me", "command": ["npx", "-y", "@modelcontextprotocol/server-filesystem", "/data/files"], "env": ["PATH=/usr/local/bin:/usr/bin:/bin", "HOME=/tmp"] }
```

`env` is the whole environment of the program: it sees nothing else of Magma's. It does run as the same user, and can read the folder of Magma: install only programs you trust.

Every client talks to the same program. After a change of its `command` or `env`, the next call starts a new one, and the old one ends once it has answered what it was asked.

With the systemd service, it sees the system and `~/magma/local`, but nothing else of your home. Install it there, or give its folder in the service: `systemctl --user edit magma`, then `[Service]` and `BindReadOnlyPaths=%h/FOLDER`. Use `BindPaths=` for a folder where it writes. This is also for a Node that lives in your home.

The Docker image has Node. This example needs its folder first: `docker exec magma mkdir -p /data/files`.

## When Magma asks them

Magma asks each source for its tools when it starts, every six hours, on SIGHUP, and when you choose it on the page. A source that does not answer keeps the tools it had. It is asked again within seconds, then less and less often. A [new tool](profiles.md#rights) waits for your approval until you have seen it.

One source may give up to 5000 tools, 16 MB, 1,000,000 values in their schemas, and 5 minutes of waiting. Beyond that its list is refused, and it keeps the tools it had.

An answer may have 16 MB and 500,000 values, and those to calls made together 48 MB. What is beyond is refused, and the agent is told so.

When a sign-in cannot be renewed, Magma waits a minute before it tries again.

`http://127.0.0.1:4790/health` needs no key and names nobody:

```json
{"ok":true,"sources":3,"failing":0,"ending":0,"tools":212}
```

`ending` counts the sign-ins that end within three days.
