"""Pocket Acorn tests on synthetic data only.

Never reads or writes the real Little List: every path is redirected
into a temporary folder, and the real files are fingerprinted (size
and modification time only, never contents) before and after.

    .venv-mac/bin/python acorn_pocket_test.py
"""

import json
import multiprocessing
import os
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent
REAL_PATHS = [
    ROOT / "acorn_tasks.json",
    ROOT / "acorn_folders.json",
    ROOT / "pocket_inbox",
    Path.home() / "Library" / "LaunchAgents"
    / "com.nordkalla.acorn.pocket.plist",
]


def fingerprint():
    result = {}

    for path in REAL_PATHS:
        try:
            info = path.stat()
            result[str(path)] = (info.st_size, info.st_mtime_ns)
        except FileNotFoundError:
            result[str(path)] = None

    return result


def passed(message):
    print("PASS:", message)


def wait_until(app, condition, timeout=5.0):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        app.processEvents()

        if condition():
            return True

        time.sleep(0.02)

    app.processEvents()
    return condition()


# ------------------------------------------- multiprocess race helpers


def produce(inbox, count, output):
    import acorn_pocket_queue as q

    ids = [q.enqueue(inbox, f"Synthetic thought {i}") for i in range(count)]
    Path(output).write_text("\n".join(ids))


def consume(inbox, stop_flag, output):
    import acorn_pocket_queue as q

    seen = []

    while True:
        claims = q.claim(inbox)

        for item in claims:
            seen.append(item.ident)
            item.acknowledge()

        if not claims and Path(stop_flag).exists():
            if not q.has_pending(inbox):
                break

        time.sleep(0.001)

    Path(output).write_text("\n".join(seen))


# ---------------------------------------------------------------- tests


def test_queue(tmp):
    import acorn_pocket_queue as q

    inbox = tmp / "queue" / "pocket_inbox"

    assert q.clean_text("  two\nlines\tand tabs  ") == "two lines and tabs"

    for bad in ("", "   ", "\n\t"):
        try:
            q.clean_text(bad)
            raise AssertionError("empty text accepted")
        except q.CaptureError:
            pass

    try:
        q.clean_text("x" * (q.MAX_TEXT + 1))
        raise AssertionError("overlong text accepted")
    except q.CaptureError:
        pass

    passed("Capture text is cleaned and bounded")

    ident = q.enqueue(inbox, "Water the synthetic ferns 🌿")
    path = inbox / f"{ident}.json"

    assert path.exists()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(inbox.stat().st_mode) == 0o700
    assert not [p for p in inbox.iterdir() if p.name.startswith(".")]
    assert json.loads(path.read_text())["text"] == "Water the synthetic ferns 🌿"
    passed("Captures are written atomically and privately (0600)")

    tasks = [{"id": "a" * 32, "text": "Existing", "done": True,
              "category": "Synthetic", "project_id": None}]

    claims = q.claim(inbox)
    assert [c.ident for c in claims] == [ident]
    assert not path.exists() and (inbox / "claimed" / path.name).exists()

    merged, added = q.merge(tasks, claims)
    assert len(merged) == 2 and merged[0] == tasks[0]
    assert merged[1] == {"id": ident, "text": "Water the synthetic ferns 🌿",
                         "done": False, "category": "", "project_id": None}
    passed("Claimed captures merge into the Inbox, existing tasks untouched")

    # Simulate a crash after the Little List was saved but before the
    # claim was acknowledged: the claim must be recovered, not doubled.
    old = time.time() - q.STALE_CLAIM_SECONDS - 5
    os.utime(inbox / "claimed" / path.name, (old, old))
    assert q.has_pending(inbox)

    again = q.claim(inbox)
    assert [c.ident for c in again] == [ident]
    merged_again, added_again = q.merge(merged, again)
    assert merged_again == merged and added_again == []

    for item in again:
        item.acknowledge()

    assert not q.has_pending(inbox)
    passed("Crash between save and cleanup produces no duplicate")

    # A fresh (not stale) claim belongs to someone else: leave it alone.
    second = q.enqueue(inbox, "In flight elsewhere")
    in_flight = q.claim(inbox)
    assert q.claim(inbox) == []
    in_flight[0].release()
    assert q.pending_ids(inbox) == {second}
    passed("Released captures return to the queue; live claims are respected")

    (inbox / "garbage.json").write_text("{not json")
    (inbox / ("b" * 32 + ".json")).write_text(json.dumps(
        {"version": 1, "id": "c" * 32, "text": "Mismatched"}
    ))

    survivors = q.claim(inbox)
    assert [c.ident for c in survivors] == [second]
    assert len(list((inbox / "rejected").iterdir())) == 2
    survivors[0].acknowledge()
    passed("Malformed captures are set aside in rejected/, never deleted")


