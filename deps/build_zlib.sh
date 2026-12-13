#!/usr/bin/env bash
set -e
source "$(dirname "$0")/env.sh"
cd "$SRCDIR"
if [ ! -f zlib-1.3.1.tar.gz ] || ! tar tzf zlib-1.3.1.tar.gz >/dev/null 2>&1; then rm -f zlib-1.3.1.tar.gz; curl -L -o zlib-1.3.1.tar.gz https://github.com/madler/zlib/releases/download/v1.3.1/zlib-1.3.1.tar.gz; fi
rm -rf zlib-1.3.1 zlib-build
tar xf zlib-1.3.1.tar.gz
cmake -S zlib-1.3.1 -B zlib-build -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-29 \
  -DCMAKE_INSTALL_PREFIX="$PREFIX" -DCMAKE_BUILD_TYPE=Release \
  -DBUILD_SHARED_LIBS=ON
cmake --build zlib-build
cmake --install zlib-build
echo "zlib done"
