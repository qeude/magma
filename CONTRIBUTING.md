# Contributing

Thank you. For a large change, open an [issue](https://github.com/qeude/magma/issues) first, so that nobody works for nothing.

## Build

With Docker alone, as the releases are made: `docker build --target files -o build .`

On your machine you need Linux, [Blood](https://blood-lang.org) 0.0.30, clang, libquickjs, libcurl, python3, git and bun:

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
| `python3 tests/hostile.py 30` | what no honest agent or source would send. After `SANITIZE=1 sh runner/build.sh` it also watches the memory |
| `docker build --target test .` | both, as GitHub does |

The README says what each folder holds.

## Pull requests

- One subject each. The title says what changes for the person who uses Magma: it becomes a line of the release notes.
- A fix comes with a line in `tests/check.py` that failed before.
- No key, no private address and no name of a real machine or person.

Your contribution is under the licence of the project, MIT.

## Publish a version

For the maintainer: Actions, release, Run workflow. Or `gh workflow run release -f bump=minor`. It builds the tip of `main`, if its checks passed. After the very first one, make the image public in the settings of its package: GitHub starts it private.
