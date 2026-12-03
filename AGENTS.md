# Agent instructions

## Read orchard's AGENTS.md first

Every agent working on this repository reads OrchardLinux/orchard's
AGENTS.md before it starts, every session, whatever the task:
https://github.com/OrchardLinux/orchard/blob/main/AGENTS.md
(raw: https://raw.githubusercontent.com/OrchardLinux/orchard/main/AGENTS.md).
Its rules apply here too: changes keyed on what a device has, never on a
board's name; short timeouts on anything run on a device. Where this file
says more, both apply.

## This repository

- One program, `bin/omarchy-camera` (Python 3, GTK3), with no build step.
  Tablets get it as the `omarchy-camera` package from `[orchard]`
  (OrchardLinux/packages, `packages/omarchy-camera`), which follows this
  repository's releases.
- Its runtime dependencies are the recipe's `depends` here
  (`pkgbuild/PKGBUILD`) and in OrchardLinux/packages; keep them the same.
- Tests: `make check` (or `python3 -m unittest discover -s tests`): no camera
  or display needed. With ffmpeg and libswscale they check the converter
  against ffmpeg. The suite is green on main: a failing test is yours to fix.
- A release: set `VERSION` in `bin/omarchy-camera` and `pkgver` in
  `pkgbuild/PKGBUILD` to the same version, merge, tag `vX.Y.Z` on main. The
  build workflow drafts the release with the package; publishing it moves
  `[orchard]` to it.
