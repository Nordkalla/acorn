"""Platform services for Pocket Acorn.

Everything operating-system specific lives here, behind a small
interface, so the capture window itself stays portable:

    services = current()
    services.before_app()           # before QApplication exists
    services.after_app()            # after QApplication exists
    services.hotkey                 # .register(text), .unregister()
    services.focus                  # .remember(), .restore()
    services.login_item             # .enabled(), .set_enabled(bool)
    launch_agents_dir(), log_dir()  # macOS LaunchAgent locations
    services.configure_window(w)    # float over every space
    services.activate(w)            # bring the capture window forward

macOS uses Carbon's RegisterEventHotKey, which needs no
Accessibility or Input Monitoring permission. Windows uses
RegisterHotKey. Both are reached through ctypes, so Pocket Acorn adds
no dependencies beyond PySide6.

Importing this module has no side effects.
"""

import ctypes
import os
import plistlib
import sys
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence


ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "acorn_pocket.py"

SETTINGS_ORG = "Acorn"
SETTINGS_APP = "DevelopmentNotebook"
SHORTCUT_KEY = "shortcuts/pocket_capture"
LOGIN_KEY = "pocket/launch_at_login"

# Qt's portable "Ctrl" is the Command key on macOS.
#   macOS:   Command + Shift + Space
#   Windows: Alt + Shift + Space
DEFAULT_SHORTCUT = (
    "Ctrl+Shift+Space" if sys.platform == "darwin"
    else "Alt+Shift+Space"
)

PORTABLE = QKeySequence.SequenceFormat.PortableText
NATIVE = QKeySequence.SequenceFormat.NativeText

K = Qt.Key
M = Qt.KeyboardModifier


# macOS LaunchAgents. Overridable so tests never touch the real ones.
LAUNCHD_PREFIX = os.environ.get("ACORN_LAUNCHD_PREFIX") or "com.nordkalla.acorn"
POCKET_LABEL = LAUNCHD_PREFIX + ".pocket"
MENUBAR_LABEL = LAUNCHD_PREFIX + ".menubar"

# Passed on to launchd jobs, so an isolated test instance stays isolated.
TEST_ENVIRONMENT = (
    "ACORN_POCKET_INSTANCE", "ACORN_POCKET_INBOX", "ACORN_POCKET_DRY",
    "ACORN_RUNTIME_DIR", "ACORN_LAUNCHD_PREFIX", "ACORN_LAUNCH_AGENTS",
    "ACORN_LOG_DIR",
)


def launch_agents_dir():
    return Path(
        os.environ.get("ACORN_LAUNCH_AGENTS")
        or Path.home() / "Library" / "LaunchAgents"
    )


def log_dir():
    return Path(
        os.environ.get("ACORN_LOG_DIR")
        or Path.home() / "Library" / "Logs" / "Acorn"
    )


def job_environment():
    environment = {
        key: os.environ[key] for key in TEST_ENVIRONMENT
        if os.environ.get(key)
    }

    # A dry (test) instance must not open real windows either.
    if environment.get("ACORN_POCKET_DRY") == "1":
        environment["QT_QPA_PLATFORM"] = os.environ.get(
            "QT_QPA_PLATFORM", "offscreen"
        )

    return environment


def parse_shortcut(text):
    """Return (key, modifiers) for a portable shortcut, or None."""

    sequence = QKeySequence.fromString(text or "", PORTABLE)

    if sequence.isEmpty():
        return None

    combination = sequence[0]
    return combination.key(), combination.keyboardModifiers()


def display_shortcut(text):
    sequence = QKeySequence.fromString(text or "", PORTABLE)
    return sequence.toString(NATIVE) or "none"


