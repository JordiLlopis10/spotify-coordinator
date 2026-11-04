"""Coordina Spotify con el vídeo de clase (ver README.md)."""
from __future__ import annotations

import asyncio
import ctypes
import logging
import logging.handlers
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from dataclasses import dataclass, replace
from pathlib import Path
from tkinter import messagebox

import platforms
import study_dialogs
from app_identity import show_toast, use_app_identity
from i18n import _, set_language
from config import CONFIG_PATH, Config, load_config_or_recover, read_config, save_config
from config_gui import ConfigGUI
from controller import Actions, Controller
from dnd_dialogs import ASK, PRESETS, ask_and_enable
from dnd_manager import STATE_PATH, DoNotDisturbManager
from dnd_state import DoNotDisturbMode
from fullscreen import fullscreen_app
from distraction_blocker import REQUEST_FILE, RESULT_FILE, HostsBlocker
from hotkeys import HotkeyManager, format_hotkey
from media import MediaWatcher
import settings_window
from statistics_manager import DB_PATH, EVENTS_PATH, StatisticsManager
from study_coordinator import DETECT_SECONDS, StudyCoordinator, StudyUI
from study_session import STATE_PATH as STUDY_STATE_PATH
from study_session import StudySessionManager
from system_tray import APP_NAME, SystemTrayIcon
from ui import ButtonUI

TICK_SECONDS = 0.25
CONFIG_CHECK_SECONDS = 1.0  # cada cuánto se mira si config.json cambió (ventana o a mano)
SETTINGS_CHECK_SECONDS = 5.0  # si la ventana nueva muere antes de esto, se abre la de Tk
WATCHER_RETRY_SECONDS = 10.0  # reintento si SMTC no responde al arrancar
STUDY_ERROR_REPEAT_SECONDS = 600.0  # el mismo fallo del asistente, como mucho una vez cada 10 min
SUMMARY_DAYS = 30
LOG_FILE = Path(__file__).with_name("spotify_coordinator.log")
DASHBOARD_FILE = Path(__file__).with_name("estadisticas.html")


def setup_logging() -> None:
    fmt = logging.Formatter("%(asctime)s.%(msecs)03d %(levelname)-7s %(name)s: %(message)s",
                            "%H:%M:%S")
    handler: logging.Handler
    if sys.stderr is None:  # pythonw: sin consola, se registra en fichero
        handler = logging.handlers.RotatingFileHandler(
            LOG_FILE, maxBytes=500_000, backupCount=1, encoding="utf-8")
    else:
        handler = logging.StreamHandler()
    handler.setFormatter(fmt)
    logging.basicConfig(level=logging.DEBUG if "--debug" in sys.argv else logging.INFO,
                        handlers=[handler])


