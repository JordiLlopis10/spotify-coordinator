"""Acceso a Windows System Media Transport Controls (SMTC) vía winrt."""
from __future__ import annotations

import asyncio
import itertools
import logging
import winreg
from dataclasses import dataclass
from typing import Callable, Mapping

from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSession as Session,
    GlobalSystemMediaTransportControlsSessionManager as Manager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
)

from config import Config
from controller import NONE, PAUSED, PLAYING, Snapshot

log = logging.getLogger("media")


FIREFOX_IDS_KEY = r"Software\Mozilla\Firefox\TaskBarIDs"


def app_names(app_id: str, aliases: Mapping[str, str] | None = None) -> set[str]:
    """Nombres con los que se reconoce un app id de SMTC (todos en minúsculas).

    Se compara con nombres completos, no con trozos: "msedge" reconoce a Edge ("MSEdge") pero
    no a "msedgewebview2.exe", que usan otras apps (Widgets, Outlook...).

        "chrome.exe"                             -> {"chrome.exe", "chrome"}
        "Mozilla.Firefox_n80bbvh6b1yt2!App"      -> {..., "mozilla.firefox", "mozilla", "firefox"}
        "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify" -> {..., "spotify"}
        "308046B0AF4A39CB" (+ alias)             -> {"308046b0af4a39cb", "firefox"}
    """
    raw = app_id.strip().lower()
    names = {raw}
    if aliases and raw in aliases:
        names.add(aliases[raw])
    package, packaged, entry = raw.partition("!")  # apps de la Store: Familia_editor!Entrada
    base = package.replace("/", "\\").rsplit("\\", 1)[-1]  # por si llega una ruta completa
    base = base.removesuffix(".exe")
    family = base.split("_", 1)[0] if packaged else base
    names.update((base, family, entry, *family.split(".")))
    names.discard("")
    return names


def firefox_aliases() -> dict[str, str]:
    """App ids de Firefox instalado con el instalador normal.

    Ese Firefox no se presenta como "firefox" sino con un hash de su carpeta (p. ej.
    "308046B0AF4A39CB"), que él mismo apunta en el registro: TaskBarIDs = {carpeta: hash}.
    """
    found: dict[str, str] = {}
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                key = winreg.OpenKey(root, FIREFOX_IDS_KEY, 0, winreg.KEY_READ | view)
            except OSError:
                continue
            with key:
                for i in itertools.count():
                    try:
                        _name, value, _kind = winreg.EnumValue(key, i)
                    except OSError:
                        break
                    if isinstance(value, str) and value.strip():
                        found[value.strip().lower()] = "firefox"
    return found


def printable(text: str) -> str:
    """Para el log: los app id los pone cada app y podrían traer saltos de línea."""
    return text if text.isprintable() else text.encode("unicode_escape").decode("ascii")


@dataclass(frozen=True)
class VideoDetails:
    """La sesión de vídeo actual, para detectar plataformas educativas (v2.0). Los textos no se
    guardan ni se escriben en el log."""
    app_id: str
    playing: bool
    texts: tuple[str, ...]   # título y artista que da el navegador


def _state(session: Session | None) -> str:
    if session is None:
        return NONE
    try:
        info = session.get_playback_info()
    except OSError:  # la sesión desapareció entre medias
        return NONE
    if info is None:  # se está cerrando (p. ej. al cerrar la pestaña): Windows da None
        return NONE
    return PLAYING if info.playback_status == Status.PLAYING else PAUSED


