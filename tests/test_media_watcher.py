"""MediaWatcher contra un SMTC falso (tareas 18.1 y 18.3): sin navegador ni Spotify reales."""
import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from config import Config
from controller import NONE, Actions, Controller, Snapshot
from controller import PAUSED as S_PAUSED, PLAYING as S_PLAYING
import media
from media import MediaWatcher, app_names, firefox_aliases
from mock_smtc import PAUSED, PLAYING, STOPPED, MockSMTC, settle


class Rig:
    def __init__(self, monkeypatch, cfg=None, aliases=None):
        self.smtc = MockSMTC.install(monkeypatch)
        self.loop = asyncio.new_event_loop()
        self.snaps: list[Snapshot] = []
        self.errors: list[str | None] = []
        self.watcher = MediaWatcher(cfg or Config(), self.loop, self.snaps.append,
                                    on_error=self.errors.append, aliases=aliases or {})

    def start(self):
        self.loop.run_until_complete(self.watcher.start())

    @property
    def last(self) -> Snapshot:
        return self.snaps[-1]

    def settle(self):
        settle(self.loop)

    def close(self):
        self.watcher.stop()
        self.loop.close()


@pytest.fixture
def rig(monkeypatch):
    r = Rig(monkeypatch)
    yield r
    r.close()


# ---- detección de vídeo ------------------------------------------------------------------
@pytest.mark.parametrize("app_id, name", [
    ("chrome.exe", "chrome"),
    ("Chrome", "chrome"),
    ("MSEdge", "msedge"),
    ("firefox.exe", "firefox"),
    ("Mozilla.Firefox_n80bbvh6b1yt2!App", "firefox"),  # Firefox de la Microsoft Store
])
def test_video_browsers_are_detected(rig, app_id, name):
    rig.smtc.add_session(app_id, PLAYING)
    rig.start()
    assert rig.last == Snapshot(S_PLAYING, NONE, name)


@pytest.mark.parametrize("app_id", [
    "PSExpressCore.exe",
    "Microsoft.ZuneVideo_8wekyb3d8bbwe!Microsoft.ZuneVideo",
    "msedgewebview2.exe",       # WebView2 de Widgets/Outlook: no es el navegador Edge
    "chromedriver.exe",
    "308046B0AF4A39CB",         # hash de Firefox sin su alias del registro
])
def test_other_apps_are_not_video(rig, app_id, caplog):
    rig.smtc.add_session(app_id, PLAYING)
    with caplog.at_level(logging.WARNING, logger="media"):
        rig.start()
    assert rig.last == Snapshot(NONE, NONE)
    assert "No se detecta ninguna sesión de vídeo" in caplog.text



def test_firefox_hash_is_recognised_through_its_alias(monkeypatch):
    rig = Rig(monkeypatch, aliases={"308046b0af4a39cb": "firefox"})
    rig.smtc.add_session("308046B0AF4A39CB", PLAYING)
    rig.start()
    assert rig.last == Snapshot(S_PLAYING, NONE, "firefox")
    rig.close()


def test_exact_app_id_in_config_still_works(monkeypatch):
    """El log aconseja copiar el app id tal cual a video_apps: eso tiene que bastar."""
    rig = Rig(monkeypatch, Config(video_apps=("308046b0af4a39cb",)))
    rig.smtc.add_session("308046B0AF4A39CB", PLAYING)
    rig.start()
    assert rig.last == Snapshot(S_PLAYING, NONE, "308046b0af4a39cb")
    rig.close()


@pytest.mark.parametrize("app_id, spotify", [
    ("Spotify.exe", True),
    ("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", True),  # Spotify de la Microsoft Store
    ("spotify-launcher.exe", False),
])
def test_spotify_variants(rig, app_id, spotify):
    rig.smtc.add_session(app_id, PLAYING)
    rig.start()
    assert rig.last.spotify == (S_PLAYING if spotify else NONE)


