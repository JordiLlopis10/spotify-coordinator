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


# ---- v2.0: estudio (tarea 21) ---------------------------------------------------------------------
@pytest.mark.parametrize("kind, target, expected", [
    ("website", "https://www.Reddit.com/r/secreto?token=abc", "reddit.com"),
    ("website", "reddit.com:443/ruta", "reddit.com"),
    ("app", r"C:\Users\yo\Juegos\Discord.exe", "discord.exe"),
    ("app", "steam", "steam.exe"),
    ("website", "no es un dominio", "?"),
    ("app", "a\nb.exe", "?"),
])
def test_sanitize_target_keeps_only_the_domain_or_exe(kind, target, expected):
    from study_session import sanitize_target

    assert sanitize_target(kind, target) == expected


def test_study_never_stores_titles_urls_or_paths(tmp_path, caplog):
    """Una sesión con títulos y rutas privadas: no aparecen ni en events.json, ni en el log, ni
    en el CSV, ni en el dashboard."""
    from config import BlockingSettings, Config, StudySettings
    from study_stats import aggregate_study, export_study_csv
    from test_study_coordinator import CAMPUS, Rig

    cfg = Config(study=StudySettings(enabled=True, subjects=(("IA", ()),)),
                 blocking=BlockingSettings(enabled=True, apps=("discord.exe",),
                                           websites=("reddit.com",), block_websites=True))
    secrets = ["secreto", "privado", "token", "Juegos", "Clase 4"]
    with caplog.at_level(logging.DEBUG):
        r = Rig(tmp_path, cfg)
        r.titles = [("chrome.exe", "Clase 4: mi tema privado - campus - Google Chrome")]
        r.coord.startup()
        r.coord.detected(CAMPUS, True)
        r.fake.answer_subject(("IA", ""))
        r.titles = [("chrome.exe", "r/secreto: post privado?token=abc - reddit.com - Google Chrome")]
        r.advance(30, step=6)
        r.titles = []
        r.coord.app_blocked(r"C:\Users\yo\Juegos\discord.exe")
        r.advance(60)
        r.coord.end_session(show_summary=False)
        r.stats.flush()
        export_study_csv(aggregate_study(r.stats.read_events()).records, tmp_path / "sesiones.csv")
        r.stats.generate_html_dashboard(tmp_path / "dashboard.html", study=cfg)
    targets = sorted(e.metadata["target"] for e in r.events(EventType.DISTRACTION_BLOCKED))
    assert targets == ["discord.exe", "reddit.com"]
    for name in ("events.json", "sesiones.csv", "dashboard.html"):
        text = (tmp_path / name).read_text(encoding="utf-8-sig")
        assert not [s for s in secrets if s in text], name
    assert not [s for s in secrets if s in caplog.text]


def test_study_state_file_keeps_no_titles(tmp_path):
    from test_study_coordinator import CAMPUS, Rig

    r = Rig(tmp_path)
    r.titles = [("chrome.exe", "Clase privada - Google Chrome")]
    r.coord.startup()
    r.coord.detected(CAMPUS, True)
    r.fake.answer_subject(("IA", "Redes"))
    r.advance(120)
    state = json.loads((tmp_path / "study_state.json").read_text(encoding="utf-8"))
    assert set(state["active"]) <= {"id", "subject", "topic", "platform", "started_at", "last_seen",
                                    "manual", "app_distractions", "website_distractions",
                                    "breaks_done", "breaks_missed"}
    assert "privada" not in json.dumps(state)