def shortcut_problem(text, hotkey):
    """Explain why a shortcut cannot be used, or return None."""

    parsed = parse_shortcut(text)

    if parsed is None:
        return None  # Empty: Pocket's shortcut is switched off.

    key, modifiers = parsed

    function_key = K.Key_F1.value <= key.value <= K.Key_F35.value
    required = M.ControlModifier | M.AltModifier | M.MetaModifier

    if not (modifiers & required) and not function_key:
        return (
            "Add " + (
                "Command, Option or Control"
                if sys.platform == "darwin"
                else "Ctrl, Alt or Win"
            ) + " so ordinary typing is not captured."
        )

    if not hotkey.supports(key):
        return "That key cannot be used as a system-wide shortcut."

    return None


def fourcc(code):
    return int.from_bytes(code.encode("ascii"), "big")


# ---------------------------------------------------------------- base


class Hotkey(QObject):
    """A single system-wide shortcut. Emits activated on press."""

    activated = Signal()

    def supports(self, key):
        return False

    def register(self, text):
        return False, "System-wide shortcuts are not supported here yet."

    def unregister(self):
        pass


class FocusKeeper:
    """Remembers the application that was in front, to return to it."""

    def remember(self):
        pass

    def restore(self):
        pass


class LoginItem:

    def enabled(self):
        return False

    def set_enabled(self, enabled):
        return False, "Launch at login is not supported here yet."

    def ensure(self, enabled):
        """Make the login item match the setting, quietly."""
        if bool(enabled) == self.enabled():
            return True, ""
        return self.set_enabled(enabled)


def pocket_command(python=None):
    return [python or sys.executable, str(SCRIPT), "--background"]


class Services:
    name = "unsupported"

    def __init__(self):
        self.hotkey = Hotkey()
        self.focus = FocusKeeper()
        self.login_item = LoginItem()

    def before_app(self):
        pass

    def after_app(self):
        pass

    def configure_window(self, widget):
        pass

    def activate(self, widget):
        widget.raise_()
        widget.activateWindow()


# --------------------------------------------------------------- macOS


MAC_KEYCODES = {
    # Physical positions on an ANSI keyboard.
    K.Key_A: 0x00, K.Key_S: 0x01, K.Key_D: 0x02, K.Key_F: 0x03,
    K.Key_H: 0x04, K.Key_G: 0x05, K.Key_Z: 0x06, K.Key_X: 0x07,
    K.Key_C: 0x08, K.Key_V: 0x09, K.Key_B: 0x0B, K.Key_Q: 0x0C,
    K.Key_W: 0x0D, K.Key_E: 0x0E, K.Key_R: 0x0F, K.Key_Y: 0x10,
    K.Key_T: 0x11, K.Key_1: 0x12, K.Key_2: 0x13, K.Key_3: 0x14,
    K.Key_4: 0x15, K.Key_6: 0x16, K.Key_5: 0x17, K.Key_Equal: 0x18,
    K.Key_9: 0x19, K.Key_7: 0x1A, K.Key_Minus: 0x1B, K.Key_8: 0x1C,
    K.Key_0: 0x1D, K.Key_BracketRight: 0x1E, K.Key_O: 0x1F,
    K.Key_U: 0x20, K.Key_BracketLeft: 0x21, K.Key_I: 0x22,
    K.Key_P: 0x23, K.Key_Return: 0x24, K.Key_L: 0x25, K.Key_J: 0x26,
    K.Key_Apostrophe: 0x27, K.Key_K: 0x28, K.Key_Semicolon: 0x29,
    K.Key_Backslash: 0x2A, K.Key_Comma: 0x2B, K.Key_Slash: 0x2C,
    K.Key_N: 0x2D, K.Key_M: 0x2E, K.Key_Period: 0x2F,
    K.Key_Tab: 0x30, K.Key_Space: 0x31, K.Key_QuoteLeft: 0x32,
    K.Key_Backspace: 0x33, K.Key_Escape: 0x35,
    K.Key_F1: 0x7A, K.Key_F2: 0x78, K.Key_F3: 0x63, K.Key_F4: 0x76,
    K.Key_F5: 0x60, K.Key_F6: 0x61, K.Key_F7: 0x62, K.Key_F8: 0x64,
    K.Key_F9: 0x65, K.Key_F10: 0x6D, K.Key_F11: 0x67,
    K.Key_F12: 0x6F, K.Key_F13: 0x69, K.Key_F14: 0x6B,
    K.Key_F15: 0x71, K.Key_F16: 0x6A, K.Key_F17: 0x40,
    K.Key_F18: 0x4F, K.Key_F19: 0x50, K.Key_F20: 0x5A,
    K.Key_Home: 0x73, K.Key_PageUp: 0x74, K.Key_Delete: 0x75,
    K.Key_End: 0x77, K.Key_PageDown: 0x79, K.Key_Left: 0x7B,
    K.Key_Right: 0x7C, K.Key_Down: 0x7D, K.Key_Up: 0x7E,
}


