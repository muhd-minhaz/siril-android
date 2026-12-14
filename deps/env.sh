#!/usr/bin/env bash
# Android cross-compilation environment (arm64-v8a) - no-space paths via junctions
export NDK=/c/Users/Minhaz/AppData/Local/Android/Sdk/ndk/27.2.12479018
export TOOLCHAIN=$NDK/toolchains/llvm/prebuilt/windows-x86_64
export API=29
export TARGET=aarch64-linux-android
export SYSROOT=$TOOLCHAIN/sysroot
# Use clang.exe directly (not the .cmd wrapper) to avoid slow cmd.exe spawns
export CC=$TOOLCHAIN/bin/clang.exe
export CXX=$TOOLCHAIN/bin/clang++.exe
export AR=$TOOLCHAIN/bin/llvm-ar.exe
export RANLIB=$TOOLCHAIN/bin/llvm-ranlib.exe
export STRIP=$TOOLCHAIN/bin/llvm-strip.exe
export PREFIX=/e/sirildeps/arm64-v8a
export DEPS=/e/sirildeps
export SRCDIR=$DEPS/src
export JOBS=6
export TARGETFLAGS="--target=${TARGET}${API} --sysroot=$SYSROOT"
export CFLAGS="$TARGETFLAGS -O2 -fPIC -I$PREFIX/include"
export CXXFLAGS="$TARGETFLAGS -O2 -fPIC -I$PREFIX/include"
export LDFLAGS="$TARGETFLAGS -L$PREFIX/lib"
export PKG_CONFIG_PATH=$PREFIX/lib/pkgconfig
mkdir -p "$SRCDIR" "$PREFIX"
