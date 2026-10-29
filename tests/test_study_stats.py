"""Estadísticas de estudio (tarea 8): Properties 9, 19, 28, 29 y 33."""
import csv
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import given
from hypothesis import strategies as st

from statistics_manager import Event, EventType as E, aggregate_days, summarize
from study_stats import (SessionRecord, aggregate_study, export_study_csv, history_items,
                         session_records, split_by_hour, weekly_subject_minutes)

DAY = date(2026, 6, 10)  # miércoles


def at(hour, minute=0, day=DAY):
    return datetime(day.year, day.month, day.day, hour, minute).timestamp()


def ended(end, minutes, subject="IA", topic="", score=90.0, **extra):
    return Event(end, E.STUDY_ENDED, {"session_id": "s", "subject": subject, "topic": topic,
                                     "platform": "moodle", "minutes": minutes,
                                     "focus_score": score, **extra})


def test_session_records_from_events():
    events = [Event(at(9), E.STUDY_STARTED, {"subject": "IA"}), ended(at(10), 60, topic="Redes",
                                                                    breaks_done=2)]
    (r,) = session_records(events)
    assert (r.subject, r.topic, r.started_at, r.ended_at, r.minutes) == ("IA", "Redes", at(9), at(10), 60)
    assert (r.breaks_done, r.trigger, r.focus_score) == (2, "auto", 90.0)


@pytest.mark.parametrize("meta", [{"minutes": -1}, {"minutes": "x"}, {}, {"minutes": True}])
def test_invalid_sessions_are_skipped(meta):
    assert session_records([Event(at(10), E.STUDY_ENDED, meta)]) == []


def test_aggregate_by_day_hour_weekday_subject():
    events = [ended(at(10, 30), 90, "IA", "Redes", 80), ended(at(18), 60, "Mates", "", 100),
              Event(at(9, 30), E.DISTRACTION_BLOCKED, {"kind": "app", "target": "discord.exe"}),
              Event(at(9, 40), E.DISTRACTION_BLOCKED, {"kind": "website", "target": "reddit.com"}),
              Event(at(17, 30), E.BREAK_ANSWERED, {"kind": "eye", "outcome": "done"}),
              Event(at(17, 40), E.BREAK_ANSWERED, {"kind": "eye", "outcome": "missed"}),
              Event(at(17, 50), E.BREAK_ANSWERED, {"kind": "eye", "outcome": "snoozed"})]
    agg = aggregate_study(events)
    d = agg.days[DAY.isoformat()]
    assert (d.minutes, d.sessions, d.avg_focus) == (150, 2, 90)
    assert (d.app_distractions, d.website_distractions, d.breaks_done, d.breaks_missed) == (1, 1, 1, 1)
    assert d.subjects == {"IA": 90, "Mates": 60}
    assert agg.hours[9] == 60 and agg.hours[10] == 30 and agg.hours[17] == 60
    assert agg.weekdays[DAY.weekday()] == 150
    assert agg.topics == {"IA": {"Redes": 90}, "Mates": {"": 60}}


def test_session_across_midnight_counts_in_both_days():
    next_day = DAY + timedelta(days=1)
    agg = aggregate_study([ended(at(0, 30, next_day), 60)])
    assert agg.days[DAY.isoformat()].minutes == pytest.approx(30)
    assert agg.days[next_day.isoformat()].minutes == pytest.approx(30)
    assert agg.days[next_day.isoformat()].sessions == 1  # la sesión cuenta el día que acaba


def test_split_by_hour():
    parts = split_by_hour(at(9, 45), at(11, 15))
    assert [(p.hour, m) for p, m in parts] == [(9, 15), (10, 60), (11, 15)]


# Feature: focus-study-assistant, Property 19: Subject-Specific Progress Tracking
def test_weekly_subject_minutes_only_count_that_week_and_subject():
    monday = DAY - timedelta(days=DAY.weekday())
    records = [SessionRecord("a", "IA", "", "", "auto", at(10, day=monday), at(11, day=monday), 90),
               SessionRecord("b", "Mates", "", "", "auto", at(10), at(10, 30), 90),
               SessionRecord("c", "IA", "", "", "auto", at(10, day=monday - timedelta(days=1)),
                             at(12, day=monday - timedelta(days=1)), 90)]  # domingo anterior
    assert weekly_subject_minutes(records, DAY) == {"IA": 60, "Mates": 30}


