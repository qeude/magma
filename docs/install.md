# Install

The README starts Magma with Docker. This page has the rest.

## Without Docker

Each [release](https://github.com/qeude/magma/releases) has an archive for `amd64` and `arm64`, for Debian 12 and later, or Ubuntu 24.04 and later. Magma also needs libcurl (`libcurl4`, or `libcurl4t64` on recent systems).

```sh
mkdir -p ~/magma/bin && tar xzf magma-*-linux-*.tar.gz -C ~/magma/bin --strip-components 1
mkdir -p ~/.config/systemd/user && cp ~/magma/bin/deploy/magma.service ~/.config/systemd/user/
systemctl --user enable --now magma && loginctl enable-linger
cat ~/magma/data/setup-code
```

Then open `http://127.0.0.1:4790/`.

To check who built an archive: `gh attestation verify magma-*.tar.gz -R qeude/magma`.

## From other machines

Keep Magma on `127.0.0.1`, and put something that speaks HTTPS in front of it. With [Tailscale](https://tailscale.com/kb/1312/serve), for your own machines only:

```sh
tailscale serve --bg 4790
```

Then put that address in `url`, in `settings.json`, and restart Magma: sign-ins come back there.

## Local MCP servers

A local server is a program that Magma runs. It is added in `settings.json` only, and not on the page:

```json
{ "name": "files", "connection": "me", "command": ["npx", "-y", "@modelcontextprotocol/server-filesystem", "/data/files"], "env": ["PATH=/usr/local/bin:/usr/bin:/bin", "HOME=/tmp"] }
```

This one needs its folder first: `docker exec magma mkdir -p /data/files`. It sees only the environment you give it. The Docker image has Node. After a change, `docker kill -s HUP magma` makes Magma read its settings again.

## Update

```sh
docker pull ghcr.io/qeude/magma && docker rm -f magma
```

Then run the first command of the README again. The settings are in the volume and stay.

## Back up

Copy the folder of Magma: `settings.json`, `admin.json` and `tokens/` are what cannot be made again. They hold keys: keep the copy in a safe place.

```sh
docker run --rm -v magma:/data:ro --entrypoint tar ghcr.io/qeude/magma -C /data -cz . > magma.tar.gz
```