class _EventHotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]


class _EventTypeSpec(ctypes.Structure):
    _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]


_EventHandlerProc = ctypes.CFUNCTYPE(
    ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
)


class ObjC:
    """Just enough of the Objective-C runtime, through ctypes."""

    def __init__(self):
        ctypes.CDLL(
            "/System/Library/Frameworks/AppKit.framework/AppKit"
        )
        self.lib = ctypes.CDLL("/usr/lib/libobjc.A.dylib")

        self.lib.objc_getClass.restype = ctypes.c_void_p
        self.lib.objc_getClass.argtypes = [ctypes.c_char_p]
        self.lib.sel_registerName.restype = ctypes.c_void_p
        self.lib.sel_registerName.argtypes = [ctypes.c_char_p]

        self.address = ctypes.cast(
            self.lib.objc_msgSend, ctypes.c_void_p
        ).value

        self.prototypes = {}

    def cls(self, name):
        return self.lib.objc_getClass(name.encode())

    def sel(self, name):
        return self.lib.sel_registerName(name.encode())

    def send(self, receiver, selector, *args,
             restype=ctypes.c_void_p, argtypes=()):
        if not receiver:
            return None

        # objc_msgSend must be called through a fixed prototype on
        # Apple silicon, never as a variadic function.
        signature = (restype, tuple(argtypes))

        if signature not in self.prototypes:
            self.prototypes[signature] = ctypes.CFUNCTYPE(
                restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes
            )(self.address)

        return self.prototypes[signature](
            receiver, self.sel(selector), *args
        )

    def responds(self, receiver, selector):
        return bool(self.send(
            receiver, "respondsToSelector:", self.sel(selector),
            restype=ctypes.c_bool, argtypes=(ctypes.c_void_p,)
        ))


