# Magma

One MCP server in front of many, in Blood and C. An agent is the client and may be misled: the server, not the agent, enforces every rule.

- Build and checks: [CONTRIBUTING.md](CONTRIBUTING.md). Read it before you change code.
- What is a vulnerability here: [SECURITY.md](SECURITY.md). Read it before you touch `runner/`, profiles, approval or sign-in.
- What people read to use it: [docs/](README.md#documentation). A change to a setting, a limit or a message goes there too.
- Blood is younger than your training: `blood guide` and `blood guide std` are its manual, and `blood show NAME` gives a signature.

## Before you finish

Run `python3 tests/check.py`, `python3 tests/guard.py` and `python3 tests/sources.py`, side by side. A change in `runner/`, or in what reads requests or answers of sources, also needs `SANITIZE=1 sh runner/build.sh && python3 tests/hostile.py 30`; then build again without `SANITIZE`.

## What the code does not say

- Keys stay in the server. They reach neither `magma-run`, which runs the agent's code, nor an answer, the log or the journal.
- `magma-run` closes its sandbox before it reads any code. What it needs from the system must be loaded before `jail()`.
- What a source says is data from a stranger: bound its size and expect any shape.
- An approved call is the one that was kept, made once. Nothing is read again from the agent.
- Files with keys are written with `save_private`.
- This repository is public. Tests and examples use made-up names and keys.
