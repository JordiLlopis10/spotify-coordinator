import csv
import json
import logging
import sqlite3
import sys
import tempfile
import threading
from contextlib import closing
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from statistics_manager import (Event, EventType, StatisticsManager, aggregate_days,
                                clean_metadata, summarize)

T0 = datetime(2026, 6, 10, 9, 0).timestamp()  # miércoles 9:00 (sin cambio de hora cerca)
E = EventType


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


def make(tmp_path, **kw):
    clock = kw.pop("clock", Clock())
    stats = StatisticsManager(tmp_path / "events.json", tmp_path / "stats.db", clock=clock, **kw)
    return stats, clock


def log_at(stats, clock, t, kind, **meta):
    clock.t = t
    stats.log_event(kind, meta)


def file_events(stats_dir):
    path = Path(stats_dir) / "events.json"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# ---- estrategias ----------------------------------------------------------
json_scalars = (st.none() | st.booleans() | st.integers(-10**6, 10**6) | st.text(max_size=20)
                | st.floats(allow_nan=False, allow_infinity=False))
metadata = st.dictionaries(st.text(max_size=10), json_scalars, max_size=4)
timestamps = st.floats(min_value=T0 - 40 * 86400, max_value=T0, allow_nan=False)
events = st.builds(Event, timestamps, st.sampled_from(list(EventType)), metadata)
realistic_events = st.builds(
    Event, timestamps, st.sampled_from(list(EventType)),
    st.fixed_dictionaries({}, optional={
        "video_app": st.sampled_from(["chrome", "msedge", "firefox"]),
        "decision_time": st.floats(0, 120),
        "mode": st.sampled_from(["session", "timed_15"]),
    }))


# ---- Property 5: integridad del registro -----------------------------------
@given(events)
def test_event_json_round_trip(event):
    assert Event.from_json(event.to_json()) == event


@given(st.lists(realistic_events, max_size=30))
@settings(max_examples=30, deadline=None)
def test_events_survive_file_round_trip(evs):
    with tempfile.TemporaryDirectory() as d:
        stats = StatisticsManager(Path(d) / "events.json", Path(d) / "stats.db")
        stats._queue.queue.extend(evs)  # como si se hubieran registrado en este orden
        assert stats.read_events() == evs


# ---- Property 4/8: agregar es idempotente ------------------------------------
def db_rows(db):
    with closing(sqlite3.connect(db)) as conn:
        return (conn.execute("SELECT * FROM daily_stats ORDER BY date").fetchall(),
                conn.execute("SELECT * FROM hourly_patterns ORDER BY hour").fetchall())


@given(st.lists(realistic_events, max_size=40))
@settings(max_examples=30, deadline=None)
def test_aggregation_is_idempotent(evs):
    with tempfile.TemporaryDirectory() as d:
        stats = StatisticsManager(Path(d) / "events.json", Path(d) / "stats.db",
                                  clock=Clock())
        stats._queue.queue.extend(evs)
        assert stats.aggregate()
        first, summary1 = db_rows(Path(d) / "stats.db"), stats.get_summary(60)
        assert stats.aggregate()
        assert stats.aggregate()
        assert db_rows(Path(d) / "stats.db") == first
        assert stats.get_summary(60) == summary1
        # y la BD da lo mismo que calcular en memoria
        assert summary1 == summarize(aggregate_days(evs).values())


# ---- registro ---------------------------------------------------------------
def test_events_are_batched_until_flush(tmp_path):
    stats, clock = make(tmp_path)
    stats.log_event(E.BUTTON_SHOWN, {"video_app": "chrome"})
    assert not (tmp_path / "events.json").exists()
    stats.flush()
    assert file_events(tmp_path) == [
        {"timestamp": T0, "event_type": "button_shown", "metadata": {"video_app": "chrome"}}]


def test_background_thread_writes_and_stop_flushes(tmp_path):
    stats, clock = make(tmp_path)
    stats.start()
    stats.log_event(E.VIDEO_STARTED, {"video_app": "chrome"})
    stats.stop()
    assert [e["event_type"] for e in file_events(tmp_path)] == ["video_started"]