class MacHotkey(Hotkey):

    SIGNATURE = fourcc("AcPk")
    HOTKEY_ID = 1

    kEventClassKeyboard = fourcc("keyb")
    kEventHotKeyPressed = 6
    kEventParamDirectObject = fourcc("----")
    typeEventHotKeyID = fourcc("hkid")
    kEventHotKeyExclusive = 1 << 0

    cmdKey = 1 << 8
    shiftKey = 1 << 9
    optionKey = 1 << 11
    controlKey = 1 << 12

    def __init__(self):
        super().__init__()

        self.carbon = None
        self.reference = None
        self.handler = None

    def _load(self):
        if self.carbon is not None:
            return

        carbon = ctypes.CDLL(
            "/System/Library/Frameworks/Carbon.framework/Carbon"
        )

        carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
        carbon.GetApplicationEventTarget.argtypes = []

        carbon.InstallEventHandler.restype = ctypes.c_int32
        carbon.InstallEventHandler.argtypes = [
            ctypes.c_void_p, _EventHandlerProc, ctypes.c_ulong,
            ctypes.POINTER(_EventTypeSpec), ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
        ]

        carbon.GetEventParameter.restype = ctypes.c_int32
        carbon.GetEventParameter.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p,
            ctypes.c_void_p,
        ]

        carbon.RegisterEventHotKey.restype = ctypes.c_int32
        carbon.RegisterEventHotKey.argtypes = [
            ctypes.c_uint32, ctypes.c_uint32, _EventHotKeyID,
            ctypes.c_void_p, ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_void_p),
        ]

        carbon.UnregisterEventHotKey.restype = ctypes.c_int32
        carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]

        # Keep a reference: ctypes callbacks must outlive their use.
        self.handler = _EventHandlerProc(self._on_event)

        spec = _EventTypeSpec(
            self.kEventClassKeyboard, self.kEventHotKeyPressed
        )
        handler_ref = ctypes.c_void_p()

        status = carbon.InstallEventHandler(
            carbon.GetApplicationEventTarget(), self.handler, 1,
            ctypes.byref(spec), None, ctypes.byref(handler_ref),
        )

        if status != 0:
            raise OSError(f"InstallEventHandler failed ({status})")

        self.carbon = carbon

    def _on_event(self, call_ref, event, user_data):
        try:
            hotkey = _EventHotKeyID()

            status = self.carbon.GetEventParameter(
                event, self.kEventParamDirectObject,
                self.typeEventHotKeyID, None,
                ctypes.sizeof(hotkey), None, ctypes.byref(hotkey),
            )

            if status != 0 or hotkey.signature != self.SIGNATURE:
                return -9874  # eventNotHandledErr

            # Leave the Carbon callback before touching widgets.
            QTimer.singleShot(0, self.activated.emit)
            return 0

        except Exception:
            return -9874

    def supports(self, key):
        return key in MAC_KEYCODES

    def register(self, text):
        self.unregister()

        parsed = parse_shortcut(text)

        if parsed is None:
            return True, "Pocket Acorn's shortcut is switched off."

        key, modifiers = parsed

        if key not in MAC_KEYCODES:
            return False, "That key cannot be used as a system-wide shortcut."

        flags = 0

        if modifiers & M.ControlModifier:
            flags |= self.cmdKey
        if modifiers & M.ShiftModifier:
            flags |= self.shiftKey
        if modifiers & M.AltModifier:
            flags |= self.optionKey
        if modifiers & M.MetaModifier:
            flags |= self.controlKey

        try:
            self._load()
        except OSError as exc:
            return False, str(exc)

        reference = ctypes.c_void_p()

        status = self.carbon.RegisterEventHotKey(
            MAC_KEYCODES[key], flags,
            _EventHotKeyID(self.SIGNATURE, self.HOTKEY_ID),
            self.carbon.GetApplicationEventTarget(),
            self.kEventHotKeyExclusive, ctypes.byref(reference),
        )

        if status != 0:
            return False, (
                display_shortcut(text)
                + " is already used by another application."
                if status == -9878 else
                f"The shortcut could not be registered ({status})."
            )

        self.reference = reference
        return True, ""

    def unregister(self):
        if self.reference is not None:
            self.carbon.UnregisterEventHotKey(self.reference)
            self.reference = None


class MacFocus(FocusKeeper):

    NSApplicationActivateIgnoringOtherApps = 1 << 1

    def __init__(self, objc):
        self.objc = objc
        self.previous = None

    def remember(self):
        self._release()

        objc = self.objc
        workspace = objc.send(objc.cls("NSWorkspace"), "sharedWorkspace")
        front = objc.send(workspace, "frontmostApplication")

        if not front:
            return

        pid = objc.send(
            front, "processIdentifier", restype=ctypes.c_int
        )

        if pid == os.getpid():
            return

        self.previous = objc.send(front, "retain")

    def restore(self):
        objc = self.objc
        app = objc.send(objc.cls("NSApplication"), "sharedApplication")
        previous = self.previous
        self.previous = None

        if previous:
            terminated = objc.send(
                previous, "isTerminated", restype=ctypes.c_bool
            )

            if not terminated:
                # macOS 14+: hand activation over cooperatively.
                if objc.responds(app, "yieldActivationToApplication:"):
                    objc.send(
                        app, "yieldActivationToApplication:", previous,
                        restype=None, argtypes=(ctypes.c_void_p,)
                    )

                objc.send(
                    previous, "activateWithOptions:",
                    self.NSApplicationActivateIgnoringOtherApps,
                    restype=ctypes.c_bool, argtypes=(ctypes.c_ulong,)
                )

            objc.send(previous, "release", restype=None)

        def still_in_front():
            # Fall back to hiding Pocket, which lets macOS bring the
            # next application forward.
            if objc.send(app, "isActive", restype=ctypes.c_bool):
                objc.send(
                    app, "hide:", None,
                    restype=None, argtypes=(ctypes.c_void_p,)
                )

        QTimer.singleShot(150, still_in_front)

    def _release(self):
        if self.previous:
            self.objc.send(self.previous, "release", restype=None)
        self.previous = None


