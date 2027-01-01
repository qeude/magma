# Contributing

Thank you. For a large change, open an [issue](https://github.com/qeude/magma/issues) first, so that nobody works for nothing.

## Build

With Docker alone, as the releases are made: `docker build --target files -o build .`

On your machine you need Linux, [Blood](https://blood-lang.org) 0.0.30, clang, libcurl, python3, git, bun, and [QuickJS](https://bellard.org/quickjs/) in the version of the Dockerfile or a later one. Distributions often have an older one, with known security holes, and `runner/build.sh` refuses it. To build it, unpack its archive as `~/tools/quickjs`, then:

```sh
make -C ~/tools/quickjs libquickjs.a qjsc
export QUICKJS=~/tools PATH=~/tools/quickjs:$PATH
```

Then:

```sh
sh runner/build.sh
blood build -o build/magma
build/magma serve data build
```

`runner/build.sh` also writes `src/look.blood` from `web/`. Run it before `blood check`, and after a change in `runner/` or `web/`.

## Check

| Command | What it checks |
|---|---|
| `python3 tests/check.py` | what an agent can and cannot do, on pretend sources |
| `python3 tests/guard.py` | what the page shows, what an agent cannot get around, and what one client cannot take from the others |
| `python3 tests/sources.py` | what a source that lies, hangs or changes can and cannot do, and where it may lead Magma. Needs openssl and clang |
| `python3 tests/hostile.py 30` | what no honest agent or source would send. After `SANITIZE=1 sh runner/build.sh` it also watches the memory |
| `docker build --target test .` | all of them, as GitHub does |
| `docker build -t magma . && tests/image.sh magma` | the image, by the steps of the README |

## Where things are

- `src/`: the server, in Blood.
- `runner/`: `runner.c` runs one piece of code with QuickJS, `fetch.c` talks to the sources, and `wait.c` starts it at the first question. [How it works](docs/how-it-works.md) says how they fit together.
- `tests/`: `check.py` has what an agent can and cannot do, on pretend sources, `guard.py` what it could try against the user and the other clients, `sources.py` what a source can and cannot do, and `hostile.py` what nobody honest would send.
- `deploy/`: the systemd service, and the start of the Docker image.
- `docs/`: what people read to use it. A change to what they see goes there too.

## Pull requests

- One subject each. The title says what changes for the person who uses Magma: it becomes a line of the release notes. A new feature gets the label `enhancement`.
- A fix comes with a line in `tests/check.py`, `tests/guard.py` or `tests/sources.py` that failed before.
- No key, no private address and no name of a real machine or person.

Your contribution is under the licence of the project, MIT.

## Publish a version

Each night, if something that people install has changed on `main` and its checks passed, a version is published. Documentation, tests and workflows alone do not make one. The number goes up by a patch, or by a minor when a pull request has the label `enhancement`.

For the maintainer: `gh workflow run release` does it at once, and `-f bump=major` is for a change that breaks something.
