import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from config import Config
from controller import NONE, PAUSED, PLAYING, Actions, Controller, Snapshot


class Rec:
    def __init__(self):
        self.calls = []
        self.actions = Actions(
            show_button=lambda: self.calls.append("show"),
            hide_button=lambda: self.calls.append("hide"),
            pause_spotify=lambda: self.calls.append("pause"),
            play_spotify=lambda: self.calls.append("play"),
        )


@pytest.fixture
def env():
    rec = Rec()
    return Controller(Config(), rec.actions), rec


def S(video, spotify):
    return Snapshot(video, spotify)


def test_button_after_5s_paused(env):
    c, r = env
    c.update(S(PLAYING, PAUSED), 0)
    c.update(S(PAUSED, PAUSED), 10)
    c.tick(14.9)
    assert r.calls == []
    c.tick(15.0)
    assert r.calls == ["show"]
    c.tick(16)
    assert r.calls == ["show"]  # no se repite


def test_no_button_without_spotify_session(env):
    c, r = env
    c.update(S(PLAYING, NONE), 0)
    c.update(S(PAUSED, NONE), 10)
    c.tick(30)
    assert r.calls == []


def test_no_button_if_spotify_already_playing(env):
    c, r = env
    c.update(S(PLAYING, PAUSED), 0)
    c.update(S(PAUSED, PLAYING), 10)
    c.tick(30)
    assert r.calls == []


def test_click_plays_and_hides(env):
    c, r = env
    c.update(S(PLAYING, PAUSED), 0)
    c.update(S(PAUSED, PAUSED), 10)
    c.tick(15)
    c.button_clicked(16)
    assert r.calls == ["show", "play", "hide"]
    c.tick(100)
    assert r.calls == ["show", "play", "hide"]


def test_dismiss_hides_without_playing(env):
    c, r = env
    c.update(S(PLAYING, PAUSED), 0)
    c.update(S(PAUSED, PAUSED), 10)
    c.tick(15)
    c.button_dismissed(16)
    c.tick(100)
    assert r.calls == ["show", "hide"]
    # y vuelve a ofrecerse en la siguiente pausa
    c.update(S(PLAYING, PAUSED), 110)
    c.tick(112)
    c.update(S(PAUSED, PAUSED), 120)
    c.tick(122)
    c.tick(126)
    assert r.calls[-1] == "show"


def test_video_resumes_hides_button_and_pauses_spotify(env):
    c, r = env
    c.update(S(PLAYING, PAUSED), 0)
    c.update(S(PAUSED, PAUSED), 10)
    c.tick(15)
    c.update(S(PLAYING, PLAYING), 20)  # Spotify sonando
    c.tick(21)  # debounce 1 s
    assert r.calls == ["show", "hide", "pause"]


def test_video_resume_without_spotify_playing_does_not_pause(env):
    c, r = env
    c.update(S(PLAYING, PAUSED), 0)
    c.update(S(PAUSED, PAUSED), 10)
    c.tick(15)
    c.update(S(PLAYING, PAUSED), 20)
    c.tick(21)
    assert r.calls == ["show", "hide"]


def test_debounce_ignores_short_flicker(env):
    c, r = env
    c.update(S(PLAYING, PAUSED), 0)
    c.update(S(PAUSED, PAUSED), 10)
    c.tick(11)                          # pausa confirmada tras el debounce
    c.update(S(PLAYING, PAUSED), 12)    # parpadeo
    c.update(S(PAUSED, PAUSED), 12.5)   # < 1 s: ignorado
    c.tick(15)
    assert r.calls == ["show"]  # la espera cuenta desde t=10


def test_short_pause_is_ignored(env):
    c, r = env
    c.update(S(PLAYING, PLAYING), 0)  # arranque: pausa Spotify
    r.calls.clear()
    c.update(S(PAUSED, PAUSED), 10)
    c.update(S(PLAYING, PAUSED), 10.5)  # vuelve antes de 1 s
    c.tick(30)
    assert r.calls == []


def test_autoclose_after_timeout(env):
    c, r = env
    c.update(S(PLAYING, PAUSED), 0)
    c.update(S(PAUSED, PAUSED), 10)
    c.tick(15)
    c.tick(74.9)
    assert r.calls == ["show"]
    c.tick(75)
    assert r.calls == ["show", "hide"]
    c.tick(200)
    assert r.calls == ["show", "hide"]  # no reaparece en la misma pausa


def test_interaction_resets_autoclose(env):
    c, r = env
    c.update(S(PLAYING, PAUSED), 0)
    c.update(S(PAUSED, PAUSED), 10)
    c.tick(15)
    c.button_interaction(60)
    c.tick(75)
    assert r.calls == ["show"]
    c.tick(120)
    assert r.calls == ["show", "hide"]


def test_startup_both_playing_pauses_spotify(env):
    c, r = env
    c.update(S(PLAYING, PLAYING), 0)
    assert r.calls == ["pause"]


def test_no_video_session_never_shows(env):
    c, r = env
    c.update(S(NONE, PAUSED), 0)
    c.tick(100)
    assert r.calls == []


