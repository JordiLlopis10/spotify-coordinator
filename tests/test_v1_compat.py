"""Compatibilidad con la v1 (tarea 20): ficheros reales escritos por la v1 funcionan sin cambios.

tests/fixtures/v1 lo generó el código de la v1 (commit b81662f): su config.json, y un events.json
y un stats.db con seis botones en junio de 2026 y un No molestar.
"""
import json
import logging
import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from config import (BlockingSettings, Config, GoalsSettings, StudySettings, UISettings,
                    WellnessSettings, load_config, load_config_or_recover)
from statistics_manager import Event, EventType as E, StatisticsManager, aggregate_days, summarize
from study_stats import session_records

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "v1"
NOW = datetime(2026, 6, 10, 12, 0).timestamp()


@pytest.fixture
def v1(tmp_path):
    for name in ("config.json", "events.json", "stats.db"):
        shutil.copy(FIXTURE / name, tmp_path / name)
    return tmp_path


def make_stats(folder, clock=lambda: NOW):
    return StatisticsManager(folder / "events.json", folder / "stats.db", clock=clock)


def test_v1_config_loads_with_the_v2_defaults(v1, caplog):
    before = (v1 / "config.json").read_bytes()
    with caplog.at_level(logging.WARNING):
        cfg, notice = load_config_or_recover(v1 / "config.json")
    assert notice is None and caplog.records == []  # ni aviso ni reparación
    assert (v1 / "config.json").read_bytes() == before  # no se reescribe al leerlo
    assert (cfg.study, cfg.blocking, cfg.wellness, cfg.goals) == (
        StudySettings(), BlockingSettings(), WellnessSettings(), GoalsSettings())
    assert cfg.ui.theme == UISettings().theme
    raw = json.loads(before.decode("utf-8"))
    assert cfg.video_apps == tuple(raw["video_apps"]) and cfg.button_text == raw["button_text"]
    assert load_config(v1 / "config.json") == cfg


def test_v1_config_saved_by_v2_keeps_the_v1_values(v1):
    from config import save_config

    cfg = load_config(v1 / "config.json")
    save_config(cfg, v1 / "config.json")
    data = json.loads((v1 / "config.json").read_text(encoding="utf-8"))
    raw = json.loads((FIXTURE / "config.json").read_text(encoding="utf-8"))
    for key, value in raw.items():  # lo de la v1 sigue igual; lo nuevo se añade
        assert data[key] == value or key == "ui", key
    assert {k: v for k, v in data["ui"].items() if k not in ("theme", "language")} == raw["ui"]
    assert data["study"]["enabled"] is False


def test_v1_events_and_db_work_unchanged(v1):
    stats = make_stats(v1)
    assert not (v1 / "stats.db.corrupt").exists()  # la BD de la v1 vale tal cual
    events = stats.read_events()
    assert len(events) == 26 and session_records(events) == []
    summary = stats.get_summary(30)
    assert (summary.total_button_shows, summary.total_accepts, summary.total_dismissals,
            summary.total_timeouts) == (6, 3, 2, 1)
    assert summary.most_used_video_app == "chrome" and summary.dnd_usage_count == 1
    with closing(sqlite3.connect(v1 / "stats.db")) as conn:
        assert conn.execute("SELECT SUM(button_shows) FROM daily_stats").fetchone() == (6,)


def test_new_events_are_appended_to_the_v1_ones(v1):
    before = (v1 / "events.json").read_bytes()
    stats = make_stats(v1)
    stats.log_event(E.STUDY_ENDED, {"session_id": "s", "subject": "IA", "minutes": 30,
                                    "started_at": NOW - 1800, "ended_at": NOW, "focus_score": 90})
    stats.log_event(E.BUTTON_SHOWN, {"video_app": "chrome"})
    stats.flush()
    after = (v1 / "events.json").read_bytes()
    assert after.startswith(before)  # nada se reescribe ni se migra
    assert len(after.splitlines()) == 28
    assert stats.get_summary(30).total_button_shows == 7
    assert [r.subject for r in session_records(stats.read_events())] == ["IA"]


def test_v1_files_make_a_dashboard(v1):
    from test_statistics_manager import dashboard_data

    stats = make_stats(v1)
    out = v1 / "dashboard.html"
    stats.generate_html_dashboard(out)
    data = dashboard_data(out.read_text(encoding="utf-8"))
    assert data["study"] is None and data["ranges"]["30"]["summary"]["total_button_shows"] == 6
    stats.generate_html_dashboard(out, study=Config(study=StudySettings(enabled=True)))
    study = dashboard_data(out.read_text(encoding="utf-8"))["study"]
    assert study["ranges"]["30"]["summary"]["sessions"] == 0


def test_study_data_can_be_deleted_without_touching_v1_data(v1):
    before = (v1 / "events.json").read_bytes()
    stats = make_stats(v1)
    stats.log_event(E.DISTRACTION_BLOCKED, {"session_id": "s", "kind": "app", "target": "x.exe"})
    stats.flush()
    from study_stats import STUDY_EVENTS

    assert stats.delete_events(STUDY_EVENTS) == 1
    assert (v1 / "events.json").read_bytes() == before


# Feature: focus-study-assistant, Property 33: Data Migration Preservation (ficheros reales)
study_events = st.lists(st.builds(
    lambda kind, offset, minutes: Event(datetime(2026, 6, 1).timestamp() + offset, kind,
                                        {"session_id": "s", "subject": "IA", "minutes": minutes,
                                         "kind": "app", "outcome": "done"}),
    st.sampled_from([E.STUDY_STARTED, E.STUDY_ENDED, E.DISTRACTION_BLOCKED, E.BREAK_SHOWN,
                     E.BREAK_ANSWERED, E.ACHIEVEMENT_UNLOCKED, E.GOAL_ACHIEVED]),
    st.floats(0, 9 * 86400), st.integers(0, 300)), max_size=30)


@settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(extra=study_events)
def test_study_events_never_change_the_v1_statistics(v1, extra):
    real = make_stats(v1).read_events()
    mixed = sorted(real + extra, key=lambda e: e.timestamp)
    assert summarize(aggregate_days(mixed).values()) == summarize(aggregate_days(real).values())
