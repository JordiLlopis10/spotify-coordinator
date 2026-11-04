"""Lógica de coordinación vídeo <-> Spotify.

Es lógica pura: no importa winrt ni tkinter. El reloj se inyecta (parámetro
`now`) para poder probarla de forma determinista.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable

from config import Config
from statistics_manager import EventType

log = logging.getLogger("controller")

PLAYING = "playing"
PAUSED = "paused"   # Paused, Stopped, Closed...: cualquier cosa que no sea Playing
NONE = "none"       # no hay sesión


@dataclass(frozen=True)
class Snapshot:
    video: str    # PLAYING | PAUSED | NONE
    spotify: str  # PLAYING | PAUSED | NONE
    video_app: str = ""  # p. ej. "chrome" (para estadísticas)


@dataclass
class Actions:
    show_button: Callable[[], None]
    hide_button: Callable[[], None]
    pause_spotify: Callable[[], None]
    play_spotify: Callable[[], None]
    log_event: Callable[[EventType, dict[str, Any]], None] = lambda kind, meta: None
    video_ended: Callable[[], None] = lambda: None  # la sesión de vídeo desapareció


class Controller:
    def __init__(self, cfg: Config, actions: Actions,
                 is_dnd_active: Callable[[], bool] = lambda: False) -> None:
        """`is_dnd_active()`: modo "No molestar" activo, o un juego a pantalla completa -> no se
        ofrece el botón."""
        self._cfg = cfg
        self._act = actions
        self._dnd = is_dnd_active
        self._snap = Snapshot(NONE, NONE)
        self._video_seen = False
        self._video_present = False   # hay sesión de vídeo (filtrado con debounce)
        self._video_none_since: float | None = None
        self._dnd_logged = False      # ya se registró "suprimido por No molestar" en esta pausa
        # Estado "aceptado" (ya filtrado por debounce) y candidato en curso.
        self._accepted: bool | None = None  # True = el vídeo suena
        self._accepted_since = 0.0
        self._cand = False
        self._cand_since = 0.0
        # Botón
        self._shown = False
        self._offered = False  # ya se ofreció en esta pausa; no repetir
        self._last_interaction = 0.0
        self._shown_at = 0.0

    def update_config(self, cfg: Config) -> None:
        """Nueva configuración en caliente (tiempos); el estado actual se conserva."""
        self._cfg = cfg

    # ---- entradas -------------------------------------------------------
    def update(self, snap: Snapshot, now: float) -> None:
        """Nueva foto del estado multimedia (por evento o por polling)."""
        if snap != self._snap:
            log.debug("Estado: vídeo=%s spotify=%s", snap.video, snap.spotify)
        self._snap = snap
        if snap.video != NONE:
            self._video_seen = True
            self._video_present = True
            self._video_none_since = None
        elif self._video_none_since is None:
            self._video_none_since = now
        raw = snap.video == PLAYING
        if self._accepted is None:
            # Arranque: se acepta el estado inicial sin esperar al debounce.
            self._cand, self._cand_since = raw, now
            self._accept(raw, now)
        elif raw != self._cand:
            self._cand, self._cand_since = raw, now
        self._evaluate(now)

    def tick(self, now: float) -> None:
        """Avanza los temporizadores (debounce, espera, autocierre)."""
        self._evaluate(now)

    def button_clicked(self, now: float) -> None:
        if not self._shown:
            return
        log.info("Botón pulsado: reanudando Spotify")
        self._event(EventType.BUTTON_ACCEPTED, decision_time=round(now - self._shown_at, 3))
        self._act.play_spotify()
        self._event(EventType.SPOTIFY_RESUMED)
        self._hide()

    def button_dismissed(self, now: float) -> None:
        """El usuario cierra el botón con la ✕: sin música hasta la próxima pausa."""
        if not self._shown:
            return
        log.info("Botón descartado por el usuario")
        self._event(EventType.BUTTON_DISMISSED, decision_time=round(now - self._shown_at, 3))
        self._hide()

    def button_interaction(self, now: float) -> None:
        """El usuario mueve el ratón por el botón: reinicia el autocierre."""
        self._last_interaction = now

    # ---- internos -------------------------------------------------------
    def _event(self, kind: EventType, **meta: Any) -> None:
        self._act.log_event(kind, meta)

    def _accept(self, playing: bool, now: float) -> None:
        was_playing = self._accepted
        self._accepted = playing
        self._accepted_since = self._cand_since
        if playing:
            log.info("Vídeo: Playing")
            self._event(EventType.VIDEO_STARTED, video_app=self._snap.video_app)
            if self._shown:
                self._hide()
            if self._snap.spotify == PLAYING:
                log.info("Vídeo sonando y Spotify sonando: pausando Spotify")
                self._act.pause_spotify()
                self._event(EventType.SPOTIFY_PAUSED)
        else:
            log.info("Vídeo: pausado/detenido (esperando %.0f s)", self._cfg.wait_seconds)
            if was_playing:
                self._event(EventType.VIDEO_PAUSED, video_app=self._snap.video_app)
            self._offered = False
            self._dnd_logged = False

    def _hide(self) -> None:
        self._shown = False
        self._offered = True
        self._act.hide_button()

    def _evaluate(self, now: float) -> None:
        if self._accepted is None:
            return
        if self._cand != self._accepted and now - self._cand_since >= self._cfg.debounce_seconds:
            self._accept(self._cand, now)
        if (self._video_present and self._video_none_since is not None
                and now - self._video_none_since >= self._cfg.debounce_seconds):
            log.info("La sesión de vídeo terminó")
            self._video_present = False
            self._act.video_ended()
        if self._accepted:
            return

        if self._shown:
            if self._snap.spotify != PAUSED:
                log.info("Spotify ya no está en pausa/ya no hay sesión: cerrando botón")
                self._hide()
            elif self._dnd():
                log.info("No molestar activado: cerrando botón")
                self._hide()
            elif now - self._last_interaction >= self._cfg.button_timeout_seconds:
                log.info("Botón cerrado por inactividad (%.0f s)", self._cfg.button_timeout_seconds)
                self._event(EventType.BUTTON_TIMEOUT)
                self._hide()
            return

        if (
            not self._offered
            and self._video_seen
            and self._snap.spotify == PAUSED
            and now - self._accepted_since >= self._cfg.wait_seconds
        ):
            if self._dnd():  # se reintenta en cada tick: si caduca en esta pausa, aparece
                if not self._dnd_logged:
                    log.info("No molestar activo: no se muestra el botón")
                    self._dnd_logged = True
                return
            log.info("Mostrando botón 'Reanudar Spotify'")
            self._shown = True
            self._offered = True
            self._last_interaction = self._shown_at = now
            self._event(EventType.BUTTON_SHOWN, video_app=self._snap.video_app)
            self._act.show_button()