@pytest.mark.parametrize("app_id, includes, excludes", [
    ("chrome.exe", {"chrome.exe", "chrome"}, set()),
    ("Chrome", {"chrome"}, set()),
    ("MSEdge", {"msedge"}, set()),
    ("msedgewebview2.exe", {"msedgewebview2"}, {"msedge"}),
    (r"C:\Program Files\VideoLAN\VLC\vlc.exe", {"vlc"}, {"videolan"}),
    ("Mozilla.Firefox_n80bbvh6b1yt2!App", {"firefox", "mozilla.firefox"}, {"n80bbvh6b1yt2"}),
])
def test_app_names(app_id, includes, excludes):
    names = app_names(app_id)
    assert includes <= names
    assert not excludes & names


def test_app_names_use_aliases():
    assert "firefox" in app_names("308046B0AF4A39CB", {"308046b0af4a39cb": "firefox"})
    assert "firefox" not in app_names("308046B0AF4A39CB")


class FakeKey:
    def __init__(self, values):
        self.values = values

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_firefox_aliases_from_registry(monkeypatch):
    keys = {(media.winreg.HKEY_CURRENT_USER, media.winreg.KEY_WOW64_64KEY):
            [(r"C:\Program Files\Mozilla Firefox", "308046B0AF4A39CB", 1),
             (r"D:\Firefox", "  ", 1)],
            (media.winreg.HKEY_LOCAL_MACHINE, media.winreg.KEY_WOW64_32KEY):
            [(r"C:\Program Files (x86)\Mozilla Firefox", "E7CF176E110C211B", 1)]}

    def open_key(root, path, reserved, access):
        assert path == media.FIREFOX_IDS_KEY
        view = access & (media.winreg.KEY_WOW64_64KEY | media.winreg.KEY_WOW64_32KEY)
        if (root, view) not in keys:
            raise FileNotFoundError(path)
        return FakeKey(keys[(root, view)])

    def enum_value(key, i):
        if i >= len(key.values):
            raise OSError("no more data")
        return key.values[i]

    monkeypatch.setattr(media.winreg, "OpenKey", open_key)
    monkeypatch.setattr(media.winreg, "EnumValue", enum_value)
    assert firefox_aliases() == {"308046b0af4a39cb": "firefox", "e7cf176e110c211b": "firefox"}


def test_firefox_aliases_without_firefox(monkeypatch):
    def missing(*args):
        raise FileNotFoundError("no está")

    monkeypatch.setattr(media.winreg, "OpenKey", missing)
    assert firefox_aliases() == {}

def test_no_video_warning_is_logged_once(rig, caplog):
    with caplog.at_level(logging.WARNING, logger="media"):
        rig.start()
        rig.watcher.refresh()
        rig.watcher.refresh()
    assert caplog.text.count("No se detecta ninguna sesión de vídeo") == 1


@pytest.mark.parametrize("status, state", [(PLAYING, S_PLAYING), (PAUSED, S_PAUSED),
                                           (STOPPED, S_PAUSED)])
def test_playback_status_mapping(rig, status, state):
    rig.smtc.add_session("chrome.exe", status)
    rig.start()
    assert rig.last.video == state


def test_closed_session_reads_as_none(rig):
    chrome = rig.smtc.add_session("chrome.exe", PLAYING)
    rig.start()
    chrome.closed = True  # desaparece entre get_sessions() y get_playback_info()
    rig.watcher.refresh()
    assert rig.last.video == NONE


def test_session_without_playback_info_reads_as_none(rig, monkeypatch):
    """Al cerrar una pestaña, Windows puede dar None en vez del estado (antes: AttributeError
    en refresh() y ese cambio se perdía)."""
    chrome = rig.smtc.add_session("chrome.exe", PLAYING)
    rig.smtc.add_session("Spotify.exe", PAUSED)
    rig.start()
    monkeypatch.setattr(chrome, "get_playback_info", lambda: None)
    rig.watcher.refresh()
    assert rig.last.video == NONE and rig.last.spotify == S_PAUSED


# ---- eventos de Windows ------------------------------------------------------------------
def test_status_changes_arrive_through_events(rig):
    chrome = rig.smtc.add_session("chrome.exe", PAUSED)
    rig.start()
    chrome.set_status(PLAYING)  # el evento llega en otro hilo, como en Windows
    assert rig.last.video == S_PAUSED  # aún no: espera a que el bucle lo procese
    rig.settle()
    assert rig.last.video == S_PLAYING