def test_race(tmp):
    inbox = tmp / "race" / "pocket_inbox"
    inbox.mkdir(parents=True)
    stop = tmp / "race" / "stop"

    context = multiprocessing.get_context("spawn")
    producers = [
        context.Process(target=produce,
                        args=(inbox, 125, tmp / "race" / f"p{i}"))
        for i in range(4)
    ]
    consumers = [
        context.Process(target=consume,
                        args=(inbox, stop, tmp / "race" / f"c{i}"))
        for i in range(2)
    ]

    for process in consumers + producers:
        process.start()

    for process in producers:
        process.join(60)

    stop.write_text("done")

    for process in consumers:
        process.join(60)

    def read(name):
        text = (tmp / "race" / name).read_text()
        return [line for line in text.splitlines() if line]

    produced = [i for n in range(4) for i in read(f"p{n}")]
    first, second = read("c0"), read("c1")

    assert len(produced) == 500
    assert len(first) + len(second) == 500, (len(first), len(second))
    assert set(first).isdisjoint(second)
    assert set(first) | set(second) == set(produced)
    passed(
        f"500 captures from 4 processes, 2 racing consumers: "
        f"{len(first)} + {len(second)}, none lost or doubled"
    )


def test_acorn_tasks(tmp, app):
    from PySide6.QtWidgets import QWidget

    import acorn_pocket_queue as q
    import acorn_tasks

    root = tmp / "acorn"
    root.mkdir()

    acorn_tasks.ROOT = root
    acorn_tasks.TASK_FILE = root / "acorn_tasks.json"
    acorn_tasks.POCKET_INBOX = root / "pocket_inbox"

    for path in (acorn_tasks.TASK_FILE, acorn_tasks.POCKET_INBOX):
        assert tmp in path.parents, path

    seed = [
        {"id": "1" * 32, "text": "Synthetic seed one", "done": False,
         "category": "", "project_id": None},
        {"id": "2" * 32, "text": "Synthetic seed two", "done": False,
         "category": "", "project_id": None},
    ]
    acorn_tasks.TASK_FILE.write_text(json.dumps(seed))

    # Captured while "Acorn was closed".
    early = [
        q.enqueue(acorn_tasks.POCKET_INBOX, f"Captured offline {i}")
        for i in range(3)
    ]

    class Owner(QWidget):
        trash = False
        current_folder = None

        def task_projects(self):
            return {}

    owner = Owner()
    warnings = []

    original_warn = acorn_tasks.AcornTasks.warn
    acorn_tasks.AcornTasks.warn = lambda self, message: warnings.append(message)

    try:
        manager = acorn_tasks.AcornTasks(owner)

        def on_disk():
            return json.loads(acorn_tasks.TASK_FILE.read_text())

        assert wait_until(app, lambda: len(manager.tasks) == 5)
        assert [t["id"] for t in on_disk()][-3:] == early
        assert all(t["category"] == "" for t in on_disk()[-3:])
        assert not q.has_pending(acorn_tasks.POCKET_INBOX)
        passed("Captures made while Acorn was closed merge at launch")

        changes = []
        manager.tasks_changed.connect(lambda: changes.append(1))

        started = time.monotonic()
        live = q.enqueue(acorn_tasks.POCKET_INBOX, "Captured while open")
        assert wait_until(app, lambda: len(manager.tasks) == 6, timeout=8)
        latency = time.monotonic() - started
        assert manager.tasks[-1]["id"] == live and changes
        passed(f"A capture appears in a running Acorn ({latency:.2f}s)")

        # Acorn edits its list while a capture is waiting: both survive.
        racing = q.enqueue(acorn_tasks.POCKET_INBOX, "Captured mid-edit")
        assert manager.set_checked("1" * 32, True)
        assert wait_until(app, lambda: len(manager.tasks) == 7, timeout=8)

        saved = {t["id"]: t for t in on_disk()}
        assert saved["1" * 32]["done"] is True and racing in saved
        passed("Editing the list while a capture waits loses nothing")

        # Saving fails: captures stay queued, one warning, no retry storm.
        root.chmod(0o500)

        try:
            failing = q.enqueue(acorn_tasks.POCKET_INBOX, "Disk is grumpy")
            assert wait_until(app, lambda: manager.pocket_failed, timeout=8)
            wait_until(app, lambda: False, timeout=1.5)
            assert len(warnings) == 1, warnings
            assert q.pending_ids(acorn_tasks.POCKET_INBOX) == {failing}
            assert failing not in {t["id"] for t in manager.tasks}
        finally:
            root.chmod(0o700)

        passed("A failed save keeps captures queued, with a single warning")

        recovery = q.enqueue(acorn_tasks.POCKET_INBOX, "Disk is happy again")
        assert wait_until(app, lambda: len(manager.tasks) == 9, timeout=8)
        ids = [t["id"] for t in on_disk()]
        assert failing in ids and recovery in ids
        assert len(ids) == len(set(ids))
        assert not q.has_pending(acorn_tasks.POCKET_INBOX)
        passed("The next capture retries and both arrive, without duplicates")

        # Retire this manager completely before the paths change.
        manager.pocket_poll.stop()
        manager.pocket_debounce.stop()
        manager.pocket_watcher.directoryChanged.disconnect()
        manager.pocket_watcher.removePaths(
            manager.pocket_watcher.directories()
        )
        app.processEvents()

        # An unreadable Little List is never overwritten.
        broken = tmp / "broken"
        broken.mkdir()
        acorn_tasks.ROOT = broken
        acorn_tasks.TASK_FILE = broken / "acorn_tasks.json"
        acorn_tasks.POCKET_INBOX = broken / "pocket_inbox"
        acorn_tasks.TASK_FILE.write_text("{ definitely not a list")

        kept = q.enqueue(acorn_tasks.POCKET_INBOX, "Kept safe")
        broken_manager = acorn_tasks.AcornTasks(Owner())
        wait_until(app, lambda: False, timeout=0.5)

        assert broken_manager.storage_error
        assert q.pending_ids(acorn_tasks.POCKET_INBOX) == {kept}
        assert acorn_tasks.TASK_FILE.read_text() == "{ definitely not a list"
        broken_manager.pocket_poll.stop()
        passed("An unreadable task file is left alone; captures wait")

    finally:
        acorn_tasks.AcornTasks.warn = original_warn


