# Game stutter every 10 seconds on Ubuntu 26.04 (GNOME Wayland)

I noticed it playing **osu!lazer**. With the frame limiter set to 480 FPS, the cursor would hitch mid-jump every ten seconds or so. Changing the frame limiter and switching OpenGL renderers made no difference. I could reproduce the same microstutter in a tiny SDL3 window with the game closed.

On my laptop, GNOME Shell was spending 30–40 ms at a time collecting JavaScript garbage. At 120 Hz, a frame lasts 8.3 ms. [Other GNOME users have reported the same pattern](https://gitlab.gnome.org/GNOME/gnome-shell/-/issues/8227).

This repo adds **Ubuntu Incremental GC** to the login screen. It gives the collector a 2 ms budget per step so GNOME can draw frames between steps. You can still pick **Ubuntu** to use the stock desktop.

## How I tracked it down

On a 118-second map I counted ten gaps longer than 25 ms between Wayland surface commits. Most were almost exactly ten seconds apart. During the stalls, samples from GNOME Shell’s main thread showed GJS and SpiderMonkey, including code that traces live objects. That timing fits the [10-second timer in GJS 1.88](https://github.com/GNOME/gjs/blob/1.88.0/gjs/context.cpp#L873-L903).

With the patch, I counted **zero gaps over 25 ms** on the same map. A short SDL3 test 42 hours into the session still showed no periodic stalls. These timings measure when the client submits frames. They can't tell you when the pixels appear on screen.

If you're seeing similar frame time spikes in a Linux game, check the spacing first. A regular hitch that also shows up outside the game is a good reason to profile the desktop before changing drivers.

## What I tested

I ran each setting once for five minutes in a separate GNOME Shell session on the same laptop. The 2 ms setting gave me the fewest long frames. The budget is a target, so individual steps can take longer.

| GC budget | Longest GC step | Shell intervals ≥25 ms | Longest Shell interval | Median Shell RSS |
|---|---:|---:|---:|---:|
| Stock | 45 ms | 19 | 51.8 ms | 232 MiB |
| 1 ms | 5 ms | 1 | 36.6 ms | 237 MiB |
| **2 ms** | **4 ms** | **0** | **24.2 ms** | **237 MiB** |
| 3 ms | 5 ms | 1 | 33.5 ms | 239 MiB |
| 4 ms | 5 ms | 1 | 29.6 ms | 237 MiB |

<details>
<summary>Benchmark setup and measurements</summary>

GNOME Shell 50.1, GJS 1.88.0, SpiderMonkey 140.8, balanced power profile. The test rotated an actor on a 960×600 virtual display at 120 Hz, kept about 12 MB of JavaScript objects alive and created and destroyed up to 400 widgets per second. A separate SDL3/OpenGL client submitted frames.

I measured Shell intervals between `BEFORE_REDRAW` callbacks and GC steps with `JS_GC_PROFILE`. The [full results](benchmark.csv) include CPU use, memory and client timings. The test extension logged warnings when it tried to access widgets during shutdown, after measurement ended.

Session age and background load varied. The patch skips compaction during sliced collections, so keep an eye on memory in long sessions.

</details>

## Before you try it

**Save your work.** A GNOME Shell crash on Wayland can end your session. Check that you can sign in from a text console with **Ctrl+Alt+F3** and turn off automatic login before testing. [Recovery instructions](#recovery-and-removal).

The installer requires **Ubuntu 26.04 on x86-64** with **`libgjs0` version `1.88.0-1`**. I used GDM, Wayland and systemd user services. Check your package with `dpkg-query -W libgjs0`.

I used a local setup for the measurements above. The installer in this repo passed a staged install and removal test. I haven't verified a full login with it on a second machine.

## Build and test

Run these commands from a fresh checkout as your usual desktop user. Review the scripts before running them, especially anything you run with `sudo`.

```sh
sudo apt install build-essential meson ninja-build pkg-config curl patch xz-utils \
  libmozjs-140-dev libglib2.0-dev libgio-2.0-dev-bin libgirepository-2.0-dev \
  libffi-dev libcairo2-dev libsysprof-capture-4-dev libreadline-dev
./build.sh
python3 tests/check.py
```

[build.sh](build.sh) downloads the GJS source, patch and test, verifies their SHA-256 hashes and builds just `libgjs`. It compares exported symbol names with Ubuntu’s library and checks that the collector frees 200 test objects. You can inspect the resulting patch in `build/adapted.patch`.

## Try one login

```sh
sudo python3 -I install.py install
systemctl --user daemon-reload
/usr/local/lib/ubuntu-incremental-gc/gc once
```

Log out, select your account and choose **Ubuntu Incremental GC** from the gear menu. Once you're back in, check which library GNOME Shell loaded.

```sh
/usr/local/lib/ubuntu-incremental-gc/gc status
```

Look for `/usr/local/lib/ubuntu-incremental-gc/libgjs.so.0`. Seeing `once: no` is normal after login. The launcher already used the flag.

The new menu entry is visible to everyone, but only the account that ran the installer through `sudo` can use the patch. The launcher loads the library into GNOME Shell alone. It leaves Ubuntu’s system libraries and original session files untouched.

## Keep using it

After a successful trial, run these commands to enable the patch for future logins through **Ubuntu Incremental GC**.

```sh
systemctl --user enable ubuntu-gc-rearm.service
/usr/local/lib/ubuntu-incremental-gc/gc enable
```

The service checks the running Shell’s library and GC budget before enabling the next login. If startup fails before that check, the next login uses stock Ubuntu. A later crash can leave the next trial enabled.

If a checked library or GNOME Shell changes after an update, the launcher falls back to stock. Check compatibility before rebuilding. The installer refuses to overwrite an existing setup.

## Recovery and removal

Choose **Ubuntu** at login to get back to the regular desktop. To cancel the next experimental login, run this from your account, including from a text console.

```sh
/usr/local/lib/ubuntu-incremental-gc/gc off
```

To uninstall, log into **Ubuntu** and run these commands from the checkout.

```sh
systemctl --user disable ubuntu-gc-rearm.service
sudo python3 -I install.py remove
systemctl --user daemon-reload
```

This removes the extra session, its service files and the custom library. Your checkout, build dependencies and the lock file under `~/.local/state/ubuntu-gc` stay in place.

## Credits

[d101c/gjs-frame-gc](https://github.com/d101c/gjs-frame-gc/tree/f9561fdbed1a6047ee229dee67b23f5b888861c5) provides the slicing patch, benchmark and collection test. This repo adapts the patch to GJS 1.88.0, keeps its original memory threshold and adds the Ubuntu login and recovery scripts. See also [the upstream GJS work](https://gitlab.gnome.org/GNOME/gjs/-/merge_requests/1137).
