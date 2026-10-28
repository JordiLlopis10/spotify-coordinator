"""Coordina Spotify con el vídeo de clase (ver README.md)."""
from __future__ import annotations

import asyncio
import ctypes
import logging
import logging.handlers
import sys
import time
from pathlib import Path

from config import load_config
from controller import Actions, Controller
from dnd_dialogs import ASK, PRESETS, ask_and_enable
from dnd_manager import DoNotDisturbManager
from dnd_state import DoNotDisturbMode
from media import MediaWatcher
from statistics_manager import StatisticsManager
from ui import ButtonUI

TICK_SECONDS = 0.25
LOG_FILE = Path(__file__).with_name("spotify_coordinator.log")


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


def acquire_single_instance():
    """Evita lanzar dos copias (p. ej. arranque con Windows + manual)."""
    handle = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\SpotifyVideoCoordinator")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return handle


async def amain() -> None:
    cfg = load_config()
    if "--debug" not in sys.argv:  # --debug manda sobre log_level de config.json
        logging.getLogger().setLevel(cfg.log_level)
    log = logging.getLogger("main")
    loop = asyncio.get_running_loop()

    # DND y estadísticas usan time.time() (se guardan en disco); el controlador, monotonic().
    dnd = DoNotDisturbManager()
    stats = StatisticsManager(enabled=cfg.statistics.enabled,
                              retention_days=cfg.statistics.retention_days,
                              auto_cleanup=cfg.statistics.auto_cleanup)
    stats.track_dnd(dnd)

    def request_dnd(mode: DoNotDisturbMode) -> None:
        """Desde cualquier hilo: pide el dato si hace falta (en el hilo de Tk) y activa."""
        ui.call(lambda root: ask_and_enable(root, dnd, mode))

    controller: Controller
    watcher: MediaWatcher
    ui = ButtonUI(
        cfg.button_text,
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
    watcher = MediaWatcher(cfg, loop, lambda snap: controller.update(snap, time.monotonic()))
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
    ), is_dnd_active=lambda: dnd.is_active(time.time()))

    ui.start()
    stats.start()
    await watcher.start()
    log.info("Vigilando sesiones multimedia (vídeo: %s | música: %s). Ctrl+C para salir.",
             "/".join(cfg.video_apps), cfg.spotify_app)

    next_poll = 0.0
    try:
        while True:
            now = time.monotonic()
            if now >= next_poll:  # respaldo por si algún evento se pierde
                watcher.refresh()
                next_poll = now + cfg.poll_seconds
            controller.tick(now)
            await asyncio.sleep(TICK_SECONDS)
    finally:
        watcher.stop()
        ui.stop()
        stats.stop()


def main() -> int:
    setup_logging()
    if acquire_single_instance() is None:
        logging.getLogger("main").error("Ya hay otra instancia en ejecución.")
        return 1
    try:
        asyncio.run(amain())
    except KeyboardInterrupt:
        logging.getLogger("main").info("Saliendo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
