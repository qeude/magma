#!/bin/sh
# Builds the three helpers in C. Needs libquickjs, libcurl, clang, python3, and bun for the part that removes TypeScript's types.
set -eu
cd "$(dirname "$0")"; python3 look.py; B=../build/runner; mkdir -p $B
# The code of agents runs in QuickJS, whose older versions have known holes in their memory: none older than the Dockerfile's.
want=$(sed -n 's/^ARG .*QUICKJS=\([0-9-]*\).*/\1/p' ../Dockerfile); have=$(qjsc -h 2>&1 | sed -n 's/.*version \([0-9-]*\).*/\1/p' | head -n 1)
[ -z "${QUICKJS:-}" ] || [ "$(cat "$QUICKJS/quickjs/VERSION")" = "$have" ] || { echo "build.sh: qjsc is $have, and QUICKJS has $(cat "$QUICKJS/quickjs/VERSION"): put $QUICKJS/quickjs first in PATH" >&2; exit 1; }
[ -n "$want" ] && [ "$(echo "${have:-0}" | tr -d -)" -ge "$(echo "$want" | tr -d -)" ] || { echo "build.sh: QuickJS $want or later is needed, and this is ${have:-unknown}. CONTRIBUTING.md says how to build it." >&2; exit 1; }
[ -d node_modules/yaml ] || bun install --silent --frozen-lockfile
for f in strip describe; do bun build $f.js --minify --format=iife --outfile=$B/$f.js >/dev/null; done
qjsc -s -s -c -N prelude -o $B/prelude.h prelude.js
qjsc -s -s -c -N strip -o $B/strip.h $B/strip.js
qjsc -s -s -c -N describe -o $B/describe.h $B/describe.js
# QUICKJS: a folder that holds QuickJS built from its sources, in quickjs/; without it, the system's.
if [ -n "${QUICKJS:-}" ]; then Q=$QUICKJS/quickjs; I=-I$QUICKJS; else Q=$(echo /usr/lib/*/quickjs); I=; fi
F="-O2 -Wall -fstack-protector-strong -D_FORTIFY_SOURCE=3 -fPIE -pie -Wl,-z,relro,-z,now -D_GNU_SOURCE"
clang $F $I -I$B runner.c -o ../build/magma-run $Q/libquickjs.a -lm
# SANITIZE=1: what reads the answers of the sources stops at the first wrong access to memory. For tests/hostile.py, never for use.
[ -z "${SANITIZE:-}" ] || F="$F -g -U_FORTIFY_SOURCE -fsanitize=address,undefined -fno-sanitize-recover=all"
clang $F fetch.c -o ../build/magma-fetch -lcurl
clang $F wait.c -o ../build/magma-wait
[ -n "${SANITIZE:-}" ] || strip ../build/magma-run ../build/magma-fetch ../build/magma-wait