def test_disabled_logs_nothing(tmp_path):
    stats, clock = make(tmp_path, enabled=False)
    stats.log_event(E.BUTTON_SHOWN)
    stats.flush()
    assert not (tmp_path / "events.json").exists()
    stats.enable()
    stats.log_event(E.BUTTON_SHOWN)
    stats.disable()
    stats.log_event(E.BUTTON_SHOWN)
    stats.flush()
    assert len(file_events(tmp_path)) == 1


def test_metadata_is_limited_to_non_sensitive_fields():
    meta = clean_metadata({"video_app": "chrome", "decision_time": 2.5, "mode": "timed_15",
                           "track_info": "Artista — Canción", "token": "secreto",
                           "user": "yo"})
    assert meta == {"video_app": "chrome", "decision_time": 2.5, "mode": "timed_15"}
    assert clean_metadata({"decision_time": float("nan")}) == {}
    assert clean_metadata({"decision_time": True}) == {}
    assert clean_metadata({"video_app": 3}) == {}
    assert clean_metadata({"video_app": "x" * 500})["video_app"] == "x" * 100
    assert clean_metadata(None) == {}


def test_concurrent_logging_keeps_every_event_in_order(tmp_path):
    stats = StatisticsManager(tmp_path / "events.json", tmp_path / "stats.db")
    stats.start()

    def worker():
        for _ in range(200):
            stats.log_event(E.SPOTIFY_PAUSED)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    stats.stop()
    stamps = [e["timestamp"] for e in file_events(tmp_path)]
    assert len(stamps) == 800
    assert stamps == sorted(stamps)  # Property 3: orden no decreciente


def test_unwritable_events_file_is_logged(tmp_path, caplog):
    stats = StatisticsManager(tmp_path / "no_existe" / "events.json", tmp_path / "stats.db")
    stats.log_event(E.BUTTON_SHOWN)
    stats.flush()
    assert any("se pierden 1 eventos" in r.getMessage() for r in caplog.records)


def test_invalid_lines_are_skipped(tmp_path, caplog):
    stats, clock = make(tmp_path)
    stats.log_event(E.BUTTON_SHOWN)
    stats.flush()
    with open(tmp_path / "events.json", "a", encoding="utf-8") as fh:
        fh.write("{ roto\n\n" + json.dumps({"timestamp": 1, "event_type": "nope"}) + "\n")
    assert len(stats.read_events()) == 1
    assert any("2 líneas inválidas" in r.getMessage() for r in caplog.records)



@pytest.mark.parametrize("line", [
    "[1, 2]",                                                       # no es un objeto
    json.dumps({"timestamp": True, "event_type": "button_shown"}),  # bool no es una fecha
    json.dumps({"timestamp": "ayer", "event_type": "button_shown"}),
    '{"timestamp": Infinity, "event_type": "button_shown"}',
    json.dumps({"timestamp": 1, "event_type": "button_shown", "metadata": [1]}),
])
def test_malformed_event_lines_are_rejected(line):
    with pytest.raises(ValueError):
        Event.from_json(line)


def test_unreadable_events_file_reads_as_empty(tmp_path, caplog):
    (tmp_path / "events.json").mkdir()  # existe pero no se puede leer como fichero
    stats, _ = make(tmp_path)
    assert stats.read_events() == []
    assert any("No se pudo leer events.json" in r.getMessage() for r in caplog.records)


def test_enable_and_disable(tmp_path):
    stats, _ = make(tmp_path)
    stats.disable()
    assert not stats.enabled
    stats.log_event(E.BUTTON_SHOWN)
    stats.enable()
    stats.log_event(E.BUTTON_ACCEPTED)
    assert [e.event_type for e in stats.read_events()] == [E.BUTTON_ACCEPTED]


def test_start_twice_keeps_one_thread(tmp_path):
    stats, _ = make(tmp_path)
    stats.start()
    thread = stats._thread
    stats.start()
    assert stats._thread is thread
    stats.stop()
    assert stats._thread is None


def test_maintenance_errors_do_not_kill_the_thread(tmp_path, caplog, monkeypatch):
    stats, _ = make(tmp_path)

    def boom():
        raise RuntimeError("disco lleno")

    monkeypatch.setattr(stats, "aggregate", boom)
    stats.start()
    stats.log_event(E.BUTTON_SHOWN)
    stats.stop()
    assert any("Fallo en el mantenimiento" in r.getMessage() for r in caplog.records)
    assert len(file_events(tmp_path)) == 1  # el lote final se escribió igual

