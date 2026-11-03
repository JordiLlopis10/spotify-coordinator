"""Recordatorios de bienestar (tarea 6): Properties 11-14."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import given
from hypothesis import strategies as st

from config import WellnessSettings
from wellness import ANSWER_SECONDS, GAP_SECONDS, MESSAGES, WellnessMonitor

T0 = 1_000_000.0
ONLY_EYE = WellnessSettings(posture_enabled=False, hydration_enabled=False)


def run(monitor, start, end, step=10.0):
    """Ticks cada `step` segundos; devuelve [(instante, Tick)] con algo dentro."""
    out, now = [], start
    while now <= end:
        tick = monitor.tick(now)
        if tick.show or tick.missed:
            out.append((now, tick))
        now += step
    return out


def test_eye_reminder_after_its_interval():
    m = WellnessMonitor(ONLY_EYE)
    m.start(T0)
    assert m.tick(T0 + 19 * 60).show is None
    reminder = m.tick(T0 + 20 * 60).show
    assert reminder.kind == "eye" and reminder.title == MESSAGES["eye"][0]
    assert "20-20-20" in reminder.advice and reminder.snooze_minutes == 5
    assert m.tick(T0 + 20 * 60 + 5).show is None  # uno a la vez


def test_done_snoozed_and_missed():
    m = WellnessMonitor(ONLY_EYE)
    m.start(T0)
    t = T0 + 20 * 60
    m.tick(t)
    m.answer("eye", "snoozed", t + 10)
    assert m.next_due("eye") == t + 10 + 5 * 60
    m.tick(t + 10 + 5 * 60)
    m.answer("eye", "done", t + 400)
    assert m.next_due("eye") == t + 400 + 20 * 60
    m.tick(t + 400 + 20 * 60)
    later = t + 400 + 20 * 60 + ANSWER_SECONDS
    assert m.tick(later).missed == "eye" and m.pending is None
    assert m.next_due("eye") == later + 20 * 60


def test_several_due_come_one_after_another():
    m = WellnessMonitor(WellnessSettings(eye_minutes=45, posture_minutes=45, hydration_minutes=45))
    m.start(T0)
    first = m.tick(T0 + 45 * 60).show
    assert first.kind == "eye"
    m.answer("eye", "done", T0 + 45 * 60 + 1)
    assert m.tick(T0 + 45 * 60 + 30).show is None              # hueco entre avisos
    assert m.tick(T0 + 45 * 60 + 1 + GAP_SECONDS).show.kind == "posture"


def test_disabled_kinds_never_show():
    m = WellnessMonitor(WellnessSettings(enabled=False))
    m.start(T0)
    assert not m.running and run(m, T0, T0 + 4 * 3600, step=60) == []


def test_late_answer_is_ignored_and_bad_outcome_raises():
    m = WellnessMonitor(ONLY_EYE)
    m.start(T0)
    m.answer("eye", "done", T0)  # no había nada pendiente
    assert m.next_due("eye") == T0 + 20 * 60
    with pytest.raises(ValueError):
        m.answer("eye", "quizás", T0)


def test_settings_change_while_running():
    m = WellnessMonitor(WellnessSettings())
    m.start(T0)
    m.update_settings(WellnessSettings(eye_minutes=30, hydration_enabled=False), T0 + 600)
    assert m.next_due("eye") == T0 + 600 + 30 * 60
    assert m.next_due("posture") == T0 + 45 * 60        # no cambió: sigue igual
    assert m.next_due("hydration") is None


def test_stop():
    m = WellnessMonitor(ONLY_EYE)
    m.start(T0)
    m.stop()
    assert not m.running and m.tick(T0 + 3600).show is None


intervals = st.integers(5, 60)


# Feature: focus-study-assistant, Property 11: Break Reminder Timing
@given(intervals, st.floats(0, 3600))
def test_reminder_when_elapsed_reaches_the_interval(minutes, extra):
    m = WellnessMonitor(WellnessSettings(eye_minutes=minutes, posture_enabled=False,
                                         hydration_enabled=False))
    m.start(T0)
    assert m.tick(T0 + minutes * 60 - 1).show is None
    assert m.tick(T0 + minutes * 60 + extra).show.kind == "eye"


# Feature: focus-study-assistant, Property 12: Snooze Reminder Rescheduling
@given(st.integers(1, 60), st.floats(0, ANSWER_SECONDS - 1))
def test_snoozed_reminder_comes_back_after_exactly_the_snooze(snooze, answered_after):
    m = WellnessMonitor(WellnessSettings(eye_snooze_minutes=snooze, posture_enabled=False,
                                         hydration_enabled=False))
    m.start(T0)
    shown = T0 + 20 * 60
    m.tick(shown)
    m.answer("eye", "snoozed", shown + answered_after)
    back = shown + answered_after + snooze * 60
    assert m.tick(back - 0.5).show is None
    assert m.tick(max(back, shown + answered_after + GAP_SECONDS)).show is not None


# Feature: focus-study-assistant, Property 13: DND Break Suppression
@given(st.integers(1, 8))
def test_nothing_shows_during_dnd(hours):
    dnd = [True]
    m = WellnessMonitor(WellnessSettings(), is_dnd_active=lambda: dnd[0])
    m.start(T0)
    assert run(m, T0, T0 + hours * 3600, step=60) == []
    dnd[0] = False
    assert m.tick(T0 + hours * 3600 + 60).show is not None  # al acabar sale lo que venció


# Feature: focus-study-assistant, Property 14: Break Completion Tracking
@given(st.lists(st.sampled_from(["done", "snoozed", None]), min_size=1, max_size=12))
def test_every_reminder_ends_with_one_recorded_outcome(answers):
    m = WellnessMonitor(ONLY_EYE)
    m.start(T0)
    now, outcomes, shown = T0, [], 0
    for answer in answers:
        now = m.next_due("eye") + GAP_SECONDS
        tick = m.tick(now)
        assert tick.show is not None
        shown += 1
        if answer is None:  # sin respuesta: caduca
            tick = m.tick(now + ANSWER_SECONDS)
            assert tick.missed == "eye"
            outcomes.append("missed")
        else:
            m.answer("eye", answer, now + 1)
            outcomes.append(answer)
    assert len(outcomes) == shown and m.pending is None