def test_video_session_closed_counts_as_ended(env):
    c, r = env
    c.update(S(PLAYING, PAUSED), 0)
    c.update(S(NONE, PAUSED), 10)  # pestaña cerrada / vídeo terminado
    c.tick(15)
    assert r.calls == ["show"]


def test_button_closes_if_spotify_starts_elsewhere(env):
    c, r = env
    c.update(S(PLAYING, PAUSED), 0)
    c.update(S(PAUSED, PAUSED), 10)
    c.tick(15)
    c.update(S(PAUSED, PLAYING), 16)
    assert r.calls == ["show", "hide"]


# ---- No molestar y estadísticas ----------------------------------------------------
from statistics_manager import EventType as E  # noqa: E402


class FullRec(Rec):
    def __init__(self):
        super().__init__()
        self.events = []
        self.actions.log_event = lambda kind, meta: self.events.append((kind, meta))
        self.actions.video_ended = lambda: self.calls.append("video_ended")


@pytest.fixture
def full():
    rec, dnd = FullRec(), {"on": False}
    return Controller(Config(), rec.actions, is_dnd_active=lambda: dnd["on"]), rec, dnd


def pause_after_playing(c, app="chrome"):
    c.update(Snapshot(PLAYING, PAUSED, app), 0)
    c.update(Snapshot(PAUSED, PAUSED, app), 10)


def test_dnd_suppresses_button(full):
    c, r, dnd = full
    dnd["on"] = True
    pause_after_playing(c)
    c.tick(15)
    c.tick(60)
    assert r.calls == []


def test_button_appears_if_dnd_ends_during_the_pause(full):
    c, r, dnd = full
    dnd["on"] = True
    pause_after_playing(c)
    c.tick(15)
    dnd["on"] = False
    c.tick(20)
    assert r.calls == ["show"]


def test_enabling_dnd_hides_visible_button(full):
    c, r, dnd = full
    pause_after_playing(c)
    c.tick(15)
    dnd["on"] = True  # p. ej. desde el menú del propio botón
    c.tick(16)
    assert r.calls == ["show", "hide"]
    dnd["on"] = False
    c.tick(30)
    assert r.calls == ["show", "hide"]  # no se repite en esta misma pausa


def test_dnd_does_not_stop_pausing_spotify(full):
    c, r, dnd = full
    dnd["on"] = True
    c.update(S(PAUSED, PLAYING), 0)
    c.update(S(PLAYING, PLAYING), 5)
    c.tick(6.1)
    assert r.calls == ["pause"]


def test_video_ended_after_debounce(full):
    c, r, dnd = full
    c.update(S(PLAYING, PAUSED), 0)
    c.update(S(NONE, PAUSED), 10)
    c.tick(10.5)
    assert "video_ended" not in r.calls
    c.tick(11)
    assert r.calls.count("video_ended") == 1
    c.tick(50)
    assert r.calls.count("video_ended") == 1


def test_brief_session_flicker_is_not_an_end(full):
    c, r, dnd = full
    c.update(S(PLAYING, PAUSED), 0)
    c.update(S(NONE, PAUSED), 10)
    c.update(S(PLAYING, PAUSED), 10.5)
    c.tick(20)
    assert "video_ended" not in r.calls


def test_no_video_ended_without_a_video_first(full):
    c, r, dnd = full
    c.update(S(NONE, PAUSED), 0)
    c.tick(30)
    assert "video_ended" not in r.calls


def test_statistics_events_for_accept(full):
    c, r, _ = full
    pause_after_playing(c, "msedge")
    c.tick(15)
    c.button_clicked(19.5)
    assert r.events == [
        (E.VIDEO_STARTED, {"video_app": "msedge"}),
        (E.VIDEO_PAUSED, {"video_app": "msedge"}),
        (E.BUTTON_SHOWN, {"video_app": "msedge"}),
        (E.BUTTON_ACCEPTED, {"decision_time": 4.5}),
        (E.SPOTIFY_RESUMED, {}),
    ]


def test_statistics_events_for_dismiss_and_timeout(full):
    c, r, _ = full
    pause_after_playing(c)
    c.tick(15)
    c.button_dismissed(17)
    assert r.events[-1] == (E.BUTTON_DISMISSED, {"decision_time": 2.0})
    c.update(S(PLAYING, PAUSED), 20)
    c.tick(21)  # pasa el debounce: el vídeo vuelve a sonar
    c.update(S(PAUSED, PAUSED), 30)
    c.tick(35)
    c.tick(95)
    assert r.events[-1] == (E.BUTTON_TIMEOUT, {})


def test_statistics_event_for_auto_pause(full):
    c, r, _ = full
    c.update(S(PAUSED, PLAYING), 0)
    c.update(S(PLAYING, PLAYING), 5)
    c.tick(6.1)
    assert (E.SPOTIFY_PAUSED, {}) in r.events


def test_startup_paused_does_not_log_video_paused(full):
    c, r, _ = full
    c.update(S(PAUSED, PAUSED), 0)
    c.tick(10)
    assert all(kind is not E.VIDEO_PAUSED for kind, _ in r.events)


def test_update_config_changes_timings(full):
    c, r, _ = full
    c.update_config(Config(wait_seconds=1.0))
    pause_after_playing(c)
    c.tick(11)
    assert r.calls == ["show"]
