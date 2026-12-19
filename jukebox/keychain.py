"""Keeps the Spotify sign-in and YouTube API key in the macOS Keychain, through Apple's `security` tool."""

import re
import subprocess

SERVICE = "Jukebox"
_SAFE = re.compile(r"[A-Za-z0-9_.\-]+")


def _security(*args: str, stdin: str | None = None) -> str | None:
    try:
        done = subprocess.run(["/usr/bin/security", *args], input=stdin, capture_output=True,
                              text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None  # no Keychain: the app just asks to sign in each time
    return done.stdout.strip() if done.returncode == 0 else None


# shortcut: any program running as you can read the item through `security` without asking;
# use the Security framework from a signed app if that matters.
def load() -> tuple[str, str] | None:
    saved = _security("find-generic-password", "-s", SERVICE, "-a", "spotify", "-w")
    client_id, colon, token = (saved or "").partition(":")
    return (client_id, token) if colon and client_id and token else None


def save(client_id: str, token: str) -> None:
    if not (_SAFE.fullmatch(client_id) and _SAFE.fullmatch(token)):
        print("Keychain: Spotify sign-in not saved, it has unexpected characters")
        return  # it goes into a command below
    # Sent on stdin, so the token never shows in the process list.
    if _security("-i", stdin=f"add-generic-password -U -s {SERVICE} -a spotify -w {client_id}:{token}\n") is None:
        print("Keychain: Spotify sign-in not saved")


def delete() -> None:
    _security("delete-generic-password", "-s", SERVICE, "-a", "spotify")


def load_key() -> str | None:
    return _security("find-generic-password", "-s", SERVICE, "-a", "youtube", "-w") or None


def save_key(key: str) -> None:
    if not _SAFE.fullmatch(key):
        print("Keychain: YouTube key not saved, it has unexpected characters")
    elif _security("-i", stdin=f"add-generic-password -U -s {SERVICE} -a youtube -w {key}\n") is None:
        print("Keychain: YouTube key not saved")


def delete_key() -> None:
    _security("delete-generic-password", "-s", SERVICE, "-a", "youtube")
