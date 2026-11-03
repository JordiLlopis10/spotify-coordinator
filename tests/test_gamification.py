"""Gamificación (tarea 7): Properties 15-27 del diseño y casos concretos."""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import given
from hypothesis import strategies as st

from gamification import (ACHIEVEMENTS, BY_ID, HistoryItem, SessionFact, average, broken_streak,
                          focus_score, goal_rate, new_achievements, progress, split_by_day,
                          streak, unlocked, week_start)

TODAY = date(2026, 6, 10)  # miércoles


def ts(day: date, hour: int = 10, minute: int = 0) -> float:
    return datetime(day.year, day.month, day.day, hour, minute).timestamp()


# ---- puntuación de enfoque --------------------------------------------------------------------
@pytest.mark.parametrize("minutes, distractions, missed, score", [
    (30, 0, 0, 90), (45, 0, 0, 100), (60, 2, 0, 85), (60, 2, 1, 80), (10, 20, 3, 0),
    (44.9, 0, 1, 85),
])
def test_focus_score_examples(minutes, distractions, missed, score):
    assert focus_score(minutes, distractions, missed) == score


minutes_st = st.floats(0, 600, allow_nan=False)
counts = st.integers(0, 60)


# Feature: focus-study-assistant, Property 23: Focus Score Range Constraint
@given(minutes_st, counts, counts)
def test_focus_score_range(minutes, distractions, missed):
    assert 0 <= focus_score(minutes, distractions, missed) <= 100


# Feature: focus-study-assistant, Property 24: Focus Score Distraction Monotonicity
@given(minutes_st, counts, counts)
def test_more_distractions_never_score_higher(minutes, distractions, missed):
    assert focus_score(minutes, distractions + 1, missed) <= focus_score(minutes, distractions, missed)


# Feature: focus-study-assistant, Property 25: Focus Score Duration Bonus
@given(st.floats(45, 600), st.floats(0, 44.99), st.integers(0, 3), counts)
def test_long_sessions_get_the_bonus(long, short, distractions, missed):
    assert focus_score(long, distractions, missed) >= focus_score(short, distractions, missed)
    if focus_score(short, distractions, missed) <= 90:
        assert focus_score(long, distractions, missed) == focus_score(short, distractions, missed) + 10


# Feature: focus-study-assistant, Property 26: Focus Score Wellness Bonus
@given(minutes_st, st.integers(0, 3), st.integers(1, 10))
def test_answering_every_reminder_gets_the_bonus(minutes, distractions, missed):
    assert focus_score(minutes, distractions, 0) > focus_score(minutes, distractions, missed) or \
        focus_score(minutes, distractions, missed) == 100


# Feature: focus-study-assistant, Property 27: Average Focus Score Calculation
@given(st.lists(st.floats(0, 100), max_size=30))
def test_average(scores):
    result = average(scores)
    if not scores:
        assert result is None
    else:
        assert result == pytest.approx(sum(scores) / len(scores))


# ---- rachas --------------------------------------------------------------------------------------
def days_back(*offsets, minutes=60):
    return {TODAY - timedelta(days=o): minutes for o in offsets}


@pytest.mark.parametrize("offsets, current, longest", [
    ((), 0, 0),
    ((0,), 1, 1),
    ((1, 2, 3), 3, 3),              # hoy aún no, pero la de ayer sigue viva
    ((2, 3, 4), 0, 3),              # ayer no se estudió: rota
    ((0, 1, 2, 5, 6, 7, 8), 3, 4),
])
def test_streak_examples(offsets, current, longest):
    s = streak(days_back(*offsets), 30, TODAY)
    assert (s.current, s.longest) == (current, longest)


def test_short_days_do_not_count():
    minutes = {**days_back(0, 1), TODAY - timedelta(days=2): 29}
    assert streak(minutes, 30, TODAY).current == 2


def test_broken_streak():
    assert broken_streak(days_back(2, 3, 4), 30, TODAY) == 3   # se perdió ayer: avisar
    assert broken_streak(days_back(1, 2), 30, TODAY) == 0       # sigue viva
    assert broken_streak(days_back(3, 4), 30, TODAY) == 0       # ya se avisó otro día
    assert broken_streak({}, 30, TODAY) == 0


day_sets = st.sets(st.integers(0, 120), max_size=60)


# Feature: focus-study-assistant, Property 22: Streak Calculation from Consecutive Days
@given(day_sets)
def test_streak_is_the_run_ending_today_or_yesterday(offsets):
    s = streak(days_back(*offsets), 30, TODAY)
    expected, start = 0, 0 if 0 in offsets else 1
    while start + expected in offsets:
        expected += 1
    assert s.current == expected
    assert s.current <= s.longest <= len(offsets)


@given(day_sets, st.integers(0, 120))
def test_studying_the_same_day_again_changes_nothing(offsets, extra):
    minutes = days_back(*offsets)
    again = dict(minutes)
    day = TODAY - timedelta(days=extra)
    if day in again:
        again[day] += 45
    assert streak(again, 30, TODAY) == streak(minutes, 30, TODAY)


