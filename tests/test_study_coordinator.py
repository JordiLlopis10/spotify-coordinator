"""StudyCoordinator (tarea 13.2): el asistente entero con falsos (interfaz, reloj, bloqueos)."""
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from config import UNCATEGORIZED, BlockingSettings, Config, GoalsSettings, StudySettings
from distraction_blocker import HostsResult
from platforms import KNOWN_PLATFORMS, DESKTOP_MEETINGS
from statistics_manager import EventType as E
from statistics_manager import StatisticsManager
from study_coordinator import DECLINE_RESET_SECONDS, StudyCoordinator, StudyUI
from study_session import StudySessionManager
from study_stats import session_records

T0 = datetime(2026, 6, 10, 10, 0).timestamp()
CAMPUS = next(p for p in KNOWN_PLATFORMS if p.id == "thebigschool")


def study_config(**sections):
    study = sections.pop("study", StudySettings(enabled=True, subjects=(("IA", ("Redes",)),)))
    return Config(study=study, **sections)


class FakeUI:
    def __init__(self):
        self.asked, self.reminders, self.summaries, self.notices, self.statuses = [], [], [], [], []
        self.resume_asked, self.hidden = [], 0

    def ui(self):
        return StudyUI(
            ask_subject=lambda name, subjects, default, timeout, done: self.asked.append(
                (name, subjects, default, timeout, done)),
            show_reminder=lambda reminder, done: self.reminders.append((reminder, done)),
            hide_reminder=lambda: setattr(self, "hidden", self.hidden + 1),
            show_summary=self.summaries.append,
            ask_resume=lambda session, done: self.resume_asked.append((session, done)),
            notify=lambda title, message: self.notices.append((title, message)),
            changed=self.statuses.append)

    def answer_subject(self, choice=("IA", "Redes"), declined=False):
        self.asked.pop()[4](choice, declined)


class FakeBlocker:
    def __init__(self):
        self.started, self.stops = [], 0

    def start(self, apps, interval):
        self.started.append((tuple(apps), interval))

    def stop(self):
        self.stops += 1


class FakeHosts:
    def __init__(self, ok=True):
        self.calls, self.ok = [], ok

    def apply(self, websites):
        self.calls.append(("apply", tuple(websites)))
        return HostsResult(self.ok, "" if self.ok else "acceso denegado", len(websites))

    def remove(self):
        self.calls.append(("remove",))
        return HostsResult(True)


class Rig:
    def __init__(self, tmp, cfg=None, installed=True, section=False, hosts_ok=True):
        self.now = T0
        self.dnd = False
        self.busy = False  # un juego a pantalla completa delante
        self.titles = []
        self.stats = StatisticsManager(tmp / "events.json", tmp / "stats.db", clock=lambda: self.now)
        self.state = tmp / "study_state.json"
        self.fake = FakeUI()
        self.blocker, self.hosts = FakeBlocker(), FakeHosts(hosts_ok)
        self.cfg = cfg or study_config()
        self.coord = self.make(installed, section)

    def make(self, installed=True, section=False):
        return StudyCoordinator(
            self.cfg, self.stats, self.fake.ui(), post=lambda fn: fn(), clock=lambda: self.now,
            is_dnd_active=lambda: self.dnd, is_busy=lambda: self.busy,
            manager=StudySessionManager(self.stats.log_event, self.cfg.study, self.state),
            app_blocker=self.blocker, hosts=self.hosts, hosts_task_installed=lambda: installed,
            hosts_section_present=lambda: section, browser_titles=lambda exes: list(self.titles),
            run_in_background=lambda fn: fn())

    def advance(self, seconds, step=30, playing_platform=None):
        end = self.now + seconds
        while self.now < end:
            self.now = min(end, self.now + step)
            if playing_platform is not None:
                self.coord.detected(playing_platform, True)
            self.coord.tick()

    def events(self, kind=None):
        return [e for e in self.stats.read_events() if kind is None or e.event_type is kind]


