// Turns the description of an HTTP API (OpenAPI 3, Swagger 2, or Google's) into { url, tools, signin, skipped }. Runs in the same jail as an agent's code.
import { parse } from 'yaml';

const VERBS = ['get', 'put', 'post', 'delete', 'patch', 'head', 'options'], MOST = 24000, WHOLE = 12 << 20;
const KEPT = ['type', 'description', 'enum', 'const', 'format', 'default', 'minimum', 'maximum', 'minLength', 'maxLength', 'pattern', 'required'];
// Headers that would make another call of this one: another method, another host, or the end of the request elsewhere.
const STEERS = /^(x[-_]http[-_]method.*|x[-_]method.*|x[-_](forwarded|original|rewrite)[-_].*|x[-_]host|forwarded|host|cookie|connection|content[-_]length|transfer[-_]encoding|te|trailer|upgrade|expect|keep[-_]alive|proxy[-_].*)$/i;
const list = x => Array.isArray(x) ? x : [], own = x => x && typeof x === 'object' && !Array.isArray(x) ? x : {};
const short = s => { s = String(s ?? '').trim(); return s.length > 1000 ? s.slice(0, 1000) + '…' : s; };

const about = (a, b) => { a = short(a).replace(/\.$/, ''); b = short(b); return !a || b.startsWith(a) ? b : short(b ? `${a}. ${b}` : a); };

const maker = (find, depth) => function shape(s, seen = []) {
  s = own(s);
  if (s.$ref) return seen.includes(s.$ref) || seen.length >= depth ? { description: String(s.$ref).split('/').pop() } : shape(find(s.$ref), [...seen, s.$ref]);
  const o = {};
  for (const k of KEPT) if (s[k] !== undefined && !(k === 'type' && s[k] === 'any') && !(k === 'required' && !Array.isArray(s[k]))) o[k] = k === 'description' ? short(s[k]) : s[k];
  if (s.items) o.items = shape(s.items, seen);
  if (s.properties) o.properties = Object.fromEntries(Object.entries(own(s.properties)).map(([k, v]) => [k, shape(v, seen)]));
  if (s.additionalProperties && typeof s.additionalProperties === 'object') o.additionalProperties = shape(s.additionalProperties, seen);
  for (const k of ['allOf', 'anyOf', 'oneOf']) if (s[k]) o[k] = list(s[k]).map(x => shape(x, seen));
  return o;
};
// As deep as fits: an API that describes everything everywhere would fill an agent's context.
const fit = (find, s) => { let o; for (const depth of [5, 3, 2, 1, 0]) { o = maker(find, depth)(s); if (JSON.stringify(o).length <= MOST) break; } return o; };

// How a list or an object is written in the query: what stands between its parts, or a way of its own.
function way(p, old) {
  if (old) return { multi: '', ssv: ' ', tsv: '\t', pipes: '|' }[p.collectionFormat] ?? ',';
  if (p.content) return 'json';
  if (p.style === 'deepObject') return 'deep';
  return p.explode ?? (p.style ?? 'form') === 'form' ? 'spread' : { spaceDelimited: ' ', pipeDelimited: '|' }[p.style] ?? ',';
}

function google(d) {
  const find = r => own(d.schemas)[r], tools = []; let skipped = 0;
  const walk = r => {
    for (const m of Object.values(own(r.methods))) {
      if (!VERBS.includes(String(m.httpMethod).toLowerCase())) { skipped++; continue; }
      const ps = Object.entries(own(m.parameters)), properties = { __proto__: null };
      for (const [k, p] of ps) { const one = fit(find, { ...p, required: undefined }); properties[k] = p.repeated ? { type: 'array', items: one } : one; }
      if (m.request) properties.body = fit(find, m.request);
      tools.push({ name: m.id, description: short(m.description), inputSchema: { type: 'object', properties, required: [...ps.filter(([, p]) => p.required).map(([k]) => k), ...(m.request ? ['body'] : [])] },
        ...(m.response ? { outputSchema: fit(find, m.response) } : {}), route: { method: m.httpMethod.toUpperCase(), path: m.path, query: ps.filter(([, p]) => p.location === 'query').map(([k]) => k), body: !!m.request } });
    }
    for (const x of Object.values(own(r.resources))) walk(x);
  };
  walk(d); return { url: d.rootUrl + d.servicePath, tools, skipped };
}