# ---- resumen ------------------------------------------------------------------
def scenario(stats, clock):
    """Dos días: 3 botones (1 aceptado a los 4 s, 1 descartado a los 2 s, 1 sin respuesta)."""
    day1, day2 = T0 - 86400, T0
    log_at(stats, clock, day1, E.VIDEO_STARTED, video_app="chrome")
    log_at(stats, clock, day1 + 1800, E.VIDEO_PAUSED, video_app="chrome")      # 30 min
    log_at(stats, clock, day1 + 1801, E.BUTTON_SHOWN, video_app="chrome")
    log_at(stats, clock, day1 + 1805, E.BUTTON_ACCEPTED, decision_time=4.0,
           track_info="no debe guardarse")
    log_at(stats, clock, day2, E.VIDEO_STARTED, video_app="firefox")
    log_at(stats, clock, day2 + 600, E.VIDEO_STARTED, video_app="chrome")
    log_at(stats, clock, day2 + 1200, E.VIDEO_PAUSED)                           # 10 min
    log_at(stats, clock, day2 + 3600, E.BUTTON_SHOWN, video_app="chrome")       # 10:00
    log_at(stats, clock, day2 + 3602, E.BUTTON_DISMISSED, decision_time=2.0)
    log_at(stats, clock, day2 + 3700, E.BUTTON_SHOWN, video_app="chrome")
    log_at(stats, clock, day2 + 3760, E.BUTTON_TIMEOUT)
    log_at(stats, clock, day2 + 3800, E.DND_ENABLED, mode="timed_30")
    log_at(stats, clock, day2 + 3900, E.DND_DISABLED, mode="timed_30")


def test_summary_metrics(tmp_path):
    stats, clock = make(tmp_path)
    scenario(stats, clock)
    s = stats.get_summary(30)
    assert (s.total_button_shows, s.total_accepts, s.total_dismissals, s.total_timeouts) == \
        (3, 1, 1, 1)
    assert s.accept_rate == pytest.approx(1 / 3)
    assert s.avg_decision_time_seconds == pytest.approx(3.0)
    assert s.total_active_time_hours == pytest.approx(40 / 60)
    assert s.most_used_video_app == "chrome"
    assert s.most_active_hour == 10
    assert s.dnd_usage_count == 1
    assert "track_info" not in (tmp_path / "events.json").read_text(encoding="utf-8")


def test_summary_respects_day_window(tmp_path):
    stats, clock = make(tmp_path)
    scenario(stats, clock)
    s = stats.get_summary(1)  # solo hoy
    assert (s.total_button_shows, s.total_accepts) == (2, 0)


def test_summary_without_data(tmp_path):
    stats, clock = make(tmp_path)
    s = stats.get_summary()
    assert s.total_button_shows == 0
    assert s.accept_rate == 0.0
    assert s.most_used_video_app is None
    assert s.most_active_hour is None


def test_unmatched_video_events_do_not_count_as_active(tmp_path):
    stats, clock = make(tmp_path)
    log_at(stats, clock, T0, E.VIDEO_PAUSED)
    log_at(stats, clock, T0 + 10, E.VIDEO_STARTED)
    assert stats.get_summary().total_active_time_hours == 0


def test_database_tables(tmp_path):
    stats, clock = make(tmp_path)
    scenario(stats, clock)
    assert stats.aggregate()
    daily, hourly = db_rows(tmp_path / "stats.db")
    assert [r[0] for r in daily] == ["2026-06-09", "2026-06-10"]
    assert len(hourly) == 24
    assert hourly[10] == (10, 1.0, 0.0)  # 2 botones a las 10 en 2 días


# ---- errores de la base de datos ------------------------------------------------
def test_corrupt_database_is_recreated(tmp_path, caplog):
    (tmp_path / "stats.db").write_bytes(b"esto no es sqlite" * 100)
    stats, clock = make(tmp_path)
    assert (tmp_path / "stats.db.corrupt").exists()
    assert any("dañada" in r.getMessage() for r in caplog.records)
    scenario(stats, clock)
    assert stats.aggregate()
    assert stats.get_summary().total_button_shows == 3


