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