class MacLoginItem(LoginItem):
    """Pocket Acorn's user LaunchAgent.

    The agent stays installed whether or not Pocket starts at login:
    Launch at Login only flips RunAtLoad. launchd therefore always
    knows the job, so Start, Stop and Restart work the same way, and
    status comes from launchd rather than from guesswork.

    KeepAlive restarts Pocket only after a crash (a signal such as
    SIGSEGV or SIGABRT). A deliberate quit, Stop, SIGTERM or force
    quit is respected and never triggers an automatic restart.
    """

    @property
    def label(self):
        return POCKET_LABEL

    @property
    def path(self):
        return launch_agents_dir() / f"{self.label}.plist"

    def definition(self, enabled=True):
        log = str(log_dir() / "pocket.log")

        definition = {
            "Label": self.label,
            # sys.executable, unresolved, keeps the virtual env.
            "ProgramArguments": pocket_command(),
            "WorkingDirectory": str(ROOT),
            "RunAtLoad": bool(enabled),
            "KeepAlive": {"Crashed": True},
            "ProcessType": "Interactive",
            "LimitLoadToSessionType": "Aqua",
            "StandardOutPath": log,
            "StandardErrorPath": log,
        }

        environment = job_environment()

        if environment:
            definition["EnvironmentVariables"] = environment

        return definition

    def current(self):
        try:
            return plistlib.loads(self.path.read_bytes())
        except Exception:
            return None

    def enabled(self):
        current = self.current()
        return bool(current and current.get("RunAtLoad"))

    def ensure(self, enabled):
        current = self.current()

        if current == self.definition(enabled):
            return True, ""

        # Never create an agent just to say "do not start": after an
        # uninstall, Pocket must not quietly reinstall itself.
        if not enabled and current is None:
            return True, ""

        return self.set_enabled(enabled)

    def set_enabled(self, enabled):
        try:
            definition = self.definition(enabled)
            Path(definition["StandardErrorPath"]).parent.mkdir(
                parents=True, exist_ok=True
            )
            write_plist(self.path, definition)
            return True, ""

        except OSError as exc:
            return False, f"Launch at login could not be changed: {exc}"

    def remove(self):
        self.path.unlink(missing_ok=True)


def write_plist(path, definition):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    temporary = path.with_suffix(".plist.tmp")
    temporary.write_bytes(plistlib.dumps(definition))
    os.replace(temporary, path)


