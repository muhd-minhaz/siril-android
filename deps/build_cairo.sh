#!/usr/bin/env bash
set -e
source "$(dirname "$0")/env.sh"
cd "$SRCDIR"

fetch() {
  if [ ! -f "$2" ] || [ $(stat -c%s "$2") -lt 1000 ]; then rm -f "$2"; curl -L -o "$2" "$1"; fi
}

# pixman
fetch "https://github.com/freedesktop/pixman/archive/refs/tags/pixman-0.44.2.tar.gz" "pixman-0.44.2.tar.gz"
rm -rf pixman-pixman-0.44.2 pixman-build
tar xf pixman-0.44.2.tar.gz
meson setup pixman-build pixman-pixman-0.44.2 \
  --cross-file /e/sirildeps/android-arm64.meson.ini \
  --native-file /e/sirildeps/native-meson.ini \
  --prefix "$PREFIX" --buildtype release \
  -Dtests=disabled -Ddemos=disabled -Dgtk=disabled -Dlibpng=disabled
meson compile -C pixman-build
meson install -C pixman-build

# cairo (minimal, pixman only)
fetch "https://github.com/freedesktop/cairo/archive/refs/tags/1.18.2.tar.gz" "cairo-1.18.2.tar.gz"
rm -rf cairo-1.18.2 cairo-build
tar xf cairo-1.18.2.tar.gz
meson setup cairo-build cairo-1.18.2 \
  --cross-file /e/sirildeps/android-arm64.meson.ini \
  --native-file /e/sirildeps/native-meson.ini \
  --prefix "$PREFIX" --buildtype release \
  -Dtests=disabled -Dgtk_doc=false \
  -Dxlib=disabled -Dxcb=disabled -Dquartz=disabled -Ddrm=disabled \
  -Degl=disabled -Dglx=disabled -Dglesv2=disabled -Dvulkan=disabled \
  -Dfreetype=disabled -Dfontconfig=disabled -Dpng=disabled -Dzlib=disabled \
  -Dspectre=disabled -Dsymbol-lookup=disabled -Dglib=disabled \
  -Dpdf=disabled -Dps=disabled -Dsvg=disabled -Dinterpreter=disabled -Dscript=disabled
meson compile -C cairo-build
meson install -C cairo-build
echo "cairo done"
