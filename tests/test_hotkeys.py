import ctypes
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from hotkeys import HotkeyManager, format_hotkey, normalize_hotkey, parse_hotkey

# Combinación que nadie usa, para las pruebas con el teclado real del sistema
UNUSED = "ctrl+alt+shift+f24"


@pytest.mark.parametrize("text, canonical", [
    ("ctrl+alt+s", "ctrl+alt+s"), ("Ctrl + Alt + S", "ctrl+alt+s"),
    ("alt+ctrl+s", "ctrl+alt+s"), ("control+shift+F9", "ctrl+shift+f9"),
    ("win+alt+d", "alt+win+d"), ("ctrl+alt+comma", "ctrl+alt+,"), ("ctrl+,", "ctrl+,"),
    ("Mayús+Ctrl+1", "ctrl+shift+1"), ("ctrl+alt+supr", "ctrl+alt+delete"), ("", ""),
    ("   ", ""),
])
def test_normalize(text, canonical):
    assert normalize_hotkey(text) == canonical


@pytest.mark.parametrize("text", ["s", "ctrl", "ctrl+alt", "ctrl+alt+s+d", "ctrl++s",
                                  "ctrl+alt+ñ", "ctrl+alt+f25", "hyper+s", "ctrl+alt+"])
def test_invalid(text):
    with pytest.raises(ValueError):
        normalize_hotkey(text)


def test_parse_and_format():
    assert parse_hotkey("ctrl+alt+s") == (0x0002 | 0x0001, ord("S"))
    assert parse_hotkey("shift+f1") == (0x0004, 0x70)
    assert parse_hotkey("ctrl+,") == (0x0002, 0xBC)
    assert format_hotkey("alt+ctrl+s") == "Ctrl+Alt+S"
    assert format_hotkey("ctrl+shift+pageup") == "Ctrl+Shift+RePág"
    with pytest.raises(ValueError):
        parse_hotkey("")


# ---- con el sistema real ------------------------------------------------------------
KEYEVENTF_KEYUP = 0x0002
VK = {"ctrl": 0x11, "alt": 0x12, "shift": 0x10, "f24": 0x87}


def press(*keys):
    user32 = ctypes.windll.user32
    try:
        for k in keys:
            user32.keybd_event(VK[k], 0, 0, 0)
    finally:
        for k in reversed(keys):
            user32.keybd_event(VK[k], 0, KEYEVENTF_KEYUP, 0)


def test_hotkey_fires_callback():
    fired = threading.Event()
    hk = HotkeyManager()
    try:
        assert hk.start({UNUSED: fired.set}) == {UNUSED: True}
        press("ctrl", "alt", "shift", "f24")
        assert fired.wait(3), "el atajo no llegó"
    finally:
        hk.stop()


def test_taken_hotkey_is_reported_not_fatal():
    first, second = HotkeyManager(), HotkeyManager()
    try:
        assert first.start({UNUSED: lambda: None}) == {UNUSED: True}
        assert second.start({UNUSED: lambda: None}) == {UNUSED: False}
    finally:
        first.stop()
        second.stop()


def test_stop_releases_the_hotkey():
    hk = HotkeyManager()
    assert hk.start({UNUSED: lambda: None})[UNUSED]
    hk.stop()
    other = HotkeyManager()
    try:
        assert other.start({UNUSED: lambda: None})[UNUSED]
    finally:
        other.stop()


def test_restart_replaces_bindings_and_stop_is_idempotent():
    calls = []
    hk = HotkeyManager()
    try:
        hk.start({UNUSED: lambda: calls.append("viejo")})
        hk.start({UNUSED: lambda: calls.append("nuevo")})
        press("ctrl", "alt", "shift", "f24")
        deadline = time.monotonic() + 3
        while not calls and time.monotonic() < deadline:
            time.sleep(0.02)
        assert calls == ["nuevo"]
    finally:
        hk.stop()
        hk.stop()
    assert HotkeyManager().start({}) == {}


def test_callback_errors_do_not_kill_the_thread():
    fired = threading.Event()
    state = {"n": 0}

    def flaky():
        state["n"] += 1
        if state["n"] == 1:
            raise RuntimeError("boom")
        fired.set()

    hk = HotkeyManager()
    try:
        hk.start({UNUSED: flaky})
        press("ctrl", "alt", "shift", "f24")
        time.sleep(0.3)
        press("ctrl", "alt", "shift", "f24")
        assert fired.wait(3)
    finally:
        hk.stop()
