"""Pocket Acorn capture queue.

Pocket Acorn never writes acorn_tasks.json. Each capture becomes one
small JSON file in pocket_inbox/, written atomically. Acorn is the
only writer of the Little List: it claims queued captures with an
atomic rename, commits them through AcornTasks, and only then deletes
them. Every step is safe to repeat, so a crash at any point leaves
either a pending capture or an already-merged one, never a lost or
doubled task.

    pocket_inbox/<id>.json          waiting to be merged
    pocket_inbox/claimed/<id>.json  being merged by an Acorn window
    pocket_inbox/rejected/...       unreadable files, kept for review

This module deliberately has no Qt dependency.
"""

import json
import os
import re
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path


QUEUE_VERSION = 1
MAX_TEXT = 4000

# A claim older than this is assumed abandoned (Acorn crashed while
# merging) and is recovered by the next merge.
STALE_CLAIM_SECONDS = 60

IDENT = re.compile(r"^[0-9a-f]{32}$")
WHITESPACE = re.compile(r"[\r\n\t\v\f]+")


class CaptureError(ValueError):
    pass


def clean_text(text):
    text = WHITESPACE.sub(" ", str(text or "")).strip()

    if not text:
        raise CaptureError("Nothing to capture.")

    if len(text) > MAX_TEXT:
        raise CaptureError(
            f"A little thought is at most {MAX_TEXT} characters."
        )

    return text


def _fsync_directory(path):
    # Make the rename itself durable; not supported everywhere.
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return

    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def ensure_inbox(inbox):
    inbox = Path(inbox)
    inbox.mkdir(mode=0o700, parents=True, exist_ok=True)
    return inbox


def enqueue(inbox, text, ident=None, created=None):
    """Atomically queue one capture and return its task id."""

    text = clean_text(text)
    ident = ident or uuid.uuid4().hex

    if not IDENT.match(ident):
        raise CaptureError("Invalid capture id.")

    inbox = ensure_inbox(inbox)

    record = {
        "version": QUEUE_VERSION,
        "id": ident,
        "text": text,
        "created": created or datetime.now().isoformat(),
    }

    # mkstemp creates the file readable by this user only.
    fd, temporary = tempfile.mkstemp(
        prefix=".capture-", suffix=".tmp", dir=inbox
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(record, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())

        os.replace(temporary, inbox / f"{ident}.json")
        _fsync_directory(inbox)

    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

    return ident


def _queue_files(folder):
    try:
        entries = list(os.scandir(folder))
    except FileNotFoundError:
        return []

    return sorted(
        Path(entry.path) for entry in entries
        if entry.is_file()
        and entry.name.endswith(".json")
        and not entry.name.startswith(".")
    )


def pending_ids(inbox):
    return {path.stem for path in _queue_files(Path(inbox))}


def has_pending(inbox):
    inbox = Path(inbox)

    if _queue_files(inbox):
        return True

    now = time.time()

    for path in _queue_files(inbox / "claimed"):
        try:
            if now - path.stat().st_mtime > STALE_CLAIM_SECONDS:
                return True
        except FileNotFoundError:
            pass

    return False


def parse(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))

    if (
        not isinstance(data, dict)
        or data.get("version") != QUEUE_VERSION
        or not isinstance(data.get("id"), str)
        or not IDENT.match(data["id"])
        or Path(path).stem != data["id"]
        or not isinstance(data.get("text"), str)
    ):
        raise CaptureError("Invalid capture record")

    data["text"] = clean_text(data["text"])
    return data


def _reject(path, inbox):
    rejected = ensure_inbox(Path(inbox) / "rejected")
    target = rejected / f"{int(time.time())}-{path.name}"

    try:
        os.replace(path, target)
    except FileNotFoundError:
        pass


class Claim:
    """A capture this process has exclusively claimed."""

    def __init__(self, path, record, inbox):
        self.path = Path(path)
        self.record = record
        self.inbox = Path(inbox)

    @property
    def ident(self):
        return self.record["id"]

    @property
    def text(self):
        return self.record["text"]

    def acknowledge(self):
        """The capture is safely in the Little List: forget it."""
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass

    def release(self):
        """Merging failed: put the capture back for a later attempt."""
        try:
            os.replace(self.path, self.inbox / self.path.name)
        except FileNotFoundError:
            pass


def claim(inbox):
    """Claim every pending capture, plus abandoned earlier claims.

    The rename into claimed/ is atomic, so when two Acorn windows
    race, each capture is claimed by exactly one of them.
    """

    inbox = Path(inbox)
    claimed = inbox / "claimed"

    if not inbox.is_dir():
        return []

    ensure_inbox(claimed)

    paths = []
    now = time.time()

    for path in _queue_files(claimed):
        try:
            stale = now - path.stat().st_mtime > STALE_CLAIM_SECONDS
        except FileNotFoundError:
            continue

        if stale:
            # Refresh the timestamp so another merge running at the
            # same moment does not treat it as abandoned as well.
            try:
                os.utime(path)
            except FileNotFoundError:
                continue

            paths.append(path)

    for path in _queue_files(inbox):
        target = claimed / path.name

        try:
            os.rename(path, target)
        except FileNotFoundError:
            continue  # Another Acorn window won the race.
        except OSError:
            if target.exists():
                continue
            raise

        try:
            os.utime(target)
        except FileNotFoundError:
            continue

        paths.append(target)

    claims = []

    for path in paths:
        try:
            record = parse(path)
        except FileNotFoundError:
            continue
        except Exception:
            _reject(path, inbox)
            continue

        claims.append(Claim(path, record, inbox))

    claims.sort(key=lambda c: (c.record.get("created") or "", c.ident))
    return claims


def merge(tasks, claims):
    """Combine queued captures with an existing Little List.

    Returns the new task list and the claims that added a task.
    Captures whose id is already present (a merge that completed
    before a crash) are skipped, so merging is idempotent.
    """

    existing = {task.get("id") for task in tasks}
    merged = list(tasks)
    added = []

    for item in claims:
        if item.ident in existing:
            continue

        existing.add(item.ident)

        merged.append({
            "id": item.ident,
            "text": item.text,
            "done": False,
            "category": "",
            "project_id": None,
        })

        added.append(item)

    return merged, added