@pytest.fixture
def rig(tmp_path):
    r = Rig(tmp_path)
    r.coord.startup()
    return r


def test_disabled_does_nothing(tmp_path):
    r = Rig(tmp_path, Config())
    r.coord.startup()
    r.coord.detected(CAMPUS, True)
    r.coord.tick()
    assert r.fake.asked == [] and r.coord.start_session("IA") is None and r.events() == []


# Feature: focus-study-assistant, Property 32: Auto-Start on Platform Detection
def test_detected_platform_asks_and_starts(rig):
    rig.coord.detected(CAMPUS, True)
    rig.coord.detected(CAMPUS, True)  # mientras se pregunta, no se vuelve a preguntar
    (name, subjects, default, timeout, _done), = rig.fake.asked
    assert (name, subjects, default, timeout) == ("The Big School", (("IA", ("Redes",)),), ("", ""), 30)
    rig.fake.answer_subject(("IA", "Redes"))
    s = rig.coord.active
    assert (s.subject, s.topic, s.platform, s.manual) == ("IA", "Redes", "thebigschool", False)
    assert rig.coord.status.active and rig.coord.status.subject == "IA"


def test_paused_video_is_not_a_class_but_a_meeting_is(rig):
    rig.coord.detected(CAMPUS, False)
    assert rig.fake.asked == []
    rig.coord.detected(DESKTOP_MEETINGS["zoom.exe"], False)
    assert rig.fake.asked[0][0] == "Zoom"


def test_no_answer_starts_uncategorized(rig):
    rig.coord.detected(CAMPUS, True)
    rig.fake.answer_subject(None)
    assert rig.coord.active.subject == UNCATEGORIZED


def test_not_now_waits_until_the_class_goes_away(rig):
    rig.coord.detected(CAMPUS, True)
    rig.fake.answer_subject(declined=True)
    rig.advance(120, playing_platform=CAMPUS)
    assert rig.fake.asked == [] and rig.coord.active is None
    rig.now += DECLINE_RESET_SECONDS
    rig.coord.detected(None, False)
    rig.coord.detected(CAMPUS, True)
    assert len(rig.fake.asked) == 1


def test_auto_end_after_the_class_goes_away(rig):
    rig.coord.detected(CAMPUS, True)
    rig.fake.answer_subject()
    rig.advance(50 * 60, playing_platform=CAMPUS)   # 50 min de clase
    rig.advance(16 * 60)                              # sin clase 16 min (fin a los 15)
    assert rig.coord.active is None
    (summary,) = rig.fake.summaries
    assert summary.minutes == pytest.approx(50, abs=0.6)   # hasta la última actividad
    assert summary.subject == "IA" and summary.focus_score >= 90
    assert ("🎓 Logro: Primer paso", "Termina tu primera sesión de estudio") in rig.fake.notices


def test_manual_session_from_the_tray(rig):
    rig.coord.start_session("IA", "", manual=True)
    rig.advance(30 * 60)
    summary = rig.coord.end_session()
    assert summary.minutes == pytest.approx(30) and rig.fake.summaries == [summary]
    assert rig.coord.end_session() is None


def test_reminders_are_shown_answered_and_missed(rig):
    rig.coord.start_session("IA", manual=True)
    rig.advance(20 * 60, step=10)
    reminder, done = rig.fake.reminders[-1]
    assert reminder.kind == "eye" and rig.coord.status.reminder_pending
    done("done")
    rig.advance(45 * 60 - 20 * 60 + 60, step=10)  # llega el de postura y nadie responde
    rig.advance(3 * 60, step=10)
    answers = [e.metadata["outcome"] for e in rig.events(E.BREAK_ANSWERED)]
    assert answers[:2] == ["done", "missed"] and rig.fake.hidden >= 1
    assert len(rig.events(E.BREAK_SHOWN)) >= 2


# Feature: focus-study-assistant, Property 13 (en la app): DND Break Suppression
def test_no_reminders_during_dnd(rig):
    rig.dnd = True
    rig.coord.start_session("IA", manual=True)
    rig.advance(3 * 3600, step=60)
    assert rig.fake.reminders == []


