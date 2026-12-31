#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
(( EUID != 0 )) || { echo "Build as an ordinary user"; exit 1; }
mkdir build
cd build
rev=f9561fdbed1a6047ee229dee67b23f5b888861c5
fetch() {
    curl -fsSL --retry 2 "$1" -o "$2"
    echo "$3  $2" | sha256sum -c -
}
fetch https://archive.ubuntu.com/ubuntu/pool/main/g/gjs/gjs_1.88.0.orig.tar.xz src.tar.xz \
    30a0b9f3317e8e60b1896db2903c70e8b0cd33df953c328755803a75191dc453
fetch "https://raw.githubusercontent.com/d101c/gjs-frame-gc/$rev/patches/0001-master-sliced-full-gc.patch" upstream.patch \
    f70c5b0dbf4afbaca43bb1d021fea168b91c70db3db9f1e322078bf30d1f9941
fetch "https://raw.githubusercontent.com/d101c/gjs-frame-gc/$rev/tests/sliced-hammer.js" smoke.js \
    348207d4ce681e3eb092968686b1e977c36d031e2dcfda90603240d6c223bd63
mkdir src
tar xf src.tar.xz --strip-components=1 -C src
# Preserve the Ubuntu 1.88 RSS threshold. Only the context line differs.
sed 's/linux_rss_trigger = std::min.*/linux_rss_trigger = MIN(UINT32_MAX, rss * 1.25);/' upstream.patch > adapted.patch
(cd src && patch -p1 --fuzz=0 < ../adapted.patch)
# Build only libgjs. The matching Ubuntu package provides GjsPrivate.
sed -i '/^### Build GjsPrivate introspection/,$d' src/meson.build
meson setup out src --wrap-mode=nofallback --buildtype=release -Doptimization=2 \
    -Dskip_gtk_tests=true -Dinstalled_tests=false -Dreadline=enabled -Dunity=on
ninja -C out -j3 libgjs.so.0.0.0
cp out/libgjs.so.0.0.0 libgjs.so.0
sys=/usr/lib/x86_64-linux-gnu
symbols() { nm -D --defined-only "$1" | awk '{print $3}' | LC_ALL=C sort; }
symbols "$sys/libgjs.so.0" > original.sym
symbols libgjs.so.0 > patched.sym
diff -u original.sym patched.sym
GJS_GC_SLICE_MS=2 LD_LIBRARY_PATH="$PWD" GI_TYPELIB_PATH="$sys/gjs/girepository-1.0" gjs -m smoke.js
sha256sum libgjs.so.0 "$sys/libgjs.so.0" "$sys/libmozjs-140.so.0" /usr/bin/gnome-shell > checksums
