import json
import math
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import given
from hypothesis import strategies as st

from dnd_state import (MAX_CUSTOM_MINUTES, MIN_CUSTOM_MINUTES, TIMED_DURATIONS, DoNotDisturbMode,
                       DoNotDisturbState, check_minutes, next_occurrence, parse_hhmm)

# 2001-2096: datetime.fromtimestamp en Windows no admite timestamps negativos
timestamps = st.floats(min_value=1e9, max_value=4e9, allow_nan=False)
timed_modes = st.sampled_from(sorted(TIMED_DURATIONS, key=lambda m: m.value))
custom_minutes = st.integers(MIN_CUSTOM_MINUTES, MAX_CUSTOM_MINUTES)
hhmm = st.builds(lambda h, m: f"{h:02d}:{m:02d}", st.integers(0, 23), st.integers(0, 59))


def states():
    timed = st.builds(DoNotDisturbState.start, timed_modes, timestamps)
    session = st.builds(DoNotDisturbState.start, st.just(DoNotDisturbMode.SESSION), timestamps)
    until = st.builds(lambda now, t: DoNotDisturbState.start(DoNotDisturbMode.UNTIL_TIME, now, t),
                      timestamps, hhmm)
    custom = st.builds(
        lambda now, m: DoNotDisturbState.start(DoNotDisturbMode.TIMED_CUSTOM, now, minutes=m),
        timestamps, custom_minutes)
    return timed | session | until | custom


# ---- Property 2: cálculos de tiempo ---------------------------------------
@given(timed_modes, timestamps)
def test_timed_expiration_is_enabled_at_plus_duration(mode, now):
    state = DoNotDisturbState.start(mode, now)
    assert state.enabled_at == now
    assert state.expires_at == now + TIMED_DURATIONS[mode]


@given(timestamps, custom_minutes)
def test_custom_expiration_is_enabled_at_plus_minutes(now, minutes):
    state = DoNotDisturbState.start(DoNotDisturbMode.TIMED_CUSTOM, now, minutes=minutes)
    assert state.minutes == minutes
    assert state.expires_at == now + minutes * 60


@pytest.mark.parametrize("minutes", [None, 0, -5, MAX_CUSTOM_MINUTES + 1, 2.5, True, "10"])
def test_custom_rejects_invalid_minutes(minutes):
    with pytest.raises(ValueError):
        check_minutes(minutes)
    with pytest.raises(ValueError):
        DoNotDisturbState.start(DoNotDisturbMode.TIMED_CUSTOM, 1e9, minutes=minutes)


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
    {"mode": "timed_custom", "enabled_at": 1e9, "expires_at": 1e9 + 60},
    {"mode": "timed_custom", "enabled_at": 1e9, "expires_at": 1e9 + 60, "minutes": 0},
])
def test_from_dict_rejects_invalid(data):
    with pytest.raises(ValueError):
        DoNotDisturbState.from_dict(data)


# ---- DoNotDisturbManager ----------------------------------------------------
from dnd_manager import DoNotDisturbManager  # noqa: E402

T0 = datetime(2026, 6, 10, 14, 0).timestamp()


@pytest.fixture
def state_file(tmp_path):
    return tmp_path / "dnd_state.json"


def test_manager_starts_inactive_without_file(state_file):
    dnd = DoNotDisturbManager(state_file, now=T0)
    assert not dnd.is_active(T0)
    assert dnd.get_state() is None
    assert not state_file.exists()


@pytest.mark.parametrize("mode", sorted(TIMED_DURATIONS, key=lambda m: m.value))
def test_manager_timed_expiration(state_file, mode):
    dnd = DoNotDisturbManager(state_file, now=T0)
    dnd.enable(mode, T0)
    end = T0 + TIMED_DURATIONS[mode]
    assert dnd.is_active(T0)
    assert dnd.is_active(end - 1)
    assert state_file.exists()
    assert not dnd.is_active(end)
    assert dnd.get_state() is None
    assert not state_file.exists()  # caducar también se persiste


def test_manager_session_mode(state_file):
    dnd = DoNotDisturbManager(state_file, now=T0)
    dnd.enable(DoNotDisturbMode.SESSION, T0)
    assert dnd.is_active(T0 + 10 * 3600)  # no caduca por tiempo
    dnd.on_video_stopped()
    assert not dnd.is_active(T0 + 10 * 3600)
    assert not state_file.exists()


def test_video_stopped_does_not_end_timed_mode(state_file):
    dnd = DoNotDisturbManager(state_file, now=T0)
    dnd.enable(DoNotDisturbMode.TIMED_30, T0)
    dnd.on_video_stopped()
    assert dnd.is_active(T0 + 60)


def test_manager_until_time(state_file):
    dnd = DoNotDisturbManager(state_file, now=T0)
    dnd.enable(DoNotDisturbMode.UNTIL_TIME, T0, "15:30")
    target = datetime(2026, 6, 10, 15, 30).timestamp()
    assert dnd.is_active(target - 1)
    assert not dnd.is_active(target)


def test_manager_until_time_invalid_target_keeps_previous(state_file):
    dnd = DoNotDisturbManager(state_file, now=T0)
    dnd.enable(DoNotDisturbMode.TIMED_15, T0)
    with pytest.raises(ValueError):
        dnd.enable(DoNotDisturbMode.UNTIL_TIME, T0, "25:00")
    assert dnd.get_state().mode is DoNotDisturbMode.TIMED_15


def test_manager_enable_replaces_and_off_disables(state_file):
    dnd = DoNotDisturbManager(state_file, now=T0)
    dnd.enable(DoNotDisturbMode.TIMED_60, T0)
    dnd.enable(DoNotDisturbMode.TIMED_15, T0 + 60)
    assert dnd.get_state().expires_at == T0 + 60 + 15 * 60
    dnd.enable(DoNotDisturbMode.OFF, T0 + 120)
    assert not dnd.is_active(T0 + 120)
    assert not state_file.exists()