def test_new_and_closed_sessions_arrive_through_events(rig, caplog):
    rig.start()
    with caplog.at_level(logging.INFO, logger="media"):
        chrome = rig.smtc.add_session("chrome.exe", PLAYING)
        rig.settle()
        assert rig.last.video == S_PLAYING
        rig.smtc.remove_session(chrome)
        rig.settle()
    assert rig.last == Snapshot(NONE, NONE)
    assert "Sesión multimedia detectada: chrome.exe" in caplog.text
    assert "Sesión multimedia cerrada: chrome.exe" in caplog.text


def test_snapshot_only_emitted_on_change(rig):
    chrome = rig.smtc.add_session("chrome.exe", PLAYING)
    rig.start()
    for _ in range(3):
        rig.watcher.refresh()
    chrome.set_status(PLAYING)
    rig.settle()
    assert len(rig.snaps) == 1


def test_stop_removes_every_subscription(rig):
    rig.smtc.add_session("chrome.exe", PLAYING)
    rig.smtc.add_session("Spotify.exe", PAUSED)
    rig.start()
    assert rig.smtc.subscribers == 4
    rig.watcher.stop()
    assert rig.smtc.subscribers == 0


# ---- Spotify -----------------------------------------------------------------------------
def test_spotify_state_is_tracked(rig):
    spotify = rig.smtc.add_session("Spotify.exe", PLAYING)
    rig.start()
    assert rig.last.spotify == S_PLAYING
    spotify.set_status(PAUSED)
    rig.settle()
    assert rig.last.spotify == S_PAUSED
    rig.smtc.remove_session(spotify)
    rig.settle()
    assert rig.last.spotify == NONE


def test_spotify_is_never_taken_as_video(rig):
    rig.smtc.add_session("Spotify.exe", PLAYING, current=True)
    rig.start()
    assert rig.last == Snapshot(NONE, S_PLAYING)


def test_pause_and_play_reach_spotify(rig, caplog):
    spotify = rig.smtc.add_session("Spotify.exe", PLAYING)
    rig.start()
    with caplog.at_level(logging.INFO, logger="media"):
        rig.watcher.pause_spotify()
        rig.settle()
        assert rig.last.spotify == S_PAUSED
        rig.watcher.play_spotify()
        rig.settle()
    assert spotify.commands == ["pause", "play"]
    assert rig.last.spotify == S_PLAYING
    assert "Spotify pause -> OK" in caplog.text


def test_rejected_command_is_logged(rig, caplog):
    spotify = rig.smtc.add_session("Spotify.exe", PAUSED)
    spotify.accept_commands = False
    rig.start()
    with caplog.at_level(logging.INFO, logger="media"):
        rig.watcher.play_spotify()
        rig.settle()
    assert "Spotify play -> rechazado" in caplog.text


def test_command_without_spotify_only_warns(rig, caplog):
    rig.start()
    with caplog.at_level(logging.WARNING, logger="media"):
        rig.watcher.play_spotify()
    assert "No hay sesión de Spotify" in caplog.text


@pytest.mark.parametrize("title, artist, text", [
    ("Song", "Band", "Band — Song"),
    ("Song", "", "Song"),
    ("  ", "Band", None),
])
def test_spotify_track(rig, title, artist, text):
    rig.smtc.add_session("Spotify.exe", PAUSED, title=title, artist=artist)
    rig.start()
    assert rig.loop.run_until_complete(rig.watcher.spotify_track()) == text


def test_spotify_track_without_spotify(rig):
    rig.start()
    assert rig.loop.run_until_complete(rig.watcher.spotify_track()) is None


# ---- varias sesiones ---------------------------------------------------------------------
def test_windows_current_session_wins(rig):
    rig.smtc.add_session("chrome.exe", PLAYING)
    edge = rig.smtc.add_session("MSEdge", PAUSED)
    rig.smtc.set_current(edge)
    rig.start()
    assert rig.last == Snapshot(S_PAUSED, NONE, "msedge")


