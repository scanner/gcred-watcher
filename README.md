# gcred-watcher

You ever have the problem where you are working with some google services, and between writing things and testing things you try to do something that uses your google creds only for it to fail in various ways because your credentials have expired and it takes you a little while of staring at the error message before you realize "oh, right, my credentials expired, I need to re-auth them."

This tool is a MacOS menu bar app written in python and using "rumps" that shows how long until your Google Cloud application default credentials expire.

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
