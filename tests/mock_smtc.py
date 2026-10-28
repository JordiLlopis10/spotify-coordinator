"""SMTC falso para probar MediaWatcher sin navegador ni Spotify (tarea 18.1).

Imita la parte de la API de winrt que usa media.py. Los eventos se disparan en otro hilo,
como en Windows, para que pase por el mismo `call_soon_threadsafe` que en la app real.

    smtc = MockSMTC.install(monkeypatch)
    chrome = smtc.add_session("chrome.exe", PLAYING)
    ...
    chrome.set_status(PAUSED)   # dispara playback_info_changed
    settle(loop)                # deja que el bucle procese el refresh()
"""
from __future__ import annotations

import asyncio
import itertools
import threading
from types import SimpleNamespace
from typing import Callable

import media
from media import Status

PLAYING, PAUSED, STOPPED = Status.PLAYING, Status.PAUSED, Status.STOPPED

_tokens = itertools.count(1)


class _Event:
    """add_xxx / remove_xxx de WinRT: un token por suscriptor."""

    def __init__(self, threaded: bool) -> None:
        self._handlers: dict[int, Callable] = {}
        self._threaded = threaded

    def add(self, handler: Callable) -> int:
        token = next(_tokens)
        self._handlers[token] = handler
        return token

    def remove(self, token: int) -> None:
        del self._handlers[token]  # token desconocido = error del código probado

    def __len__(self) -> int:
        return len(self._handlers)

    def fire(self, sender) -> None:
        handlers = list(self._handlers.values())
        if not self._threaded:
            for h in handlers:
                h(sender, None)
            return
        t = threading.Thread(target=lambda: [h(sender, None) for h in handlers],
                             name="winrt-mock")
        t.start()
        t.join()


class MockSession:
    def __init__(self, app_id: str, status=PAUSED, *, title: str = "", artist: str = "",
                 threaded: bool = True) -> None:
        self.source_app_user_model_id = app_id
        self.status = status
        self.title, self.artist = title, artist
        self.closed = False
        self.commands: list[str] = []
        self.accept_commands = True
        self.playback_info_changed = _Event(threaded)

    # ---- API de winrt -----------------------------------------------------
    def get_playback_info(self):
        if self.closed:
            raise OSError("la sesión ya no existe")
        return SimpleNamespace(playback_status=self.status)

    def add_playback_info_changed(self, handler) -> int:
        return self.playback_info_changed.add(handler)

    def remove_playback_info_changed(self, token: int) -> None:
        self.playback_info_changed.remove(token)

    async def try_get_media_properties_async(self):
        return SimpleNamespace(title=self.title, artist=self.artist)

    async def try_pause_async(self) -> bool:
        return self._command("pause", PAUSED)

    async def try_play_async(self) -> bool:
        return self._command("play", PLAYING)

    # ---- control desde el test -------------------------------------------
    def set_status(self, status) -> None:
        self.status = status
        self.playback_info_changed.fire(self)

    def _command(self, what: str, status) -> bool:
        self.commands.append(what)
        if self.accept_commands:
            self.set_status(status)
        return self.accept_commands


class MockSMTC:
    """GlobalSystemMediaTransportControlsSessionManager falso."""

    def __init__(self, *, threaded: bool = True) -> None:
        self.sessions: list[MockSession] = []
        self.current: MockSession | None = None
        self.threaded = threaded
        self.sessions_changed = _Event(threaded)
        self.current_session_changed = _Event(threaded)
        self.broken = False  # get_sessions() lanza OSError (RPC caído)

    @classmethod
    def install(cls, monkeypatch, **kwargs) -> "MockSMTC":
        """Sustituye `media.Manager`: `await Manager.request_async()` devuelve este objeto."""
        smtc = cls(**kwargs)

        async def request_async():
            return smtc

        monkeypatch.setattr(media, "Manager", SimpleNamespace(request_async=request_async))
        return smtc

    # ---- API de winrt -----------------------------------------------------
    def get_sessions(self) -> list[MockSession]:
        if self.broken:
            raise OSError("RPC no disponible")
        return list(self.sessions)

    def get_current_session(self) -> MockSession | None:
        return self.current

    def add_sessions_changed(self, handler) -> int:
        return self.sessions_changed.add(handler)

    def remove_sessions_changed(self, token: int) -> None:
        self.sessions_changed.remove(token)

    def add_current_session_changed(self, handler) -> int:
        return self.current_session_changed.add(handler)

    def remove_current_session_changed(self, token: int) -> None:
        self.current_session_changed.remove(token)

    # ---- control desde el test -------------------------------------------
    def add_session(self, app_id: str, status=PAUSED, *, current: bool = False,
                    **kwargs) -> MockSession:
        kwargs.setdefault("threaded", self.threaded)
        session = MockSession(app_id, status, **kwargs)
        self.sessions.append(session)
        self.sessions_changed.fire(self)
        if current:
            self.set_current(session)
        return session

    def remove_session(self, session: MockSession) -> None:
        session.closed = True
        self.sessions.remove(session)
        if self.current is session:
            self.current = None
        self.sessions_changed.fire(self)

    def set_current(self, session: MockSession | None) -> None:
        self.current = session
        self.current_session_changed.fire(self)

    @property
    def subscribers(self) -> int:
        """Suscripciones vivas (para comprobar que stop() lo deja todo limpio)."""
        return (len(self.sessions_changed) + len(self.current_session_changed)
                + sum(len(s.playback_info_changed) for s in self.sessions))


def settle(loop: asyncio.AbstractEventLoop, rounds: int = 3) -> None:
    """Procesa lo encolado con call_soon_threadsafe y las tareas creadas por los comandos."""
    for _ in range(rounds):
        loop.run_until_complete(asyncio.sleep(0))
