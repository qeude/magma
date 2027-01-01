// Turns the description of a Google API into DIR/rest/NAME.json. node tools/google.mjs gmail v1 > rest/gmail.json
// The source's `url` is then the address printed on the error output.
const [api, version] = process.argv.slice(2);
const d = await (await fetch(`https://www.googleapis.com/discovery/v1/apis/${api}/${version}/rest`)).json();
const shape = (s, seen = []) => {
  if (s.$ref) return seen.includes(s.$ref) || seen.length > 4 ? { type: 'object', description: s.$ref } : shape(d.schemas[s.$ref], [...seen, s.$ref]);
  const o = {}; if (s.type && s.type !== 'any') o.type = s.type; if (s.description) o.description = s.description; if (s.enum) o.enum = s.enum;
  if (s.items) o.items = shape(s.items, seen);
  if (s.properties) o.properties = Object.fromEntries(Object.entries(s.properties).map(([k, v]) => [k, shape(v, seen)]));
  if (s.additionalProperties) o.additionalProperties = shape(s.additionalProperties, seen);
  return o;
};
const tools = [];
const walk = r => {
  for (const m of Object.values(r.methods ?? {})) {
    const ps = Object.entries(m.parameters ?? {}), properties = {};
    for (const [k, p] of ps) { const one = shape({ ...p, required: undefined }); properties[k] = p.repeated ? { type: 'array', items: one } : one; }
    if (m.request) properties.body = shape(m.request);
    const required = [...ps.filter(([, p]) => p.required).map(([k]) => k), ...(m.request ? ['body'] : [])];
    tools.push({ name: m.id, description: m.description, inputSchema: { type: 'object', properties, required }, ...(m.response ? { outputSchema: shape(m.response) } : {}),
      route: { method: m.httpMethod, path: m.path, query: ps.filter(([, p]) => p.location === 'query').map(([k]) => k), body: !!m.request } });
  }
  for (const x of Object.values(r.resources ?? {})) walk(x);
};
walk(d); console.error(d.rootUrl + d.servicePath); console.log(JSON.stringify({ tools }));
