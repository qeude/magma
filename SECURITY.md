# Security

Tell a vulnerability in private: [open an advisory](https://github.com/qeude/magma/security/advisories/new). Please do not open an issue for it.

Say what an attacker needs, what they get, and how to see it. You get an answer within a week. Magma is kept by one person in their free time: there is no bounty, and the fix is published with your name if you wish.

Only the last release is fixed.

## What Magma expects

- It speaks plain HTTP on 127.0.0.1. Put HTTPS in front of it, and do not open it to the internet.
- The folder of Magma holds the keys of every source. Only the user that runs Magma should read it: an agent that can read that folder can get past everything below.
- The code of an agent runs in a process that can only read, write and use memory. It never sees a key.
- A source of the internet cannot lead Magma to your own network. [Where a source is](docs/sources.md#on-your-network-or-on-the-internet) is kept when it is added.
- An agent reaches only the tools that its profile allows, and a call that needs approval is not made without one. The page shows such a call as it will be sent.
- One client cannot stop the others, nor the web page.

Something that breaks one of these, or stops the server from an agent or a source, is a vulnerability.
