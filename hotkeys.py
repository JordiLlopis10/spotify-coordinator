"""Atajos de teclado globales (funcionan aunque el foco esté en el navegador).

Se registran con RegisterHotKey en un hilo propio con su bucle de mensajes; los
callbacks se llaman desde ese hilo. Los atajos se escriben como "ctrl+alt+s".
"""
from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import wintypes
from typing import Callable

from i18n import N_, _

log = logging.getLogger("hotkeys")

MODIFIERS = {"ctrl": 0x0002, "alt": 0x0001, "shift": 0x0004, "win": 0x0008}  # orden canónico
_MOD_ALIASES = {"control": "ctrl", "ctl": "ctrl", "mayus": "shift", "mayús": "shift",
                "windows": "win", "super": "win"}
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
PM_NOREMOVE = 0x0000

KEYS: dict[str, int] = {
    **{c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"},
    **{f"f{n}": 0x6F + n for n in range(1, 25)},  # F1 = 0x70
    "space": 0x20, "pause": 0x13, "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, ",": 0xBC, ".": 0xBE, "-": 0xBD,
}
_KEY_ALIASES = {"comma": ",", "coma": ",", "period": ".", "punto": ".", "minus": "-",
                "espacio": "space", "supr": "delete", "del": "delete", "ins": "insert",
                "inicio": "home", "fin": "end", "repag": "pageup", "avpag": "pagedown"}


def normalize_hotkey(text: str) -> str:
    """"Ctrl + Alt + S" -> "ctrl+alt+s"; "" -> "" (sin atajo). ValueError si no es válido.

    Hace falta al menos un modificador (ctrl, alt, shift, win) y exactamente una tecla.
    """
    text = text.strip().lower()
    if not text:
        return ""
    parts = [p.strip() for p in text.split("+")]
    if any(not p for p in parts):
        raise ValueError(_("Atajo mal escrito: {text}").format(text=repr(text)))
    mods: set[str] = set()
    keys: list[str] = []
    for part in parts:
        part = _MOD_ALIASES.get(part, part)
        if part in MODIFIERS:
            mods.add(part)
        else:
            keys.append(_KEY_ALIASES.get(part, part))
    if len(keys) != 1 or keys[0] not in KEYS:
        raise ValueError(_("Atajo con una tecla no válida: {text}").format(text=repr(text)))
    if not mods:
        raise ValueError(_("El atajo necesita Ctrl, Alt, Shift o Win: {text}")
                         .format(text=repr(text)))
    return "+".join([m for m in MODIFIERS if m in mods] + keys)


def parse_hotkey(text: str) -> tuple[int, int]:
    """Atajo -> (modificadores, código de tecla virtual) para RegisterHotKey."""
    canonical = normalize_hotkey(text)
    if not canonical:
        raise ValueError(_("Atajo vacío"))
    *mods, key = canonical.split("+")
    flags = 0
    for mod in mods:
        flags |= MODIFIERS[mod]
    return flags, KEYS[key]


def format_hotkey(text: str) -> str:
    """"ctrl+alt+s" -> "Ctrl+Alt+S" (para menús y mensajes)."""
    names = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win", "space": N_("Espacio"),
             "pageup": N_("RePág"), "pagedown": N_("AvPág"), "delete": N_("Supr"),
             "insert": "Insert", "home": N_("Inicio"), "end": N_("Fin"), "pause": N_("Pausa")}
    return "+".join(_(names[p]) if p in names else p.upper()
                    for p in normalize_hotkey(text).split("+"))


class HotkeyManager:
    def __init__(self) -> None:
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT,
                                                wintypes.UINT]
        self._user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                             wintypes.UINT, wintypes.UINT]
        self._user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                              wintypes.UINT, wintypes.UINT, wintypes.UINT]
        self._user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT,
                                                    wintypes.WPARAM, wintypes.LPARAM]
        self._thread: threading.Thread | None = None
        self._thread_id = 0

    def start(self, bindings: dict[str, Callable[[], None]]) -> dict[str, bool]:
        """Registra {atajo: callback} (sustituye los anteriores). Devuelve {atajo: registrado}.

        Un atajo que ya usa otro programa no se registra (se avisa en el log).
        """
        self.stop()
        if not bindings:
            return {}
        results: dict[str, bool] = {}
        ready = threading.Event()

        def run() -> None:
            user32 = self._user32
            msg = wintypes.MSG()
            # Crea la cola de mensajes del hilo antes de que stop() pueda escribir en ella.
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_NOREMOVE)
            self._thread_id = threading.get_native_id()
            callbacks: dict[int, Callable[[], None]] = {}
            for ident, (combo, callback) in enumerate(bindings.items(), start=1):
                mods, vk = parse_hotkey(combo)
                if user32.RegisterHotKey(None, ident, mods | MOD_NOREPEAT, vk):
                    callbacks[ident] = callback
                    results[combo] = True
                    log.info("Atajo registrado: %s", format_hotkey(combo))
                else:
                    results[combo] = False
                    log.warning("No se pudo registrar el atajo %s (¿lo usa otro programa?): "
                                "error %d", format_hotkey(combo), ctypes.get_last_error())
            ready.set()
            try:
                while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    if msg.message == WM_HOTKEY and msg.wParam in callbacks:
                        try:
                            callbacks[msg.wParam]()
                        except Exception:
                            log.exception("Error en el atajo de teclado")
            finally:
                for ident in callbacks:
                    user32.UnregisterHotKey(None, ident)

        self._thread = threading.Thread(target=run, name="hotkeys", daemon=True)
        self._thread.start()
        ready.wait(5)
        return dict(results)

    def stop(self) -> None:
        thread, self._thread = self._thread, None
        if thread is None:
            return
        self._user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        thread.join(timeout=5)
