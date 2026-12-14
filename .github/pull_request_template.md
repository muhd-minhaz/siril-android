## What this changes

<!-- One or two sentences. Link the issue it closes, if any: "Closes #12". -->

## Type

- [ ] UI (Compose) — portrait and landscape
- [ ] Engine / JNI bridge
- [ ] PyQt6 shim or bundled `sirilpy`
- [ ] Build, tooling or dependencies
- [ ] Documentation

## Verified

- [ ] `python tools/test_shim.py` passes
- [ ] `py -3.14 tools/gui_probe.py --repo <scripts repo>` — no new `FAIL`
- [ ] Built with `gradlew assembleDebug` and installed on a device (say which)
- [ ] `STATUS.md` has a dated entry (for anything larger than a fix)

Device / Android version:

## Notes for reviewers

<!-- Anything subtle: shim behaviour changed, a script now passes, a package is
     still missing, a known limitation you did not fix. -->
