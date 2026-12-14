$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "env.ps1")
$ndk = $NdkRoot
$cmake = $CMake
$ninja = $Ninja
$src = $Src
$prefix = $Prefix
New-Item -ItemType Directory -Force -Path $src, $prefix | Out-Null
Set-Location $src
if (-not (Test-Path "zlib-1.3.1.tar.gz")) {
    Invoke-WebRequest -Uri "https://github.com/madler/zlib/releases/download/v1.3.1/zlib-1.3.1.tar.gz" -OutFile "zlib-1.3.1.tar.gz"
}
if (Test-Path "zlib-1.3.1") { Remove-Item -Recurse -Force "zlib-1.3.1" }
if (Test-Path "zlib-build") { Remove-Item -Recurse -Force "zlib-build" }
tar xf zlib-1.3.1.tar.gz
& $cmake -S "zlib-1.3.1" -B "zlib-build" -G Ninja `
  "-DCMAKE_TOOLCHAIN_FILE=$ndk/build/cmake/android.toolchain.cmake" `
  "-DANDROID_ABI=arm64-v8a" "-DANDROID_PLATFORM=android-29" `
  "-DCMAKE_INSTALL_PREFIX=$prefix" "-DCMAKE_BUILD_TYPE=Release" `
  "-DBUILD_SHARED_LIBS=ON" "-DCMAKE_MAKE_PROGRAM=$ninja"
& $cmake --build "zlib-build"
& $cmake --install "zlib-build"
Write-Output "zlib done"
