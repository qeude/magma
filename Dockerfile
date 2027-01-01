# The one way Magma is built for others: `docker build .` gives the image, `--target files -o DIR` the programs, `--target test` runs the checks.
FROM debian:12-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c AS build
ARG BLOOD=0.0.30 QUICKJS=2026-06-04
ARG BLOOD_x86_64=634709a5df3dcea0b6922ad6d48c426cfe92987f1457c4a13e678ab4915cf1ab BLOOD_aarch64=db755c912a1de54152ba1cb7bebcc0cf7266356416df4f29e650df3bae96a387 QUICKJS_SUM=b376e839b322978313d929fd20663b11ba58b75df5a46c126dd19ea2fa70ad2a
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends ca-certificates curl git clang-19 lld-19 make gcc libc6-dev libcurl4-openssl-dev python3 unzip xz-utils >/dev/null \
 && ln -s /usr/bin/clang-19 /usr/local/bin/clang && ln -s /usr/bin/ld.lld-19 /usr/local/bin/ld.lld
WORKDIR /tools
RUN m=$(uname -m); case $m in x86_64) a=x86_64 s=$BLOOD_x86_64;; *) a=arm64 s=$BLOOD_aarch64;; esac \
 && curl -fsSL -o b.tgz https://github.com/anomalyco/blood/releases/download/v$BLOOD/blood-$BLOOD-linux-$a.tar.gz && echo "$s  b.tgz" | sha256sum -c && mkdir blood && tar xzf b.tgz -C blood && rm b.tgz
RUN curl -fsSL -o q.txz https://bellard.org/quickjs/quickjs-$QUICKJS.tar.xz && echo "$QUICKJS_SUM  q.txz" | sha256sum -c && tar xJf q.txz && mv quickjs-$QUICKJS quickjs && make -C quickjs -j4 libquickjs.a qjsc >/dev/null
COPY --from=oven/bun:1.5.0-slim@sha256:87bb0c95059d336a4f0eeb75385e4035a6027e7323ac0d91587c2fa83e44123d /usr/local/bin/bun /usr/local/bin/bun
ENV PATH=/tools/blood:/tools/quickjs:$PATH QUICKJS=/tools
WORKDIR /magma
COPY . .
RUN sh runner/build.sh && BLOOD_CPU=generic blood build -o build/magma

# Side by side: what an agent can and cannot do, and what nobody honest would send.
FROM build AS check
RUN python3 tests/check.py && python3 tests/guard.py && python3 tests/sources.py && touch /passed
FROM build AS hostile
ARG SECONDS=30 SEED=1
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends libclang-rt-19-dev >/dev/null && SANITIZE=1 sh runner/build.sh && python3 tests/hostile.py "$SECONDS" "$SEED" && touch /passed
FROM scratch AS test
COPY --from=check /passed /check
COPY --from=hostile /passed /hostile

FROM scratch AS files
COPY --from=build /magma/build/magma /magma/build/magma-run /magma/build/magma-wait /magma/build/magma-fetch /magma/LICENSE /

# Node, because most local MCP servers need it.
FROM node:26-bookworm-slim@sha256:91800df00693b328158b9ed5ed77eb28d63afdba500fed37789eed57dc17e214
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends ca-certificates libcurl4 >/dev/null && rm -rf /var/lib/apt/lists/* && install -d -o node -g node -m 700 /data
COPY --from=files / /opt/magma/
USER node
VOLUME /data
EXPOSE 4790
# Inside a container it must listen to all: what is open outside is for `docker run -p` to say.
CMD ["/opt/magma/magma", "serve", "/data", "/opt/magma", "0.0.0.0"]