def test_playing_tab_wins_when_current_is_not_video(rig):
    rig.smtc.add_session("chrome.exe", PAUSED)
    rig.smtc.add_session("MSEdge", PLAYING)
    rig.smtc.add_session("Spotify.exe", PLAYING, current=True)
    rig.start()
    assert rig.last == Snapshot(S_PLAYING, S_PLAYING, "msedge")


def test_first_video_when_none_is_playing(rig):
    rig.smtc.add_session("chrome.exe", PAUSED)
    rig.smtc.add_session("MSEdge", PAUSED)
    rig.start()
    assert rig.last.video_app == "chrome"


def test_switching_current_session(rig):
    chrome = rig.smtc.add_session("chrome.exe", PLAYING, current=True)
    edge = rig.smtc.add_session("MSEdge", PAUSED)
    rig.start()
    assert rig.last.video_app == "chrome"
    rig.smtc.set_current(edge)
    rig.settle()
    assert rig.last == Snapshot(S_PAUSED, NONE, "msedge")
    rig.smtc.remove_session(edge)
    rig.settle()
    assert rig.last.video_app == "chrome"
    assert chrome.status == PLAYING


def test_video_apps_update_applies_on_next_refresh(rig):
    rig.smtc.add_session("vlc.exe", PLAYING)
    rig.start()
    assert rig.last.video == NONE
    rig.watcher.update_config(Config(video_apps=("vlc",)))
    rig.watcher.refresh()
    assert rig.last == Snapshot(S_PLAYING, NONE, "vlc")


def test_broken_smtc_reports_once_and_recovers(rig):
    rig.smtc.add_session("chrome.exe", PLAYING)
    rig.start()
    rig.smtc.broken = True
    rig.watcher.refresh()
    rig.watcher.refresh()
    rig.smtc.broken = False
    rig.watcher.refresh()
    assert rig.errors == ["No se pueden leer las sesiones multimedia", None]


# ---- MediaWatcher + Controller, como en main.py ------------------------------------------
def test_full_flow_with_controller(monkeypatch):
    """Spotify suena → empieza un vídeo → se pausa Spotify → el vídeo se pausa → botón → reanudar."""
    rig = Rig(monkeypatch)
    clock = [0.0]
    calls = []
    cfg = Config(wait_seconds=2.0, debounce_seconds=1.0)
    controller = Controller(cfg, Actions(
        show_button=lambda: calls.append("show"),
        hide_button=lambda: calls.append("hide"),
        pause_spotify=rig.watcher.pause_spotify,
        play_spotify=rig.watcher.play_spotify,
    ))
    rig.watcher._on_snapshot = lambda snap: controller.update(snap, clock[0])

    def advance(seconds):
        end = clock[0] + seconds
        while clock[0] < end:
            clock[0] = round(clock[0] + 0.25, 2)
            controller.tick(clock[0])
            rig.settle()

    spotify = rig.smtc.add_session("Spotify.exe", PLAYING)
    chrome = rig.smtc.add_session("chrome.exe", PAUSED)
    rig.start()
    advance(2)
    chrome.set_status(PLAYING)
    advance(2)
    assert spotify.commands == ["pause"] and spotify.status == PAUSED
    chrome.set_status(PAUSED)
    advance(4)
    assert calls == ["show"]
    controller.button_clicked(clock[0])
    rig.settle()
    assert spotify.commands == ["pause", "play"] and spotify.status == PLAYING
    assert calls == ["show", "hide"]
    rig.close()


# ---- v2.0: datos del vídeo para detectar plataformas --------------------------------------------
def test_video_details(rig):
    rig.smtc.add_session("Spotify.exe", PLAYING, title="Canción", artist="Grupo")
    rig.smtc.add_session("chrome.exe", PLAYING, title="Tema 3: Redes", artist="Campus Virtual")
    rig.start()
    details = rig.loop.run_until_complete(rig.watcher.video_details())
    assert details.app_id == "chrome.exe" and details.playing
    assert details.texts == ("Tema 3: Redes", "Campus Virtual")


def test_video_details_without_video_or_texts(rig):
    rig.start()
    assert rig.loop.run_until_complete(rig.watcher.video_details()) is None
    rig.smtc.add_session("chrome.exe", PAUSED)
    details = rig.loop.run_until_complete(rig.watcher.video_details())
    assert details.texts == () and not details.playing
