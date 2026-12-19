"""Jukebox in its own window: the same local server, shown by pywebview."""

import errno
import os
import sys
import threading
import webbrowser

import webview

from jukebox import keychain, server

BUSY = ("<body style='font:15px system-ui;padding:24px'><p>Jukebox is already running, or port "
        "8765 is busy.</p><p>Close the other copy (its Terminal window), then open Jukebox again.</p>")


def run(port: int = 8765) -> None:
    if getattr(sys, "frozen", False):
        # A packaged Python looks for certificates where it was built; macOS keeps a set here.
        os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/cert.pem")
    data = server.data_dir()
    try:
        app = server.make_server(data, server.MUSIC, port)
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        webview.create_window("Jukebox", html=BUSY, width=480, height=220)
        webview.start()
        return
    app.open_browser = webbrowser.open
    app.use_keychain(keychain)
    threading.Thread(target=app.serve_forever, daemon=True).start()
    webview.create_window("Jukebox", f"http://127.0.0.1:{app.server_port}",
                          width=1280, height=800, min_size=(900, 600), text_select=True)
    try:
        # private_mode off, so the Spotify client ID is remembered between launches.
        webview.start(private_mode=False, storage_path=str(data / "webview"))
    finally:
        app.shutdown()
        app.server_close()


if __name__ == "__main__":
    run()
