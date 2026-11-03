"""StudySessionManager (tarea 5): Properties 2-5, recuperación y final automático."""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from config import UNCATEGORIZED, StudySettings
from statistics_manager import EventType as E
from statistics_manager import StatisticsManager
from study_session import SAVE_SECONDS, StudySessionManager, load_state
from study_stats import aggregate_study, session_records

T0 = datetime(2026, 6, 10, 10, 0).timestamp()


class Rig:
    """Gestor con el StatisticsManager real: lo que se registra pasa el filtro de privacidad."""

    def __init__(self, tmp, **settings):
        self.stats = StatisticsManager(tmp / "events.json", tmp / "stats.db")
        self.state_path = tmp / "study_state.json"
        self.manager = StudySessionManager(self.stats.log_event, StudySettings(**settings),
                                           self.state_path)

    def events(self):
        return self.stats.read_events()

    def kinds(self):
        return [e.event_type for e in self.events()]


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


def test_start_and_end(rig):
    s = rig.manager.start("IA", "Redes", "moodle", T0)
    assert rig.manager.active == s
    assert rig.manager.start("Otra", "", "", T0 + 5) == s  # una sola sesión
    record = rig.manager.end(T0 + 50 * 60)
    assert rig.manager.active is None and rig.manager.end(T0 + 99) is None
    assert (record.subject, record.topic, record.platform, record.trigger) == (
        "IA", "Redes", "moodle", "auto")
    assert record.minutes == 50 and record.focus_score == 100  # 45+ min, sin distracciones
    assert rig.kinds() == [E.STUDY_STARTED, E.STUDY_ENDED]
    assert session_records(rig.events()) == [record]  # el evento lleva todo lo necesario


def test_distractions_and_breaks_are_counted(rig):
    rig.manager.start("IA", "", "", T0, manual=True)
    rig.manager.record_distraction("app", "discord.exe", T0 + 60)
    rig.manager.record_distraction("website", "reddit.com", T0 + 120)
    rig.manager.record_break_shown("eye")
    rig.manager.record_break("eye", "snoozed")
    rig.manager.record_break("eye", "done")
    rig.manager.record_break("posture", "missed")
    record = rig.manager.end(T0 + 30 * 60)
    assert (record.app_distractions, record.website_distractions) == (1, 1)
    assert (record.breaks_done, record.breaks_missed, record.trigger) == (1, 1, "manual")
    assert record.focus_score == 70  # 80 - 2*5, sin bonus
    targets = [e.metadata["target"] for e in rig.events() if e.event_type is E.DISTRACTION_BLOCKED]
    assert targets == ["discord.exe", "reddit.com"]


def test_nothing_is_recorded_without_a_session(rig):
    rig.manager.record_distraction("app", "x.exe", T0)
    rig.manager.record_break("eye", "done")
    rig.manager.record_break_shown("eye")
    rig.manager.touch(T0)
    assert rig.events() == []


# Feature: focus-study-assistant, Property 3: Session Timeout Categorization
def test_no_answer_means_uncategorized_and_keeps_the_last_choice(rig):
    rig.manager.start("IA", "Redes", "", T0)
    rig.manager.end(T0 + 60)
    s = rig.manager.start("", "", "udemy", T0 + 120)  # el diálogo caducó
    assert s.subject == UNCATEGORIZED
    assert rig.manager.last_choice == ("IA", "Redes")


# Feature: focus-study-assistant, Property 4: Subject/Topic Persistence
def test_last_choice_survives_a_restart(tmp_path):
    rig = Rig(tmp_path)
    rig.manager.start("Matemáticas", "Cálculo", "", T0)
    rig.manager.end(T0 + 60)
    again = StudySessionManager(rig.stats.log_event, state_path=rig.state_path)
    assert again.last_choice == ("Matemáticas", "Cálculo")


def test_auto_end_uses_the_last_activity(tmp_path):
    rig = Rig(tmp_path, auto_end_minutes=15)
    rig.manager.start("IA", "", "moodle", T0)
    rig.manager.touch(T0 + 40 * 60)
    assert not rig.manager.should_auto_end(T0 + 50 * 60)
    assert rig.manager.auto_end(T0 + 50 * 60) is None
    record = rig.manager.auto_end(T0 + 56 * 60)
    assert record.ended_at == T0 + 40 * 60 and record.minutes == 40


def test_manual_sessions_never_end_alone(tmp_path):
    rig = Rig(tmp_path, auto_end_minutes=1)
    rig.manager.start("IA", "", "", T0, manual=True)
    assert not rig.manager.should_auto_end(T0 + 10 * 3600)


def test_active_session_is_saved_at_most_every_minute(rig):
    rig.manager.start("IA", "", "", T0)
    rig.manager.touch(T0 + 10)
    assert load_state(rig.state_path).active.last_seen == T0  # aún no
    rig.manager.touch(T0 + SAVE_SECONDS + 1)
    assert load_state(rig.state_path).active.last_seen == T0 + SAVE_SECONDS + 1


def test_recover_after_a_crash(tmp_path):
    rig = Rig(tmp_path)
    rig.manager.start("IA", "Redes", "moodle", T0)
    rig.manager.touch(T0 + 25 * 60)  # se guarda
    # la app se cierra de golpe: otro gestor lee el estado al arrancar
    again = StudySessionManager(rig.stats.log_event, state_path=rig.state_path)
    old = again.recover()
    assert old.subject == "IA" and again.active is None and again.recover() is None
    (record,) = session_records(rig.stats.read_events())
    assert record.trigger == "recovered" and record.minutes == 25  # se pierde < 1 min


# Feature: focus-study-assistant, Property 2: Study Time Recording Completeness
# Feature: focus-study-assistant, Property 5: Study Time Attribution
@settings(max_examples=40, deadline=None)
@given(st.lists(st.tuples(st.sampled_from(["IA", "Mates", "Historia"]),
                          st.sampled_from(["", "Tema 1", "Tema 2"]),
                          st.floats(0.5, 300), st.floats(0, 600)), min_size=1, max_size=8))
def test_durations_and_attribution(sessions):
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        rig = Rig(Path(tmp))
        now, expected = T0, {}
        for subject, topic, minutes, gap in sessions:
            now += gap * 60
            rig.manager.start(subject, topic, "", now)
            now += minutes * 60
            record = rig.manager.end(now)
            assert record.minutes == pytest.approx(minutes)
            expected[(subject, topic)] = expected.get((subject, topic), 0) + minutes
        agg = aggregate_study(rig.events())
        for (subject, topic), minutes in expected.items():
            assert agg.topics[subject][topic] == pytest.approx(minutes)
        assert agg.minutes == pytest.approx(sum(expected.values()))
