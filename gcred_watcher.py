#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "rumps",
# ]
# ///
"""
MacOS menu bar app that passively monitors Google Cloud credential expiry.

Reads the token expiry timestamp from gcloud's local access_tokens.db and
displays a color-coded countdown in the menu bar. Polls every 30 seconds.
This tool is strictly read-only — it never refreshes or extends credentials.
"""

import configparser
import sqlite3
import threading
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path

import rumps

GCLOUD_DIR = Path.home() / ".config" / "gcloud"

CHECK_INTERVAL = 30  # seconds between credential checks

# Thresholds (in minutes) for transitioning between states
THRESHOLD_GREEN = 30
THRESHOLD_ORANGE = 10


class CredState(StrEnum):
    """Maps credential health to menu bar icons.

    Since macOS menu bar items don't support colored text natively, we use
    colored emoji as visual indicators instead.
    """

    UNKNOWN = "❓"
    OK = "🔵"
    EXPIRING_SOON = "🟢"
    EXPIRING_VERY_SOON = "🟠"
    EXPIRED = "❌"

    @classmethod
    def from_minutes(cls, minutes_remaining: float | None) -> "CredState":
        """Determine credential state from minutes until expiry.

        Args:
            minutes_remaining: Minutes until token expires, or None if unknown.

        Returns:
            The CredState corresponding to the time remaining.
        """
        if minutes_remaining is None:
            return cls.UNKNOWN
        if minutes_remaining <= 0:
            return cls.EXPIRED
        if minutes_remaining <= THRESHOLD_ORANGE:
            return cls.EXPIRING_VERY_SOON
        if minutes_remaining <= THRESHOLD_GREEN:
            return cls.EXPIRING_SOON
        return cls.OK


def _format_delta(minutes_remaining: float) -> str:
    """Format minutes remaining as a compact string (e.g. '2h31m', '8m').

    Args:
        minutes_remaining: Minutes until token expires. Values <= 0 return
            "EXPIRED".

    Returns:
        Compact human-readable duration string for the menu bar.
    """
    if minutes_remaining <= 0:
        return "GCS Creds Expired"
    hours, mins = divmod(int(minutes_remaining), 60)
    if hours > 0:
        return f"GCS creds expire in {hours}h{mins:02d}m"
    return f"GCS creds expire in {mins}m"


def _get_active_account() -> str | None:
    """Read the active gcloud account from the default configuration."""
    try:
        named_config = (GCLOUD_DIR / "active_config").read_text().strip() or "default"
    except FileNotFoundError:
        named_config = "default"
    config = configparser.ConfigParser()
    config.read(GCLOUD_DIR / "configurations" / f"config_{named_config}")
    return config.get("core", "account", fallback=None)


def _check_credentials() -> tuple[datetime | None, float | None, str | None]:
    """Read token expiry from gcloud's access_tokens.db.

    Returns a tuple of (expiry_datetime, minutes_remaining, error_string).
    On success, error_string is None. On failure, the first two are None.

    This is intentionally read-only. We could use google-auth to load the
    ADC refresh token and call creds.refresh() to obtain a fresh access
    token, but we deliberately do NOT do that. This tool is a passive
    observer — it should never extend or modify a user's authentication
    session. Reasons:
      - Silently refreshing tokens undermines session length policies that
        an org may enforce for security reasons.
      - A refresh may require a second factor (e.g. reauth or device
        policy check) that this tool cannot satisfy.
      - The user should be in control of when their credentials are
        renewed, via `gcloud auth login --update-adc`.

    If a future version adds auto-refresh, it must be opt-in and clearly
    disclosed to the user.
    """
    try:
        account = _get_active_account()
        if not account:
            return None, None, "No active gcloud account configured"

        db_path = GCLOUD_DIR / "access_tokens.db"
        if not db_path.exists():
            return None, None, "access_tokens.db not found"

        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            row = conn.execute(
                "SELECT token_expiry FROM access_tokens WHERE account_id = ?",
                (account,),
            ).fetchone()
        finally:
            conn.close()

        if not row or not row[0]:
            return None, None, f"No token found for {account}"

        expiry = datetime.fromisoformat(row[0]).replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        remaining = (expiry - now).total_seconds() / 60.0
        return expiry, remaining, None
    except Exception as e:
        return None, None, str(e)


_STATUS_MESSAGES: dict[CredState, str] = {
    CredState.EXPIRED: "⚠ Credentials expired — re-auth needed",
    CredState.EXPIRING_VERY_SOON: "⚠ Expiring very soon",
    CredState.EXPIRING_SOON: "Expiring soon",
    CredState.OK: "Credentials OK",
}


class GCredWatcherApp(rumps.App):
    """Menu bar app displaying a color-coded countdown to credential expiry.

    On launch and every CHECK_INTERVAL seconds, reads the token expiry from
    gcloud's local SQLite database and updates the menu bar title and dropdown
    menu items. Credential checks run in background threads to keep the UI
    responsive.
    """

    def __init__(self) -> None:
        super().__init__(f"{CredState.UNKNOWN} GCred", quit_button=None)

        self.expiry_item = rumps.MenuItem("Expires: checking...")
        self.remaining_item = rumps.MenuItem("Remaining: checking...")
        self.status_item = rumps.MenuItem("Status: checking...")
        self.quit_item = rumps.MenuItem("Quit", callback=rumps.quit_application)

        self.menu = [
            self.expiry_item,
            self.remaining_item,
            self.status_item,
            rumps.separator,
            self.quit_item,
        ]

        # Initial check in background so the app starts immediately
        threading.Thread(target=self._refresh_status, daemon=True).start()

    @rumps.timer(CHECK_INTERVAL)
    def _tick(self, _sender: rumps.Timer) -> None:
        """Periodic timer callback that triggers a background status refresh.

        Args:
            _sender: The rumps Timer that fired. Unused.
        """
        threading.Thread(target=self._refresh_status, daemon=True).start()

    def _refresh_status(self) -> None:
        """Poll credential expiry and update all menu bar UI elements."""
        expiry, remaining, error = _check_credentials()

        if error:
            self.title = f"{CredState.UNKNOWN} GCred: ?"
            self.expiry_item.title = f"Error: {error[:60]}"
            self.remaining_item.title = "Remaining: unknown"
            self.status_item.title = "Could not read credentials"
            return

        state = CredState.from_minutes(remaining)
        delta_str = _format_delta(remaining)
        local_expiry = expiry.astimezone().strftime("%H:%M:%S")

        self.title = f"{state} {delta_str}"
        self.expiry_item.title = f"Expires at: {local_expiry}"
        self.remaining_item.title = f"Remaining: {delta_str}"
        self.status_item.title = _STATUS_MESSAGES[state]


if __name__ == "__main__":
    GCredWatcherApp().run()