# ---- objetivos -----------------------------------------------------------------------------------
# Feature: focus-study-assistant, Property 15: Daily Goal Progress Calculation
@given(st.floats(0, 2000), st.integers(1, 1440))
def test_progress_is_clamped_ratio(done, target):
    assert progress(done, target) == pytest.approx(min(1.0, done / target))


def test_progress_without_goal():
    assert progress(50, 0) == 0


# Feature: focus-study-assistant, Property 18: Weekly Goal Reset
@given(st.dates(date(2020, 1, 1), date(2030, 12, 31)))
def test_weeks_start_on_monday(day):
    start = week_start(day)
    assert start.weekday() == 0 and 0 <= (day - start).days < 7


# Feature: focus-study-assistant, Property 17: Daily Goal Reset
def test_daily_progress_counts_only_that_day():
    minutes = {d: m for d, m in split_by_day(ts(TODAY, 23, 30), ts(TODAY + timedelta(days=1), 0, 45))}
    assert minutes == {TODAY: 30, TODAY + timedelta(days=1): 45}  # la medianoche reparte


# Feature: focus-study-assistant, Property 20: Goal Achievement Rate Calculation
@given(st.dictionaries(st.integers(0, 29), st.floats(0, 300), max_size=30), st.integers(1, 300))
def test_goal_rate(by_offset, target):
    minutes = {TODAY - timedelta(days=o): m for o, m in by_offset.items()}
    first = TODAY - timedelta(days=29)
    rate = goal_rate(minutes, target, first, TODAY)
    assert rate == pytest.approx(sum(1 for m in minutes.values() if m >= target) / 30)


@given(st.floats(0, 1e5), st.floats(0, 1e5))
def test_split_by_day_keeps_every_minute(start_offset, length):
    start = ts(TODAY) + start_offset
    parts = split_by_day(start, start + length * 60)
    assert sum(m for _, m in parts) == pytest.approx(length if length > 0 else 0, abs=1e-6)


# ---- logros --------------------------------------------------------------------------------------
def test_there_are_at_least_20_achievements():
    assert len(ACHIEVEMENTS) >= 20
    assert len(BY_ID) == len(ACHIEVEMENTS)  # ids únicos


def session(day, minutes=60, score=90.0, subject="IA", hour=10):
    start = ts(day, hour)
    return HistoryItem(start + minutes * 60, SessionFact(start, start + minutes * 60, subject,
                                                         minutes, score))


def test_unlock_dates_come_from_history():
    first = session(TODAY - timedelta(days=2), minutes=30)
    items = [first, session(TODAY - timedelta(days=1)), session(TODAY, minutes=130, score=100)]
    when, history = unlocked(items)
    assert when["first_session"] == first.timestamp
    assert when["streak_3"] == items[2].timestamp     # al tercer día seguido
    assert when["long_session"] == items[2].timestamp
    assert when["perfect_focus"] == items[2].timestamp
    assert "hours_10" not in when
    assert history.sessions == 3 and history.minutes == 220


def test_distraction_breaks_and_time_of_day_achievements():
    items = [HistoryItem(ts(TODAY, 9) + i, distraction=True) for i in range(10)]
    items += [HistoryItem(ts(TODAY, 9, 30) + i, break_done=True) for i in range(10)]
    items += [session(TODAY, hour=7), session(TODAY, minutes=60, hour=22)]
    when, _ = unlocked(items)
    assert {"distractions_10", "breaks_10", "early_bird", "night_owl"} <= when.keys()


def test_goal_achievements_need_a_goal():
    items = [session(TODAY - timedelta(days=d), minutes=120) for d in range(7)]
    assert "goal_week" not in unlocked(items)[0]
    when, _ = unlocked(items, daily_goal=90)
    assert {"goal_first", "goal_week"} <= when.keys()


def test_new_achievements_in_order():
    before = {"first_session": 1.0}
    after = {"first_session": 1.0, "streak_3": 5.0, "hours_1": 3.0}
    assert [a.id for a in new_achievements(before, after)] == ["hours_1", "streak_3"]


facts = st.builds(lambda day, minutes, score, subject: session(TODAY - timedelta(days=day),
                                                               minutes, score, subject),
                  st.integers(0, 40), st.integers(1, 300), st.floats(0, 100),
                  st.sampled_from(["IA", "Mates", "Historia", "Inglés"]))


# Feature: focus-study-assistant, Property 21: Achievement Unlock at Threshold
@given(st.lists(facts, max_size=25), st.lists(facts, max_size=10))
def test_unlocked_achievements_stay_unlocked(items, more):
    first, _ = unlocked(items)
    later, _ = unlocked(items + more)
    for achievement_id, when in first.items():
        assert later.get(achievement_id, when) <= when  # sigue (y nunca más tarde)
        assert achievement_id in later
