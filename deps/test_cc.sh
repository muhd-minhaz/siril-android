#!/usr/bin/env bash
set -e
source "$(dirname "$0")/env.sh"
echo "CC=$CC"
ls -la "$TOOLCHAIN/bin/" | grep aarch64 | head
echo 'int main(){return 0;}' > /tmp/t.c
"$CC" /tmp/t.c -o /tmp/t
"$TOOLCHAIN/bin/llvm-readelf.exe" -h /tmp/t | grep -E 'Class|Machine'
