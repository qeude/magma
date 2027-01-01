# How it works

```mermaid
flowchart LR
    agent[Agent] -- MCP, with its key --> magma
    you[You] -- web page --> magma
    subgraph machine[Your machine]
        magma[magma<br>rights, keys, approval]
        run[magma-run<br>one for each run, closed]
        fetch[magma-fetch<br>TLS and connections]
        local[Local servers]
        magma <-- lines of JSON --> run
        magma --> fetch
        fetch --> local
    end
    fetch --> web[Sources on the web]
```

## The processes

- **`magma`** is the server, in Blood. One thread holds the connections, 32 do the runs, and 4 serve the web page. It alone knows the keys and decides what may be done.
- **`magma-run`** runs one piece of code with [QuickJS](https://bellard.org/quickjs/), then exits. Before it reads the code, it gives up every right but reading and writing what it already holds, and using memory (seccomp). It cannot open a file or a connection, nor start a program.
- **`magma-wait`** costs almost nothing and waits for the first question to a source. It then becomes **`magma-fetch`**, which speaks to the sources with libcurl, keeps the connections open, and runs the local servers. It leaves after 90 seconds of rest.

This is why Magma takes about 4 MB at rest.

## A call, from end to end

1. The agent sends `execute` with its code. Magma finds the profile by the SHA-256 of its key.
2. A new `magma-run` closes itself in, then starts the code.
3. The code asks for a tool. `magma-run` writes one line of JSON to the server: a path and arguments.
4. Magma looks at the rights that this profile has now. A tool outside `allow` does not exist. A call in `deny` is refused, and so is one that could not be sent as it was asked.
5. If the call needs you, Magma keeps it and stops the run. You see the call as it was kept, and that one is made.
6. Magma adds the key of the source and hands the question to `magma-fetch`.
7. The answer goes back to the code as data. A line goes to the journal.
8. What the code returns goes to the agent.

## What protects what

| If this is hostile | then |
|---|---|
| The agent, misled by what it read | it has the rights of its profile, and no more. It has no key to give away. What you must approve waits for you |
| The code it writes | it is in a process with no network and no files, for 20 seconds of computing. When memory is short, this process ends before Magma |
| A client that asks for too much | it has [limits](profiles.md#limits) of its own, and the others go on |
| A source | its answers are data, with a limit of size and of values. The process that asks for its tools has a limit of memory of its own, and its end does not stop the server. One on the internet cannot lead Magma [into your network](sources.md#on-your-network-or-on-the-internet). It can lie in what its tools say of themselves, which an agent reads |
| Somebody on your network | Magma listens on 127.0.0.1 only |
| A page that an agent keeps | it is shown without scripts, network or your session |

Two things are outside of this. Somebody who can read the folder of Magma has its keys. A source that says of a destructive tool that it is safe gets no approval for it, unless `ask` names it. [SECURITY.md](../SECURITY.md) says what counts as a vulnerability.

## The folder of Magma

| | |
|---|---|
| `settings.json` | the port, the profiles and the sources, with their keys |
| `admin.json` | the password of the web page, as a hash |
| `tokens/` | the sign-ins |
| `rest/` | the HTTP APIs, as read from their descriptions |
| `pages/` | the pages that agents keep |
| `setup-code` | until the page has a password |
| `journal.jsonl`, `journal.1.jsonl` to `journal.4.jsonl` | what was done |
| `decisions.jsonl`, `decisions.1.jsonl` | what you decided on the web page |
| `known.json` | the tools of each source that you have seen |
| `catalog.json`, `catalog.*.bin` | the tools, as the sources last described them. Magma makes them again |
