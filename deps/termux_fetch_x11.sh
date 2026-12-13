#!/usr/bin/env bash
# Download Termux x11-repo aarch64 .deb packages and extract libs/headers into our prefix.
set -e
source "$(dirname "$0")/env.sh"
IDX=/e/sirildeps/termux-x11-Packages.txt
BASE=https://packages.termux.dev/apt/termux-x11
WORK=/e/sirildeps/termux-x11
mkdir -p "$WORK" "$PREFIX/lib" "$PREFIX/include"

get_filename() {
  awk -v pkg="$1" '
    BEGIN{RS="";FS="\n"}
    {name="";fn=""}
    {for(i=1;i<=NF;i++){if($i ~ /^Package: /){name=substr($i,10)} if($i ~ /^Filename: /){fn=substr($i,11)}}}
    name==pkg{print fn; exit}
  ' "$IDX"
}

for pkg in "$@"; do
  fn=$(get_filename "$pkg")
  if [ -z "$fn" ]; then echo "!! package not found: $pkg"; continue; fi
  deb="$WORK/$(basename "$fn")"
  if [ ! -f "$deb" ]; then
    echo ">> downloading $pkg ($fn)"
    curl -sL -o "$deb" "$BASE/$fn"
  fi
  ex="$WORK/x-$pkg"
  rm -rf "$ex"; mkdir -p "$ex"
  ( cd "$ex" && ar x "$deb" 2>/dev/null )
  if [ -f "$ex/data.tar.xz" ]; then
    mkdir -p "$ex/data"
    tar xf "$ex/data.tar.xz" -C "$ex/data" \
      --wildcards './data/data/com.termux/files/usr/lib/*' \
                   './data/data/com.termux/files/usr/include/*' \
                   './data/data/com.termux/files/usr/share/glib-2.0/*' \
                   './data/data/com.termux/files/usr/share/locale/*' \
      2>/dev/null || true
    SRC="$ex/data/data/data/com.termux/files/usr"
    [ -d "$SRC" ] || SRC="$ex/data/data/com.termux/files/usr"
    if [ -d "$SRC/lib" ]; then cp -a "$SRC/lib/." "$PREFIX/lib/" 2>/dev/null || true; fi
    if [ -d "$SRC/include" ]; then cp -a "$SRC/include/." "$PREFIX/include/" 2>/dev/null || true; fi
    if [ -d "$SRC/share" ]; then mkdir -p "$PREFIX/share"; cp -a "$SRC/share/." "$PREFIX/share/" 2>/dev/null || true; fi
  fi
  echo "   done $pkg"
done
echo "termux x11 fetch complete"
