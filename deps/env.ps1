# Shared environment for the PowerShell build scripts in this directory.
#
# Dot-source it:  . (Join-Path $PSScriptRoot "env.ps1")
#
# Values come from the environment, so nothing is machine specific:
#   SIRIL_DEPS_ROOT   dependency tree (default: this directory)
#   ANDROID_HOME / ANDROID_SDK_ROOT, ANDROID_NDK_HOME
$ErrorActionPreference = "Stop"

$SdkRoot = if ($env:ANDROID_HOME) { $env:ANDROID_HOME }
           elseif ($env:ANDROID_SDK_ROOT) { $env:ANDROID_SDK_ROOT }
           else { Join-Path $env:LOCALAPPDATA "Android\Sdk" }
$NdkRoot = if ($env:ANDROID_NDK_HOME) { $env:ANDROID_NDK_HOME }
           else { Join-Path $SdkRoot "ndk\27.2.12479018" }

$SdkCmake = Get-ChildItem -Path (Join-Path $SdkRoot "cmake") -Directory `
  -ErrorAction SilentlyContinue | Sort-Object Name -Descending |
  Select-Object -First 1
$CMake = if ($SdkCmake) { Join-Path $SdkCmake.FullName "bin\cmake.exe" }
         else { (Get-Command cmake -ErrorAction SilentlyContinue).Source }
$Ninja = if ($SdkCmake) { Join-Path $SdkCmake.FullName "bin\ninja.exe" }
         else { (Get-Command ninja -ErrorAction SilentlyContinue).Source }

$DepsRoot = if ($env:SIRIL_DEPS_ROOT) { $env:SIRIL_DEPS_ROOT } else { $PSScriptRoot }
$Src = Join-Path $DepsRoot "src"
$Prefix = Join-Path $DepsRoot "arm64-v8a"

if (-not (Test-Path (Join-Path $NdkRoot "build\cmake\android.toolchain.cmake"))) {
  throw "NDK not found under $NdkRoot. Set ANDROID_NDK_HOME or ANDROID_HOME."
}
if (-not $CMake -or -not (Test-Path $CMake)) {
  throw "cmake not found. Install the Android SDK CMake package or put cmake on PATH."
}
if (-not $Ninja -or -not (Test-Path $Ninja)) {
  throw "ninja not found. It ships with the Android SDK CMake package."
}

New-Item -ItemType Directory -Force -Path $Src, $Prefix | Out-Null
