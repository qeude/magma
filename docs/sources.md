# Sources

A source is what Magma takes tools from. Each tool has a path of three parts, such as `docs.main.search`: the source, the connection, and the name that the source gives.

Sources are added on the web page, or in `settings.json`, in the folder of Magma. After a change by hand, send SIGHUP: `docker kill -s HUP magma`, or `systemctl --user kill -s HUP magma`.

## MCP servers over HTTP

On the page, choose a name and give the address. Three cases:

- **No key**: nothing more to do. `https://docs.mcp.cloudflare.com/mcp` is one.
- **A key**: give the header and its value, such as `Authorization` and `Bearer ...`.
- **A sign-in**: add the source, then choose Sign in. Magma sends you to the provider, keeps the token, and renews it. When the provider does not let programs make themselves known, the page asks for the client id and secret that the provider gave you, and shows the return address to give it. A source on the internet cannot send Magma to an address of your own network at this moment.

By hand:

```json
{
  "sources": [
    { "name": "docs", "connection": "main", "url": "https://docs.mcp.cloudflare.com/mcp" },
    { "name": "shop", "connection": "work", "url": "https://mcp.example.com/mcp", "headers": ["Authorization: Bearer KEY"] }
  ]
}
```

Two accounts of one service are two sources. On the page they have two names. By hand they can share the name and differ by `connection`.

## HTTP APIs

Give the address of a description in OpenAPI 3, Swagger 2 or Google's own format. Each operation becomes a tool, and anything but reading waits for your approval.

Add these on the page only: Magma reads the description there, and keeps what it makes of it in the folder `rest/`. To take a new version of the description, remove the source and add it again.

Limits:

- Operations that take a form or a file are left out. The page says how many.
- The description must be in one file.
- A YAML description of several megabytes takes too long to read: give its JSON form.

## Local servers

A local server is a program that Magma starts when it is needed. It can only be added by hand, since it runs a command:

```json
{ "name": "files", "connection": "me", "command": ["npx", "-y", "@modelcontextprotocol/server-filesystem", "/data/files"], "env": ["PATH=/usr/local/bin:/usr/bin:/bin", "HOME=/tmp"] }
```

`env` is the whole environment of the program: it sees nothing else of Magma's. It does run as the same user, and can read the folder of Magma: install only programs you trust.

The Docker image has Node. This example needs its folder first: `docker exec magma mkdir -p /data/files`.

## When Magma asks them

Magma asks each source for its tools when it starts, every six hours, on SIGHUP, and when you choose it on the page. A source that does not answer keeps the tools it had. It is asked again within seconds, then less and less often.

`http://127.0.0.1:4790/health` needs no key and names nobody:

```json
{"ok":true,"sources":3,"failing":0,"ending":0,"tools":212}
```

`ending` counts the sign-ins that end within three days.
