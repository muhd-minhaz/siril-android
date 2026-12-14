$ErrorActionPreference = "Stop"
$ndk = "C:\Users\Minhaz\AppData\Local\Android\Sdk\ndk\27.2.12479018"
$cmake = "C:\Users\Minhaz\AppData\Local\Android\Sdk\cmake\3.22.1\bin\cmake.exe"
$ninja = "C:\Users\Minhaz\AppData\Local\Android\Sdk\cmake\3.22.1\bin\ninja.exe"
$src = "E:\Siril Android Port\deps\src"
$prefix = "E:\Siril Android Port\deps\arm64-v8a"
New-Item -ItemType Directory -Force -Path $src, $prefix | Out-Null
$common = @(
  "-DCMAKE_TOOLCHAIN_FILE=$ndk/build/cmake/android.toolchain.cmake",
  "-DANDROID_ABI=arm64-v8a",
  "-DANDROID_PLATFORM=android-29",
  "-DCMAKE_INSTALL_PREFIX=$prefix",
  "-DCMAKE_BUILD_TYPE=Release",
  "-DCMAKE_MAKE_PROGRAM=$ninja",
  "-DCMAKE_PREFIX_PATH=$prefix"
)
function Fetch($url, $file) {
  $p = Join-Path $src $file
  if (-not (Test-Path $p)) { Invoke-WebRequest -Uri $url -OutFile $p }
}
function BuildCMake($name, $srcdir, $extra) {
  Write-Output "===== $name ====="
  $b = Join-Path $src "$name-build"
  if (Test-Path $b) { Remove-Item -Recurse -Force $b }
  & $cmake -S (Join-Path $src $srcdir) -B $b -G Ninja @common @extra
  if ($LASTEXITCODE -ne 0) { throw "$name configure failed" }
  & $cmake --build $b
  if ($LASTEXITCODE -ne 0) { throw "$name build failed" }
  & $cmake --install $b
  if ($LASTEXITCODE -ne 0) { throw "$name install failed" }
}
function Untar($file, $dir) {
  Set-Location $src
  if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
  tar xf $file
}

# libpng
Fetch "https://github.com/pnggroup/libpng/archive/refs/tags/v1.6.43.tar.gz" "libpng-1.6.43.tar.gz"
Untar "libpng-1.6.43.tar.gz" "libpng-1.6.43"
BuildCMake "libpng" "libpng-1.6.43" @("-DPNG_SHARED=ON","-DPNG_STATIC=OFF","-DPNG_TESTS=OFF","-DZLIB_ROOT=$prefix","-DPNG_TOOLS=OFF")

# libjpeg-turbo
Fetch "https://github.com/libjpeg-turbo/libjpeg-turbo/archive/refs/tags/3.0.4.tar.gz" "libjpeg-turbo-3.0.4.tar.gz"
Untar "libjpeg-turbo-3.0.4.tar.gz" "libjpeg-turbo-3.0.4"
BuildCMake "libjpeg-turbo" "libjpeg-turbo-3.0.4" @("-DENABLE_SHARED=ON","-DENABLE_STATIC=OFF","-DWITH_TURBOJPEG=ON","-DWITH_SIMD=OFF","-DWITH_JAVA=OFF")

# lcms2 built separately via autotools (no CMakeLists)

# pcre2
Fetch "https://github.com/PCRE2Project/pcre2/archive/refs/tags/pcre2-10.44.tar.gz" "pcre2-10.44.tar.gz"
Untar "pcre2-10.44.tar.gz" "pcre2-pcre2-10.44"
BuildCMake "pcre2" "pcre2-pcre2-10.44" @("-DBUILD_SHARED_LIBS=ON","-DPCRE2_BUILD_TESTS=OFF","-DPCRE2_SUPPORT_JIT=ON","-DPCRE2_BUILD_PCRE2_16=OFF","-DPCRE2_BUILD_PCRE2_32=OFF")

Write-Output "ALL CMAKE LIBS DONE"
