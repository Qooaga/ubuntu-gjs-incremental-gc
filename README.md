# Ubuntu GJS Incremental GC

An experimental **second login option** for Ubuntu 26.04 on Wayland. It runs GNOME Shell with a locally built GJS that splits forced garbage collection into smaller steps. The regular **Ubuntu** login stays available.

I started investigating this after seeing a small hitch about every ten seconds in osu!lazer. A standalone SDL3 window reproduced it. During the stalls, CPU samples from the GNOME Shell main thread clustered in SpiderMonkey and GJS, including root tracing. See [GNOME Shell issue #8227](https://gitlab.gnome.org/GNOME/gnome-shell/-/issues/8227) for similar reports.

**Credit:** [d101c/gjs-frame-gc](https://github.com/d101c/gjs-frame-gc/tree/f9561fdbed1a6047ee229dee67b23f5b888861c5) developed the slicing patch, benchmark and collection test. This repo adapts the patch context to GJS 1.88.0, preserves its RSS threshold and packages an opt-in Ubuntu session with recovery controls. It fetches the original patch and test by revision and SHA-256. See also [the upstream GJS work](https://gitlab.gnome.org/GNOME/gjs/-/merge_requests/1137).

## What changed on one laptop

One five-minute run per mode, GNOME Shell 50.1, GJS 1.88.0, SpiderMonkey 140.8, balanced power profile. An isolated 960×600 virtual display ran at 120 Hz with a rotating actor, a target of 400 temporary widgets per second and 12 MB nominal JS ballast. A separate SDL3/OpenGL client submitted frames. [All aggregate measurements](benchmark.csv).

| GC budget | Longest GC step | Shell intervals ≥25 ms | Longest Shell interval | Median Shell RSS |
|---|---:|---:|---:|---:|
| Stock | 45 ms | 19 | 51.8 ms | 232 MiB |
| 1 ms | 5 ms | 1 | 36.6 ms | 237 MiB |
| **2 ms** | **4 ms** | **0** | **24.2 ms** | **237 MiB** |
| 3 ms | 5 ms | 1 | 33.5 ms | 239 MiB |
| 4 ms | 5 ms | 1 | 29.6 ms | 237 MiB |

Shell intervals came from BEFORE_REDRAW callbacks. GC steps came from JS_GC_PROFILE. The CSV counts warnings from the benchmark extension accessing disposed widgets at teardown separately. There were no such errors during the timed workload.

On the same 118-second map, Wayland submission gaps over 25 ms fell from 10 to 0. A short SDL3 retest after 42 hours still showed no periodic stalls. These are observations from one machine. Session age and background load varied. Submission times do not measure display latency. The 2 ms budget is a target, and a long GC step is still possible. Sliced collections skip compaction, so watch memory over time.

## Before trying it

- Target: Ubuntu **26.04 amd64**, GDM, Wayland, GNOME Shell 50.1, **libgjs0 1.88.0-1**, systemd user services. Other versions are untested. The installer checks the OS, architecture, GJS package and key paths.
- A compositor crash can end your session and lose unsaved work. Save work and make sure you can sign in on a TTY (Ctrl+Alt+F3) before testing. Avoid automatic login.
- The reported runs used the original local integration. The portable installer here was tested in a staging directory. A full login with this exact installer on another machine remains unverified.
- Inspect the scripts and downloaded source before granting root access. Use a private checkout you control. Checksums detect changes, they cannot establish trust in a modified checkout.
- The installer adds a system-wide GDM entry for one designated user. Other users fall back to Ubuntu. It refuses to overwrite an existing integration. No system libraries, Ubuntu session files or global loader settings are replaced.

## Build and test as your desktop user

Install build dependencies from Ubuntu first. These commands assume GNOME Shell and GJS are already installed.

```sh
sudo apt install build-essential meson ninja-build pkg-config curl patch xz-utils \
  libmozjs-140-dev libglib2.0-dev libgio-2.0-dev-bin libgirepository-2.0-dev \
  libffi-dev libcairo2-dev libsysprof-capture-4-dev libreadline-dev
./build.sh
python3 tests/check.py
```

The build requires a fresh build directory. It only compiles libgjs, uses Ubuntu's GjsPrivate typelib, checks exported symbol names and runs the upstream WeakRef smoke test. Inspect build/adapted.patch. No binary is distributed here.

## Install and try one login

```sh
sudo python3 -I install.py install
systemctl --user daemon-reload
/usr/local/lib/ubuntu-incremental-gc/gc once
```

Log out, select your account and use the gear menu to choose **Ubuntu Incremental GC**. After logging in:

```sh
/usr/local/lib/ubuntu-incremental-gc/gc status
```

Look for /usr/local/lib/ubuntu-incremental-gc/libgjs.so.0 in the running process. The once flag should already be gone. The custom launcher uses the dynamic loader's --preload for Shell only. It sets GJS_GC_SLICE_MS=2. If a checked library or GNOME Shell changes, the next login falls back to stock. Rebuild and revalidate before trying again.

## Optional recurring use

Run only after a successful trial:

```sh
systemctl --user enable ubuntu-gc-rearm.service
/usr/local/lib/ubuntu-incremental-gc/gc enable
```

The service checks the running Shell's mapped library and budget after startup, then arms the next selected experimental login. A failed startup consumes the one-shot flag. A crash later in the session can happen after rearming. You can always select **Ubuntu** directly.

## Recovery and removal

From your account, including a TTY, cancel the next experimental login without sudo:

```sh
/usr/local/lib/ubuntu-incremental-gc/gc off
```

Choose **Ubuntu** at the next login. Once back in the regular desktop, from this checkout:

```sh
systemctl --user disable ubuntu-gc-rearm.service
sudo python3 -I install.py remove
systemctl --user daemon-reload
```

The removal command targets the additional GDM entry, GNOME session definition, two user-unit drop-ins, rearm service and dedicated library directory. It does not remove build dependencies or your checkout. The empty state directory and lock file may remain under ~/.local/state/ubuntu-gc.