def test_falls_back_to_memory_when_database_fails(tmp_path, caplog, monkeypatch):
    stats, clock = make(tmp_path)
    scenario(stats, clock)

    def locked():
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(stats, "_connect", locked)
    assert stats.get_summary().total_button_shows == 3
    assert any("no disponible" in r.getMessage() for r in caplog.records)
    stats.log_event(E.BUTTON_SHOWN)  # se sigue registrando en events.json
    stats.flush()
    assert len(file_events(tmp_path)) == 14



def test_locked_database_at_startup_is_left_alone(tmp_path, caplog, monkeypatch):
    def locked(self):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(StatisticsManager, "_connect", locked)
    make(tmp_path)
    assert any("bloqueada" in r.getMessage() for r in caplog.records)
    assert not (tmp_path / "stats.db.corrupt").exists()


def test_database_that_cannot_be_recreated(tmp_path, caplog, monkeypatch):
    def broken(self):
        raise sqlite3.DatabaseError("file is not a database")

    monkeypatch.setattr(StatisticsManager, "_connect", broken)
    stats, clock = make(tmp_path)
    assert any("No se pudo recrear stats.db" in r.getMessage() for r in caplog.records)
    scenario(stats, clock)
    assert stats.get_summary().total_button_shows == 3  # sigue funcionando en memoria


def test_daily_stats_fall_back_when_reading_fails(tmp_path, caplog, monkeypatch):
    stats, clock = make(tmp_path)
    scenario(stats, clock)
    real = stats._connect
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) > 1:  # aggregate() funciona, la lectura posterior no
            raise sqlite3.OperationalError("disk I/O error")
        return real()

    monkeypatch.setattr(stats, "_connect", flaky)
    days = stats.daily_stats(30)
    assert sum(d.button_shows for d in days) == 3
    assert any("calculo en memoria" in r.getMessage() for r in caplog.records)

# ---- limpieza -------------------------------------------------------------------
def test_clear_old_events(tmp_path):
    stats, clock = make(tmp_path)
    log_at(stats, clock, T0 - 100 * 86400, E.BUTTON_SHOWN)
    log_at(stats, clock, T0 - 10 * 86400, E.BUTTON_SHOWN)
    clock.t = T0
    assert stats.clear_old_events(90) == 1
    assert len(stats.read_events()) == 1
    assert stats.clear_old_events(90) == 0
    assert not (tmp_path / "events.json.tmp").exists()


def test_background_maintenance_cleans_and_aggregates(tmp_path):
    stats, clock = make(tmp_path, retention_days=30)
    log_at(stats, clock, T0 - 40 * 86400, E.BUTTON_SHOWN)
    log_at(stats, clock, T0, E.BUTTON_SHOWN)
    stats.flush()
    stats.start()
    stats.stop()
    assert len(stats.read_events()) == 1
    daily, _ = db_rows(tmp_path / "stats.db")
    assert [r[0] for r in daily] == ["2026-06-10"]



def test_cleanup_write_failure_keeps_events(tmp_path, caplog, monkeypatch):
    import statistics_manager

    stats, clock = make(tmp_path)
    log_at(stats, clock, T0 - 100 * 86400, E.BUTTON_SHOWN)
    clock.t = T0
    stats.flush()

    def fail(path, text):
        raise PermissionError("en uso por OneDrive")

    monkeypatch.setattr(statistics_manager, "atomic_write_text", fail)
    assert stats.clear_old_events(90) == 0
    assert len(stats.read_events()) == 1
    assert any("No se pudo limpiar" in r.getMessage() for r in caplog.records)

# ---- exportación ----------------------------------------------------------------
def test_export_csv(tmp_path):
    stats, clock = make(tmp_path)
    scenario(stats, clock)
    out = tmp_path / "export.csv"
    stats.export_csv(out)
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert [r["date"] for r in rows] == ["2026-06-09", "2026-06-10"]
    assert rows[0]["accepts"] == "1"
    assert rows[0]["active_minutes"] == "30.0"
    assert rows[0]["avg_decision_seconds"] == "4.0"
    assert json.loads(rows[1]["video_app_usage"]) == {"chrome": 1, "firefox": 1}


def test_export_csv_to_bad_path_raises(tmp_path):
    stats, clock = make(tmp_path)
    with pytest.raises(OSError):
        stats.export_csv(tmp_path / "no_existe" / "export.csv")


def dashboard_data(html):
    start = html.index("const DATA = ") + len("const DATA = ")
    return json.loads(html[start:html.index(";\n", start)])