def test_manager_state_survives_restart(state_file):
    DoNotDisturbManager(state_file, now=T0).enable(DoNotDisturbMode.TIMED_30, T0)
    saved = DoNotDisturbManager(state_file, now=T0).get_state()  # "antes" de reiniciar
    restored = DoNotDisturbManager(state_file, now=T0 + 600)
    assert restored.get_state() == saved
    assert restored.is_active(T0 + 600)


def test_manager_discards_expired_state_on_load(state_file):
    DoNotDisturbManager(state_file, now=T0).enable(DoNotDisturbMode.TIMED_15, T0)
    restored = DoNotDisturbManager(state_file, now=T0 + 15 * 60)
    assert restored.get_state() is None
    assert not state_file.exists()


@pytest.mark.parametrize("content", ["{ roto", "[]", '{"mode": "forever", "enabled_at": 1}'])
def test_manager_ignores_unreadable_file(state_file, caplog, content):
    state_file.write_text(content, encoding="utf-8")
    dnd = DoNotDisturbManager(state_file, now=T0)
    assert not dnd.is_active(T0)
    assert any("ilegible" in r.getMessage() for r in caplog.records)
    assert not state_file.exists()


def test_manager_keeps_working_when_file_cannot_be_written(tmp_path, caplog):
    dnd = DoNotDisturbManager(tmp_path / "no_existe" / "dnd_state.json", now=T0)
    dnd.enable(DoNotDisturbMode.TIMED_30, T0)
    assert dnd.is_active(T0 + 60)  # sigue en memoria
    assert any(r.levelname == "ERROR" and "solo en memoria" in r.getMessage()
               for r in caplog.records)


def test_manager_file_is_plain_json(state_file):
    DoNotDisturbManager(state_file, now=T0).enable(DoNotDisturbMode.SESSION, T0)
    data = json.loads(state_file.read_text(encoding="utf-8"))
    assert data == {"mode": "session", "enabled_at": T0, "expires_at": None, "target_time": None,
                    "minutes": None}
    assert not state_file.with_name("dnd_state.json.tmp").exists()


def test_manager_concurrent_access(state_file):
    import threading

    dnd = DoNotDisturbManager(state_file, now=T0)
    errors = []

    def worker(i):
        try:
            for k in range(50):
                dnd.enable(DoNotDisturbMode.TIMED_15, T0 + k)
                dnd.is_active(T0 + k + i)
                if k % 7 == 0:
                    dnd.disable()
        except Exception as exc:  # pragma: no cover - solo si falla
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    restored = DoNotDisturbManager(state_file, now=T0).get_state()
    assert restored == dnd.get_state()  # el fichero refleja el último estado en memoria


def test_old_state_file_without_minutes_still_loads(state_file):
    state_file.write_text(json.dumps({"mode": "timed_30", "enabled_at": T0,
                                      "expires_at": T0 + 1800, "target_time": None}),
                          encoding="utf-8")
    assert DoNotDisturbManager(state_file, now=T0).is_active(T0 + 60)


def test_manager_custom_duration(state_file):
    dnd = DoNotDisturbManager(state_file, now=T0)
    dnd.enable(DoNotDisturbMode.TIMED_CUSTOM, T0, minutes=45)
    assert dnd.is_active(T0 + 45 * 60 - 1)
    assert DoNotDisturbManager(state_file, now=T0).get_state().minutes == 45
    assert not dnd.is_active(T0 + 45 * 60)


def test_listeners_see_every_change_once(state_file):
    dnd = DoNotDisturbManager(state_file, now=T0)
    seen = []
    dnd.add_listener(lambda state: seen.append(state and state.mode))
    dnd.enable(DoNotDisturbMode.TIMED_15, T0)
    dnd.disable()
    dnd.disable()  # ya desactivado: sin aviso
    dnd.enable(DoNotDisturbMode.SESSION, T0)
    dnd.on_video_stopped()
    dnd.enable(DoNotDisturbMode.TIMED_15, T0)
    dnd.is_active(T0 + 15 * 60)  # caduca
    dnd.is_active(T0 + 15 * 60)
    with pytest.raises(ValueError):
        dnd.enable(DoNotDisturbMode.TIMED_CUSTOM, T0)  # sin minutos: no cambia nada
    M = DoNotDisturbMode
    assert seen == [M.TIMED_15, None, M.SESSION, None, M.TIMED_15, None]


def test_listener_errors_do_not_break_manager(state_file, caplog):
    dnd = DoNotDisturbManager(state_file, now=T0)

    def broken(state):
        raise RuntimeError("boom")

    dnd.add_listener(broken)
    dnd.enable(DoNotDisturbMode.TIMED_15, T0)
    assert dnd.is_active(T0)
    assert any("listener" in r.getMessage() for r in caplog.records)


def test_listener_runs_without_lock_held(state_file):
    """Un listener que usa el gestor desde otro hilo no debe bloquearse."""
    import threading

    dnd = DoNotDisturbManager(state_file, now=T0)
    results, blocked = [], []

    def listener(state):
        t = threading.Thread(target=lambda: results.append(dnd.is_active(T0)))
        t.start()
        t.join(timeout=2)
        blocked.append(t.is_alive())  # (un assert aquí lo capturaría el propio gestor)

    dnd.add_listener(listener)
    dnd.enable(DoNotDisturbMode.SESSION, T0)
    dnd.on_video_stopped()
    assert blocked == [False, False], "el listener se llamó con el lock tomado"
    assert results == [True, False]
