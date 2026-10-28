import logging
import sys
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import animation_manager

REAL_TIMER_RESOLUTION = animation_manager.timer_resolution
from hypothesis import given
from hypothesis import strategies as st

from animation_manager import (FRAME_MS, AnimationManager, AnimationType, Tween, ease_out,
                               hide_tween, progress, show_tween)
from config import AnimationSettings


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class FakeWindow:
    """Lo mínimo de tk que usa AnimationManager; los after() se ejecutan a mano con run()."""

    def __init__(self, clock, x=10, y=500):
        self.clock = clock
        self.alpha, self.x, self.y = 1.0, x, y
        self.frames = []  # (t, alpha, x, y)
        self.pending = {}
        self._next_id = 0
        self.destroyed = False

    def attributes(self, name, value):
        assert name == "-alpha"
        self._check()
        self.alpha = value

    def geometry(self, spec):
        self._check()
        x, y = spec.lstrip("+").split("+")
        self.x, self.y = int(x), int(y)
        self.frames.append((self.clock.t, self.alpha, self.x, self.y))

    def winfo_x(self):
        return self.x

    def winfo_y(self):
        return self.y

    def after(self, ms, fn):
        self._next_id += 1
        key = f"after#{self._next_id}"
        self.pending[key] = (ms, fn)
        return key

    def after_cancel(self, key):
        self.pending.pop(key, None)

    def _check(self):
        if self.destroyed:
            raise tk.TclError("bad window path name")

    def run(self, max_frames=1000, step_ms=None):
        """Avanza el reloj y ejecuta los after() pendientes hasta que no quede ninguno."""
        for _ in range(max_frames):
            if not self.pending:
                return
            key, (ms, fn) = next(iter(self.pending.items()))
            del self.pending[key]
            self.clock.t += (step_ms if step_ms is not None else ms) / 1000
            fn()
        raise AssertionError("la animación no termina")


@pytest.fixture(autouse=True)
def timer(monkeypatch):
    """Cuenta los timeBeginPeriod/timeEndPeriod en vez de llamar a Windows."""
    calls = []
    monkeypatch.setattr(animation_manager, "timer_resolution", calls.append)
    return calls


def manager(kind="fade_slide", duration_ms=300, enabled=True):
    clock = Clock()
    return AnimationManager(AnimationSettings(kind, duration_ms, enabled), clock), clock


# ---- funciones puras (Property 3/4: límites) -------------------------------
reals = st.floats(allow_nan=False, allow_infinity=False, min_value=-1e6, max_value=1e6)


@given(reals)
def test_ease_out_bounded(t):
    assert 0.0 <= ease_out(t) <= 1.0


@given(st.floats(0, 1), st.floats(0, 1))
def test_ease_out_monotonic(a, b):
    lo, hi = sorted((a, b))
    assert ease_out(lo) <= ease_out(hi)


def test_ease_out_values():
    assert ease_out(0) == 0
    assert ease_out(1) == 1
    assert ease_out(0.5) == 0.75  # 1 - 0.5^2: decelera


@given(reals, st.floats(min_value=-10, max_value=10, allow_nan=False))
def test_progress_bounded(elapsed, duration):
    assert 0.0 <= progress(elapsed, duration) <= 1.0


@given(st.sampled_from(list(AnimationType)), st.booleans(),
       st.integers(-5000, 5000), st.integers(-5000, 5000),
       st.tuples(st.integers(-500, 500), st.integers(-500, 500)), reals)
def test_tween_values_stay_between_endpoints(kind, showing, x, y, offset, p):
    tween = (show_tween if showing else hide_tween)(kind, x, y, offset)
    alpha, fx, fy = tween.at(p)
    assert 0.0 <= alpha <= 1.0
    assert min(tween.x0, tween.x1) <= fx <= max(tween.x0, tween.x1)
    assert min(tween.y0, tween.y1) <= fy <= max(tween.y0, tween.y1)


