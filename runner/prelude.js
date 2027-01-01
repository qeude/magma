// What an agent's code sees: `tools`, `emit`, `console`. It reaches the outside only through __send, one JSON line at a time.
(function (g) {
  const send = g.__send; delete g.__send;
  // Kept from the code, which may change the originals. The server trusts none of it all the same.
  const { stringify, parse } = JSON, waiting = { __proto__: null }; let next = 1;
  const logs = [], emitted = [];
  const ask = (path, args) => new Promise((ok, no) => {
    const id = next++; waiting[id] = { ok, no };
    send(stringify({ t: 'call', id, path, args: args === undefined ? {} : args }));
  });
  g.__reply = line => {
    const m = parse(line), w = waiting[m.id];
    if (!w) return; delete waiting[m.id];
    if (m.fault) w.no(new Error(m.fault)); else w.ok(m.result);
  };

  // ---- JSON Schema to TypeScript ----
  const key = k => /^[A-Za-z_$][\w$]*$/.test(k) ? k : JSON.stringify(k);
  const ts = (s, root, deep, seen) => {
    if (s === true || s == null || deep > 8) return 'unknown';
    if (s === false) return 'never';
    if (s.$ref) {
      if (!s.$ref.startsWith('#/') || seen.includes(s.$ref)) return 'unknown';
      let at = root; for (const p of s.$ref.slice(2).split('/')) at = at?.[p.replace(/~1/g, '/').replace(/~0/g, '~')];
      return ts(at, root, deep + 1, [...seen, s.$ref]);
    }
    const go = x => ts(x, root, deep + 1, seen);
    if ('const' in s) return JSON.stringify(s.const);
    if (s.enum) return s.enum.map(x => JSON.stringify(x)).join(' | ');
    const any = s.anyOf || s.oneOf; if (any) return '(' + any.map(go).join(' | ') + ')';
    if (s.allOf) return '(' + s.allOf.map(go).join(' & ') + ')';
    if (Array.isArray(s.type)) return '(' + s.type.map(t => go({ ...s, type: t })).join(' | ') + ')';
    if (s.type === 'array') return s.items ? go(s.items) + '[]' : 'unknown[]';
    if (s.type === 'integer') return 'number';
    if (s.type === 'object' || s.properties) {
      const need = s.required || [], out = Object.entries(s.properties || {}).map(([k, v]) =>
        (v?.description ? `/** ${String(v.description).replace(/\*\//g, '* /').replace(/\s+/g, ' ')} */ ` : '') + `${key(k)}${need.includes(k) ? '' : '?'}: ${go(v)};`);
      const more = s.additionalProperties;
      if (more && typeof more === 'object') out.push(`[k: string]: ${go(more)};`);
      else if (!out.length) out.push('[k: string]: unknown;');
      return '{ ' + out.join(' ') + ' }';
    }
    return s.type || 'unknown';
  };
  const describe = async a => {
    const d = await ask('describe.tool', a);
    if (d.error) return d;
    return { path: d.path, name: d.name, description: d.description, annotations: d.annotations, inputTypeScript: ts(d.inputSchema, d.inputSchema, 0, []),
      outputTypeScript: `{ ok: true; data: ${d.outputSchema ? `{ structuredContent: ${ts(d.outputSchema, d.outputSchema, 0, [])}; content: unknown[] }` : 'unknown'} } | { ok: false; error: ToolError }`,
      typeScriptDefinitions: { ToolError: '{ code: string; message: string; details?: unknown }' } };
  };

  const node = path => new Proxy(function () {}, {
    get: (_, k) => typeof k === 'symbol' || (k === 'then' && path) ? undefined : node(path ? path + '.' + k : k),
    apply: (_, __, [args]) => path === 'describe.tool' ? describe(args) : ask(path, args),
    ownKeys: () => { throw new Error('tools cannot be listed: use tools.search()'); },
  });
  g.tools = node('');
  g.emit = v => { emitted.push(v === undefined ? null : v); };
  const show = x => { if (typeof x === 'string') return x; if (x instanceof Error) return `${x}\n${x.stack || ''}`; try { return JSON.stringify(x) ?? String(x); } catch { return String(x); } };
  g.console = {}; for (const k of ['log', 'info', 'warn', 'error', 'debug']) g.console[k] = (...a) => { if (logs.length < 1000) logs.push(`[${k}] ${a.map(show).join(' ')}`); };

  g.__follow = p => p.then(
    r => send(stringify({ t: 'done', result: r === undefined ? null : r, logs, emitted })),
    e => send(stringify({ t: 'fail', error: e instanceof Error ? `${e.name}: ${e.message}` : show(e), logs, emitted }))
  ).catch(e => send(stringify({ t: 'fail', error: `the result is not JSON: ${e.message}`, logs, emitted: [] })));
})(globalThis);
