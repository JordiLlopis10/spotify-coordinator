"""La app ante Windows: su nombre y su icono en vez de los de Python.

La app corre con pythonw.exe, así que sin esto Windows la presenta como «Python»: icono de
Python en la barra de tareas y en las ventanas, y «Python» como remitente de las notificaciones.
`use_app_identity()` le da un AppUserModelID propio (registrado en HKCU con su nombre e icono),
y `app_icon()` es el .ico para las ventanas (Tk y la de configuración) y los accesos directos.

Los avisos clásicos de la bandeja (Shell_NotifyIcon) salen siempre como «Python», aunque el
proceso tenga su AppUserModelID: `show_toast()` usa las notificaciones de Windows (WinRT), que sí
salen con el nombre y el icono registrados.
"""
from __future__ import annotations

import ctypes
import logging
import winreg
from pathlib import Path
from xml.sax.saxutils import escape

log = logging.getLogger("app")

APP_ID = "SpotifyCoordinator.App"
APP_NAME = "Spotify Coordinator"
HERE = Path(__file__).resolve().parent
ICON_ICO = HERE / "app.ico"
ICON_PNG = HERE / "app.png"
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
REGISTRY_KEY = rf"Software\Classes\AppUserModelId\{APP_ID}"


def app_icon() -> Path:
    """app.ico (y app.png) con el logo de la app; se generan la primera vez."""
    if not (ICON_ICO.exists() and ICON_PNG.exists()):
        from system_tray import make_app_icon

        image = make_app_icon(256)
        image.save(ICON_ICO, format="ICO", sizes=ICO_SIZES)
        image.save(ICON_PNG, format="PNG")
    return ICON_ICO


def use_app_identity() -> None:
    """Llamar al empezar, antes de crear ventanas o el icono de la bandeja. Si algo falla, la
    app sigue igual (solo se vería el icono de Python)."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (OSError, AttributeError) as exc:
        log.debug("Sin AppUserModelID propio: %s", exc)
    try:
        app_icon()
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
            winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, str(ICON_PNG))
    except OSError as exc:
        log.debug("No se pudo registrar el nombre y el icono de la app: %s", exc)


def toast_xml(title: str, message: str) -> str:
    """El aviso en el XML de Windows; el texto va escapado (un < o un & no lo rompen)."""
    return ("<toast><visual><binding template='ToastGeneric'>"
            f"<text>{escape(title)}</text><text>{escape(message)}</text>"
            "</binding></visual></toast>")


def _notifier():
    from winrt.windows.ui.notifications import ToastNotificationManager

    return ToastNotificationManager.create_toast_notifier_with_id(APP_ID)


def show_toast(title: str, message: str) -> bool:
    """Aviso de Windows con el nombre y el icono de la app. False si no se pudo: quien llama usa
    entonces el aviso clásico de la bandeja."""
    try:
        from winrt.windows.data.xml.dom import XmlDocument
        from winrt.windows.ui.notifications import ToastNotification

        doc = XmlDocument()
        doc.load_xml(toast_xml(title, message))
        _notifier().show(ToastNotification(doc))
        return True
    except Exception as exc:  # noqa: BLE001 - WinRT puede fallar de muchas formas; hay plan B
        log.debug("Aviso de Windows no disponible (%s); uso el de la bandeja", exc)
        return False