@pytest.mark.parametrize("kind, alpha0, start", [
    (AnimationType.NONE, 1.0, (10, 500)),
    (AnimationType.FADE, 0.0, (10, 500)),
    (AnimationType.SLIDE, 1.0, (10, 560)),
    (AnimationType.FADE_SLIDE, 0.0, (10, 560)),
])
def test_show_tween_per_type(kind, alpha0, start):
    tween = show_tween(kind, 10, 500)
    assert tween == Tween(alpha0, 1.0, *start, 10, 500)
    assert tween.at(1.0) == (1.0, 10, 500)


def test_hide_tween_ends_hidden_and_offset():
    assert hide_tween(AnimationType.FADE_SLIDE, 10, 500).at(1.0) == (0.0, 10, 560)
    assert hide_tween(AnimationType.SLIDE, 10, 500).at(1.0) == (1.0, 10, 560)


# ---- AnimationManager --------------------------------------------------------
@pytest.mark.parametrize("duration_ms", [100, 300, 1000, 2000])
def test_show_completes_within_duration_tolerance(duration_ms):
    anim, clock = manager(duration_ms=duration_ms)
    win = FakeWindow(clock)
    done = []
    t0 = clock.t
    anim.animate_show(win, 10, 500, lambda: done.append(clock.t))
    win.run()
    assert len(done) == 1
    assert abs((done[0] - t0) - duration_ms / 1000) <= 0.050
    assert (win.alpha, win.x, win.y) == (1.0, 10, 500)
    assert not anim.busy


def test_first_frame_applied_synchronously():
    anim, clock = manager("fade")
    win = FakeWindow(clock)
    anim.animate_show(win, 10, 500, lambda: None)
    assert win.alpha == 0.0  # antes de cualquier after(): se puede hacer deiconify sin parpadeo
    assert anim.busy


def test_frames_every_16ms_and_values_monotonic():
    anim, clock = manager("fade_slide", 300)
    win = FakeWindow(clock)
    anim.animate_show(win, 10, 500, lambda: None)
    assert all(ms == FRAME_MS for ms, _ in win.pending.values())
    win.run()
    alphas = [a for _, a, _, _ in win.frames]
    ys = [y for _, _, _, y in win.frames]
    assert alphas == sorted(alphas)
    assert ys == sorted(ys, reverse=True)  # sube desde abajo
    assert len(win.frames) >= 300 // FRAME_MS


def test_time_based_not_frame_based():
    """Con fotogramas lentos (50 ms) dura lo mismo, con menos fotogramas."""
    anim, clock = manager(duration_ms=300)
    win = FakeWindow(clock)
    t0, done = clock.t, []
    anim.animate_show(win, 10, 500, lambda: done.append(clock.t))
    win.run(step_ms=50)
    assert done[0] - t0 == pytest.approx(0.3, abs=0.05)
    assert len(win.frames) <= 8


def test_hide_starts_from_current_position():
    anim, clock = manager("slide")
    win = FakeWindow(clock, x=30, y=400)
    done = []
    anim.animate_hide(win, lambda: done.append(True))
    win.run()
    assert done == [True]
    assert (win.x, win.y) == (30, 460)


@pytest.mark.parametrize("settings", [("none", 300, True), ("fade", 300, False)])
def test_no_animation_is_instant(settings):
    anim, clock = manager(*settings)
    win = FakeWindow(clock)
    done = []
    anim.animate_show(win, 10, 500, lambda: done.append(True))
    assert done == [True]
    assert win.pending == {}
    assert (win.alpha, win.x, win.y) == (1.0, 10, 500)


def test_new_animation_cancels_running_one():
    anim, clock = manager("fade", 300)
    win = FakeWindow(clock)
    shown, hidden = [], []
    anim.animate_show(win, 10, 500, lambda: shown.append(True))
    for _ in range(3):  # avanza unos fotogramas
        key, (ms, fn) = next(iter(win.pending.items()))
        del win.pending[key]
        clock.t += ms / 1000
        fn()
    assert 0 < win.alpha < 1
    anim.animate_hide(win, lambda: hidden.append(True))
    # Property 10: la cancelada queda en su estado final antes de empezar la nueva
    assert win.frames[-2][1] == 1.0
    assert len(win.pending) == 1
    win.run()
    assert shown == []
    assert hidden == [True]
    assert win.alpha == 0.0


