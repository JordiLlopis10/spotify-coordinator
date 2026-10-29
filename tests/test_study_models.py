"""Modelos de la sesión de estudio y study_state.json (tarea 3)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import given
from hypothesis import strategies as st

from study_session import (SessionSummary, StudySession, StudyState, load_state, save_state)

T0 = 1_780_000_000.0


def test_new_session_cleans_names():
    s = StudySession.new("  Matemáticas  ", "", "moodle", T0)
    assert (s.subject, s.topic, s.platform, s.started_at, s.last_seen) == (
        "Matemáticas", "", "moodle", T0, T0)
    assert StudySession.new("", "Cálculo", "", T0).subject == "Sin categoría"
    assert len(s.id) == 32 and s.id != StudySession.new("x", "", "", T0).id


def test_changes_create_copies():
    s = StudySession.new("IA", "Redes", "udemy", T0)
    t = s.with_distraction("app").with_distraction("website").with_break(True).with_break(False)
    assert (s.distractions, t.distractions) == (0, 2)
    assert (t.app_distractions, t.website_distractions, t.breaks_done, t.breaks_missed) == (1, 1, 1, 1)
    assert t.seen(T0 + 60).last_seen == T0 + 60
    assert t.seen(T0 + 60).seen(T0 + 30).last_seen == T0 + 60  # nunca hacia atrás
    with pytest.raises(ValueError):
        s.with_distraction("telefono")


def test_minutes():
    s = StudySession.new("IA", "", "", T0)
    assert s.minutes(T0 + 90 * 60) == 90
    assert s.minutes(T0 - 5) == 0


def test_summary_properties():
    summary = SessionSummary("IA", "", "moodle", T0, T0 + 3600, 85.0, 2, 1, 3, 0)
    assert (summary.minutes, summary.distractions) == (60, 3)


sessions = st.builds(
    StudySession.new, st.sampled_from(["IA", "Matemáticas", "Historia"]),
    st.sampled_from(["", "Redes", "Cálculo"]), st.sampled_from(["", "moodle", "custom:campus"]),
    st.floats(1e9, 2e9), st.booleans())


@given(session=sessions, distractions=st.lists(st.sampled_from(["app", "website"]), max_size=5),
       breaks=st.lists(st.booleans(), max_size=5), extra=st.floats(0, 1e5))
def test_session_json_round_trip(session, distractions, breaks, extra):
    for kind in distractions:
        session = session.with_distraction(kind)
    for done in breaks:
        session = session.with_break(done)
    session = session.seen(session.started_at + extra)
    assert StudySession.from_dict(json.loads(json.dumps(session.to_dict()))) == session


@pytest.mark.parametrize("raw", [
    None, [], {"id": "x"},
    {"id": "x", "subject": "IA", "started_at": "ayer", "last_seen": 1},
    {"id": "x", "subject": "IA", "started_at": 10, "last_seen": 5},          # al revés
    {"id": "x", "subject": "IA", "started_at": 1, "last_seen": 2, "breaks_done": -1},
    {"id": "x", "subject": "IA", "started_at": float("nan"), "last_seen": 2},
])
def test_invalid_sessions_are_rejected(raw):
    assert StudySession.from_dict(raw) is None


def test_state_round_trip(tmp_path):
    path = tmp_path / "study_state.json"
    assert load_state(path) == StudyState()  # no existe
    state = StudyState(StudySession.new("IA", "Redes", "moodle", T0).with_break(True), "IA", "Redes")
    assert save_state(state, path)
    assert load_state(path) == state
    assert save_state(StudyState(None, "IA", ""), path)
    assert load_state(path) == StudyState(None, "IA", "")


def test_corrupt_state_is_set_aside(tmp_path, caplog):
    path = tmp_path / "study_state.json"
    path.write_text("{ roto", encoding="utf-8")
    assert load_state(path) == StudyState()
    assert (tmp_path / "study_state.json.corrupt").exists()
    path.write_text(json.dumps({"active": {"id": "x"}, "last_subject": "IA"}), encoding="utf-8")
    assert load_state(path) == StudyState(None, "IA", "")  # sesión mala descartada, resto vale
    assert "no es válida" in caplog.text


def test_save_failure_is_reported(tmp_path):
    assert not save_state(StudyState(), tmp_path / "no_existe" / "study_state.json")
