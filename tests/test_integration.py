"""Controller + DoNotDisturbManager + StatisticsManager reales, cableados como en main.py.

Sin Tk ni winrt: el botón y Spotify se sustituyen por un registro de llamadas. El reloj
del controlador (monotonic) y el de DND/estadísticas (time.time) avanzan juntos.
"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from config import Config
from controller import NONE, PAUSED, PLAYING, Actions, Controller, Snapshot
from dnd_manager import DoNotDisturbManager
from dnd_state import DoNotDisturbMode as M
from statistics_manager import StatisticsManager

WALL0 = datetime(2026, 6, 10, 10, 0).timestamp()


class App:
    def __init__(self, tmp_path):
        self.mono = 0.0
        self.calls = []
        wall = lambda: WALL0 + self.mono  # noqa: E731
        self.dnd = DoNotDisturbManager(tmp_path / "dnd_state.json", now=wall())
        self.stats = StatisticsManager(tmp_path / "events.json", tmp_path / "stats.db",
                                       clock=wall)
        self.stats.track_dnd(self.dnd)
        self.wall = wall
        self.controller = Controller(Config(wait_seconds=2.0), Actions(
            show_button=lambda: self.calls.append("show"),
            hide_button=lambda: self.calls.append("hide"),
            pause_spotify=lambda: self.calls.append("pause"),
            play_spotify=lambda: self.calls.append("play"),
            log_event=self.stats.log_event,
            video_ended=self.dnd.on_video_stopped,
        ), is_dnd_active=lambda: self.dnd.is_active(wall()))

    def at(self, t, video=None, spotify=PAUSED):
        self.mono = t
        if video is not None:
            self.controller.update(Snapshot(video, spotify, "chrome" if video != NONE else ""), t)
        self.controller.tick(t)

    def run(self, until, step=0.25):
        while self.mono < until:
            self.at(round(self.mono + step, 2))


@pytest.fixture
def app(tmp_path):
    return App(tmp_path)


def test_full_cycle_is_recorded(app):
    app.at(0, PLAYING)
    app.at(10, PAUSED)
    app.run(12.5)
    assert app.calls == ["show"]
    app.controller.button_clicked(15)
    assert app.calls == ["show", "play", "hide"]
    s = app.stats.get_summary(1)
    assert (s.total_button_shows, s.total_accepts) == (1, 1)
    assert s.avg_decision_time_seconds == pytest.approx(15 - 12, abs=0.3)
    assert s.most_used_video_app == "chrome"


def test_dnd_suppresses_then_expires(app):
    app.dnd.enable(M.TIMED_15, app.wall())
    app.at(0, PLAYING)
    app.at(10, PAUSED)
    app.run(60)
    assert app.calls == []
    app.run(15 * 60 + 1)  # caduca durante la misma pausa: ahora sí aparece
    assert app.calls == ["show"]
    events = [e.event_type.value for e in app.stats.read_events()]
    assert events.count("dnd_enabled") == 1 and events.count("dnd_disabled") == 1


def test_dnd_from_button_menu_hides_it(app):
    app.at(0, PLAYING)
    app.at(10, PAUSED)
    app.run(13)
    assert app.calls == ["show"]
    app.dnd.enable(M.TIMED_CUSTOM, app.wall(), minutes=20)  # menú del clic derecho
    app.run(13.5)
    assert app.calls == ["show", "hide"]
    assert app.stats.get_summary(1).dnd_usage_count == 1


def test_session_mode_ends_when_video_closes(app):
    app.dnd.enable(M.SESSION, app.wall())
    app.at(0, PLAYING)
    app.at(10, PAUSED)
    app.run(30)
    assert app.calls == [] and app.dnd.get_state() is not None
    app.at(31, NONE)  # se cierra la pestaña
    app.run(33)
    assert app.dnd.get_state() is None
    # como al terminar cualquier vídeo: se ofrece volver a la música
    assert app.calls == ["show"]
    # siguiente vídeo: comportamiento normal
    app.at(40, PLAYING)
    app.run(42)
    app.at(50, PAUSED)
    app.run(53)
    assert app.calls == ["show", "hide", "show"]


def test_pausing_a_video_does_not_end_session_mode(app):
    app.dnd.enable(M.SESSION, app.wall())
    app.at(0, PLAYING)
    app.at(10, PAUSED)
    app.run(120)
    assert app.dnd.is_active(app.wall())


def test_dnd_survives_restart(tmp_path):
    first = App(tmp_path)
    first.dnd.enable(M.TIMED_30, first.wall())
    second = App(tmp_path)  # reinicio: mismo dnd_state.json
    second.at(0, PLAYING)
    second.at(10, PAUSED)
    second.run(60)
    assert second.calls == []
