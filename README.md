# gcred-watcher

You ever have the problem where you are working with some google services, and between writing things and testing things you try to do something that uses your google creds only for it to fail in various ways because your credentials have expired and it takes you a little while of staring at the error message before you realize "oh, right, my credentials expired, I need to re-auth them."

This tool is a MacOS menu bar app written in python and using "rumps" that shows how long until your Google Cloud application default credentials expire.

It runs on macOS only.

## How it works

gcred-watcher reads the token expiry timestamp directly from gcloud's local `access_tokens.db` SQLite database (`~/.config/gcloud/access_tokens.db`). It looks up the active account from your gcloud configuration and checks the corresponding token's expiry every 30 seconds. This is entirely passive — it never refreshes, extends, or modifies your credentials in any way.

The app runs in your macOS menu bar via `rumps`. It shows a colored icon and countdown so you can tell at a glance whether your credentials are healthy, expiring soon, or already expired.

## Status indicators

| Icon | Meaning |
|------|---------|
| 🔵   | More than 30 minutes remaining |
| 🟢   | 10–30 minutes remaining |
| 🟠   | Less than 10 minutes remaining |
| ❌   | Credentials expired |
| ❓   | Unable to read credentials |

## Running

Requires [uv](https://docs.astral.sh/uv/):

```bash
uv run --script gcred_watcher.py
```

Or make it executable and run directly:

```bash
chmod +x gcred_watcher.py
./gcred_watcher.py
```

Dependencies are declared inline in the script and managed automatically by `uv`.

From the repository root, `make run` does the same.

## Starting at login

`make install` sets the app up as a per-user LaunchAgent. It starts the
app now and again at every login. Run it from the repository root:

```bash
make install
```

| Command | What it produces | Where |
|---------|------------------|-------|
| `make install` | A copy of `gcred_watcher.py`, which is what the agent runs | `~/.local/share/gcred-watcher/gcred_watcher.py` |
| | The script's Python environment (rumps and pyobjc), built now so a login doesn't need the network | uv's cache: `$(uv cache dir)/environments-v2/gcred-watcher-<hash>/` |
| | The LaunchAgent, loaded with `launchctl bootstrap` | `~/Library/LaunchAgents/com.apricot.gcred-watcher.plist` |
| | The app's log, once the agent starts | `~/Library/Logs/gcred-watcher.log` |
| `make uninstall` | Stops the app and removes the LaunchAgent and the copy. It leaves the log and uv's cached environment. | |
| `make status` | Installs nothing. Shows whether the agent is loaded, its pid and its last exit code. | |
| `make run` | Installs nothing. Runs the app from the working tree. | |

The agent runs a copy of the script, so changes in the working tree take
effect only after `make install` runs again. That stops the running app,
copies the script again and restarts it.

The plist names uv by the absolute path `make install` found on your
`PATH`, because launchd's `PATH` does not include it. Run `make install`
again if uv moves. If `uv cache clean` deletes the script's environment,
the next start needs the network to rebuild it. launchd retries every 15
seconds until it can.

macOS shows a "Background Items Added" notification the first time.
Choosing **Quit** from the menu stops the app until the next login or the
next `make install`. If the app crashes, launchd restarts it.

If you also start the app by hand, you get a second icon. Stop the one
you started before running `make install`.

## Menu bar

Click the icon to see:
- Expiry time (local)
- Time remaining
- Current status

## Re-authenticating

This app only monitors credentials — it does not refresh them. When they expire, re-authenticate in your terminal:

```bash
gcloud auth login --update-adc
```
