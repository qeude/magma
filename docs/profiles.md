# Profiles and approval

A profile is a key and the rights that go with it. Make one for each person, environment or agent that must not have the same rights. The agent sends its key as `Authorization: Bearer KEY` to `/mcp`.

A profile made on the web page sees every tool, and needs your approval there for each risky call. Its key is shown once; Magma keeps only its SHA-256. You can change its rights, give it a new key or remove it at any time: what you take away is refused at once, even to a run that has begun.

## Rights

Each is a list of tools. A `*` at the end stands for anything.

| | |
|---|---|
| `allow` | What the profile sees. Nothing else exists for it. |
| `risky` | Risky tools that it may use without asking you. |
| `ask` | More calls that must wait for you, though their source does not say that they are risky. |
| `deny` | What is refused whatever the rest says. |

A tool is risky when its source marks it as destructive, or when it writes to an HTTP API. A source may forget to say so: keep `allow` short, and use `ask`.

`ask` and `deny` also take `PATH?ARGUMENT`, for the calls that give this argument. `calendar.*?attendees` is any call to the calendar that invites somebody.

In `settings.json`:

```json
{
  "profiles": [
    { "name": "laptop", "key": "SHA-256 of the key, in hexadecimal", "allow": ["*"], "ask": ["mail.*"], "deny": ["bank.*"], "approval": "page" },
    { "name": "reader", "key": "...", "allow": ["docs.*", "files.me.read_file"] }
  ]
}
```

To make a key by hand: `openssl rand -hex 24`, then `printf %s KEY | sha256sum`.

## Approval

At a call that needs approval, the run stops and Magma keeps the call as it was asked. Once you approve it, Magma makes exactly that call, once, and the code goes on from there. Nothing is read again from the agent.

- `"approval": "page"`, for profiles made on the page: only you can approve, on the web page, where the whole call is shown. The agent gives you the link, then waits with the tool `resume`.
- `"approval": "agent"`, the default of a profile written by hand: the agent shows you the call in the conversation, and brings your answer with `resume`. Magma cannot see you there, and a misled agent could approve its own call.

A call waits for an hour at most. A restart of Magma forgets those that wait. At most 24 runs wait at once.

An agent that can read the folder of Magma, or use the browser where you are signed in, gets past both. Run Magma as another user or on another machine, and put what must never happen in `deny`.

## Web page

The page is written on the server, without JavaScript or anything from elsewhere. Its password is kept as a PBKDF2 hash. Five wrong passwords in a row close the sign-in for a minute to the address that sent them, and sixty close it to all. Behind a proxy, the address is the last one of `X-Forwarded-For`.

To choose another password, stop Magma, delete `admin.json` in its folder, and start it again: it gives a new setup code.

## Journal

`journal.jsonl` has a line for each call, and for each change made on the page:

```json
{"at":1798818531,"client":"laptop","what":"docs.main.search","how":"done","ms":412,"why":""}
```

`how` is `done`, `failed`, `forbidden`, `waiting`, `approved`, `declined` or `changed`. `client` is the name of the profile. The arguments and the answers are not written. After 5 MB the file becomes `journal.1.jsonl`, which replaces the one before.
