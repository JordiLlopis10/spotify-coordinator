"""Manejo de errores que no encaja en los tests de cada módulo (tareas 16.x)."""
import asyncio
import logging
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import main
import media
from config import Config
from media import MediaWatcher


@pytest.fixture
def hooks():
    saved = sys.excepthook, threading.excepthook
    main.install_excepthooks()
    yield
    sys.excepthook, threading.excepthook = saved


def test_thread_errors_go_to_the_log(hooks, caplog):
    def boom():
        raise RuntimeError("fallo en segundo plano")

    t = threading.Thread(target=boom, name="prueba")
    with caplog.at_level(logging.ERROR, logger="main"):
        t.start()
        t.join()
    record = next(r for r in caplog.records if "hilo prueba" in r.getMessage())
    assert record.exc_info[1].args == ("fallo en segundo plano",)


def test_main_thread_errors_go_to_the_log(hooks, caplog):
    try:
        raise ValueError("sin capturar")
    except ValueError:
        with caplog.at_level(logging.CRITICAL, logger="main"):
            sys.excepthook(*sys.exc_info())
    assert any(r.levelname == "CRITICAL" for r in caplog.records)


# ---- MediaWatcher sin SMTC ---------------------------------------------------------------
class FailingManager:
    @staticmethod
    async def request_async():
        raise OSError("SMTC no disponible")


class HalfManager:
    """request_async funciona pero falla la segunda suscripción."""

    def __init__(self):
        self.removed = []

    def add_sessions_changed(self, cb):
        return "tok1"

    def add_current_session_changed(self, cb):
        raise OSError("no se pudo suscribir")

    def remove_sessions_changed(self, tok):
        self.removed.append(tok)


def test_watcher_start_failure_is_retryable(monkeypatch):
    monkeypatch.setattr(media, "Manager", FailingManager)
    loop = asyncio.new_event_loop()
    watcher = MediaWatcher(Config(), loop, lambda snap: None)
    with pytest.raises(OSError):
        loop.run_until_complete(watcher.start())
    watcher.refresh()  # sin conexión: no rompe
    watcher.stop()     # ni al parar
    loop.close()


def test_watcher_never_keeps_half_a_connection(monkeypatch):
    half = HalfManager()

    class Factory:
        @staticmethod
        async def request_async():
            return half

    monkeypatch.setattr(media, "Manager", Factory)
    loop = asyncio.new_event_loop()
    watcher = MediaWatcher(Config(), loop, lambda snap: None)
    with pytest.raises(OSError):
        loop.run_until_complete(watcher.start())
    assert half.removed == ["tok1"]  # se deshizo la primera suscripción
    watcher.stop()
    loop.close()


def test_watcher_reports_errors_and_recovery():
    errors = []
    loop = asyncio.new_event_loop()
    watcher = MediaWatcher(Config(), loop, lambda snap: None, on_error=errors.append)

    class Broken:
        def get_sessions(self):
            raise OSError("RPC no disponible")

    class Empty:
        def get_sessions(self):
            return []

        def get_current_session(self):
            return None

    watcher._manager = Broken()
    watcher.refresh()
    watcher.refresh()  # se avisa una sola vez
    watcher._manager = Empty()
    watcher.refresh()
    assert errors == ["No se pueden leer las sesiones multimedia", None]
    watcher._manager = None
    loop.close()
