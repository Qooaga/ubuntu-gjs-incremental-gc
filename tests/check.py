"""Run after build.sh. No root access, no login session required."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import install as app

assert os.getuid() != 0
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    uid = str(os.getuid())
    app.install(root, uid)
    try:
        app.install(root, uid)
    except FileExistsError:
        pass
    else:
        raise AssertionError("Replaced existing installation")
    base = root / app.BASE
    for name in ("gc", "login", "launch"):
        file = base / name
        text = file.read_text().replace("/usr/local/lib/ubuntu-incremental-gc", str(base))
        text = text.replace("/usr/bin/gnome-session ", "/bin/echo ")
        file.write_text(text)
    env = dict(os.environ, HOME=tmp, XDG_RUNTIME_DIR=tmp)

    def call(name, *args):
        return subprocess.check_output([base / name, *args], env=env, text=True).strip()

    call("gc", "once")
    assert call("login") == "--session=ubuntu-gc"
    assert call("login") == "--session=ubuntu"
    assert "GNOME Shell" in call("launch", "--version")
    assert not (root / "ubuntu-gc-pending").exists()
    call("gc", "enable")
    call("gc", "off")
    assert call("login") == "--session=ubuntu"
    call("gc", "once")
    (base / "libgjs.so.0").write_bytes(b"changed")
    assert call("login") == "--session=ubuntu"
    app.remove(root, uid)
    assert not base.exists() and not any((root / p).exists() for p in app.UNITS)
print("PASS: staged install, conflict, login, fallback, checksum, removal")
