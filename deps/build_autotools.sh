#!/usr/bin/env bash
set -e
source "$(dirname "$0")/env.sh"
cd "$SRCDIR"

fetch() { # url file
  if [ ! -f "$2" ]; then curl -L -o "$2" "$1"; fi
}

build_configure() { # name srcdir extra-configure-args...
  local name=$1; local dir=$2; shift 2
  echo "===== $name ====="
  rm -rf "$name-build"
  mkdir -p "$name-build"
  cd "$name-build"
  "$OLDPWD/$dir/configure" --host=aarch64-linux-android --build=x86_64-pc-cygwin \
    --prefix="$PREFIX" --disable-static --enable-shared --disable-dependency-tracking \
    CC="$CC" CXX="$CXX" AR="$AR" RANLIB="$RANLIB" STRIP="$STRIP" \
    "$@"
  make -j$JOBS
  make install
  cd "$SRCDIR"
}

build_lcms2() {
  fetch "https://github.com/mm2/Little-CMS/archive/refs/tags/lcms2.16.tar.gz" "lcms2.16.tar.gz"
  rm -rf Little-CMS-lcms2.16; tar xf lcms2.16.tar.gz
  build_configure lcms2 Little-CMS-lcms2.16 --disable-utils
}

build_gsl() {
  if [ ! -f gsl-2.8.tar.gz ] || [ $(stat -c%s gsl-2.8.tar.gz) -lt 1000 ]; then rm -f gsl-2.8.tar.gz; curl -L -o gsl-2.8.tar.gz "https://ftp.gnu.org/gnu/gsl/gsl-2.8.tar.gz"; fi
  rm -rf gsl-2.8; tar xf gsl-2.8.tar.gz
  build_configure gsl gsl-2.8
}

build_fftw() {
  fetch "https://github.com/FFTW/fftw3/archive/refs/tags/fftw-3.3.10.tar.gz" "fftw-3.3.10.tar.gz"
  rm -rf fftw3-fftw-3.3.10; tar xf fftw-3.3.10.tar.gz
  build_configure fftw fftw3-fftw-3.3.10 --enable-float --enable-threads --disable-fortran --disable-doc
}

build_cfitsio() {
  fetch "https://github.com/HEASARC/cfitsio/archive/refs/tags/cfitsio-4.4.1.tar.gz" "cfitsio-4.4.1.tar.gz"
  rm -rf cfitsio-cfitsio-4.4.1; tar xf cfitsio-4.4.1.tar.gz
  build_configure cfitsio cfitsio-cfitsio-4.4.1 --disable-fortran --disable-utilities
}

build_wcslib() {
  fetch "https://github.com/astropy/wcslib/archive/refs/tags/wcslib-7.12.tar.gz" "wcslib-7.12.tar.gz"
  rm -rf wcslib-wcslib-7.12; tar xf wcslib-7.12.tar.gz
  build_configure wcslib wcslib-wcslib-7.12 --without-fortran --with-cfitsiolib="$PREFIX/lib" --with-cfitsioinc="$PREFIX/include" --disable-fortran
}

build_libiconv() {
  fetch "https://ftp.gnu.org/pub/gnu/libiconv/libiconv-1.17.tar.gz" "libiconv-1.17.tar.gz"
  rm -rf libiconv-1.17; tar xf libiconv-1.17.tar.gz
  build_configure libiconv libiconv-1.17
}

build_libffi() {
  fetch "https://github.com/libffi/libffi/releases/download/v3.4.6/libffi-3.4.6.tar.gz" "libffi-3.4.6.tar.gz"
  rm -rf libffi-3.4.6; tar xf libffi-3.4.6.tar.gz
  build_configure libffi libffi-3.4.6
}

# Run requested steps
for step in "$@"; do $step; done
