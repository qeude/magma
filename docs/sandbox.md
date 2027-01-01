# What an agent writes

An agent gets two tools. `execute` runs a piece of TypeScript. `resume` goes on with a run that waited for you. The agent is told how to use them: this page is for you, or for who writes instructions for an agent.

```ts
const { items } = await tools.search({ query: 'search documentation' });
const r = await tools[items[0].path]({ query: 'limits' });
return r.ok ? r.data : r.error;
```

The agent reads the answer of this code, and not what each call gave. Ten calls, a filter and a sum cost it one short answer.

## Functions

| | |
|---|---|
| `tools.search({ query, namespace?, limit?, offset? })` | Finds tools by words. `namespace` keeps one source. Gives `{ items, total, hasMore, nextOffset }`, 12 items unless `limit` says more, up to 100. |
| `tools.describe.tool({ path })` | The TypeScript types of a tool, and whether this profile may call it. |
| `tools[path](input)` or `tools.a.b.c(input)` | Calls it. Gives `{ ok: true, data }` or `{ ok: false, error }`. |
| `tools.pages.save({ name, title, html })` | Keeps a page that you open from the web page of Magma. `tools.pages.list({})` and `tools.pages.remove({ name })` go with it. |
| `emit(value)` | Adds MCP content, such as an image, to the answer. |
| `console.log(...)` | Goes to `logs`, in the answer. |
| `return value` | The result, as JSON. |

Calls made together with `Promise.all` run together, 16 at a time.

A call that fails does not throw: look at `ok`. A path that does not exist, or that this profile may not see, does throw, with `no tool PATH`.

## Limits

| | |
|---|---|
| Computing | 20 seconds, without the time of the calls |
| The whole run | 5 minutes, without the time you take to approve |
| Memory | 128 MB |
| Calls | 5,000 |
| One call, or the result | 8 MB, and 250,000 values |
| A page | 2 MB, and 200 pages for a client |

A run ends when its client closes the connection, unless it has asked for an approval. [Profiles](profiles.md#limits) has what all the runs of a profile share.

There is no `fetch`, no file, no `import` and no timer: everything goes through `tools`. Nothing stays from one run to the next.

## Pages

A page is one HTML document with everything inside: styles, and drawings in SVG. It is shown in a frame without scripts, network or forms, and has no access to your session.
