"""Icono en la bandeja del sistema (pystray) con estado activo/pausado/error y menú.

pystray corre en su propio hilo (en win32 la ventana se crea y atiende dentro de
`Icon.run()`); los menús se ejecutan en ese hilo, así que los callbacks que abren
ventanas Tk deben pasar la petición al hilo de Tk. Los métodos públicos son seguros
desde cualquier hilo: los cambios del icono se encolan y los aplica el hilo de pystray
(se le avisa con un mensaje de Windows a su ventana). Así nunca se reconstruye el menú
desde otro hilo mientras está abierto en pantalla (pystray destruiría el que se ve).
"""
from __future__ import annotations

import ctypes
import logging
import math
import queue
import threading
import time
from ctypes import wintypes
from enum import Enum
from typing import Any, Callable

import pystray
from PIL import Image, ImageDraw

from dnd_dialogs import ASK as DND_ASK
from dnd_dialogs import PRESETS as DND_PRESETS
from dnd_manager import DoNotDisturbManager
from dnd_state import TIMED_DURATIONS, DoNotDisturbMode, DoNotDisturbState

log = logging.getLogger("tray")

APP_NAME = "Spotify Coordinator"
REFRESH_SECONDS = 15.0  # tooltip "quedan X min" y caducidad del DND sin otros eventos
ICON_SIZE = 64
MAX_TOOLTIP = 127       # límite de Windows (szTip)
MENU_RETRY_SECONDS = 1.0  # si el menú estaba abierto, se reconstruye al poco de cerrarlo
WM_APPLY = 0x0400 + 50  # WM_USER + 50 (pystray usa +10 y +11): "aplica lo pendiente"
GUI_POPUPMENUMODE = 0x0010


class _GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("hwndActive", wintypes.HWND), ("hwndFocus", wintypes.HWND),
                ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND),
                ("rcCaret", wintypes.RECT)]


def menu_open() -> bool:
    """¿Tiene el hilo actual un menú emergente abierto? (TrackPopupMenuEx en curso)."""
    info = _GUITHREADINFO(cbSize=ctypes.sizeof(_GUITHREADINFO))
    if not ctypes.windll.user32.GetGUIThreadInfo(threading.get_native_id(),
                                                 ctypes.byref(info)):
        return False
    return bool(info.flags & GUI_POPUPMENUMODE)


class TrayStatus(Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    ERROR = "error"


COLORS = {TrayStatus.ACTIVE: "#1db954", TrayStatus.PAUSED: "#f5b400",
          TrayStatus.ERROR: "#e5484d"}


def make_icon(status: TrayStatus) -> Image.Image:
    """Círculo de color con símbolo: ▶ activo, ❚❚ en pausa, ! error (dibujado a 4× y reducido)."""
    ss = 4
    size = ICON_SIZE * ss
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2 * ss, 2 * ss, size - 2 * ss, size - 2 * ss), fill=COLORS[status])
    c, r = size / 2, size * 0.2
    if status is TrayStatus.ACTIVE:
        d.polygon([(c - r * 0.75, c - r), (c - r * 0.75, c + r), (c + r, c)], fill="white")
    elif status is TrayStatus.PAUSED:
        w = r * 0.55
        d.rectangle((c - r * 0.85, c - r, c - r * 0.85 + w, c + r), fill="white")
        d.rectangle((c + r * 0.85 - w, c - r, c + r * 0.85, c + r), fill="white")
    else:
        w = r * 0.35
        d.rectangle((c - w, c - r * 1.15, c + w, c + r * 0.35), fill="white")
        d.ellipse((c - w, c + r * 0.65, c + w, c + r * 0.65 + 2 * w), fill="white")
    return img.resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS)


def format_minutes(minutes: int) -> str:
    """45 -> "45 min", 60 -> "1 h", 80 -> "1 h 20 min"."""
    hours, mins = divmod(minutes, 60)
    if not hours:
        return f"{mins} min"
    return f"{hours} h" + (f" {mins} min" if mins else "")