class MediaWatcher:
    """Observa las sesiones multimedia y emite un Snapshot en cada cambio."""

    def __init__(self, cfg: Config, loop: asyncio.AbstractEventLoop,
                 on_snapshot: Callable[[Snapshot], None],
                 on_error: Callable[[str | None], None] = lambda message: None,
                 aliases: Mapping[str, str] | None = None) -> None:
        """`on_error(mensaje)` si no se pueden leer las sesiones; `on_error(None)` al recuperarse.
        `aliases`: app id -> nombre (por defecto, los de Firefox del registro)."""
        self._cfg = cfg
        self._aliases = firefox_aliases() if aliases is None else dict(aliases)
        self._loop = loop
        self._on_snapshot = on_snapshot
        self._on_error = on_error
        self._failing = False
        self._manager: Manager | None = None
        self._tokens: dict[str, tuple[Session, object]] = {}  # app id -> (sesión, token)
        self._known_ids: set[str] = set()
        self._warned_no_video = False
        self._last: Snapshot | None = None

    # ---- ciclo de vida --------------------------------------------------
    async def start(self) -> None:
        """Conecta con SMTC; si falla, propaga el error y se puede volver a llamar."""
        manager = await Manager.request_async()
        # Los eventos llegan en hilos de WinRT: se reenvían al bucle asyncio.
        tok_sessions = manager.add_sessions_changed(lambda *_: self._poke())
        try:
            tok_current = manager.add_current_session_changed(lambda *_: self._poke())
        except OSError:
            manager.remove_sessions_changed(tok_sessions)
            raise
        # Solo se guarda si todo fue bien: stop() no ve nunca una conexión a medias.
        self._manager, self._tok_sessions, self._tok_current = manager, tok_sessions, tok_current
        self.refresh()

    def stop(self) -> None:
        """Quita todas las suscripciones; se puede llamar varias veces."""
        for session, token in self._tokens.values():
            try:
                session.remove_playback_info_changed(token)
            except OSError:
                pass
        self._tokens.clear()
        if self._manager is not None:
            self._manager.remove_sessions_changed(self._tok_sessions)
            self._manager.remove_current_session_changed(self._tok_current)
            self._manager = None

    def _poke(self) -> None:
        self._loop.call_soon_threadsafe(self.refresh)

    # ---- lectura de estado ---------------------------------------------
    def update_config(self, cfg: Config) -> None:
        """Nuevas apps de vídeo/música en caliente; se aplican en el siguiente refresh()."""
        self._cfg = cfg
        self._warned_no_video = False

    def _app_name(self, session: Session | None) -> str:
        """Nombre corto para estadísticas: la entrada de video_apps que coincide ("chrome")."""
        if session is None:
            return ""
        names = app_names(session.source_app_user_model_id, self._aliases)
        return next((app for app in self._cfg.video_apps if app in names),
                    session.source_app_user_model_id.lower())

    def _matches(self, session: Session, apps) -> bool:
        names = app_names(session.source_app_user_model_id, self._aliases)
        return any(app in names for app in apps)

    def _sessions(self) -> list[Session]:
        return list(self._manager.get_sessions()) if self._manager else []

    def _find_spotify(self) -> Session | None:
        for s in self._sessions():
            if self._matches(s, (self._cfg.spotify_app,)):
                return s
        return None

    def _pick_video(self, sessions: list[Session]) -> Session | None:
        videos = [s for s in sessions if self._matches(s, self._cfg.video_apps)]
        if not videos:
            return None
        # Varias pestañas/navegadores: manda la sesión "actual" de Windows.
        current = self._manager.get_current_session()
        if current is not None and self._matches(current, self._cfg.video_apps):
            return current
        for s in videos:
            if _state(s) == PLAYING:
                return s
        return videos[0]

    def _subscribe(self, sessions: list[Session]) -> None:
        ids = {s.source_app_user_model_id for s in sessions}
        for s in sessions:
            app = s.source_app_user_model_id
            if app not in self._tokens:
                tok = s.add_playback_info_changed(lambda *_: self._poke())
                self._tokens[app] = (s, tok)
        for app in list(self._tokens):
            if app not in ids:
                del self._tokens[app]
        for app in ids - self._known_ids:
            log.info("Sesión multimedia detectada: %s", printable(app))
        for app in self._known_ids - ids:
            log.info("Sesión multimedia cerrada: %s", printable(app))
        self._known_ids = ids

    def refresh(self) -> None:
        try:
            sessions = self._sessions()
            self._subscribe(sessions)
            video = self._pick_video(sessions)
            spotify = next(
                (s for s in sessions if self._matches(s, (self._cfg.spotify_app,))), None)
            snap = Snapshot(_state(video), _state(spotify), self._app_name(video))
        except OSError as exc:
            log.warning("Error leyendo sesiones multimedia: %s", exc)
            if not self._failing:
                self._failing = True
                self._on_error("No se pueden leer las sesiones multimedia")
            return
        if self._failing:
            self._failing = False
            self._on_error(None)
        if video is None and not self._warned_no_video:
            self._warned_no_video = True
            log.warning(
                "No se detecta ninguna sesión de vídeo (%s). Abre un vídeo en el "
                "navegador y dale a reproducir; si usas otro navegador, añade su "
                "app id a 'video_apps' en config.json (arriba se listan las "
                "sesiones detectadas).", ", ".join(self._cfg.video_apps))
        elif video is not None:
            self._warned_no_video = False
        if snap != self._last:
            self._last = snap
            self._on_snapshot(snap)

    async def video_details(self) -> VideoDetails | None:
        """La sesión de vídeo que se está vigilando, o None si no hay."""
        try:
            video = self._pick_video(self._sessions())
        except OSError:
            return None
        if video is None:
            return None
        texts: tuple[str, ...] = ()
        try:
            props = await video.try_get_media_properties_async()
            texts = tuple(t.strip() for t in (props.title or "", props.artist or "") if t.strip())
        except OSError:
            pass
        return VideoDetails(video.source_app_user_model_id, _state(video) == PLAYING, texts)

    async def spotify_track(self) -> str | None:
        """"Artista — Canción" de la sesión de Spotify, o None si no hay datos."""
        session = self._find_spotify()
        if session is None:
            return None
        try:
            props = await session.try_get_media_properties_async()
        except OSError as exc:
            log.warning("No se pudo leer la canción de Spotify: %s", exc)
            return None
        title, artist = (props.title or "").strip(), (props.artist or "").strip()
        if not title:
            return None
        return f"{artist} — {title}" if artist else title

    # ---- órdenes a Spotify ---------------------------------------------
    def pause_spotify(self) -> None:
        self._command("pause")

    def play_spotify(self) -> None:
        self._command("play")

    def _command(self, what: str) -> None:
        session = self._find_spotify()
        if session is None:
            log.warning("No hay sesión de Spotify; no puedo hacer %s", what)
            return

        async def run() -> None:
            try:
                op = session.try_pause_async() if what == "pause" else session.try_play_async()
                ok = await op
                log.info("Spotify %s -> %s", what, "OK" if ok else "rechazado")
            except OSError as exc:
                log.warning("Spotify %s falló: %s", what, exc)

        self._loop.create_task(run())
