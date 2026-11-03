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
from config import UNCATEGORIZED
from i18n import _, plural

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
    ACTIVE = "active"    # vigilando (con el estudio activado: estudiando)
    PAUSED = "paused"    # No molestar (o un recordatorio de descanso pendiente)
    ERROR = "error"
    IDLE = "idle"        # estudio activado y sin sesión


COLORS = {TrayStatus.ACTIVE: "#1db954", TrayStatus.PAUSED: "#f5b400",
          TrayStatus.ERROR: "#e5484d", TrayStatus.IDLE: "#8a8f9c"}


def make_icon(status: TrayStatus) -> Image.Image:
    """Círculo de color con símbolo: ▶ activo, ❚❚ en pausa, ! error (dibujado a 4× y reducido)."""
    ss = 4
    size = ICON_SIZE * ss
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2 * ss, 2 * ss, size - 2 * ss, size - 2 * ss), fill=COLORS[status])
    c, r = size / 2, size * 0.2
    if status in (TrayStatus.ACTIVE, TrayStatus.IDLE):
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


def make_app_icon(size: int = 256) -> Image.Image:
    """Icono de la app (acceso directo): el logo del dashboard, cuadrado redondeado con
    degradado verde→violeta y ▶ blanco."""
    ss = 4
    big = size * ss
    start, end = (0x19, 0xA3, 0x4A), (0x7C, 0x6C, 0xF0)
    gradient = Image.new("RGBA", (big, big))
    px = gradient.load()
    for y in range(big):
        for x in range(big):
            t = (x + y) / (2 * (big - 1))  # 135°: de arriba a la izquierda a abajo a la derecha
            px[x, y] = tuple(round(a + (b - a) * t) for a, b in zip(start, end)) + (255,)
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big - 1, big - 1), radius=big * 0.22, fill=255)
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    img.paste(gradient, (0, 0), mask)
    c, r = big / 2, big * 0.22
    ImageDraw.Draw(img).polygon([(c - r * 0.7, c - r), (c - r * 0.7, c + r), (c + r * 1.05, c)],
                                fill="white")
    return img.resize((size, size), Image.LANCZOS)


def tr(text: str) -> Callable[[Any], str]:
    """Texto de un elemento del menú, traducido cada vez que se muestra."""
    return lambda _item: _(text)


def format_minutes(minutes: int) -> str:
    """45 -> "45 min", 60 -> "1 h", 80 -> "1 h 20 min"."""
    hours, mins = divmod(minutes, 60)
    if not hours:
        return f"{mins} min"
    return f"{hours} h" + (f" {mins} min" if mins else "")


