#!/bin/sh
# Builds the three helpers in C. Needs libquickjs, libcurl, clang, and bun for the part that removes TypeScript's types.
set -eu
cd "$(dirname "$0")"; B=../build/runner; mkdir -p $B
[ -d node_modules/sucrase ] || bun add --silent sucrase@3
bun build strip.js --minify --format=iife --outfile=$B/strip.js >/dev/null
qjsc -s -s -c -N prelude -o $B/prelude.h prelude.js
qjsc -s -s -c -N strip -o $B/strip.h $B/strip.js
F="-O2 -Wall -fstack-protector-strong -D_FORTIFY_SOURCE=3 -fPIE -pie -Wl,-z,relro,-z,now -D_GNU_SOURCE"
clang $F -I$B runner.c -o ../build/magma-run /usr/lib/*/quickjs/libquickjs.a -lm
clang $F fetch.c -o ../build/magma-fetch -lcurl
clang $F wait.c -o ../build/magma-wait
strip ../build/magma-run ../build/magma-fetch ../build/magma-wait