def dnd_duration_text(state: DoNotDisturbState) -> str:
    """Cómo se activó: "Durante 30 min", "Hasta las 15:30", "Hasta que termine el vídeo"."""
    if state.mode is DoNotDisturbMode.SESSION:
        return "Hasta que termine el vídeo"
    if state.mode is DoNotDisturbMode.UNTIL_TIME:
        return f"Hasta las {state.target_time}"
    minutes = state.minutes or int(TIMED_DURATIONS.get(state.mode, 0) // 60)
    return f"Durante {format_minutes(minutes)}"


def status_text(state: DoNotDisturbState | None, error: str | None, now: float) -> str:
    """Texto de estado para tooltip y "Estado" del menú."""
    if error:
        return f"Error: {error}"
    if state is None:
        return "Activo"
    if state.mode is DoNotDisturbMode.SESSION:
        return "En pausa hasta que termine el vídeo"
    if state.mode is DoNotDisturbMode.UNTIL_TIME:
        return f"En pausa hasta las {state.target_time}"
    remaining = math.ceil(max(0.0, (state.expires_at or now) - now) / 60)
    return f"En pausa (quedan {format_minutes(max(remaining, 1))})"


def tooltip(state: DoNotDisturbState | None, error: str | None, now: float) -> str:
    return f"{APP_NAME}: {status_text(state, error, now)}"[:MAX_TOOLTIP]


def status_of(state: DoNotDisturbState | None, error: str | None) -> TrayStatus:
    if error:
        return TrayStatus.ERROR
    return TrayStatus.PAUSED if state is not None else TrayStatus.ACTIVE


def transition_notice(old: tuple[TrayStatus, DoNotDisturbState | None],
                      new: tuple[TrayStatus, DoNotDisturbState | None],
                      error: str | None) -> tuple[str, str] | None:
    """(título, mensaje) de la notificación para un cambio de estado, o None."""
    (old_status, old_state), (new_status, new_state) = old, new
    if new_status is TrayStatus.ERROR:
        return ("Error", error or "") if old_status is not TrayStatus.ERROR else None
    if new_state is not None and new_state != old_state:
        return "No molestar activado", dnd_duration_text(new_state)
    if old_status is TrayStatus.PAUSED and new_status is TrayStatus.ACTIVE:
        return "Vigilancia reanudada", "El botón vuelve a aparecer al pausar el vídeo."
    if old_status is TrayStatus.ERROR and new_status is TrayStatus.ACTIVE:
        return "Funcionando de nuevo", "Vigilancia activa."
    return None


class SystemTrayIcon:
    def __init__(self, dnd: DoNotDisturbManager, *,
                 on_config: Callable[[], None],
                 on_stats: Callable[[], None],
                 on_exit: Callable[[], None],
                 on_dashboard: Callable[[], None] | None = None,
                 ask_dnd: Callable[[DoNotDisturbMode], None] | None = None,
                 notifications: bool = True,
                 clock: Callable[[], float] = time.time,
                 icon_factory: Callable[..., Any] = pystray.Icon) -> None:
        """`ask_dnd(modo)` abre el diálogo de "Otra duración…"/"Hasta las…" (sin él, no se
        ofrecen). Los callbacks se llaman desde el hilo de pystray."""
        self._dnd = dnd
        self._on_config, self._on_stats, self._on_exit = on_config, on_stats, on_exit
        self._on_dashboard = on_dashboard
        self.config_shortcut = ""  # p. ej. "Ctrl+Alt+S": se muestra junto a "Configuración…"
        self._ask_dnd = ask_dnd
        self.notifications = notifications
        self._clock = clock
        self._factory = icon_factory
        self._images = {s: make_icon(s) for s in TrayStatus}  # se generan una vez
        self._lock = threading.Lock()
        self._error: str | None = None
        self._can_post = False  # True con pystray win32 (ver start())
        self._shown: tuple[TrayStatus, DoNotDisturbState | None] | None = None
        self._icon: Any = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()  # adelanta el siguiente refresco (menú pendiente)
        self._refresher: threading.Thread | None = None
        self._calls: queue.Queue[Callable[[Any], None]] = queue.Queue()  # para el hilo de pystray
        self._menu_dirty = False  # no se pudo reconstruir (estaba abierto)
        dnd.add_listener(lambda state: self.refresh())

    # ---- ciclo de vida --------------------------------------------------
    def start(self) -> bool:
        """Crea el icono y lo muestra en segundo plano. False si no se pudo crear."""
        status, state = self._current()
        try:
            self._icon = self._factory(APP_NAME, self._images[status],
                                       tooltip(state, self._error, self._clock()),
                                       self.build_menu())
        except Exception:
            log.exception("No se pudo crear el icono de la bandeja")
            self._icon = None
            return False
        handlers = getattr(self._icon, "_message_handlers", None)
        self._can_post = isinstance(handlers, dict)  # pystray win32 (no un icono falso)
        if self._can_post:  # se atiende en el bucle de mensajes de su ventana
            handlers[WM_APPLY] = lambda wparam, lparam: self._apply_pending()
        self._shown = (status, state)
        self._stop.clear()
        self._wake.clear()
        self._thread = threading.Thread(target=self._run, name="tray", daemon=True)
        self._thread.start()
        self._refresher = threading.Thread(target=self._refresh_loop, name="tray-refresh",
                                           daemon=True)
        self._refresher.start()
        return True

    def stop(self) -> None:
        """Quita el icono de la bandeja y espera a sus hilos."""
        self._stop.set()
        self._wake.set()
        icon, self._icon = self._icon, None
        if icon is not None:
            try:
                icon.stop()
            except Exception:
                log.exception("Error al cerrar el icono de la bandeja")
        for thread in (self._thread, self._refresher):
            if thread is not None and thread is not threading.current_thread():
                thread.join(timeout=5)
        self._thread = self._refresher = None

    @property
    def running(self) -> bool:
        return self._icon is not None

    def _run(self) -> None:
        try:
            if self._can_post:
                self._icon.run(setup=self._on_ready)
            else:
                self._icon.run()
        except Exception:
            log.exception("El icono de la bandeja se cerró por un error")

    def _refresh_loop(self) -> None:
        while not self._stop.is_set():
            if self._wake.wait(REFRESH_SECONDS):  # menú pendiente (o parada): reintento pronto
                self._wake.clear()
                self._stop.wait(MENU_RETRY_SECONDS)
            if not self._stop.is_set():
                self.refresh()

    # ---- hilo de pystray ------------------------------------------------
    def _in_tray_thread(self, fn: Callable[[Any], None]) -> None:
        """Ejecuta `fn(icon)` en el hilo de pystray.

        Sin el backend win32 de pystray (icono falso en los tests) se llama directamente.
        Si su ventana aún no existe, queda en cola hasta `_on_ready`.
        """
        icon = self._icon
        if icon is None:
            return
        if not self._can_post or self._thread is threading.current_thread():
            self._call(fn, icon)
            return
        self._calls.put(fn)
        self._post(icon)

    def _post(self, icon: Any) -> None:
        hwnd = getattr(icon, "_hwnd", None)
        if hwnd and not ctypes.windll.user32.PostMessageW(hwnd, WM_APPLY, 0, 0):
            log.debug("La ventana de la bandeja ya no existe; se descarta la actualización")

    def _on_ready(self, icon: Any) -> None:
        """Setup de pystray (otro hilo, con la ventana ya creada): mostrar y aplicar la cola."""
        icon.visible = True
        self._post(icon)

    def _apply_pending(self) -> None:
        icon = self._icon
        while True:
            try:
                fn = self._calls.get_nowait()
            except queue.Empty:
                return
            if icon is not None:
                self._call(fn, icon)

    @staticmethod
    def _call(fn: Callable[[Any], None], icon: Any) -> None:
        try:
            fn(icon)
        except Exception:
            log.exception("No se pudo actualizar el icono de la bandeja")

    def _rebuild_menu(self, icon: Any) -> None:
        if self._thread is threading.current_thread() and menu_open():
            self._menu_dirty = True
            self._wake.set()  # el hilo de refresco lo reintenta en MENU_RETRY_SECONDS
            return
        self._menu_dirty = False
        icon.update_menu()

    # ---- estado ---------------------------------------------------------
    def set_error(self, message: str | None) -> None:
        """Icono rojo con `message` (p. ej. "Spotify no responde"); None vuelve a la normalidad."""
        with self._lock:
            self._error = message
        self.refresh()

    def _current(self) -> tuple[TrayStatus, DoNotDisturbState | None]:
        state = self._dnd.get_state() if self._dnd.is_active(self._clock()) else None
        return status_of(state, self._error), state

    def refresh(self) -> None:
        """Actualiza icono, tooltip y menú; notifica si el estado cambió."""
        current = self._current()  # fuera del lock: is_active() puede avisar a listeners
        with self._lock:
            previous = self._shown
            if self._icon is None:
                return
            self._shown = current
            status, state = current
            image = (self._images[status]
                     if previous is None or previous[0] is not status else None)
            title = tooltip(state, self._error, self._clock())
            notice = transition_notice(previous, current, self._error) if previous else None
            if not self.notifications:
                notice = None

        def apply(icon: Any) -> None:
            if image is not None:
                icon.icon = image
            icon.title = title
            self._rebuild_menu(icon)
            if notice:
                icon.notify(notice[1], notice[0])

        self._in_tray_thread(apply)

    def show_notification(self, title: str, message: str) -> None:
        if self.notifications:
            self._in_tray_thread(lambda icon: icon.notify(message, title))

    # ---- menú -----------------------------------------------------------
    def build_menu(self) -> pystray.Menu:
        item, sep = pystray.MenuItem, pystray.Menu.SEPARATOR
        paused = lambda _item: self._current()[1] is not None  # noqa: E731
        dnd_items = [item(text, self._enable(mode)) for text, mode in DND_PRESETS]
        if self._ask_dnd is not None:
            dnd_items += [item(text, self._ask(mode)) for text, mode in DND_ASK]
        return pystray.Menu(
            item(lambda _item: f"Estado: {status_text(*self._status_args())}",
                 self._show_status, default=True),
            sep,
            item("Reanudar ahora", self._resume, visible=paused),
            item("No molestar", pystray.Menu(*dnd_items)),
            sep,
            item(lambda _item: "Configuración…" + (f"\t{self.config_shortcut}"
                                                    if self.config_shortcut else ""),
                 lambda: self._on_config()),
            item("Estadísticas…", lambda: self._on_stats()),
            item("Abrir dashboard…", lambda: self._on_dashboard(),
                 visible=self._on_dashboard is not None),
            sep,
            item("Salir", lambda: self._on_exit()),
        )

    def _status_args(self) -> tuple[DoNotDisturbState | None, str | None, float]:
        return self._current()[1], self._error, self._clock()

    def _enable(self, mode: DoNotDisturbMode) -> Callable[[], None]:
        return lambda: self._dnd.enable(mode, self._clock())

    def _ask(self, mode: DoNotDisturbMode) -> Callable[[], None]:
        return lambda: self._ask_dnd(mode)

    def _resume(self) -> None:
        self._dnd.disable()

    def _show_status(self) -> None:
        text = status_text(*self._status_args())
        self._in_tray_thread(lambda icon: icon.notify(text, APP_NAME))