class MacServices(Services):
    name = "macos"

    NSApplicationActivationPolicyAccessory = 1

    CanJoinAllSpaces = 1 << 0
    IgnoresCycle = 1 << 6
    FullScreenAuxiliary = 1 << 8

    def __init__(self):
        self.objc = None
        self.hotkey = MacHotkey()
        self.focus = FocusKeeper()
        self.login_item = MacLoginItem()

    def before_app(self):
        # Stop Qt turning Pocket into a Dock application at startup.
        os.environ.setdefault(
            "QT_MAC_DISABLE_FOREGROUND_APPLICATION_TRANSFORM", "1"
        )

    def after_app(self):
        from PySide6.QtGui import QGuiApplication

        # Offscreen (tests) windows are not NSViews: stay out of AppKit.
        if QGuiApplication.platformName() != "cocoa":
            return

        try:
            self.objc = ObjC()
        except OSError:
            return

        app = self.objc.send(
            self.objc.cls("NSApplication"), "sharedApplication"
        )

        # A background accessory: no Dock icon and no menu bar.
        self.objc.send(
            app, "setActivationPolicy:",
            self.NSApplicationActivationPolicyAccessory,
            restype=ctypes.c_bool, argtypes=(ctypes.c_long,)
        )

        self.focus = MacFocus(self.objc)

    def _nswindow(self, widget):
        if self.objc is None:
            return None

        view = ctypes.c_void_p(int(widget.winId()))
        return self.objc.send(view, "window")

    def configure_window(self, widget):
        window = self._nswindow(widget)

        if not window:
            return

        self.objc.send(
            window, "setCollectionBehavior:",
            self.CanJoinAllSpaces | self.IgnoresCycle
            | self.FullScreenAuxiliary,
            restype=None, argtypes=(ctypes.c_ulong,)
        )

        # Pocket hides itself on deactivation so it can keep a draft.
        self.objc.send(
            window, "setHidesOnDeactivate:", False,
            restype=None, argtypes=(ctypes.c_bool,)
        )

    def activate(self, widget):
        if self.objc is not None:
            app = self.objc.send(
                self.objc.cls("NSApplication"), "sharedApplication"
            )
            self.objc.send(
                app, "activateIgnoringOtherApps:", True,
                restype=None, argtypes=(ctypes.c_bool,)
            )

        super().activate(widget)


# ------------------------------------------------------------- Windows


WIN_VIRTUAL_KEYS = {
    K.Key_Space: 0x20, K.Key_Return: 0x0D, K.Key_Enter: 0x0D,
    K.Key_Tab: 0x09, K.Key_Backspace: 0x08, K.Key_Escape: 0x1B,
    K.Key_PageUp: 0x21, K.Key_PageDown: 0x22, K.Key_End: 0x23,
    K.Key_Home: 0x24, K.Key_Left: 0x25, K.Key_Up: 0x26,
    K.Key_Right: 0x27, K.Key_Down: 0x28, K.Key_Insert: 0x2D,
    K.Key_Delete: 0x2E, K.Key_QuoteLeft: 0xC0, K.Key_Minus: 0xBD,
    K.Key_Equal: 0xBB, K.Key_BracketLeft: 0xDB,
    K.Key_BracketRight: 0xDD, K.Key_Backslash: 0xDC,
    K.Key_Semicolon: 0xBA, K.Key_Apostrophe: 0xDE,
    K.Key_Comma: 0xBC, K.Key_Period: 0xBE, K.Key_Slash: 0xBF,
}

for _offset in range(26):
    WIN_VIRTUAL_KEYS[Qt.Key(K.Key_A.value + _offset)] = 0x41 + _offset

for _offset in range(10):
    WIN_VIRTUAL_KEYS[Qt.Key(K.Key_0.value + _offset)] = 0x30 + _offset

for _offset in range(24):
    WIN_VIRTUAL_KEYS[Qt.Key(K.Key_F1.value + _offset)] = 0x70 + _offset


