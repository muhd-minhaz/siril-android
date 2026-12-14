#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
READELF=$TOOLCHAIN/bin/llvm-readelf.exe
cd "$PREFIX/lib" || exit 1
for f in *.so*; do
  [ -f "$f" ] || continue
  soname=$("$READELF" -d "$f" 2>/dev/null | sed -n 's/.*SONAME.*\[\(.*\)\].*/\1/p' | head -1)
  [ -z "$soname" ] && continue
  if [ "$soname" != "$f" ] && [ ! -e "$soname" ]; then
    ln -s "$f" "$soname"
  fi
  dev=$(printf '%s' "$soname" | sed 's/\.so\..*$/.so/')
  if [ "$dev" != "$soname" ] && [ ! -e "$dev" ]; then
    ln -s "$soname" "$dev"
  fi
done
echo "symlinks fixed"
ls -la libglib-2.0.so* libgsl*.so* libcfitsio* libwcs* libfftw3f* 2>/dev/null | head -30
