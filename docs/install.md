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

The service closes Magma in: it sees the system, and of your home `~/magma` only. [Local servers](sources.md#local-servers) says what to do for a program that is elsewhere.

To check who built an archive: `gh attestation verify magma-*.tar.gz -R qeude/magma`.

## From other machines

Keep Magma on `127.0.0.1`, and put something that speaks HTTPS in front of it. With [Tailscale](https://tailscale.com/kb/1312/serve), for your own machines only:

```sh
tailscale serve --bg 4790
```

Then put that address in `url`, in `settings.json`, and restart Magma: sign-ins come back there.

Give the whole of Magma only to what writes `X-Forwarded-For` itself, as `tailscale serve` does. Something that passes bytes on without it should let through `/mcp` alone.

## Settings

Everything is in one folder: the volume `magma`, seen as `/data` in the container, or `~/magma/data` without Docker. Most of it is set on the web page. `settings.json` can also be written by hand:

| Field | |
|---|---|
| `port` | 4790 unless you change it |
| `url` | the address by which your browser reaches Magma, when something stands in front of it |
| `sources` | [Sources](sources.md) |
| `profiles` | [the profiles](profiles.md) |

It holds keys, and must be readable by its user only. With Docker, take it out, edit it, and put it back:

```sh
docker exec magma cat /data/settings.json > settings.json
docker exec -i magma sh -c 'cat > /data/settings.json' < settings.json && docker kill -s HUP magma
```

Then remove your copy.

## Update

```sh
docker pull ghcr.io/qeude/magma && docker rm -f magma
```

Then run the first command of the README again. The settings are in the volume and stay.

## Back up

Copy the folder of Magma: `settings.json`, `admin.json`, `known.json`, `tokens/`, `rest/` and `pages/` are what cannot be made again. They hold keys: keep the copy in a safe place.

```sh
docker run --rm -v magma:/data:ro --entrypoint tar ghcr.io/qeude/magma -C /data -cz . > magma.tar.gz
```