class WindowsHotkey(Hotkey):

    HOTKEY_ID = 0xACE1
    WM_HOTKEY = 0x0312
    MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN = 0x1, 0x2, 0x4, 0x8
    MOD_NOREPEAT = 0x4000
    ERROR_HOTKEY_ALREADY_REGISTERED = 1409

    def __init__(self):
        super().__init__()

        self.registered = False
        self.filter = None
        self.user32 = None

    def _load(self):
        if self.user32 is not None:
            return

        from ctypes import wintypes
        from PySide6.QtCore import QAbstractNativeEventFilter
        from PySide6.QtWidgets import QApplication

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.RegisterHotKey.argtypes = [
            wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT
        ]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.UnregisterHotKey.restype = wintypes.BOOL

        owner = self

        class Filter(QAbstractNativeEventFilter):
            def nativeEventFilter(self, event_type, message):
                if bytes(event_type) == b"windows_generic_MSG":
                    msg = wintypes.MSG.from_address(int(message))

                    if (
                        msg.message == owner.WM_HOTKEY
                        and msg.wParam == owner.HOTKEY_ID
                    ):
                        QTimer.singleShot(0, owner.activated.emit)
                        return True, 0

                return False, 0

        self.filter = Filter()
        QApplication.instance().installNativeEventFilter(self.filter)
        self.user32 = user32

    def supports(self, key):
        return key in WIN_VIRTUAL_KEYS

    def register(self, text):
        self.unregister()

        parsed = parse_shortcut(text)

        if parsed is None:
            return True, "Pocket Acorn's shortcut is switched off."

        key, modifiers = parsed

        if key not in WIN_VIRTUAL_KEYS:
            return False, "That key cannot be used as a system-wide shortcut."

        flags = self.MOD_NOREPEAT

        if modifiers & M.ControlModifier:
            flags |= self.MOD_CONTROL
        if modifiers & M.ShiftModifier:
            flags |= self.MOD_SHIFT
        if modifiers & M.AltModifier:
            flags |= self.MOD_ALT
        if modifiers & M.MetaModifier:
            flags |= self.MOD_WIN

        self._load()

        # A null window posts WM_HOTKEY to this (the GUI) thread.
        if not self.user32.RegisterHotKey(
            None, self.HOTKEY_ID, flags, WIN_VIRTUAL_KEYS[key]
        ):
            error = ctypes.get_last_error()
            return False, (
                display_shortcut(text)
                + " is already used by another application."
                if error == self.ERROR_HOTKEY_ALREADY_REGISTERED else
                f"The shortcut could not be registered ({error})."
            )

        self.registered = True
        return True, ""

    def unregister(self):
        if self.registered:
            self.user32.UnregisterHotKey(None, self.HOTKEY_ID)
            self.registered = False


class WindowsFocus(FocusKeeper):

    def __init__(self):
        self.user32 = ctypes.WinDLL("user32")
        self.user32.GetForegroundWindow.restype = ctypes.c_void_p
        self.user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        self.user32.IsWindow.argtypes = [ctypes.c_void_p]
        self.previous = None

    def remember(self):
        self.previous = self.user32.GetForegroundWindow()

    def restore(self):
        previous, self.previous = self.previous, None

        if previous and self.user32.IsWindow(previous):
            self.user32.SetForegroundWindow(previous)


class WindowsLoginItem(LoginItem):

    KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
    NAME = "AcornPocket"

    def command(self):
        python = Path(sys.executable)
        windowless = python.with_name("pythonw.exe")

        if windowless.exists():
            python = windowless

        return " ".join(
            f'"{part}"' if " " in part or "\\" in part else part
            for part in pocket_command(str(python))
        )

    def _value(self):
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.KEY) as key:
                return winreg.QueryValueEx(key, self.NAME)[0]
        except OSError:
            return None

    def enabled(self):
        return self._value() is not None

    def ensure(self, enabled):
        if enabled and self._value() == self.command():
            return True, ""
        if not enabled and not self.enabled():
            return True, ""
        return self.set_enabled(enabled)

    def set_enabled(self, enabled):
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, self.KEY, 0,
                winreg.KEY_SET_VALUE
            ) as key:
                if enabled:
                    winreg.SetValueEx(
                        key, self.NAME, 0, winreg.REG_SZ, self.command()
                    )
                else:
                    try:
                        winreg.DeleteValue(key, self.NAME)
                    except FileNotFoundError:
                        pass

            return True, ""

        except OSError as exc:
            return False, f"Launch at login could not be changed: {exc}"


class WindowsServices(Services):
    name = "windows"

    def __init__(self):
        self.hotkey = WindowsHotkey()
        self.focus = WindowsFocus()
        self.login_item = WindowsLoginItem()

    def after_app(self):
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "Nordkalla.Acorn.Pocket"
        )

    def activate(self, widget):
        # The process that received the hotkey may take the foreground.
        user32 = ctypes.WinDLL("user32")
        user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        user32.SetForegroundWindow(ctypes.c_void_p(int(widget.winId())))

        super().activate(widget)


def current():
    if sys.platform == "darwin":
        return MacServices()

    if os.name == "nt":
        return WindowsServices()

    return Services()