def install_excepthooks() -> None:
    """Errores no capturados al log: con pythonw no hay consola y se perderían."""
    log = logging.getLogger("main")

    def main_hook(kind, value, tb) -> None:
        if issubclass(kind, KeyboardInterrupt):
            sys.__excepthook__(kind, value, tb)
            return
        log.critical("Error no capturado", exc_info=(kind, value, tb))

    def thread_hook(args: threading.ExceptHookArgs) -> None:
        if args.exc_type is SystemExit:
            return
        name = args.thread.name if args.thread else "?"
        log.error("Error no capturado en el hilo %s", name,
                  exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = main_hook
    threading.excepthook = thread_hook


def apply_log_level(cfg: Config) -> None:
    if "--debug" not in sys.argv:  # --debug manda sobre log_level de config.json
        logging.getLogger().setLevel(cfg.log_level)


def acquire_single_instance():
    """Evita lanzar dos copias (p. ej. arranque con Windows + manual)."""
    handle = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\SpotifyVideoCoordinator")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return handle


def configured_language(path: Path = CONFIG_PATH) -> str:
    """ui.language de config.json, sin avisos (si no se puede leer, "auto")."""
    cfg = read_config(path) if path.exists() else None
    return cfg.ui.language if cfg is not None else "auto"


def already_running_notice() -> None:
    """Aviso (cuadro de Windows) al abrir el acceso directo con la app ya en marcha."""
    ctypes.windll.user32.MessageBoxW(
        None, _("Spotify Coordinator ya está en marcha.\n\nLo tienes en la bandeja del sistema, "
                "junto al reloj (si no lo ves, pulsa la flecha ^)."), APP_NAME,
        0x40 | 0x10000 | 0x40000)  # MB_ICONINFORMATION | MB_SETFOREGROUND | MB_TOPMOST


@dataclass(frozen=True)
class AppFiles:
    """Dónde guarda la app sus datos: junto al código (los tests usan una carpeta temporal)."""
    config: Path = CONFIG_PATH
    dnd_state: Path = STATE_PATH
    events: Path = EVENTS_PATH
    db: Path = DB_PATH
    dashboard: Path = DASHBOARD_FILE
    study_state: Path = STUDY_STATE_PATH
    blocking_request: Path = REQUEST_FILE
    blocking_result: Path = RESULT_FILE

    @classmethod
    def in_folder(cls, folder: Path) -> AppFiles:
        return cls(*(Path(folder) / getattr(cls, name).name
                     for name in ("config", "dnd_state", "events", "db", "dashboard",
                                  "study_state", "blocking_request", "blocking_result")))


def opposite_corner(position: str) -> str:
    """Los avisos de estudio salen en la esquina de enfrente del botón de Spotify."""
    vertical, horizontal = position.split("_")
    return f"{vertical}_{'right' if horizontal == 'left' else 'left'}"


def _mtime(path: Path) -> int | None:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return None


async def amain(files: AppFiles = AppFiles()) -> None:
    set_language(configured_language(files.config))  # antes: el aviso de config.json dañado
    cfg, config_notice = load_config_or_recover(files.config)
    set_language(cfg.ui.language)
    apply_log_level(cfg)
    log = logging.getLogger("main")
    loop = asyncio.get_running_loop()
    stopping = asyncio.Event()

    # DND y estadísticas usan time.time() (se guardan en disco); el controlador, monotonic().
    dnd = DoNotDisturbManager(files.dnd_state)
    stats = StatisticsManager(files.events, files.db, enabled=cfg.statistics.enabled,
                              retention_days=cfg.statistics.retention_days,
                              auto_cleanup=cfg.statistics.auto_cleanup)
    stats.track_dnd(dnd)
    hotkeys = HotkeyManager()
    tray: SystemTrayIcon | None = None
    config_window: list[ConfigGUI] = []  # solo se toca desde el hilo de Tk

    # ---- acciones que llegan desde otros hilos (bandeja, atajos, botón) -----------
    def request_dnd(mode: DoNotDisturbMode) -> None:
        """Pide el dato si hace falta (en el hilo de Tk) y activa el No molestar."""
        ui.call(lambda root: ask_and_enable(root, dnd, mode, theme=cfg.ui.theme))

    def toggle_dnd() -> None:
        if dnd.is_active(time.time()):
            dnd.disable()
        else:
            dnd.enable(DoNotDisturbMode(cfg.hotkeys.dnd_mode), time.time())

    def open_config_tk() -> None:
        """La ventana de configuración clásica (Tk): si la nueva no se puede abrir."""
        def show(root: tk.Tk) -> None:
            if not config_window or config_window[0].window is None:
                config_window[:] = [ConfigGUI(
                    root, files.config, stats=stats,
                    on_apply=lambda new: loop.call_soon_threadsafe(reconfigure, new),
                    on_close=config_window.clear)]  # se destruye al cerrar
            config_window[0].show()
        ui.call(show)

    def open_config() -> None:
        """La ventana nueva (settings_window.py, otro proceso); guarda en config.json y la
        recarga en caliente la aplica. Si ya está abierta, ella misma se pone delante."""
        if not settings_window.available():
            open_config_tk()
            return
        exe = Path(sys.executable)
        pythonw = exe.with_name("pythonw.exe")
        command = [str(pythonw if pythonw.exists() else exe), str(Path(settings_window.__file__)),
                   "--config", str(files.config), "--events", str(files.events),
                   "--db", str(files.db), "--dashboard", str(files.dashboard),
                   "--study-state", str(files.study_state),
                   "--request", str(files.blocking_request), "--result", str(files.blocking_result)]
        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY: que pueda ponerse delante
        try:
            proc = subprocess.Popen(command, creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError:
            log.exception("No se pudo abrir la ventana de configuración nueva")
            open_config_tk()
            return

        def check() -> None:  # p. ej. sin WebView2: la ventana nueva sale enseguida con error
            if proc.poll() not in (None, 0):
                log.error("La ventana de configuración nueva falló (código %s); abro la clásica",
                          proc.returncode)
                open_config_tk()
        threading.Timer(SETTINGS_CHECK_SECONDS, check).start()

    def open_dashboard() -> None:
        try:
            stats.generate_html_dashboard(files.dashboard, SUMMARY_DAYS, cfg.ui.theme,
                                          cfg if cfg.study.enabled else None)
        except OSError as exc:
            log.error("No se pudo generar el dashboard: %s", exc)
            if tray is not None:
                tray.show_notification(_("No se pudo generar el dashboard"), str(exc))
            return
        webbrowser.open(files.dashboard.resolve().as_uri())

    def request_exit() -> None:
        loop.call_soon_threadsafe(stopping.set)

    def set_error(message: str | None) -> None:
        if tray is not None:
            tray.set_error(message)

    # ---- bandeja y atajos -------------------------------------------------------
    def start_tray(current: Config) -> SystemTrayIcon | None:
        icon = SystemTrayIcon(dnd, on_config=open_config, on_stats=open_dashboard,
                              on_exit=request_exit,
                              ask_dnd=request_dnd, notifications=current.show_notifications,
                              study_status=lambda: study.status,
                              on_start_study=lambda subject, topic: loop.call_soon_threadsafe(
                                  lambda: study.start_session(subject, topic, manual=True)),
                              on_end_study=lambda: loop.call_soon_threadsafe(study.end_session),
                              toast=show_toast)
        icon.config_shortcut = format_hotkey(current.hotkeys.config)
        if icon.start():
            return icon
        ui.call(lambda root: messagebox.showwarning(
            APP_NAME, _("No se pudo crear el icono de la bandeja del sistema.\n\n"
                        "La aplicación sigue funcionando con el botón flotante y los atajos de "
                        "teclado. Los detalles están en el log."), parent=root))
        return None

    def register_hotkeys(current: Config) -> None:
        bindings = {}
        if current.hotkeys.config:
            bindings[current.hotkeys.config] = open_config
        if current.hotkeys.dnd:
            bindings[current.hotkeys.dnd] = toggle_dnd
        taken = [combo for combo, ok in hotkeys.start(bindings).items() if not ok]
        if taken and tray is not None:
            tray.show_notification(_("Atajo no disponible"),
                                   _("{keys}: ya lo usa otro programa. Cámbialo en Configuración "
                                     "→ Avanzado.").format(keys=", ".join(map(format_hotkey, taken))))

    # ---- recarga en caliente ------------------------------------------------------
    def reconfigure(new: Config) -> None:
        """Aplica una configuración nueva (Guardar/Aplicar o config.json editado a mano)."""
        nonlocal cfg, tray
        if new == cfg:
            return
        old, cfg = cfg, new
        log.info("Configuración actualizada")
        apply_log_level(new)
        controller.update_config(new)
        watcher.update_config(new)
        if new.ui.language != old.ui.language:
            set_language(new.ui.language)  # al momento: los textos se piden al mostrarlos
        ui.configure(text=_(new.button_text), position=new.ui.button_position,
                     animation=new.ui.animation)
        if new.statistics.enabled:
            stats.enable()
        else:
            stats.disable()
        stats.retention_days = new.statistics.retention_days
        stats.auto_cleanup = new.statistics.auto_cleanup
        if new.system_tray and tray is None:
            tray = start_tray(new)
        elif not new.system_tray and tray is not None:
            tray.stop()
            tray = None
        elif tray is not None:
            tray.notifications = new.show_notifications
            tray.config_shortcut = format_hotkey(new.hotkeys.config)
        if new.hotkeys != old.hotkeys:
            register_hotkeys(new)
        study.update_config(new)
        if tray is not None:
            tray.refresh()  # el menú de asignaturas sale de la configuración
        watcher.refresh()

    def in_fullscreen_app() -> bool:
        """¿Un juego a pantalla completa delante? Entonces no sale ninguna ventana encima."""
        return fullscreen_app(platforms.exe_for_app_id(app) for app in cfg.video_apps)

    # ---- núcleo -------------------------------------------------------------------
    controller: Controller
    watcher: MediaWatcher
    ui = ButtonUI(
        _(cfg.button_text),  # el texto por defecto también se traduce
        on_click=lambda: loop.call_soon_threadsafe(
            lambda: controller.button_clicked(time.monotonic())),
        on_close=lambda: loop.call_soon_threadsafe(
            lambda: controller.button_dismissed(time.monotonic())),
        on_interaction=lambda: loop.call_soon_threadsafe(
            lambda: controller.button_interaction(time.monotonic())),
        position=cfg.ui.button_position,
        animation=cfg.ui.animation,
        on_dnd=request_dnd,
        dnd_options=PRESETS + ASK,
    )
    watcher = MediaWatcher(cfg, loop, lambda snap: controller.update(snap, time.monotonic()),
                           on_error=set_error)
    shown = {"gen": 0}  # invalida un show pendiente si llega un hide mientras se lee la canción

    async def show_with_track() -> None:
        shown["gen"] += 1
        gen = shown["gen"]
        track = await watcher.spotify_track()
        if gen == shown["gen"]:
            ui.show(track)

    def hide_button() -> None:
        shown["gen"] += 1
        ui.hide()

    controller = Controller(cfg, Actions(
        show_button=lambda: loop.create_task(show_with_track()),
        hide_button=hide_button,
        pause_spotify=watcher.pause_spotify,
        play_spotify=watcher.play_spotify,
        log_event=stats.log_event,
        video_ended=dnd.on_video_stopped,
    ), is_dnd_active=lambda: dnd.is_active(time.time()) or in_fullscreen_app())

    # ---- asistente de estudio (v2.0) -----------------------------------------------------
    reminder_card: list = []  # aviso de descanso visible (solo se toca en el hilo de Tk)

    def show_reminder(reminder, done) -> None:
        def show(root: tk.Tk) -> None:
            hide(root)
            reminder_card[:] = [study_dialogs.show_reminder(
                root, reminder, done, cfg.ui.theme, opposite_corner(cfg.ui.button_position))]
        ui.call(show)

    def hide(root: tk.Tk) -> None:
        for card in reminder_card:
            if card.win.winfo_exists():
                card.win.destroy()
        reminder_card.clear()

    def remember_subject(subject: str, topic: str) -> None:
        """Asignatura o tema nuevos escritos en el diálogo: a config.json."""
        subjects = dict(cfg.study.subjects)
        topics = subjects.get(subject, ())
        subjects[subject] = topics + ((topic,) if topic and topic not in topics else ())
        new = replace(cfg, study=replace(cfg.study, subjects=tuple(subjects.items())))
        try:
            save_config(new, files.config)
        except OSError as exc:
            log.error("No se pudo guardar la asignatura nueva: %s", exc)
            return
        reconfigure(new)

    def notify(title: str, message: str) -> None:
        if tray is not None:
            tray.show_notification(title, message)
        else:
            log.info("%s: %s", title, message)

    study = StudyCoordinator(
        cfg, stats,
        StudyUI(
            ask_subject=lambda name, subjects, default, timeout, done: ui.call(
                lambda root: study_dialogs.ask_subject(root, name, subjects, default, timeout,
                                                       done, cfg.ui.theme)),
            show_reminder=show_reminder,
            hide_reminder=lambda: ui.call(hide),
            show_summary=lambda summary: ui.call(lambda root: study_dialogs.show_summary(
                root, summary, cfg.ui.theme, opposite_corner(cfg.ui.button_position),
                on_dashboard=lambda: loop.call_soon_threadsafe(open_dashboard))),
            ask_resume=lambda session, done: ui.call(
                lambda root: study_dialogs.ask_resume(root, session, done, cfg.ui.theme)),
            notify=notify,
            changed=lambda status: tray.refresh() if tray is not None else None,
        ),
        post=loop.call_soon_threadsafe,
        clock=lambda: time.time(),
        is_dnd_active=lambda: dnd.is_active(time.time()),
        is_busy=lambda: in_fullscreen_app(),
        manager=StudySessionManager(stats.log_event, cfg.study, files.study_state),
        hosts=HostsBlocker(files.blocking_request, files.blocking_result),
        on_new_subject=remember_subject,
    )

    study_error = ["", -STUDY_ERROR_REPEAT_SECONDS]  # último fallo del asistente y cuándo

    def study_failed(exc: Exception) -> None:
        """Un fallo inesperado del asistente no tumba la app (Spotify sigue): al log con su
        traza y un aviso; si se repite en cada vuelta, solo de vez en cuando."""
        text, now = f"{type(exc).__name__}: {exc}", time.monotonic()
        if text == study_error[0] and now - study_error[1] < STUDY_ERROR_REPEAT_SECONDS:
            return
        first = text != study_error[0]
        study_error[:] = [text, now]
        log.error("Error en el asistente de estudio (la app sigue): %s", text, exc_info=exc)
        if first:
            notify(_("Asistente de estudio"), _("Algo falló; el resto de la app sigue. Los "
                                                "detalles están en spotify_coordinator.log."))

    async def detect_class() -> None:
        """¿Hay una clase? Datos del vídeo + ventanas del navegador o de Zoom/Teams."""
        details = await watcher.video_details()
        found = platforms.detect(details.app_id if details else "",
                                 details.texts if details else (), cfg.study.custom_platforms)
        study.detected(found, bool(details and details.playing))

    async def start_watcher() -> bool:
        """Conecta con SMTC. Si falla, icono rojo y se reintenta desde el bucle."""
        try:
            await watcher.start()
        except (OSError, RuntimeError) as exc:
            log.error("No se pudo acceder a los controles multimedia de Windows (%s); "
                      "reintento en %.0f s", exc, WATCHER_RETRY_SECONDS)
            set_error(_("No se puede acceder a los controles multimedia de Windows"))
            return False
        set_error(None)
        return True

    try:
        ui.start()
        if config_notice:
            ui.call(lambda root: messagebox.showwarning(APP_NAME, config_notice, parent=root))
        stats.start()
        if cfg.system_tray:
            tray = start_tray(cfg)
        register_hotkeys(cfg)
        try:
            study.startup()
        except Exception as exc:  # noqa: BLE001 - sin asistente, pero con Spotify
            study_failed(exc)
        watcher_ready = await start_watcher()
        next_watcher_retry = time.monotonic() + WATCHER_RETRY_SECONDS
        log.info("Vigilando sesiones multimedia (vídeo: %s | música: %s). Para salir: "
                 "bandeja → Salir, o Ctrl+C con consola.",
                 "/".join(cfg.video_apps), cfg.spotify_app)

        next_poll = next_detect = 0.0
        next_config_check = time.monotonic() + CONFIG_CHECK_SECONDS
        config_mtime = _mtime(files.config)
        while not stopping.is_set():
            now = time.monotonic()
            if not watcher_ready and now >= next_watcher_retry:
                watcher_ready = await start_watcher()
                next_watcher_retry = now + WATCHER_RETRY_SECONDS
            if now >= next_poll:  # respaldo por si algún evento se pierde
                watcher.refresh()
                next_poll = now + cfg.poll_seconds
            if now >= next_config_check:
                next_config_check = now + CONFIG_CHECK_SECONDS
                mtime = _mtime(files.config)
                if mtime != config_mtime:
                    config_mtime = mtime
                    new = read_config(files.config)  # None si está a medio editar
                    if new is not None:
                        reconfigure(new)
            controller.tick(now)
            try:
                if study.enabled and watcher_ready and now >= next_detect:
                    next_detect = now + DETECT_SECONDS
                    await detect_class()
                study.tick()
            except Exception as exc:  # noqa: BLE001 - el asistente no puede parar la app
                study_failed(exc)
            try:
                await asyncio.wait_for(stopping.wait(), TICK_SECONDS)
            except TimeoutError:
                pass
        log.info("Saliendo (desde la bandeja).")
    finally:
        try:
            study.shutdown()  # cierra la sesión y quita el bloqueo de webs (esperando)
        except Exception:  # noqa: BLE001 - que el resto se cierre igual
            log.exception("No se pudo cerrar el asistente de estudio")
        hotkeys.stop()
        if tray is not None:
            tray.stop()
        watcher.stop()
        ui.stop()
        stats.stop()


def main() -> int:
    setup_logging()
    install_excepthooks()
    log = logging.getLogger("main")
    set_language(configured_language())
    if acquire_single_instance() is None:
        log.error("Ya hay otra instancia en ejecución.")
        if "--shortcut" in sys.argv:  # doble clic en el acceso directo: que se note algo
            already_running_notice()
        return 1
    use_app_identity()  # su nombre e icono (no los de Python) en Windows y en los avisos
    try:
        asyncio.run(amain())
    except KeyboardInterrupt:
        log.info("Saliendo.")
    except Exception:
        log.critical("Error inesperado: la aplicación se cierra", exc_info=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
