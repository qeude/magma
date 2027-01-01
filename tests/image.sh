#!/bin/bash
# The steps of the README on the Docker image: the setup code, a password, a profile, and a call to a local server that Node runs.   Usage: tests/image.sh IMAGE
set -euo pipefail; IMAGE=$1 N=magma-test-$$ DOCKER=${DOCKER:-docker} T=$(mktemp -d)
trap '$DOCKER logs $N 2>&1 | tail -20; $DOCKER rm -fv $N >/dev/null 2>&1 || true; rm -rf "$T"' EXIT
$DOCKER run -d --name $N -p 127.0.0.1::4790 "$IMAGE" >/dev/null
B=http://$($DOCKER port $N 4790/tcp | head -1)
for _ in $(seq 50); do curl -sf -o /dev/null "$B/" && break; sleep .2; done
# The smallest MCP server there is, and a source for it in settings.json.
$DOCKER exec -i $N sh -c 'cat > /data/echo.js' <<'J'
require('readline').createInterface({ input: process.stdin }).on('line', l => {
  const { id, method, params } = JSON.parse(l); if (id === undefined) return;
  const result = { initialize: { protocolVersion: '2025-06-18', capabilities: { tools: {} }, serverInfo: { name: 'echo', version: '1' } },
    'tools/list': { tools: [{ name: 'echo', description: 'Says it again', annotations: { readOnlyHint: true }, inputSchema: { type: 'object', properties: { text: { type: 'string' } } } }] },
    'tools/call': { content: [{ type: 'text', text: 'heard ' + params?.arguments?.text }] } }[method] ?? {};
  console.log(JSON.stringify({ jsonrpc: '2.0', id, result }));
});
J
page() { curl -sS -b "$T/jar" -c "$T/jar" -H "Origin: $B" "$@"; }
page -o /dev/null --data-urlencode "code=$($DOCKER exec $N cat /data/setup-code)" --data-urlencode 'password=correct horse battery' "$B/login"
KEY=$(page -L -d name=laptop "$B/profiles/add" | grep -oE '[0-9a-f]{48}' | head -1); [ -n "$KEY" ]
$DOCKER exec $N node -e 'const fs = require("fs"), f = "/data/settings.json", s = JSON.parse(fs.readFileSync(f)); s.sources.push({ name: "near", connection: "me", command: ["node", "/data/echo.js"], env: ["PATH=/usr/local/bin:/usr/bin:/bin"] }); fs.writeFileSync(f, JSON.stringify(s))'
$DOCKER kill -s HUP $N >/dev/null
ask() { curl -s -m 30 -H "Authorization: Bearer $1" -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"execute","arguments":{"code":"return await tools.near.me.echo({ text: \"you\" })"}}}' "$B/mcp"; }
for _ in $(seq 20); do ask "$KEY" > "$T/said"; grep -q 'heard you' "$T/said" && break; sleep .5; done
grep -q 'heard you' "$T/said" || { cat "$T/said"; exit 1; }
if ask wrong | grep -q 'heard you'; then echo "a wrong key is let in"; exit 1; fi
echo "the image works"
