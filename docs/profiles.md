# Profiles and approval

A profile is a key and the rights that go with it. Make one for each person, environment or agent that must not have the same rights. The agent sends its key as `Authorization: Bearer KEY` to `/mcp`.

A profile made on the web page sees every tool, and needs your approval there for each risky call. Its key is shown once; Magma keeps only its SHA-256. You can change its rights, give it a new key or remove it at any time: what you take away is refused at once, even to a run that has begun.

## Rights

Each is a list of tools. A `*` at the end stands for anything.

| | |
|---|---|
| `allow` | What the profile sees. Nothing else exists for it. |
| `risky` | Tools that it may use without asking you, though they ask by themselves. |
| `ask` | More calls that must wait for you, though their source does not say that they are risky. |
| `deny` | What is refused whatever the rest says. |

A tool waits for your approval unless its source says that it is safe:

- An MCP server says so with `destructiveHint: false` or `readOnlyHint: true`. When it says nothing, the tool asks, as the MCP specification wants. Many servers say nothing. On the page of the source, you can choose the tools that one client may use without asking; they go to its `risky`.
- For an HTTP API, what only reads (`GET`) is safe, and the rest asks.
- A tool that is new since you last looked at its source asks, and so does one that its source said to be destructive and no longer does. The page tells you, and it stops once you choose "I have seen them" on the page of the source. What is in `risky` does not ask.

A source can lie: keep `allow` short, and use `ask`.

`ask` and `deny` also look at what a call gives:

| | |
|---|---|
| `calendar.*?attendees` | the calls that give the argument `attendees` |
| `mail.*?body.addLabelIds` | the same, inside another argument |
| `mail.*?body.addLabelIds=TRASH` | only those that give it this value, alone or in a list |

An argument given as `null` or as an empty list does not count. Upper and lower case are the same, in names and in values. Inside a list, each element is looked at. An argument that is the text of a JSON object or list is looked at as that object or list, since some sources take it so. A call that gives the same argument twice is always refused.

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

- `"approval": "page"`, for profiles made on the page: only you can approve, on the web page, where the whole call is shown (see below). The agent gives you the link, then waits with the tool `resume`.
- `"approval": "agent"`, the default of a profile written by hand: the agent shows you the call in the conversation, and brings your answer with `resume`. Magma cannot see you there, and a misled agent could approve its own call.

**Approve and stop asking for this tool**, on the page, approves the call and lets its profile use this tool without asking from then on: the tool goes to `risky`, and out of `ask`. Rules of `ask` on several tools, such as `mail.*`, or on what a call gives, stay. When one of them would ask for this call all the same, the button is not there. To go back, change the rules of the profile. An agent cannot do this, even with `"approval": "agent"`.

A call waits for an hour at most. A restart of Magma forgets those that wait.

### What the page shows

Each value has its line, with its name and its kind: `"true"` is a text, `true` is not. A name with anything but letters, digits, `_` and `-` is in quotes. The words of Magma are in another type than those of the agent:

- **not known to this tool**: the source does not describe this argument, and probably ignores it. Do not count on it.
- **not sent**: the argument is given as `null`, or empty, and changes nothing.
- **Sends**: for an HTTP API, the method and the address, as they will be sent. An argument that the API does not have is refused before you are asked.
- **Magma reads this base64 as**: a mail is given in base64. Its text is shown, and the base64 is below. When Magma cannot read it, it says so.

A new call comes below the others, and the page does not reload by itself while calls wait.

## Limits

One profile cannot take everything from the others. Agents that share a key share these:

| | for one profile | for all |
|---|---|---|
| Runs that go on at once. Others wait for their turn | 8 | 31 |
| Runs that wait for you | 12 | 24 |
| Calls of one run that wait for you together | 50 | |
| Requests that wait for a run | 48 | 96 |
| One call that waits for you | 1 MB, or about 10,000 values | |
| All those that wait for you | 4 MB | 16 MB |
| Requests, code and answers on their way | 64 MB | |
| Pages | 200 | 600 |

Magma stops reading from a connection that leaves more than 64 KB of answers unread, and goes on once they are read. Above 64 MB, a client gets an error for new work, and the answers on their way still come.

When all the places of runs that wait are taken, the oldest result that nobody has asked for gives its place.

A run ends when its client closes the connection, unless it has asked for your approval: the client can then come back to it with `resume`. [What an agent writes](sandbox.md#limits) has the limits of one run.

An agent that can read the folder of Magma, or use the browser where you are signed in, gets past both. Run Magma as another user or on another machine, and put what must never happen in `deny`.

## Web page

The page is written on the server, without JavaScript or anything from elsewhere. Its password is kept as a PBKDF2 hash. Five wrong passwords in a row close the sign-in for a minute to the address that sent them, and sixty close it to all. A browser that has signed in before has a count of its own, which strangers cannot use up. Behind a proxy, the address is the last one of `X-Forwarded-For`. Without a proxy that writes it, a visitor can write what they want there: only the limit for all then holds.

Over plain HTTP, the page takes a sign-in or a form only at an address by number, at a name without a dot, at one that ends in `.local`, `.lan`, `.internal`, `.home.arpa` or `.localhost`, or at the one in `url`. Any other name could be a stranger's that leads to your machine. Over HTTPS, every name works.

Browsers send the cookies of a host to all its ports. If other services that you do not trust run under the same host name, give Magma a name of its own.

To choose another password, stop Magma, delete `admin.json` in its folder, and start it again: it gives a new setup code.

## Journal

`journal.jsonl` has a line for each call, and for each change made on the page:

```json
{"at":1798818531,"client":"laptop","what":"docs.main.search","how":"done","ms":412,"why":"","n":1}
```

`how` is `done`, `failed`, `forbidden`, `waiting`, `approved`, `declined`, `expired` or `changed`. `client` is the name of the profile. `n` is the number of calls that the line stands for: the same refusal many times at once is one line. The arguments and the answers are not written. After 5 MB the file becomes `journal.1.jsonl`, and four old ones are kept.

An agent that makes enough calls can push the old lines out. What you decide on the web page, and what comes of it, is therefore also in `decisions.jsonl`, where nothing else goes.