def test_cancel_leaves_final_state_without_callback():
    anim, clock = manager("fade_slide")
    win = FakeWindow(clock)
    done = []
    anim.animate_show(win, 10, 500, lambda: done.append(True))
    anim.cancel()
    assert (win.alpha, win.x, win.y) == (1.0, 10, 500)
    assert win.pending == {}
    assert done == []
    assert not anim.busy
    anim.cancel()  # sin animación: no hace nada


def test_stalled_animation_completes_and_logs(caplog):
    anim, clock = manager("fade", 2000)
    win = FakeWindow(clock)
    done = []
    anim.animate_show(win, 10, 500, lambda: done.append(True))
    with caplog.at_level(logging.ERROR, logger="animation"):
        win.run(step_ms=1200)  # el hilo de Tk estuvo bloqueado 1.2 s
    assert done == [True]
    assert win.alpha == 1.0
    assert any("atascada" in r.getMessage() for r in caplog.records)


def test_destroyed_window_stops_quietly():
    anim, clock = manager("fade")
    win = FakeWindow(clock)
    done = []
    anim.animate_show(win, 10, 500, lambda: done.append(True))
    win.destroyed = True
    win.run()
    assert done == []
    assert not anim.busy


def test_update_config_applies_to_next_animation():
    anim, clock = manager("fade", 300)
    anim.update_config(AnimationSettings("none", 300, True))
    assert anim.kind is AnimationType.NONE
    win = FakeWindow(clock)
    done = []
    anim.animate_show(win, 10, 500, lambda: done.append(True))
    assert done == [True]


def test_on_complete_can_chain_another_animation():
    anim, clock = manager("fade", 100)
    win = FakeWindow(clock)
    order = []

    def then_hide():
        order.append("shown")
        anim.animate_hide(win, lambda: order.append("hidden"))

    anim.animate_show(win, 10, 500, then_hide)
    win.run()
    assert order == ["shown", "hidden"]


# ---- posiciones -------------------------------------------------------------------
from animation_manager import corner_position, slide_offset  # noqa: E402

WORK = (0, 0, 1920, 1040)  # barra de tareas abajo


@pytest.mark.parametrize("position, xy, offset", [
    ("bottom_left", (16, 1040 - 40 - 16), (0, 60)),
    ("bottom_right", (1920 - 200 - 16, 1040 - 40 - 16), (0, 60)),
    ("top_left", (16, 16), (0, -60)),
    ("top_right", (1920 - 200 - 16, 16), (0, -60)),
])
def test_corner_positions(position, xy, offset):
    assert corner_position(position, 200, 40, WORK, 16) == xy
    assert slide_offset(position) == offset


def test_corner_position_respects_work_area_origin():
    # segundo monitor a la izquierda / barra de tareas arriba
    assert corner_position("top_left", 200, 40, (-1280, 40, 0, 1024), 16) == (-1264, 56)


# ---- temporizador de 1 ms durante la animación -------------------------------
def balanced(calls):
    return calls.count(True) == calls.count(False)


def test_fine_timer_only_while_animating(timer):
    anim, clock = manager("fade", 300)
    win = FakeWindow(clock)
    anim.animate_show(win, 10, 500, lambda: None)
    assert timer == [True]
    win.run()
    assert timer == [True, False]


@pytest.mark.parametrize("ending", ["cancel", "replace", "destroyed", "stalled"])
def test_fine_timer_is_always_given_back(timer, ending):
    anim, clock = manager("fade_slide", 300)
    win = FakeWindow(clock)
    anim.animate_show(win, 10, 500, lambda: None)
    if ending == "cancel":
        anim.cancel()
        anim.cancel()
    elif ending == "replace":
        anim.animate_hide(win, lambda: None)
        win.run()
    elif ending == "destroyed":
        win.destroyed = True
        win.run()
    else:
        win.run(step_ms=1200)
    assert timer and balanced(timer)
    assert not anim.busy


def test_no_animation_does_not_touch_the_timer(timer):
    anim, clock = manager("none")
    anim.animate_show(FakeWindow(clock), 10, 500, lambda: None)
    assert timer == []


def test_real_timer_resolution_calls_windows():
    REAL_TIMER_RESOLUTION(True)  # la función real (el fixture solo sustituye el atributo)
    REAL_TIMER_RESOLUTION(False)