def test_html_dashboard(tmp_path):
    stats, clock = make(tmp_path)
    scenario(stats, clock)
    log_at(stats, clock, T0 + 4000, E.VIDEO_STARTED, video_app="</script><b>x")
    out = tmp_path / "dashboard.html"
    stats.generate_html_dashboard(out)
    html = out.read_text(encoding="utf-8")
    assert "/*__DATA__*/" not in html
    assert "</script><b>" not in html  # el JSON incrustado no puede cerrar el <script>
    data = dashboard_data(html)
    assert data["default"] == 30 and data["theme"] == "dark"
    stats.generate_html_dashboard(out, theme="light")  # otro tema: se regenera
    assert dashboard_data(out.read_text(encoding="utf-8"))["theme"] == "light"
    assert sorted(data["ranges"], key=int) == ["7", "30", "90"]
    month = data["ranges"]["30"]
    assert month["summary"]["total_button_shows"] == 3
    assert month["hours"][10] == 2
    # todos los días del periodo, también los vacíos, terminando hoy
    assert len(month["daily"]) == 30
    assert [d["date"] for d in month["daily"][-2:]] == ["2026-06-09", "2026-06-10"]
    assert sum(d["shows"] for d in month["daily"]) == 3
    assert month["apps"][0] == ["chrome", 2]


def test_dashboard_ranges_and_other_apps(tmp_path):
    stats, clock = make(tmp_path)
    for i, app in enumerate(["a", "b", "c", "d", "e", "f", "g"]):
        for _ in range(7 - i):
            log_at(stats, clock, T0 - 20 * 86400, E.VIDEO_STARTED, video_app=app)
    log_at(stats, clock, T0, E.BUTTON_SHOWN)
    clock.t = T0
    out = tmp_path / "dashboard.html"
    stats.generate_html_dashboard(out, days=14)
    data = dashboard_data(out.read_text(encoding="utf-8"))
    assert data["default"] == 14 and "14" in data["ranges"]  # el pedido se añade a los fijos
    assert data["ranges"]["7"]["apps"] == []  # los vídeos fueron hace 20 días
    apps = data["ranges"]["30"]["apps"]
    assert apps[:5] == [["a", 7], ["b", 6], ["c", 5], ["d", 4], ["e", 3]]
    assert apps[5] == ["Otras", 2 + 1]
    assert data["ranges"]["7"]["summary"]["total_button_shows"] == 1



def test_dashboard_is_only_regenerated_when_data_changes(tmp_path, monkeypatch):
    stats, clock = make(tmp_path)
    scenario(stats, clock)
    out = tmp_path / "dashboard.html"
    assert stats.generate_html_dashboard(out)
    assert not stats.generate_html_dashboard(out)        # mismos datos: se reutiliza
    log_at(stats, clock, T0 + 5000, E.BUTTON_SHOWN)      # (aún en cola: cuenta igual)
    assert stats.generate_html_dashboard(out)
    assert stats.generate_html_dashboard(out, days=7)    # otro periodo
    out.unlink()
    assert stats.generate_html_dashboard(out, days=7)    # la borraron
    clock.t += 86400
    assert stats.generate_html_dashboard(out, days=7)    # otro día: cambia la ventana

def test_dashboard_study_tab_data(tmp_path):
    import dataclasses

    from config import Config, GoalsSettings

    stats, clock = make(tmp_path)
    scenario(stats, clock)
    out = tmp_path / "dashboard.html"
    stats.generate_html_dashboard(out)
    assert dashboard_data(out.read_text(encoding="utf-8"))["study"] is None  # v1: sin pestaña
    cfg = dataclasses.replace(Config(), goals=GoalsSettings(45, (("IA", 100),), 20))
    assert stats.generate_html_dashboard(out, study=cfg)  # con estudio: se regenera
    study = dashboard_data(out.read_text(encoding="utf-8"))["study"]
    assert sorted(study["ranges"], key=int) == ["7", "30", "90"]
    assert study["ranges"]["30"]["summary"]["sessions"] == 0
    assert study["subjects"] == {}
    assert study["ranges"]["7"]["summary"]["daily_goal"] == 45
    assert study["ranges"]["7"]["weekly"] == [["IA", 0, 100]]
    assert len(study["achievements"]) == 27
    assert not any(a["unlocked_at"] for a in study["achievements"])
    log_at(stats, clock, T0 + 600, E.STUDY_ENDED, session_id="s", subject="IA", minutes=10,
           started_at=T0, ended_at=T0 + 600, focus_score=90)
    stats.generate_html_dashboard(out)  # estudio desactivado, pero con sesiones: se ven
    study = dashboard_data(out.read_text(encoding="utf-8"))["study"]
    assert study["ranges"]["7"]["summary"]["sessions"] == 1
    assert study["ranges"]["7"]["summary"]["daily_goal"] == 0
    assert list(study["subjects"]) == ["IA"]  # filtro por asignatura
    assert study["subjects"]["IA"]["7"]["summary"]["minutes"] == 10
    first = next(a for a in study["achievements"] if a["id"] == "first_session")
    assert first["unlocked_at"] == T0 + 600