function open(d, from) {
  const old = d.swagger !== undefined, origin = /^https?:\/\/[^/?#]+/.exec(from)[0];
  const find = r => { if (!String(r).startsWith('#/')) throw new Error('this description is split over several files: give the address of a whole one'); return String(r).slice(2).split('/').reduce((o, k) => own(o)[decodeURIComponent(k).replace(/~1/g, '/').replace(/~0/g, '~')] ?? (Array.isArray(o) ? o[k] : undefined), d); };
  const real = x => { for (let i = 0; i < 9 && own(x).$ref; i++) x = find(x.$ref); return own(x); };
  let url = '';
  if (old) url = (d.host ? (list(d.schemes).includes('https') || !list(d.schemes).length ? 'https' : d.schemes[0]) + '://' + d.host : origin) + (d.basePath ?? '');
  else { const s = own(list(d.servers)[0]); url = String(s.url ?? '/').replace(/\{([^}]*)\}/g, (_, k) => own(own(s.variables)[k]).default ?? ''); }
  if (!/^https?:\/\//.test(url)) url = url.startsWith('/') ? origin + url : origin + (from.slice(origin.length).replace(/[?#].*/, '').replace(/[^/]*$/, '') || '/') + url.replace(/^\.\//, '');
  url = url.replace(/\/+$/, '');
  const tools = [], names = new Set(); let skipped = 0;
  for (const [path, item0] of Object.entries(own(d.paths))) {
    if (!path.startsWith('/')) { skipped++; continue; }   // it could name another host
    const item = real(item0);
    for (const verb of VERBS) {
      const op = item[verb]; if (!op || typeof op !== 'object') continue;
      const all = new Map(); for (const p0 of [...list(item.parameters), ...list(op.parameters)]) { const p = real(p0); if (p.name) all.set(p.in + ' ' + p.name, p); }
      const ps = [...all.values()], properties = { __proto__: null }, required = [], route = { method: verb.toUpperCase(), path, query: [], body: false };
      // What Magma cannot send: a form, a file, or an address of its own.
      let body, json = true;
      if (old) {
        const b = ps.find(p => p.in === 'body'), takes = list(op.consumes ?? d.consumes); body = b && { schema: b.schema, required: b.required };
        json = !ps.some(p => p.in === 'formData') && (!b || !takes.length || takes.some(t => /json/.test(t)));
      } else if (op.requestBody) {
        const b = real(op.requestBody), types = Object.keys(own(b.content)), type = types.find(t => /^application\/([^;]*\+)?json/.test(t)) ?? types.find(t => t === '*/*');
        json = !!type; if (type) { body = { schema: b.content[type].schema, required: b.required }; if (type !== 'application/json' && type !== '*/*') route.kind = type; }
      }
      if (!json || op.servers || item.servers || ps.some(p => p.in === 'path' && ['label', 'matrix'].includes(p.style))) { skipped++; continue; }
      for (const p of ps) {
        if (!['path', 'query', 'header'].includes(p.in) || p.in === 'header' && (/^(accept|content-type|authorization)$/i.test(p.name) || STEERS.test(p.name)) || p.name in properties || p.name === 'body' && body) continue;
        properties[p.name] = fit(find, { ...own(p.schema ?? own(Object.values(own(p.content))[0]).schema ?? p), ...(p.description ? { description: p.description } : {}) });
        if (p.required || p.in === 'path') required.push(p.name);
        if (p.in === 'query') { route.query.push(p.name); const by = way(p, old); if (by) (route.ways ??= []).push({ name: p.name, by }); }
        if (p.in === 'header') (route.header ??= []).push(p.name);
      }
      if (body) { properties.body = fit(find, body.schema); route.body = true; if (body.required) required.push('body'); }
      let name = String(op.operationId ?? `${verb}_${path}`).replace(/[^A-Za-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 100) || verb;
      for (let i = 2, first = name; names.has(name); i++) name = `${first}_${i}`;
      names.add(name);
      const answers = own(op.responses), a = real(answers[Object.keys(answers).sort().find(k => /^2/.test(k)) ?? 'default']);
      const out = old ? a.schema : own(a.content)[Object.keys(own(a.content)).find(t => /json/.test(t))]?.schema;
      tools.push({ name, description: about(op.summary, op.description) || `${route.method} ${path}`, inputSchema: { type: 'object', properties, ...(required.length ? { required } : {}) }, ...(out ? { outputSchema: fit(find, out) } : {}), route });
    }
  }
  const made = { url, tools, skipped };
  for (const s0 of Object.values(own(old ? d.securityDefinitions : own(d.components).securitySchemes))) {
    const s = real(s0), f = old ? (s.flow === 'accessCode' ? s : undefined) : own(s.flows).authorizationCode;
    if (s.type === 'oauth2' && f?.authorizationUrl && f.tokenUrl) { made.signin = { authorize: String(f.authorizationUrl), token: String(f.tokenUrl), scope: Object.keys(own(f.scopes)).join(' ') }; break; }
  }
  return made;
}

globalThis.__describe = (text, from) => {
  let d; try { d = JSON.parse(text); } catch { try { d = parse(text, { logLevel: 'silent', maxAliasCount: 1000, uniqueKeys: false }); } catch { /* said below */ } }
  const made = own(d).discoveryVersion ? google(d) : d?.swagger === '2.0' || String(own(d).openapi).startsWith('3') ? open(d, from) : undefined;
  if (!made) throw new Error('this address does not give an OpenAPI description');
  if (!made.tools.length) throw new Error('this description has no operation that Magma can call');
  const all = JSON.stringify({ t: 'done', ...made });
  if (all.length > WHOLE) throw new Error('this description makes more than 12 MB of tools');
  return all;
};
