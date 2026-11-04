"""¿Hay delante un programa a pantalla completa (un juego, una presentación)?

Mientras lo haya, la app no saca ninguna ventana encima: sacaba del juego a quien estaba jugando.
Se lo pregunta a Windows, que es lo mismo que mira para callar sus propias notificaciones, y
detecta también los juegos en «pantalla completa sin bordes». Los navegadores no cuentan: un
vídeo a pantalla completa no se minimiza por una ventana encima, y ahí el botón hace falta.
"""
from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes
from pathlib import Path
from typing import Iterable

log = logging.getLogger("fullscreen")

# QUERY_USER_NOTIFICATION_STATE: pantalla completa, Direct3D exclusivo, presentación y app de la Store
FULLSCREEN_STATES = frozenset({2, 3, 4, 7})
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def notification_state() -> int:
    """El estado que da Windows; 0 si no se puede saber."""
    state = ctypes.c_int()
    try:
        result = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    except (OSError, AttributeError):
        return 0
    return state.value if result == 0 else 0


def foreground_exe() -> str:
    """Nombre en minúsculas del .exe de la ventana en primer plano ("" si no se puede saber)."""
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    pid = wintypes.DWORD()
    if not user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid)):
        return ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buffer))
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return ""
        return Path(buffer.value).name.lower()
    finally:
        kernel32.CloseHandle(handle)


def fullscreen_app(ignore: Iterable[str] = ()) -> bool:
    """True si hay un programa a pantalla completa delante, salvo los .exe de `ignore`."""
    if notification_state() not in FULLSCREEN_STATES:
        return False
    return foreground_exe() not in {name.lower() for name in ignore}