def test_blocked_app_counts_and_warns(rig):
    rig.coord.app_blocked("discord.exe")  # sin sesión: nada
    rig.coord.start_session("IA", manual=True)
    rig.coord.app_blocked("discord.exe")
    assert rig.coord.active.app_distractions == 1
    assert rig.fake.notices[-1][0] == "App bloqueada"


def blocking_rig(tmp_path, **kwargs):
    cfg = study_config(blocking=BlockingSettings(enabled=True, apps=("discord.exe",),
                                                 websites=("reddit.com",), block_websites=True))
    r = Rig(tmp_path, cfg, **kwargs)
    r.coord.startup()
    return r


def test_blocking_follows_the_session(tmp_path):
    r = blocking_rig(tmp_path)
    r.coord.start_session("IA", manual=True)
    assert r.blocker.started == [(("discord.exe",), 2)]
    assert r.hosts.calls == [("apply", ("reddit.com",))]
    r.titles = [("chrome.exe", "reddit.com - Google Chrome")]
    r.advance(30, step=6)
    r.advance(30, step=6)  # la misma web en menos de un minuto: un intento
    assert r.coord.active.website_distractions == 1
    r.coord.end_session()
    assert r.blocker.stops >= 1 and r.hosts.calls[-1] == ("remove",)


def test_websites_without_the_permission_task(tmp_path):
    r = blocking_rig(tmp_path, installed=False)
    r.coord.start_session("IA", manual=True)
    assert r.hosts.calls == [] and r.fake.notices[-1][0] == "Bloqueo de webs sin activar"


def test_hosts_failure_is_reported_and_the_session_goes_on(tmp_path):
    r = blocking_rig(tmp_path, hosts_ok=False)
    r.coord.start_session("IA", manual=True)
    assert r.coord.active is not None
    assert r.fake.notices[-1] == ("No se pudo cambiar el bloqueo de webs", "acceso denegado")


def test_leftover_hosts_block_is_cleaned_at_startup(tmp_path):
    r = Rig(tmp_path, section=True)
    r.coord.startup()
    assert r.hosts.calls == [("remove",)]


# Feature: focus-study-assistant, Property 30: Distraction Blocking Conditional Activation
@settings(max_examples=30, deadline=None)
@given(enabled=st.booleans(), apps=st.lists(st.sampled_from(["a.exe", "b.exe"]), max_size=2,
                                            unique=True))
def test_app_blocking_starts_if_and_only_if_configured(enabled, apps):
    with tempfile.TemporaryDirectory() as tmp:
        cfg = study_config(blocking=BlockingSettings(enabled=enabled, apps=tuple(apps)))
        r = Rig(Path(tmp), cfg)
        r.coord.startup()
        r.coord.start_session("IA", manual=True)
        assert bool(r.blocker.started) == (enabled and bool(apps))


def test_daily_and_weekly_goals_are_celebrated_once(tmp_path):
    cfg = study_config(goals=GoalsSettings(daily_minutes=60, weekly_subject_minutes=(("IA", 90),)))
    r = Rig(tmp_path, cfg)
    r.coord.startup()
    r.coord.start_session("IA", manual=True)
    r.advance(61 * 60, step=30)
    titles = [t for t, _ in r.fake.notices]
    assert titles.count("🎯 Objetivo del día cumplido") == 1
    r.coord.end_session()
    r.coord.start_session("IA", manual=True)
    r.advance(31 * 60, step=30)
    titles = [t for t, _ in r.fake.notices]
    assert titles.count("🎯 Objetivo del día cumplido") == 1
    assert titles.count("🎯 Objetivo semanal de IA cumplido") == 1
    assert {e.metadata["goal"] for e in r.events(E.GOAL_ACHIEVED)} == {
        "daily:2026-06-10", "weekly:IA:2026-06-08"}


