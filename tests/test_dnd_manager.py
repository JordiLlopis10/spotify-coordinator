import json
import math
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import given
from hypothesis import strategies as st

from dnd_state import (TIMED_DURATIONS, DoNotDisturbMode, DoNotDisturbState, next_occurrence,
                       parse_hhmm)

# 2001-2096: datetime.fromtimestamp en Windows no admite timestamps negativos
timestamps = st.floats(min_value=1e9, max_value=4e9, allow_nan=False)
timed_modes = st.sampled_from(sorted(TIMED_DURATIONS, key=lambda m: m.value))
hhmm = st.builds(lambda h, m: f"{h:02d}:{m:02d}", st.integers(0, 23), st.integers(0, 59))


def states():
    timed = st.builds(DoNotDisturbState.start, timed_modes, timestamps)
    session = st.builds(DoNotDisturbState.start, st.just(DoNotDisturbMode.SESSION), timestamps)
    until = st.builds(lambda now, t: DoNotDisturbState.start(DoNotDisturbMode.UNTIL_TIME, now, t),
                      timestamps, hhmm)
    return timed | session | until


# ---- Property 2: cálculos de tiempo ---------------------------------------
@given(timed_modes, timestamps)
def test_timed_expiration_is_enabled_at_plus_duration(mode, now):
    state = DoNotDisturbState.start(mode, now)
    assert state.enabled_at == now
    assert state.expires_at == now + TIMED_DURATIONS[mode]


@given(timed_modes, timestamps)
def test_timed_is_active_until_expiration(mode, now):
    state = DoNotDisturbState.start(mode, now)
    assert not state.is_expired(now)
    assert not state.is_expired(math.nextafter(state.expires_at, 0))  # último instante activo
    assert state.is_expired(state.expires_at)
    assert state.is_expired(state.expires_at + 1)


@given(timestamps, hhmm)
def test_until_time_is_within_next_day(now, target):
    state = DoNotDisturbState.start(DoNotDisturbMode.UNTIL_TIME, now, target)
    assert state.target_time == target
    assert now < state.expires_at <= now + 25 * 3600  # +1 h de margen por el cambio de hora


@given(timestamps)
def test_session_never_expires_by_time(now):
    state = DoNotDisturbState.start(DoNotDisturbMode.SESSION, now)
    assert state.expires_at is None
    assert not state.is_expired(now + 10 * 365 * 24 * 3600)


# ---- Property 7: persistencia ----------------------------------------------
@given(states())
def test_state_json_round_trip(state):
    assert DoNotDisturbState.from_dict(json.loads(json.dumps(state.to_dict()))) == state


# ---- casos concretos ------------------------------------------------------
def test_until_time_later_today_and_tomorrow():
    now = datetime(2026, 6, 10, 14, 0).timestamp()
    assert next_occurrence("15:30", now) == datetime(2026, 6, 10, 15, 30).timestamp()
    assert next_occurrence("13:00", now) == datetime(2026, 6, 11, 13, 0).timestamp()
    assert next_occurrence("14:00", now) == datetime(2026, 6, 11, 14, 0).timestamp()


@pytest.mark.parametrize("text", ["24:00", "12:60", "9:05", "09:5", "ab:cd", "", " 09:05", None])
def test_parse_hhmm_rejects_invalid(text):
    with pytest.raises(ValueError):
        parse_hhmm(text)


def test_parse_hhmm_valid():
    assert parse_hhmm("00:00") == (0, 0)
    assert parse_hhmm("23:59") == (23, 59)


def test_start_rejects_off_and_until_time_without_target():
    with pytest.raises(ValueError):
        DoNotDisturbState.start(DoNotDisturbMode.OFF, 0)
    with pytest.raises(ValueError):
        DoNotDisturbState.start(DoNotDisturbMode.UNTIL_TIME, 0)


@pytest.mark.parametrize("data", [
    [],
    {"mode": "forever", "enabled_at": 1e9},
    {"mode": "timed_15", "enabled_at": "ayer"},
    {"mode": "timed_15", "enabled_at": True},
    {"mode": "timed_15", "enabled_at": 1e9, "expires_at": float("nan")},
    {"mode": "until_time", "enabled_at": 1e9, "expires_at": 1e9 + 60},
    {"mode": "until_time", "enabled_at": 1e9, "expires_at": 1e9 + 60, "target_time": "25:00"},
    {"mode": ["session"], "enabled_at": 1e9},
])
def test_from_dict_rejects_invalid(data):
    with pytest.raises(ValueError):
        DoNotDisturbState.from_dict(data)
