import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "Jukebox.command"


def stub(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(0o755)


@pytest.mark.parametrize("running, expected", [
    ("echo '<title>Jukebox</title>'", "open http://127.0.0.1:8765"),
    ("exit 7", "python -u -m jukebox.server"),
])
def test_launcher_shows_a_running_app_or_starts_one(tmp_path, running, expected):
    folder = tmp_path / "My Jukebox"  # a space in the path must not break it
    folder.mkdir()
    shutil.copy(SCRIPT, folder)
    stub(tmp_path / "bin/curl", running)
    stub(tmp_path / "bin/open", 'echo "open $*"')
    stub(folder / ".venv/bin/python", '[ "$1" = -c ] || echo "python $*"')
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}
    done = subprocess.run([folder / SCRIPT.name], env=env, capture_output=True, text=True, timeout=30)
    assert done.stdout.strip() == expected


def test_launcher_can_be_double_clicked():
    assert os.access(SCRIPT, os.X_OK)
