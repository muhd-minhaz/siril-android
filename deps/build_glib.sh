#!/usr/bin/env bash
set -e
source "$(dirname "$0")/env.sh"
cd "$SRCDIR"
VER=2.80.5
if [ ! -f glib-$VER.tar.xz ] || [ $(stat -c%s glib-$VER.tar.xz) -lt 1000 ]; then
  rm -f glib-$VER.tar.xz
  curl -L -o glib-$VER.tar.xz "https://download.gnome.org/sources/glib/2.80/glib-$VER.tar.xz"
fi
rm -rf glib-$VER glib-build
tar xf glib-$VER.tar.xz
meson setup glib-build glib-$VER \
  --cross-file /e/sirildeps/android-arm64.meson.ini \
  --native-file /e/sirildeps/native-meson.ini \
  --prefix "$PREFIX" --buildtype release \
  -Dtests=false -Dintrospection=disabled -Ddocumentation=false \
  -Dman-pages=disabled -Dlibmount=disabled -Dselinux=disabled \
  -Dbsymbolic_functions=false
meson compile -C glib-build
meson install -C glib-build
echo "glib done"
