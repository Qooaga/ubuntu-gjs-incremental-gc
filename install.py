"""Install an additional GDM option. Never start, stop or replace a desktop."""
import hashlib
import os
from pathlib import Path
import platform
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BASE = Path("usr/local/lib/ubuntu-incremental-gc")
USER = Path("etc/systemd/user")
ENTRY = Path("usr/share/wayland-sessions/ubuntu-gc.desktop")
UNITS = {
    USER / "gnome-session@ubuntu-gc.target.d/gc.conf": "target.conf",
    USER / "org.gnome.Shell@ubuntu-gc.service.d/gc.conf": "shell.conf",
    USER / "ubuntu-gc-rearm.service": "ubuntu-gc-rearm.service",
    Path("usr/share/gnome-session/sessions/ubuntu-gc.session"): "ubuntu-gc.session",
    ENTRY: "ubuntu-gc.desktop",
}
SYSTEM = ["/usr/lib/x86_64-linux-gnu/libgjs.so.0",
          "/usr/lib/x86_64-linux-gnu/libmozjs-140.so.0", "/usr/bin/gnome-shell"]


def files(uid):
    if not uid.isdecimal() or int(uid) == 0:
        raise ValueError("Use sudo from the intended desktop user")
    data = (HERE / "build/libgjs.so.0").read_bytes()
    checks = "".join(hashlib.sha256(blob).hexdigest() + "  " + name + "\n"
                     for name, blob in [("libgjs.so.0", data)] +
                     [(name, Path(name).read_bytes()) for name in SYSTEM])
    if checks != (HERE / "build/checksums").read_text():
        raise ValueError("Build or system files changed. Rebuild first.")
    result = {BASE / "libgjs.so.0": data, BASE / "checksums": checks.encode(),
              BASE / "owner": uid.encode()}
    for name in ("login", "launch", "gc"):
        result[BASE / name] = (HERE / "session" / name).read_bytes().replace(
            b"@UID@", uid.encode())
    for path, name in UNITS.items():
        result[path] = (HERE / "session" / name).read_bytes()
    return result


def install(root, uid):
    payload = files(uid)
    for path in [BASE, *payload]:
        if os.path.lexists(root / path):
            raise FileExistsError(root / path)
    created = []
    try:
        for path, blob in payload.items():
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as f:
                created.append(dest)
                f.write(blob)
                os.fchmod(f.fileno(), 0o755 if path.name in ("login", "launch", "gc") else 0o644)
    except BaseException:
        for dest in reversed(created):
            dest.unlink(missing_ok=True)
        raise


def remove(root, uid):
    if (root / BASE / "owner").read_text() != uid:
        raise ValueError("Wrong account")
    for path in reversed(UNITS):
        (root / path).unlink(missing_ok=True)
    for name in ("login", "launch", "gc", "libgjs.so.0", "checksums", "owner"):
        (root / BASE / name).unlink(missing_ok=True)
    for path in [BASE, *(p.parent for p in UNITS if p.name == "gc.conf")]:
        try:
            (root / path).rmdir()
        except OSError:
            pass


if __name__ == "__main__":
    os.umask(0o022)
    if os.getuid() != 0 or sys.argv[1:] not in (["install"], ["remove"]):
        sys.exit("Use sudo python3 -I install.py install|remove")
    user = os.environ["SUDO_UID"]
    if sys.argv[1] == "remove":
        remove(Path("/"), user)
    else:
        version = platform.freedesktop_os_release()
        gjs = subprocess.check_output(["/usr/bin/dpkg-query", "-W", "-f=${Version}", "libgjs0"], text=True)
        if (version["ID"], version["VERSION_ID"], platform.machine(), gjs) != (
                "ubuntu", "26.04", "x86_64", "1.88.0-1"):
            sys.exit("Unsupported OS or GJS package")
        for path in ["/usr/share/wayland-sessions/ubuntu.desktop",
                     "/usr/lib/systemd/user/org.gnome.Shell@.service",
                     "/lib64/ld-linux-x86-64.so.2"]:
            if not Path(path).exists():
                sys.exit("Missing " + path)
        install(Path("/"), user)
