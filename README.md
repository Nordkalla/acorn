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

## Requirements

- Windows
- Python 3.13
- PySide6
- Windows PowerShell
- .NET Framework C# compiler

## Installation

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

## Privacy

Acorn stores its notebook and tasks locally.
Personal databases, task lists, Pocket Acorn captures,
exported Markdown libraries,
backups and virtual environments are excluded from this repository.

## Development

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
