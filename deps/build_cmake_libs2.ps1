$ErrorActionPreference = "Stop"
$ndk = "C:\Users\Minhaz\AppData\Local\Android\Sdk\ndk\27.2.12479018"
$cmake = "C:\Users\Minhaz\AppData\Local\Android\Sdk\cmake\3.22.1\bin\cmake.exe"
$ninja = "C:\Users\Minhaz\AppData\Local\Android\Sdk\cmake\3.22.1\bin\ninja.exe"
$src = "E:\sirildeps\src"
$prefix = "E:\sirildeps\arm64-v8a"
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
  if (-not (Test-Path $p) -or (Get-Item $p).Length -lt 1000) {
    if (Test-Path $p) { Remove-Item $p -Force }
    Invoke-WebRequest -Uri $url -OutFile $p
  }
}
function Untar($file, $dir) {
  Set-Location $src
  if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
  tar xf $file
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

# expat
Fetch "https://github.com/libexpat/libexpat/releases/download/R_2_6_4/expat-2.6.4.tar.gz" "expat-2.6.4.tar.gz"
Untar "expat-2.6.4.tar.gz" "expat-2.6.4"
BuildCMake "expat" "expat-2.6.4" @("-DEXPAT_SHARED_LIBS=ON","-DEXPAT_BUILD_TOOLS=OFF","-DEXPAT_BUILD_EXAMPLES=OFF","-DEXPAT_BUILD_TESTS=OFF")

# libtiff
Fetch "https://github.com/libsdl-org/libtiff/archive/refs/tags/v4.7.0.tar.gz" "libtiff-4.7.0.tar.gz"
Untar "libtiff-4.7.0.tar.gz" "libtiff-4.7.0"
BuildCMake "libtiff" "libtiff-4.7.0" @("-DBUILD_SHARED_LIBS=ON","-Dtiff-tools=OFF","-Dtiff-tests=OFF","-Dtiff-contrib=OFF","-Dtiff-docs=OFF","-Dlzma=OFF","-Dzstd=OFF","-Dwebp=OFF","-Djpeg=ON","-Dzlib=ON")

# libraw
Fetch "https://github.com/LibRaw/LibRaw/archive/refs/tags/0.21.3.tar.gz" "libraw-0.21.3.tar.gz"
Untar "libraw-0.21.3.tar.gz" "LibRaw-0.21.3"
BuildCMake "libraw" "LibRaw-0.21.3" @("-DBUILD_SHARED_LIBS=ON","-DLIBRAW_BUILDSAMPLES=OFF","-DLIBRAW_BUILDDOCS=OFF","-DENABLE_EXAMPLES=OFF")

# exiv2
Fetch "https://github.com/Exiv2/exiv2/archive/refs/tags/v0.28.3.tar.gz" "exiv2-0.28.3.tar.gz"
Untar "exiv2-0.28.3.tar.gz" "exiv2-0.28.3"
BuildCMake "exiv2" "exiv2-0.28.3" @("-DEXIV2_BUILD_EXIV2_COMMAND=OFF","-DEXIV2_BUILD_UNIT_TESTS=OFF","-DEXIV2_ENABLE_BMFF=OFF","-DEXIV2_ENABLE_PNG=ON","-DEXIV2_ENABLE_NLS=OFF","-DEXIV2_ENABLE_LENSDATA=OFF","-DEXIV2_ENABLE_VIDEO=OFF")

Write-Output "ALL CMAKE LIBS 2 DONE"