def dnd_duration_text(state: DoNotDisturbState) -> str:
    """Cómo se activó: "Durante 30 min", "Hasta las 15:30", "Hasta que termine el vídeo"."""
    if state.mode is DoNotDisturbMode.SESSION:
        return _("Hasta que termine el vídeo")
    if state.mode is DoNotDisturbMode.UNTIL_TIME:
        return _("Hasta las {time}").format(time=state.target_time)
    minutes = state.minutes or int(TIMED_DURATIONS.get(state.mode, 0) // 60)
    return _("Durante {duration}").format(duration=format_minutes(minutes))


def status_text(state: DoNotDisturbState | None, error: str | None, now: float) -> str:
    """Texto de estado para tooltip y "Estado" del menú."""
    if error:
        return _("Error: {error}").format(error=error)
    if state is None:
        return _("Activo")
    if state.mode is DoNotDisturbMode.SESSION:
        return _("En pausa hasta que termine el vídeo")
    if state.mode is DoNotDisturbMode.UNTIL_TIME:
        return _("En pausa hasta las {time}").format(time=state.target_time)
    remaining = math.ceil(max(0.0, (state.expires_at or now) - now) / 60)
    return _("En pausa (quedan {duration})").format(duration=format_minutes(max(remaining, 1)))


def study_text(study: Any) -> str:
    """Resumen de estudio para el tooltip ("" sin estudio activado)."""
    if study is None or not study.enabled:
        return ""
    goal = (_("hoy {done}/{goal} min").format(done=round(study.today_minutes), goal=study.daily_goal)
            if study.daily_goal
            else _("hoy {duration}").format(duration=format_minutes(round(study.today_minutes)))
            if study.today_minutes >= 1 else "")
    parts = []
    if study.active:
        name = _(study.subject) + (f" ({study.topic})" if study.topic else "")
        parts += [_("Estudiando {subject}").format(subject=name),
                  format_minutes(max(1, round(study.minutes))),
                  _("enfoque {score}").format(score=round(study.focus_score))]
    streak = _("racha {days}").format(days=study.streak) if study.streak else ""
    parts += [p for p in (goal, streak) if p]
    return " · ".join(parts)


def tooltip(state: DoNotDisturbState | None, error: str | None, now: float,
            study: Any = None) -> str:
    text = study_text(study)
    status = status_text(state, error, now)
    if text and study.active and not error and state is None:
        status = text
    elif text:
        status = f"{status} · {text}"
    return f"{APP_NAME}: {status}"[:MAX_TOOLTIP]


def status_of(state: DoNotDisturbState | None, error: str | None,
              study: Any = None) -> TrayStatus:
    if error:
        return TrayStatus.ERROR
    if state is not None:
        return TrayStatus.PAUSED
    if study is not None and study.enabled:  # v2.0: gris sin sesión, verde estudiando
        if study.reminder_pending:
            return TrayStatus.PAUSED
        return TrayStatus.ACTIVE if study.active else TrayStatus.IDLE
    return TrayStatus.ACTIVE


def transition_notice(old: tuple[TrayStatus, DoNotDisturbState | None],
                      new: tuple[TrayStatus, DoNotDisturbState | None],
                      error: str | None) -> tuple[str, str] | None:
    """(título, mensaje) de la notificación para un cambio de estado, o None."""
    (old_status, old_state), (new_status, new_state) = old, new
    if new_status is TrayStatus.ERROR:
        return (_("Error"), error or "") if old_status is not TrayStatus.ERROR else None
    if new_state is not None and new_state != old_state:
        return _("No molestar activado"), dnd_duration_text(new_state)
    if old_state is not None and new_state is None:  # (no al responder un recordatorio)
        return _("Vigilancia reanudada"), _("El botón vuelve a aparecer al pausar el vídeo.")
    if old_status is TrayStatus.ERROR:
        return _("Funcionando de nuevo"), _("Vigilancia activa.")
    return None


class SystemTrayIcon:
    def __init__(self, dnd: DoNotDisturbManager, *,
                 on_config: Callable[[], None],
                 on_stats: Callable[[], None],
                 on_exit: Callable[[], None],
                 ask_dnd: Callable[[DoNotDisturbMode], None] | None = None,
                 notifications: bool = True,
                 clock: Callable[[], float] = time.time,
                 icon_factory: Callable[..., Any] = pystray.Icon,
                 study_status: Callable[[], Any] | None = None,
                 on_start_study: Callable[[str, str], None] | None = None,
                 on_end_study: Callable[[], None] | None = None,
                 toast: Callable[[str, str], bool] | None = None) -> None:
        """`ask_dnd(modo)` abre el diálogo de "Otra duración…"/"Hasta las…" (sin él, no se
        ofrecen). Los callbacks se llaman desde el hilo de pystray.

        v2.0: `study_status()` devuelve el StudyStatus actual (inmutable); con el estudio
        activado el menú ofrece empezar y terminar sesiones."""
        self._study = study_status or (lambda: None)
        self._on_start_study = on_start_study
        self._toast = toast  # aviso con el nombre de la app; sin él (o si falla), el de pystray
        self._on_end_study = on_end_study
        self._dnd = dnd
        self._on_config, self._on_stats, self._on_exit = on_config, on_stats, on_exit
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
                                       tooltip(state, self._error, self._clock(), self._study()),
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
        return status_of(state, self._error, self._study()), state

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
            title = tooltip(state, self._error, self._clock(), self._study())
            notice = transition_notice(previous, current, self._error) if previous else None
            if not self.notifications:
                notice = None

        def apply(icon: Any) -> None:
            if image is not None:
                icon.icon = image
            icon.title = title
            self._rebuild_menu(icon)
            if notice:
                self._notify(icon, notice[0], notice[1])

        self._in_tray_thread(apply)

    def show_notification(self, title: str, message: str) -> None:
        if self.notifications:
            self._in_tray_thread(lambda icon: self._notify(icon, title, message))

    # ---- menú -----------------------------------------------------------
    def build_menu(self) -> pystray.Menu:
        """Los textos son funciones: se traducen al mostrar el menú (el idioma puede cambiar)."""
        item, sep = pystray.MenuItem, pystray.Menu.SEPARATOR
        paused = lambda _item: self._current()[1] is not None  # noqa: E731
        dnd_items = [item(tr(text), self._enable(mode)) for text, mode in DND_PRESETS]
        if self._ask_dnd is not None:
            dnd_items += [item(tr(text), self._ask(mode)) for text, mode in DND_ASK]
        return pystray.Menu(
            item(lambda _item: _("Estado: {status}").format(status=status_text(*self._status_args())),
                 self._show_status, default=True),
            sep,
            item(tr("Reanudar ahora"), self._resume, visible=paused),
            *self._study_items(),
            item(tr("No molestar"), pystray.Menu(*dnd_items)),
            sep,
            item(lambda _item: _("Configuración…") + (f"\t{self.config_shortcut}"
                                                       if self.config_shortcut else ""),
                 lambda: self._on_config()),
            item(tr("Estadísticas…"), lambda: self._on_stats()),  # abre el dashboard
            sep,
            item(tr("Salir"), lambda: self._on_exit()),
        )

    def _study_items(self) -> list[pystray.MenuItem]:
        """v2.0: sesiones de estudio (ocultas con el estudio desactivado)."""
        if self._on_start_study is None:
            return []
        item, sep = pystray.MenuItem, pystray.Menu.SEPARATOR
        enabled = lambda _i: bool(getattr(self._study(), "enabled", False))  # noqa: E731
        idle = lambda _i: enabled(_i) and not self._study().active  # noqa: E731
        studying = lambda _i: enabled(_i) and self._study().active  # noqa: E731

        def start(subject: str, topic: str) -> Callable[[], None]:
            return lambda: self._on_start_study(subject, topic)

        def subjects():
            study = self._study()
            for name, topics in (study.subjects if study else ()):
                if topics:
                    yield item(name, pystray.Menu(
                        item(tr("Sin tema"), start(name, "")),
                        *(item(topic, start(name, topic)) for topic in topics)))
                else:
                    yield item(name, start(name, ""))
            yield item(tr(UNCATEGORIZED), start("", ""))

        def end_text(_i) -> str:
            s = self._study()
            return _("Terminar sesión ({subject} · {duration})").format(
                subject=_(s.subject), duration=format_minutes(max(1, round(s.minutes))))

        def today_text(_i) -> str:
            s = self._study()
            if s.daily_goal:
                pct = min(100, round(100 * s.today_minutes / s.daily_goal))
                return _("Hoy: {done}/{goal} min ({pct} %)").format(
                    done=round(s.today_minutes), goal=s.daily_goal, pct=pct)
            if s.today_minutes >= 1:
                return _("Hoy: {duration}").format(duration=format_minutes(round(s.today_minutes)))
            return _("Hoy: aún sin estudiar")

        def streak_text(_i) -> str:
            days = self._study().streak
            return plural(days, "Racha: {n} día 🔥", "Racha: {n} días 🔥") if days else _("Racha: 0 días")

        return [
            sep,
            item(tr("Empezar sesión de estudio"), pystray.Menu(subjects), visible=idle),
            item(end_text, lambda: self._on_end_study and self._on_end_study(), visible=studying),
            item(today_text, None, enabled=False, visible=enabled),
            item(streak_text, None, enabled=False, visible=enabled),
            sep,
        ]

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
        self._in_tray_thread(lambda icon: self._notify(icon, APP_NAME, text))

    def _notify(self, icon: Any, title: str, message: str) -> None:
        if self._toast is None or not self._toast(title, message):
            icon.notify(message, title)