def test_window(tmp, app):
    os.environ["ACORN_POCKET_INBOX"] = str(tmp / "window" / "pocket_inbox")
    os.environ["ACORN_POCKET_DRY"] = "1"

    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    import acorn_pocket
    import acorn_pocket_platform as platform_services
    import acorn_pocket_queue as q

    assert tmp in acorn_pocket.INBOX.parents

    class Controller:
        services = platform_services.Services()
        hotkey_paused = False

        def register(self, shortcut):
            return True, ""

        def apply_settings(self, startup=False):
            pass

        def apply_login_item(self, enabled):
            pass

        def quit(self):
            pass

    window = acorn_pocket.PocketWindow(Controller())
    inbox = acorn_pocket.INBOX

    assert window.entry.placeholderText() == "A little thought..."
    assert window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert window.windowFlags() & Qt.WindowType.FramelessWindowHint

    window.toggle()
    app.processEvents()
    assert window.isVisible() and window.focusWidget() is window.entry
    passed("Shortcut opens a frameless, always-on-top window, input focused")

    QTest.keyClicks(window.entry, "Synthetic pocket thought")
    QTest.keyClick(window.entry, Qt.Key.Key_Return)
    assert not window.isVisible() and window.entry.text() == ""

    records = [q.parse(p) for p in inbox.glob("*.json")]
    assert [r["text"] for r in records] == ["Synthetic pocket thought"]
    passed("Enter queues the thought and dismisses the window")

    window.toggle()
    QTest.keyClick(window.entry, Qt.Key.Key_Return)
    assert window.isVisible() and len(list(inbox.glob("*.json"))) == 1
    passed("Enter on an empty entry does nothing")

    QTest.keyClicks(window.entry, "Never mind")
    QTest.keyClick(window.entry, Qt.Key.Key_Escape)
    assert not window.isVisible() and window.entry.text() == ""
    assert len(list(inbox.glob("*.json"))) == 1
    passed("Escape dismisses without saving")

    window.toggle()
    QTest.keyClicks(window.entry, "Half a thought")
    window.application_state_changed(Qt.ApplicationState.ApplicationInactive)
    window.shown_at = 0
    window.application_state_changed(Qt.ApplicationState.ApplicationInactive)
    assert not window.isVisible() and window.entry.text() == "Half a thought"
    passed("Clicking away tucks Pocket away but keeps the draft")

    capture_height = window.sizeHint().height()
    window.toggle()
    window.open_settings()
    assert window.in_settings()
    assert window.sizeHint().height() > capture_height
    window.close_settings()
    assert window.sizeHint().height() == capture_height
    window.dismiss(clear=True)
    passed("Settings open in place and the bar returns to its compact size")

    hotkey = platform_services.MacHotkey()
    default = platform_services.parse_shortcut(
        platform_services.DEFAULT_SHORTCUT
    )
    assert default[0] == Qt.Key.Key_Space

    if sys.platform == "darwin":
        assert default[1] & Qt.KeyboardModifier.ControlModifier  # Command
        assert default[1] & Qt.KeyboardModifier.ShiftModifier

    assert platform_services.MAC_KEYCODES[Qt.Key.Key_Space] == 0x31
    assert platform_services.WIN_VIRTUAL_KEYS[Qt.Key.Key_Space] == 0x20
    assert platform_services.WIN_VIRTUAL_KEYS[Qt.Key.Key_P] == 0x50
    assert platform_services.WIN_VIRTUAL_KEYS[Qt.Key.Key_F5] == 0x74

    windows = platform_services.parse_shortcut("Alt+Shift+Space")
    assert windows[1] & Qt.KeyboardModifier.AltModifier
    assert windows[1] & Qt.KeyboardModifier.ShiftModifier

    assert platform_services.shortcut_problem("Space", hotkey)
    assert platform_services.shortcut_problem("Shift+A", hotkey)
    assert platform_services.shortcut_problem("Ctrl+Shift+Space", hotkey) is None
    assert platform_services.shortcut_problem("F6", hotkey) is None
    assert platform_services.shortcut_problem("", hotkey) is None
    passed("Shortcuts map to Cmd+Shift+Space (macOS), Alt+Shift+Space (Windows)")