def test_broken_streak_is_announced_once_a_day(tmp_path):
    r = Rig(tmp_path)
    for days_ago in (4, 3, 2):  # tres días seguidos... y ayer nada
        r.now = T0 - days_ago * 86400
        r.coord.start_session("IA", manual=True)
        r.now += 40 * 60
        r.coord.end_session(show_summary=False)
    r.now = T0
    r.coord.startup()
    assert ("Racha perdida", "Llevabas 3 días seguidos estudiando. ¡Hoy empiezas otra!") in r.fake.notices
    again = r.make()
    again.startup()  # reiniciar la app el mismo día no lo repite
    assert sum(t == "Racha perdida" for t, _ in r.fake.notices) == 1


def test_crashed_session_is_recovered_and_can_continue(tmp_path):
    r = Rig(tmp_path)
    r.coord.startup()
    r.coord.start_session("IA", "Redes", manual=True)
    r.advance(10 * 60)
    # la app se cierra de golpe: otro coordinador arranca con el mismo estado
    r.now += 3600
    again = r.make()
    again.startup()
    (old, answer), = r.fake.resume_asked
    assert old.subject == "IA"
    answer(True)
    assert again.active.subject == "IA" and again.active.topic == "Redes"
    triggers = [rec.trigger for rec in session_records(r.events())]
    assert triggers == ["recovered"]


def test_turning_study_off_ends_the_session(rig):
    rig.coord.start_session("IA", manual=True)
    rig.coord.update_config(Config())
    assert rig.coord.active is None and rig.fake.summaries


def test_shutdown_closes_the_session_quietly(rig):
    rig.coord.start_session("IA", manual=True)
    rig.now += 600
    rig.coord.shutdown()
    assert rig.coord.active is None and rig.fake.summaries == []
    assert [r.trigger for r in session_records(rig.events())] == ["manual"]


def test_status_for_the_tray(tmp_path):
    from config import WellnessSettings

    # sin recordatorios: uno sin responder bajaría el enfoque (y eso ya se prueba arriba)
    cfg = study_config(goals=GoalsSettings(daily_minutes=120),
                       wellness=WellnessSettings(enabled=False))
    r = Rig(tmp_path, cfg)
    r.coord.startup()
    r.coord.start_session("IA", "Redes", manual=True)
    r.advance(30 * 60, step=20)
    s = r.coord.status
    assert (s.enabled, s.active, s.subject, s.topic) == (True, True, "IA", "Redes")
    assert s.minutes == pytest.approx(30, abs=0.5) and s.today_minutes == pytest.approx(30, abs=0.5)
    assert (s.daily_goal, s.focus_score) == (120, 90)
    assert r.fake.statuses and r.fake.statuses[-1] == s


def test_new_subject_from_the_dialog_is_reported(tmp_path):
    r = Rig(tmp_path)
    new = []
    r.coord = StudyCoordinator(
        r.cfg, r.stats, r.fake.ui(), post=lambda fn: fn(), clock=lambda: r.now,
        manager=StudySessionManager(r.stats.log_event, r.cfg.study, r.state),
        app_blocker=r.blocker, hosts=r.hosts, hosts_task_installed=lambda: True,
        hosts_section_present=lambda: False, browser_titles=lambda exes: [],
        run_in_background=lambda fn: fn(), on_new_subject=lambda s, t: new.append((s, t)))
    r.coord.startup()
    for choice in (("IA", "Redes"), ("IA", "Agentes"), ("Historia", ""), None):
        r.coord.detected(CAMPUS, True)
        r.fake.answer_subject(choice)
        r.coord.end_session(show_summary=False)
    assert new == [("IA", "Agentes"), ("Historia", "")]  # Redes ya existía; sin respuesta, nada


def test_shutdown_removes_the_website_block_synchronously(tmp_path):
    r = blocking_rig(tmp_path)
    queued = []
    r.coord._background = queued.append  # como el hilo de fondo real: no corre solo
    r.coord.start_session("IA", manual=True)
    queued.pop()()  # se aplica
    r.coord.shutdown()
    assert r.hosts.calls == [("apply", ("reddit.com",)), ("remove",)] and queued == []
