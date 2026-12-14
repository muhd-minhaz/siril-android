$ErrorActionPreference = "Stop"
$ndk = "C:\Users\Minhaz\AppData\Local\Android\Sdk\ndk\27.2.12479018"
$cmake = "C:\Users\Minhaz\AppData\Local\Android\Sdk\cmake\3.22.1\bin\cmake.exe"
$ninja = "C:\Users\Minhaz\AppData\Local\Android\Sdk\cmake\3.22.1\bin\ninja.exe"
$src = "E:\Siril Android Port\deps\src"
$prefix = "E:\Siril Android Port\deps\arm64-v8a"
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