def test_single_instance(tmp):
    import acorn_pocket

    env = dict(os.environ)
    env.update({
        "ACORN_POCKET_INSTANCE": f"test-{os.getpid()}",
        "ACORN_POCKET_DRY": "1",
        "ACORN_POCKET_INBOX": str(tmp / "instance" / "pocket_inbox"),
        "QT_QPA_PLATFORM": "offscreen",
    })
    os.environ["ACORN_POCKET_INSTANCE"] = env["ACORN_POCKET_INSTANCE"]

    command = [sys.executable, str(ROOT / "acorn_pocket.py")]

    first = subprocess.Popen(
        command + ["--background"], env=env, cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )

    try:
        deadline = time.monotonic() + 10

        while not acorn_pocket.send_command("ping"):
            assert first.poll() is None, first.stdout.read().decode()
            assert time.monotonic() < deadline, "Pocket did not start"
            time.sleep(0.1)

        second = subprocess.run(
            command + ["--background"], env=env, cwd=ROOT,
            capture_output=True, timeout=15
        )
        assert second.returncode == 0
        assert first.poll() is None
        passed("A second launch hands over and exits; one instance remains")

        stopper = subprocess.run(
            command + ["--quit"], env=env, cwd=ROOT,
            capture_output=True, timeout=15
        )
        assert stopper.returncode == 0
        assert first.wait(timeout=10) == 0
        passed("--quit stops the running instance cleanly")

    finally:
        if first.poll() is None:
            first.kill()


def main():
    from PySide6.QtWidgets import QApplication

    before = fingerprint()
    app = QApplication([])

    with tempfile.TemporaryDirectory(prefix="pocket-test-") as name:
        tmp = Path(name).resolve()

        test_queue(tmp)
        test_race(tmp)
        test_acorn_tasks(tmp, app)
        test_window(tmp, app)
        test_single_instance(tmp)

    assert fingerprint() == before, "Real Acorn files changed!"
    passed("Real task files, inbox and login item untouched")

    print("\nPocket Acorn tests finished.")


if __name__ == "__main__":
    main()
