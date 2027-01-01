# When something is wrong

Look at the log first: `docker logs magma`, or `journalctl --user -u magma`. The page Sources says what each source last answered.

| What you see | What to do |
|---|---|
| The page does not open from another machine | Magma listens on `127.0.0.1`. Put HTTPS in front of it: [Install](install.md#from-other-machines) |
| `can't start: settings.json or the port` | `settings.json` is not valid JSON, or something else has the port. `python3 -m json.tool settings.json` says where the mistake is |
| I lost the setup code | It is in the file `setup-code` of the folder of Magma: `docker exec magma cat /data/setup-code` |
| I lost the password | Stop Magma, delete `admin.json`, start it again |
| The agent gets 401 | Its key is wrong, or was replaced. Make a new one on the page Profiles |
| The agent finds no tool | The profile's `allow` is too short, or the source did not answer: see the page Sources |
| A source on my machine does not answer, with Docker | Inside the container, `127.0.0.1` is the container. Start it with `--add-host host.docker.internal:host-gateway` and use `host.docker.internal` |
| After a sign-in, the browser comes back to the wrong address | Put the address you use in `url`, in `settings.json`, and restart Magma |
| "Magma does not know the name" | You opened the page over plain HTTP by a name that could be a stranger's. Put that address in `url`, in `settings.json`, and restart Magma |
| Every tool of a source asks for approval | The source does not say which ones are safe, or has not answered since Magma was updated. Choose those that may go without asking on the page of the source |
| `too many calls already wait` | Answer those on the page Approvals, or let them expire: [limits](profiles.md#limits) |
| `too much is on its way` | The client has more than 64 MB of requests, code and unread answers: [limits](profiles.md#limits) |
| `an answer with too much in it`, `hold 48 MB at most` | The agent asked for more than Magma takes: it must ask for less, or make fewer calls together |
| `this tool has no argument` | The agent gave an HTTP API something that it would not get. `tools.describe.tool()` gives the arguments |
| A local server fails with the systemd service, and works by hand | The service hides your home: [Local servers](sources.md#local-servers) |
| A local server fails | Give `PATH` and `HOME` in its `env`: it gets nothing else. Try its command by hand with `env -i` |
| `has both public and private addresses` | Magma cannot tell whether the source is yours. [Say so by hand](sources.md#on-your-network-or-on-the-internet) |
| `a private address` | The source was added as one of the internet, and its name now leads to your network. If that is right, set its `network` to `"home"` |
| `gives more than 5000 tools`, `16 MB` or `too much in it` | The source lists more than Magma takes: see [the limits](sources.md#when-magma-asks-them) |
| `is forbidden to this profile` | The call is in `deny` |
| A call that waited is gone | It waits an hour, and a restart forgets it. Ask the agent again |
| A change in `settings.json` does nothing | Send SIGHUP. `port` and `url` need a restart |

Something else? Ask in the [discussions](https://github.com/qeude/magma/discussions). Do not paste `settings.json`: it holds keys.
