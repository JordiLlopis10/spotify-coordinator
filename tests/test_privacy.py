"""Privacidad y seguridad (tarea 21): todo se queda en este PC y no se guarda nada personal."""
import ast
import json
import logging
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest

import config
import dnd_manager
import main
import statistics_manager
from mock_smtc import PAUSED, PLAYING, MockSMTC, settle
from statistics_manager import EventType, StatisticsManager

APP_MODULES = sorted(p for p in ROOT.glob("*.py") if not p.name.startswith("test_"))
NETWORK = {"socket", "ssl", "http", "urllib", "requests", "httpx", "aiohttp", "ftplib",
           "smtplib", "websocket", "websockets", "xmlrpc"}


def imported_modules(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module.split(".")[0]


@pytest.mark.parametrize("path", APP_MODULES, ids=lambda p: p.name)
def test_no_module_can_send_data_over_the_network(path):
    assert not NETWORK & set(imported_modules(path))


def test_dashboard_never_goes_online(tmp_path):
    """La página lleva datos y gráficos dentro: no descarga nada ni envía nada."""
    stats = StatisticsManager(tmp_path / "events.json", tmp_path / "stats.db")
    stats.log_event(EventType.BUTTON_SHOWN, {"video_app": "chrome"})
    out = tmp_path / "dashboard.html"
    stats.generate_html_dashboard(out)
    html = out.read_text(encoding="utf-8")
    urls = set(re.findall(r"https?://[^\s\"'<>)]+", html))
    assert urls == {"http://www.w3.org/2000/svg"}  # el espacio de nombres de SVG, no una descarga
    for api in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "<form", "<img",
                "<script src", "<link", "@import", "url(http", "import("):
        assert api not in html


def test_files_are_kept_next_to_the_app():
    for path in (config.CONFIG_PATH, dnd_manager.STATE_PATH, statistics_manager.EVENTS_PATH,
                 statistics_manager.DB_PATH, main.LOG_FILE, main.DASHBOARD_FILE):
        assert path.parent == ROOT


def test_events_never_store_extra_metadata(tmp_path):
    stats = StatisticsManager(tmp_path / "events.json", tmp_path / "stats.db")
    stats.log_event(EventType.BUTTON_SHOWN, {"video_app": "chrome", "track": "Artista — Canción",
                                             "title": "Mi clase privada", "user": "yo"})
    stats.flush()
    line = json.loads((tmp_path / "events.json").read_text(encoding="utf-8"))
    assert line["metadata"] == {"video_app": "chrome"}


def test_song_titles_are_not_logged(monkeypatch, caplog):
    import asyncio

    from config import Config
    from media import MediaWatcher

    smtc = MockSMTC.install(monkeypatch)
    smtc.add_session("Spotify.exe", PAUSED, title="Canción secreta", artist="Artista")
    smtc.add_session("chrome.exe", PLAYING)
    loop = asyncio.new_event_loop()
    watcher = MediaWatcher(Config(), loop, lambda snap: None, aliases={})
    with caplog.at_level(logging.DEBUG):
        loop.run_until_complete(watcher.start())
        assert loop.run_until_complete(watcher.spotify_track()) == "Artista — Canción secreta"
        watcher.play_spotify()
        settle(loop)
    watcher.stop()
    loop.close()
    assert "Canción secreta" not in caplog.text


def test_app_ids_cannot_forge_log_lines(monkeypatch, caplog):
    import asyncio

    from config import Config
    from media import MediaWatcher

    smtc = MockSMTC.install(monkeypatch)
    smtc.add_session("evil.exe\n12:00:00.000 INFO    main: línea falsa", PLAYING)
    loop = asyncio.new_event_loop()
    watcher = MediaWatcher(Config(), loop, lambda snap: None, aliases={})
    with caplog.at_level(logging.INFO, logger="media"):
        loop.run_until_complete(watcher.start())
    watcher.stop()
    loop.close()
    assert all("\n" not in r.getMessage() for r in caplog.records)
    assert "evil.exe\\n12:00" in caplog.text