def test_format_summary(tmp_path):
    from statistics_manager import format_summary

    stats, clock = make(tmp_path)
    scenario(stats, clock)
    text = format_summary(stats.get_summary(30), 30)
    assert "Botones mostrados: 3" in text
    assert "Tasa de aceptación: 33 %" in text
    assert "Hora más activa: 10:00" in text
    (tmp_path / "vacio").mkdir()
    empty, _ = make(tmp_path / "vacio")
    assert "App de vídeo más usada: —" in format_summary(empty.get_summary(), 30)


def test_track_dnd_logs_mode(tmp_path):
    from dnd_manager import DoNotDisturbManager
    from dnd_state import DoNotDisturbMode

    stats, clock = make(tmp_path)
    dnd = DoNotDisturbManager(tmp_path / "dnd.json", now=T0)
    stats.track_dnd(dnd)
    dnd.enable(DoNotDisturbMode.TIMED_30, T0)
    dnd.disable()
    stats.flush()
    assert [(e["event_type"], e["metadata"]) for e in file_events(tmp_path)] == [
        ("dnd_enabled", {"mode": "timed_30"}), ("dnd_disabled", {"mode": "timed_30"})]
    assert stats.get_summary().dnd_usage_count == 1


def test_90_day_study_dashboard_is_fast(tmp_path):
    """18.5: el dashboard de 90 días ≤ 2 s, con mucho más uso del normal (≈17 000 eventos)."""
    import dataclasses
    import time

    from config import Config, GoalsSettings, StudySettings

    lines = []
    for day in range(90):
        base = T0 - day * 86400
        for i in range(40):
            t = base - i * 900
            lines += [(t, E.VIDEO_STARTED, {"video_app": "chrome"}),
                      (t + 600, E.VIDEO_PAUSED, {"video_app": "chrome"}),
                      (t + 601, E.BUTTON_SHOWN, {"video_app": "chrome"}),
                      (t + 604, E.BUTTON_ACCEPTED, {"decision_time": 3.0})]
        for s in range(4):
            start, sid = base - 8 * 3600 + s * 3600, f"{day}-{s}"  # de 1:00 a 5:00
            lines += [(start + 300 * k, kind, {"session_id": sid, "kind": "eye", "outcome": "done",
                                               "target": "reddit.com"})
                      for k in range(3) for kind in (E.DISTRACTION_BLOCKED, E.BREAK_ANSWERED)]
            lines.append((start + 3600, E.STUDY_ENDED, {
                "session_id": sid, "subject": ["IA", "Python", "Mates"][s % 3], "minutes": 60,
                "started_at": start, "ended_at": start + 3600, "focus_score": 85}))
    lines.sort(key=lambda line: line[0])
    (tmp_path / "events.json").write_text("".join(
        json.dumps({"timestamp": t, "event_type": k.value, "metadata": m}) + "\n"
        for t, k, m in lines), encoding="utf-8")
    stats, _ = make(tmp_path)
    cfg = dataclasses.replace(Config(), study=StudySettings(enabled=True),
                              goals=GoalsSettings(60, (("IA", 300),), 30))
    start = time.perf_counter()
    stats.generate_html_dashboard(tmp_path / "dashboard.html", 90, study=cfg)
    assert time.perf_counter() - start < 2.0
    data = dashboard_data((tmp_path / "dashboard.html").read_text(encoding="utf-8"))
    assert data["study"]["ranges"]["90"]["summary"]["sessions"] == 360
