#!/bin/sh
# Runs code on a server: tools/ask.sh 'return 1'. URL and KEY say which one.
set -eu
python3 -c 'import json,sys; print(json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"execute","arguments":{"code":sys.argv[1]}}}))' "$1" |
  curl -s -w '\n%{http_code} %{time_total}s\n' -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' --data-binary @- "$URL"
