# Changelog

Notable changes to Acorn, newest first.

## 2026-12-25

### Added

- **macOS login services.** `install-mac.sh` installs Pocket Acorn and
  a menu bar controller as user LaunchAgents and starts them at once.
  No sudo and no reboot needed. It is safe to run again: it reloads
  only what changed.
- **Menu bar controller.** A monochrome acorn in the menu bar shows
  whether Pocket Acorn is Running, Stopped, Starting or in Error, with
  Start, Stop and Restart, a Launch at Login toggle (on by default),
  Open Acorn, View Logs and Quit. No Dock icon, no Terminal window.
- **`uninstall-mac.sh`.** Removes the login services and keeps all
  Acorn data.
- **Terminal service controls.** `acorn_pocket_service.py status`,
  `start`, `stop`, `restart` and `login on|off`.
- **Kept drafts.** A half-typed Pocket thought is kept when Pocket
  stops and returns in the capture window.
- **Service tests.** Run a real, isolated Pocket Acorn under launchd
  on synthetic data.

### Changed

- launchd restarts Pocket Acorn only after a crash. A deliberate Stop,
  Quit or SIGTERM exits cleanly and stays stopped.
- Launch at Login now controls whether Pocket Acorn starts when you
  log in. The LaunchAgent stays installed, so Start and Stop always
  work.
- The Field Manual's login setting applies at once, even while Pocket
  Acorn is stopped.
- `launch-pocket-mac.sh` starts and stops the launchd-managed instance.

### Fixed

- Pocket Acorn could run twice when started from both Terminal and
  launchd, because each used a different temporary folder. The lock
  and control socket now live in a fixed per-user folder.

### Earlier on 2026-12-25

- Pocket Acorn quick capture, the Grove dashboard and Forage search.
- Tighter Forage relevance, and a fix for the Forage sidebar label.

## 2026-12-24

- Little List improvements, folder icons and native macOS integration.
- Adopted the PolyForm Noncommercial License 1.0.0.

## 2026-12-23

- Development ticket drafting and compact sidebar utilities.
- Initial release of the Acorn development notebook.
