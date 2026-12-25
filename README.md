# Acorn

[![License: PolyForm Noncommercial](https://img.shields.io/badge/License-PolyForm%20Noncommercial-7C946B.svg)](LICENSE)


### A little stash for big ideas.

A native, offline-first development notebook by Nordkälla.

## Features

- Local SQLite storage
- Markdown editing and botanical reading layouts
- Code cards with copy controls
- Project folders with drag-and-drop filing
- Searchable tickets
- Completed ticket archive
- Customizable keyboard shortcuts
- External Markdown library synchronization
- Quick task capture and the Little List
- Original botanical artwork
- Native Windows launcher
- macOS login services and a menu bar controller

## Requirements

Windows:

- Python 3.13
- PySide6
- Windows PowerShell
- .NET Framework C# compiler

macOS:

- macOS 13 or later
- Python 3.13 (`brew install python@3.13`)
- PySide6 (installed by `install-mac.sh`)

## Installation

### macOS

Clone the repository and run, as yourself (no sudo):

    ./install-mac.sh

This creates `.venv-mac` if needed and installs two user
LaunchAgents, starting both straight away with no reboot:

| LaunchAgent                   | What it runs                 |
|-------------------------------|------------------------------|
| `com.nordkalla.acorn.pocket`  | Pocket Acorn quick capture   |
| `com.nordkalla.acorn.menubar` | The menu bar controller      |

Run it again at any time, for example after updating: it reloads
only what changed and never starts a second copy of anything. Use
`./install-mac.sh --no-login` to install without starting Pocket
Acorn at login.

To remove the login services:

    ./uninstall-mac.sh

Uninstalling removes both LaunchAgents and turns Launch at Login
off. Notes, tasks, queued captures, settings, logs and the Python
environment are kept. Open Acorn itself with `./launch-mac.sh`.

### Windows

Clone the repository and open PowerShell in its directory.

    powershell -ExecutionPolicy Bypass -File install-windows.ps1

Launch Acorn.exe.

From WSL, an installed copy can also be launched using:

    ./launch.sh

## Pocket Acorn

Pocket Acorn captures a little thought from anywhere, even while
Acorn is closed. Press the shortcut, type, and press Enter: the
thought joins the Little List inbox and your previous window
returns to the front. Escape dismisses without saving.

| Platform | Default shortcut |
|----------|------------------|
| macOS    | Cmd + Shift + Space |
| Windows  | Alt + Shift + Space |

Acorn starts Pocket Acorn automatically, and Pocket Acorn starts at
login (a LaunchAgent on macOS, a Run entry on Windows). Change the
shortcut or the login setting in Acorn's Field Manual, or press
Cmd/Ctrl+, in the Pocket window. Cmd/Ctrl+Q there stops it.

Pocket Acorn never edits the task list directly. Each capture is
written atomically to `pocket_inbox/`, and Acorn merges it into the
Little List, immediately when open and otherwise at next launch.
It needs no Accessibility or Input Monitoring permission.

    ./launch-pocket-mac.sh          # start in the background
    ./launch-pocket-mac.sh --quit   # stop

### Menu bar controller (macOS)

A small monochrome acorn in the menu bar shows whether Pocket Acorn
is **Running**, **Stopped**, **Starting** or in **Error**, and offers:

- Start, Stop and Restart Pocket Acorn
- Launch at Login (on by default; shared with the Field Manual)
- Open Acorn and View Logs (opens `pocket.log` in Console)
- Quit Menu Bar Controller

The controller has no Dock icon and no Terminal window. It is a
separate process from Pocket Acorn:

- Stopping Pocket Acorn keeps the controller in the menu bar.
- Quitting the controller leaves Pocket Acorn running. The
  controller returns at the next login, or when you run
  `./install-mac.sh` again.

Pocket Acorn and the controller run under launchd. launchd restarts
either one only after a crash. A deliberate Stop, Quit, Cmd+Q,
`--quit` or SIGTERM exits cleanly and stays stopped. Stopping or
restarting never discards captures: they are already on disk in
`pocket_inbox/`. A half-typed thought is kept as a draft and comes
back in the capture window. Only one Pocket Acorn and one
controller can run at a time, however they are started.

Launch at Login only changes whether Pocket Acorn starts when you
log in. The agent stays installed, so Start and Stop keep working
when it is off.

The same controls are available from Terminal:

    .venv-mac/bin/python acorn_pocket_service.py status
    .venv-mac/bin/python acorn_pocket_service.py start|stop|restart
    .venv-mac/bin/python acorn_pocket_service.py login on|off

Logs are in `~/Library/Logs/Acorn/` (`pocket.log`, `menubar.log`).

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## Privacy

Acorn stores its notebook and tasks locally.
Personal databases, task lists, Pocket Acorn captures and drafts,
exported Markdown libraries, logs,
backups and virtual environments are excluded from this repository.
The LaunchAgents are generated on each Mac by `install-mac.sh`.

## Development

Tests run on synthetic data and leave real files untouched:

    .venv-mac/bin/python acorn_pocket_test.py
    .venv-mac/bin/python acorn_pocket_service_test.py

The service test runs a real, isolated Pocket Acorn under launchd
with its own temporary label, inbox and LaunchAgents folder.

Developed by akta at Nordkälla.

Original source code and artwork.
No public license has been granted.

## License

Acorn is source-available under the
[PolyForm Noncommercial License 1.0.0](LICENSE).

Personal and other permitted noncommercial use, modification,
and redistribution are welcome, subject to the license terms.

Commercial use is not granted under this license.
For separate commercial licensing permission, contact Nordkalla.

Third-party dependencies, models and artwork retain their
respective licenses.
