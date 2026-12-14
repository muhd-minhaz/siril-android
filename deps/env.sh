#!/usr/bin/env bash
# Android cross-compilation environment (arm64-v8a).
#
# Nothing here is machine specific: the dependency root defaults to this
# directory (override with SIRIL_DEPS_ROOT) and the NDK is found through the
# Android SDK environment (ANDROID_HOME / ANDROID_NDK_HOME).
#
#   source deps/env.sh
#   bash deps/build_glib.sh
#
# Written for Git Bash on Windows; on Linux/macOS only the NDK prebuilt
# directory name differs and is detected below.

_win_to_unix() {
  if command -v cygpath >/dev/null 2>&1; then
    cygpath -u "$1"
  else
    printf '%s' "$1"
  fi
}

_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# SIRIL_DEPS_ROOT may point outside the checkout; create it if needed so the
# absolute path resolution below never fails.
if [ -n "${SIRIL_DEPS_ROOT:-}" ]; then
  mkdir -p "$SIRIL_DEPS_ROOT" 2>/dev/null || true
  DEPS="$(cd "$SIRIL_DEPS_ROOT" 2>/dev/null && pwd)"
  export DEPS="${DEPS:-$SIRIL_DEPS_ROOT}"
else
  export DEPS="$_here"
fi
export PREFIX="$DEPS/arm64-v8a"
export SRCDIR="$DEPS/src"

_sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-${LOCALAPPDATA:-$HOME}/Android/Sdk}}"
_sdk="$(_win_to_unix "$_sdk")"
export NDK="$(_win_to_unix "${ANDROID_NDK_HOME:-$_sdk/ndk/27.2.12479018}")"

if [ -z "$TOOLCHAIN" ]; then
  TOOLCHAIN="$NDK/toolchains/llvm/prebuilt/windows-x86_64"
  if [ ! -d "$TOOLCHAIN" ]; then
    TOOLCHAIN="$(ls -d "$NDK"/toolchains/llvm/prebuilt/*/ 2>/dev/null | head -n 1)"
  fi
  export TOOLCHAIN="${TOOLCHAIN%/}"
fi

if [ ! -d "$TOOLCHAIN" ]; then
  echo "env.sh: NDK toolchain not found (looked under $NDK)." >&2
  echo "  Set ANDROID_HOME or ANDROID_NDK_HOME to your SDK/NDK." >&2
fi

# Use clang directly (not the .cmd wrapper) to avoid slow cmd.exe spawns.
_exe=""
[ -f "$TOOLCHAIN/bin/clang.exe" ] && _exe=".exe"

export API=29
export TARGET=aarch64-linux-android
export SYSROOT=$TOOLCHAIN/sysroot
export CC=$TOOLCHAIN/bin/clang$_exe
export CXX=$TOOLCHAIN/bin/clang++$_exe
export AR=$TOOLCHAIN/bin/llvm-ar$_exe
export RANLIB=$TOOLCHAIN/bin/llvm-ranlib$_exe
export STRIP=$TOOLCHAIN/bin/llvm-strip$_exe
export JOBS="${JOBS:-6}"
export TARGETFLAGS="--target=${TARGET}${API} --sysroot=$SYSROOT"
export CFLAGS="$TARGETFLAGS -O2 -fPIC -I$PREFIX/include"
export CXXFLAGS="$TARGETFLAGS -O2 -fPIC -I$PREFIX/include"
export LDFLAGS="$TARGETFLAGS -L$PREFIX/lib"
export PKG_CONFIG_PATH=$PREFIX/lib/pkgconfig
mkdir -p "$SRCDIR" "$PREFIX"
