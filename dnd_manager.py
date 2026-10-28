"""Gestor del modo "No molestar": activar/desactivar, caducidad y persistencia en dnd_state.json.

Los instantes (`now`) son de `time.time()` (ver dnd_state.py). Lo usan varios hilos
(asyncio, Tk, pystray), así que todo acceso al estado va con un lock.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime
from pathlib import Path

from dnd_state import DoNotDisturbMode, DoNotDisturbState
from storage import atomic_write_text

log = logging.getLogger("dnd")

STATE_PATH = Path(__file__).with_name("dnd_state.json")


def describe(state: DoNotDisturbState) -> str:
    """Texto corto para logs: "timed_30 hasta 15:42", "session"."""
    if state.expires_at is None:
        return state.mode.value
    return f"{state.mode.value} hasta {datetime.fromtimestamp(state.expires_at):%H:%M}"


class DoNotDisturbManager:
    """Sin fichero de estado = DND desactivado; al desactivar se borra el fichero."""

    def __init__(self, state_file: Path = STATE_PATH, now: float | None = None) -> None:
        self._path = Path(state_file)
        self._lock = threading.RLock()
        self._state: DoNotDisturbState | None = None
        self.load_state(now)

    def enable(self, mode: DoNotDisturbMode, now: float,
               target_time: str | None = None) -> None:
        """Activa (o sustituye) el DND. ValueError si target_time no es "HH:MM" válido."""
        if mode is DoNotDisturbMode.OFF:
            self.disable()
            return
        state = DoNotDisturbState.start(mode, now, target_time)
        with self._lock:
            self._state = state
            self.save_state()
        log.info("No molestar activado (%s)", describe(state))

    def disable(self) -> None:
        with self._lock:
            if self._state is None:
                return
            self._state = None
            self.save_state()
        log.info("No molestar desactivado")

    def is_active(self, now: float) -> bool:
        """True si el DND está activo; si ha caducado, lo desactiva."""
        with self._lock:
            if self._state is None:
                return False
            if self._state.is_expired(now):
                log.info("No molestar caducado (%s)", describe(self._state))
                self._state = None
                self.save_state()
                return False
            return True

    def get_state(self) -> DoNotDisturbState | None:
        """Estado actual tal cual; llamar antes a is_active(now) para descartar el caducado."""
        return self._state

    def on_video_stopped(self) -> None:
        """La sesión de vídeo terminó: fin del modo SESSION (los demás modos siguen)."""
        with self._lock:
            if self._state is not None and self._state.mode is DoNotDisturbMode.SESSION:
                log.info("Fin de la sesión de vídeo")
                self.disable()

    # ---- persistencia ---------------------------------------------------
    def save_state(self) -> None:
        """Si no se puede escribir, se registra el error y el estado sigue solo en memoria."""
        with self._lock:
            try:
                if self._state is None:
                    self._path.unlink(missing_ok=True)
                else:
                    atomic_write_text(self._path, json.dumps(self._state.to_dict(), indent=2))
            except OSError as exc:
                log.error("No se pudo guardar %s (%s); el modo No molestar sigue solo en "
                          "memoria", self._path.name, exc)

    def load_state(self, now: float | None = None) -> None:
        """Restaura el estado guardado si sigue vigente; si caducó o es ilegible, lo descarta."""
        now = time.time() if now is None else now
        with self._lock:
            self._state = None
            if not self._path.exists():
                return
            try:
                state = DoNotDisturbState.from_dict(
                    json.loads(self._path.read_text(encoding="utf-8")))
            except (OSError, ValueError) as exc:  # JSONDecodeError es ValueError
                log.warning("%s ilegible (%s); No molestar desactivado", self._path.name, exc)
                self.save_state()  # borra el fichero para no repetir el aviso
                return
            if state.mode is DoNotDisturbMode.OFF or state.is_expired(now):
                log.info("No molestar guardado ya caducado (%s)", describe(state))
                self.save_state()
                return
            self._state = state
        log.info("No molestar restaurado (%s)", describe(state))
