# Security policy

## Reporting a vulnerability

Please do not open a public issue for a security problem. Use GitHub's private
reporting instead: **Security** tab -> **Report a vulnerability**, which opens a
private advisory visible only to the maintainers.

Useful details: the app version (release tag or commit), the device and Android
version, whether the phone is rooted, and the smallest sequence of steps that
reproduces the problem.

## Scope

This project ships a native Android app, a Python runtime and a Qt
compatibility shim, so the interesting areas are:

- the JNI bridge and the headless engine (`android/app/src/main/cpp/`,
  `siril/`): memory-safety bugs reachable from an image file or a script;
- the Python runtime and the bundled `sirilpy` client
  (`android/app/src/main/assets/`): anything that lets a downloaded script
  escape its sandbox expectations;
- the script downloader and the repository browser: path traversal or writes
  outside the app's private storage;
- dependency downloads: `tools/fetch_deps.py` verifies Termux packages against
  the SHA-256 published in the checked-in indexes, so a mismatch there would be
  a supply-chain issue.

Plain crashes of a third-party script, or a package that simply has no Android
build, are not security issues — report those with the bug template.

## Supported versions

Only the latest release and `main` receive fixes. This is an alpha port; older
builds are not maintained.