def test_history_items_for_achievements():
    events = [ended(at(10), 30), Event(at(9), E.DISTRACTION_BLOCKED, {"kind": "app"}),
              Event(at(9, 30), E.BREAK_ANSWERED, {"outcome": "done"}),
              Event(at(9, 40), E.BREAK_ANSWERED, {"outcome": "missed"})]
    items = history_items(events)
    assert sum(1 for i in items if i.session) == 1
    assert sum(i.distraction for i in items) == 1 and sum(i.break_done for i in items) == 1


def test_export_csv(tmp_path):
    records = [SessionRecord("a", "=HYPERLINK(\"x\")", "Redes", "moodle", "manual",
                             at(9, 30), at(10, 45), 85.0, 1, 0, 2, 0)]
    out = tmp_path / "estudio.csv"
    export_study_csv(records, out)
    header, row = list(csv.reader(out.open(encoding="utf-8")))
    assert header[:4] == ["date", "start", "end", "subject"]
    assert row[:3] == [DAY.isoformat(), "09:30", "10:45"]
    assert row[3].startswith("'=")  # no se ejecuta como fórmula al abrirlo en Excel
    assert row[7:] == ["75.0", "85", "1", "0", "2", "0"]


sessions = st.lists(st.tuples(st.sampled_from(["IA", "Mates", "Historia", "Inglés"]),
                              st.floats(0.1, 400), st.floats(0, 5 * 86400)), max_size=25)


# Feature: focus-study-assistant, Property 28: Statistics Aggregation Consistency
# Feature: focus-study-assistant, Property 29: Subject Breakdown Completeness
@given(sessions)
def test_totals_add_up(items):
    events = [ended(at(0) + offset, minutes, subject) for subject, minutes, offset in items]
    agg = aggregate_study(events)
    total = sum(minutes for _, minutes, _ in items)
    assert agg.minutes == pytest.approx(total, abs=1e-6)
    assert sum(agg.subjects.values()) == pytest.approx(total, abs=1e-6)
    assert sum(agg.hours) == pytest.approx(total, abs=1e-6)
    assert sum(agg.weekdays) == pytest.approx(total, abs=1e-6)
    for d in agg.days.values():
        assert sum(d.subjects.values()) == pytest.approx(d.minutes, abs=1e-6)


# Feature: focus-study-assistant, Property 9: Distraction Logging Completeness
@given(st.lists(st.tuples(st.sampled_from(["app", "website"]), st.floats(0, 30 * 86400)),
                max_size=40))
def test_every_distraction_is_counted(attempts):
    events = [Event(at(0) + offset, E.DISTRACTION_BLOCKED, {"kind": kind}) for kind, offset in attempts]
    agg = aggregate_study(events)
    assert sum(d.app_distractions for d in agg.days.values()) == sum(k == "app" for k, _ in attempts)
    assert sum(d.distractions for d in agg.days.values()) == len(attempts)


# Feature: focus-study-assistant, Property 33: Data Migration Preservation
v1_events = st.lists(st.builds(
    lambda kind, offset: Event(at(8) + offset, kind, {"video_app": "chrome"}),
    st.sampled_from([E.BUTTON_SHOWN, E.BUTTON_ACCEPTED, E.BUTTON_DISMISSED, E.VIDEO_STARTED,
                     E.VIDEO_PAUSED, E.DND_ENABLED]), st.floats(0, 10 * 86400)), max_size=30)


@given(v1_events, sessions)
def test_study_events_do_not_change_the_v1_statistics(v1, study):
    mixed = v1 + [ended(at(0) + offset, minutes, subject) for subject, minutes, offset in study]
    assert summarize(aggregate_days(mixed).values()) == summarize(aggregate_days(v1).values())
