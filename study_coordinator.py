"""El asistente de estudio en marcha (v2.0, tarea 13.2): une sesión, bienestar, bloqueo y
gamificación.

Sin Tk ni Windows: se le inyectan la interfaz (`StudyUI`), el reloj y los bloqueadores, así que
se prueba entero con falsos. Todos sus métodos se llaman desde el hilo principal (asyncio): lo que
llega de otros hilos (respuestas de los diálogos, apps bloqueadas, la tarea del hosts) entra por
`post`, que main.py implementa con `loop.call_soon_threadsafe`.

Ciclo: main.py llama a `detected()` cada DETECT_SECONDS con lo que ve (plataforma educativa y si
el vídeo suena) y a `tick()` en cada vuelta del bucle.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime
from typing import Callable

from config import UNCATEGORIZED, Config
from distraction_blocker import (AppBlocker, HostsBlocker, HostsResult, blocked_domain_in_title,
                                 hosts_has_section, task_installed)
from gamification import broken_streak, focus_score, new_achievements, streak, unlocked
from i18n import _
from platforms import DESKTOP_MEETINGS, Platform, exe_for_app_id, window_titles
from statistics_manager import EventType, StatisticsManager
from study_session import SessionSummary, StudySession, StudySessionManager
from study_stats import SessionRecord, aggregate_study, history_items, weekly_subject_minutes
from system_tray import format_minutes
from wellness import Reminder, WellnessMonitor

log = logging.getLogger("study")

DETECT_SECONDS = 5.0       # cada cuánto main.py mira si hay una clase
STATUS_SECONDS = 15.0      # el tooltip de la bandeja se refresca como mucho así
GOALS_SECONDS = 30.0       # cada cuánto se mira si se cumplió un objetivo
WEBSITE_CHECK_SECONDS = 5.0
DECLINE_RESET_SECONDS = 300.0  # «Ahora no» vale hasta que la clase desaparezca 5 minutos
ATTEMPT_EVERY = 60.0       # una web que se reintenta cuenta una vez por minuto
MEETING_IDS = {p.id for p in DESKTOP_MEETINGS.values()}


@dataclass(frozen=True)
class StudyStatus:
    """Foto del estado para la bandeja (la lee desde su hilo: es inmutable)."""
    enabled: bool = False
    active: bool = False
    subject: str = ""
    topic: str = ""
    started_at: float = 0.0
    minutes: float = 0.0
    focus_score: float = 0.0
    today_minutes: float = 0.0
    daily_goal: int = 0
    streak: int = 0
    reminder_pending: bool = False
    subjects: tuple[tuple[str, tuple[str, ...]], ...] = ()


@dataclass(frozen=True)
class StudyUI:
    """Lo que el coordinador pide a la interfaz. Las respuestas llegan por los callbacks."""
    ask_subject: Callable[[str, tuple, tuple[str, str], int,
                           Callable[[tuple[str, str] | None, bool], None]], None]
    show_reminder: Callable[[Reminder, Callable[[str], None]], None]
    hide_reminder: Callable[[], None]
    show_summary: Callable[[SessionSummary], None]
    ask_resume: Callable[[StudySession, Callable[[bool], None]], None]
    notify: Callable[[str, str], None]
    changed: Callable[[StudyStatus], None]


def _background(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="study-hosts", daemon=True).start()


class StudyCoordinator:
    def __init__(self, cfg: Config, stats: StatisticsManager, ui: StudyUI,
                 post: Callable[[Callable[[], None]], None], *,
                 clock: Callable[[], float] = time.time,
                 is_dnd_active: Callable[[], bool] = lambda: False,
                 is_busy: Callable[[], bool] = lambda: False,
                 manager: StudySessionManager | None = None,
                 app_blocker: AppBlocker | None = None,
                 hosts: HostsBlocker | None = None,
                 hosts_task_installed: Callable[[], bool] = task_installed,
                 hosts_section_present: Callable[[], bool] = hosts_has_section,
                 browser_titles: Callable[[set[str]], list[tuple[str, str]]] = window_titles,
                 run_in_background: Callable[[Callable[[], None]], None] = _background,
                 on_new_subject: Callable[[str, str], None] = lambda subject, topic: None) -> None:
        """`on_new_subject(asignatura, tema)`: se eligió en el diálogo una asignatura o un tema
        que no estaba en la configuración (main.py lo guarda en config.json).
        `is_busy()`: hay un juego a pantalla completa delante, y ninguna ventana puede salir
        encima: los recordatorios esperan, igual que con No molestar, y las preguntas también."""
        self._cfg = cfg
        self._stats = stats
        self._ui = ui
        self._post = post
        self._clock = clock
        self._dnd = is_dnd_active
        self._busy = is_busy
        self._resume_pending: StudySession | None = None  # esperando a que acabe el juego
        self._manager = manager or StudySessionManager(stats.log_event, cfg.study)
        self._blocker = app_blocker or AppBlocker(lambda name: post(lambda: self.app_blocked(name)))
        self._hosts = hosts or HostsBlocker()
        self._task_installed = hosts_task_installed
        self._section_present = hosts_section_present
        self._titles = browser_titles
        self._background = run_in_background
        self._on_new_subject = on_new_subject
        self._wellness = WellnessMonitor(cfg.wellness, lambda: is_dnd_active() or is_busy())
        self._asking = False
        self._declined = False
        self._last_educational = 0.0
        self._platform: Platform | None = None
        self._hosts_applied = False
        self._next_status = 0.0
        self._next_website_check = 0.0
        self._next_goals_check = 0.0
        self._website_seen: dict[str, float] = {}
        self._day = ""
        self._minutes_by_day: dict[date, float] = {}
        self._records: list[SessionRecord] = []
        self._unlocked: dict[str, float] = {}
        self._goals_done: set[str] = set()   # "daily:2026-06-10", "weekly:IA:2026-06-08"
        self._status = StudyStatus()

    # ---- estado -------------------------------------------------------------------------
    @property
    def status(self) -> StudyStatus:
        return self._status

    @property
    def enabled(self) -> bool:
        return self._cfg.study.enabled

    @property
    def active(self) -> StudySession | None:
        return self._manager.active

    def _refresh_history(self) -> None:
        """Totales desde events.json: al arrancar, al acabar una sesión y al cambiar de día."""
        events = self._stats.read_events()
        agg = aggregate_study(events)
        self._records = agg.records
        self._minutes_by_day = agg.minutes_by_day()
        g = self._cfg.goals
        self._unlocked, _history = unlocked(history_items(events), g.streak_minimum_minutes,
                                     g.daily_minutes)
        self._goals_done = {str(e.metadata.get("goal")) for e in events
                            if e.event_type is EventType.GOAL_ACHIEVED}

    def _today_minutes(self, now: float) -> float:
        today = datetime.fromtimestamp(now).date()
        done = self._minutes_by_day.get(today, 0.0)
        session = self._manager.active
        if session is not None:
            start = max(session.started_at,
                        datetime.combine(today, datetime.min.time()).timestamp())
            done += max(0.0, self._session_end(session, now) - start) / 60
        return done

    def _session_end(self, session: StudySession, now: float) -> float:
        """Hasta dónde cuenta una sesión ahora: manual = ahora; automática = última actividad."""
        return now if session.manual else session.last_seen

    def _publish(self, now: float, force: bool = False) -> None:
        if not force and now < self._next_status:
            return
        self._next_status = now + STATUS_SECONDS
        session = self._manager.active
        g = self._cfg.goals
        minutes_by_day = dict(self._minutes_by_day)
        today = datetime.fromtimestamp(now).date()
        minutes_by_day[today] = self._today_minutes(now)
        current = streak(minutes_by_day, g.streak_minimum_minutes, today).current
        if session is None:
            status = StudyStatus(self.enabled, today_minutes=minutes_by_day[today],
                                 daily_goal=g.daily_minutes, streak=current,
                                 subjects=self._cfg.study.subjects)
        else:
            minutes = session.minutes(self._session_end(session, now))
            status = StudyStatus(
                self.enabled, True, session.subject, session.topic, session.started_at, minutes,
                focus_score(minutes, session.distractions, session.breaks_missed),
                minutes_by_day[today], g.daily_minutes, current,
                self._wellness.pending is not None, self._cfg.study.subjects)
        if status != self._status:
            self._status = status
            self._ui.changed(status)

    # ---- arranque, configuración, salida -------------------------------------------------------
    def startup(self) -> None:
        """Recupera una sesión que no se cerró y limpia un bloqueo de webs que se quedara puesto."""
        now = self._clock()
        old = self._manager.recover()
        self._refresh_history()
        self._day = datetime.fromtimestamp(now).date().isoformat()
        if old is not None and self.enabled:
            self._resume_pending = old
            self._ask_resume()
        if self._manager.active is None and self._section_present():
            self._remove_hosts()
        self._check_broken_streak(now)
        self._publish(now, force=True)

    def _resume(self, old: StudySession, yes: bool) -> None:
        if yes and self._manager.active is None:
            self.start_session(old.subject, old.topic, old.platform, manual=old.manual)

    def update_config(self, cfg: Config) -> None:
        old, self._cfg = self._cfg, cfg
        self._manager.update_settings(cfg.study)
        now = self._clock()
        self._wellness.update_settings(cfg.wellness, now)
        if not cfg.study.enabled and self._manager.active is not None:
            self.end_session()
        elif self._manager.active is not None and cfg.blocking != old.blocking:
            self._apply_blocking()
        if cfg.goals != old.goals:
            self._refresh_history()
        self._publish(now, force=True)

    def shutdown(self) -> None:
        """Al salir de la app: la sesión se cierra bien (no hace falta recuperarla) y el
        bloqueo de webs se quita esperando a que termine (un hilo de fondo moriría al salir)."""
        self._background = lambda fn: fn()
        if self._manager.active is not None:
            self.end_session(show_summary=False)
        elif self._hosts_applied:
            self._remove_hosts()
        self._blocker.stop()

    # ---- detección -----------------------------------------------------------------------------
    def detected(self, platform: Platform | None, playing: bool) -> None:
        """Lo que ve main.py cada DETECT_SECONDS: plataforma educativa (o None) y si suena."""
        if not self.enabled:
            return
        now = self._clock()
        educational = platform is not None and (playing or platform.id in MEETING_IDS)
        if educational:
            self._last_educational = now
            self._platform = platform
        elif now - self._last_educational >= DECLINE_RESET_SECONDS:
            self._declined = False
        session = self._manager.active
        if session is not None:
            if educational:
                self._manager.touch(now)
            return
        if (educational and self._cfg.study.auto_start and not self._asking and not self._declined
                and not self._busy()):
            self._ask_subject(platform)

    def _ask_subject(self, platform: Platform) -> None:
        self._asking = True
        study = self._cfg.study

        def answered(choice: tuple[str, str] | None, declined: bool) -> None:
            self._post(lambda: self._subject_answered(platform, choice, declined))

        self._ui.ask_subject(platform.name, study.subjects, self._manager.last_choice,
                             study.prompt_timeout_seconds, answered)

    def _subject_answered(self, platform: Platform, choice: tuple[str, str] | None,
                          declined: bool) -> None:
        self._asking = False
        if declined:
            self._declined = True
            log.info("Sesión automática rechazada: no se vuelve a preguntar en esta clase")
            return
        subject, topic = choice if choice is not None else (UNCATEGORIZED, "")  # sin respuesta
        known = dict(self._cfg.study.subjects)
        if subject != UNCATEGORIZED and (subject not in known or (topic and topic not in known[subject])):
            self._on_new_subject(subject, topic)
        self.start_session(subject, topic, platform.id)

    # ---- sesión ---------------------------------------------------------------------------------
    def start_session(self, subject: str, topic: str = "", platform: str = "",
                      manual: bool = False) -> StudySession | None:
        if not self.enabled:
            return None
        now = self._clock()
        if self._manager.active is not None:
            return self._manager.active
        session = self._manager.start(subject, topic, platform, now, manual)
        self._wellness.start(now)
        self._apply_blocking()
        self._publish(now, force=True)
        return session

    def end_session(self, trigger: str | None = None, show_summary: bool = True,
                    at: float | None = None) -> SessionSummary | None:
        session = self._manager.active
        if session is None:
            return None
        now = self._clock()
        end_at = at if at is not None else self._session_end(session, now)
        record = self._manager.end(end_at, trigger)
        if self._wellness.pending is not None:
            self._ui.hide_reminder()
        self._wellness.stop()
        self._blocker.stop()
        if self._hosts_applied:
            self._remove_hosts()
        before = dict(self._unlocked)
        self._refresh_history()
        fresh = new_achievements(before, self._unlocked)
        for achievement in fresh:
            self._stats.log_event(EventType.ACHIEVEMENT_UNLOCKED, {"achievement": achievement.id})
            self._ui.notify(_("{icon} Logro: {title}").format(icon=achievement.icon,
                                                             title=_(achievement.title)),
                            _(achievement.description))
        self._check_goals(now)
        summary = SessionSummary(
            record.subject, record.topic, record.platform, record.started_at, record.ended_at,
            record.focus_score, record.app_distractions, record.website_distractions,
            record.breaks_done, record.breaks_missed, self._today_minutes(now),
            self._cfg.goals.daily_minutes, tuple(a.title for a in fresh))
        if show_summary and self._busy():  # el aviso de Windows no sale encima del juego
            self._ui.notify(_("Sesión terminada"), _("{duration} de estudio").format(
                duration=format_minutes(max(1, round(summary.minutes)))))
        elif show_summary:
            self._ui.show_summary(summary)
        self._publish(now, force=True)
        return summary

    # ---- bloqueo --------------------------------------------------------------------------------
    def _apply_blocking(self) -> None:
        b = self._cfg.blocking
        if b.enabled and b.apps:
            self._blocker.start(b.apps, b.check_seconds)
        else:
            self._blocker.stop()
        wants_websites = b.enabled and b.block_websites and bool(b.websites)
        if not wants_websites:
            if self._hosts_applied:
                self._remove_hosts()
            return
        if not self._task_installed():
            self._ui.notify(_("Bloqueo de webs sin activar"),
                            _("Actívalo en Configuración → Bloqueo para que funcione (Windows pide "
                              "permiso una sola vez)."))
            return
        websites = b.websites
        self._background(lambda: self._post_hosts(self._hosts.apply(websites), applied=True))

    def _remove_hosts(self) -> None:
        self._hosts_applied = False
        if self._task_installed():
            self._background(lambda: self._post_hosts(self._hosts.remove(), applied=False))

    def _post_hosts(self, result: HostsResult, applied: bool) -> None:
        self._post(lambda: self._hosts_done(result, applied))

    def _hosts_done(self, result: HostsResult, applied: bool) -> None:
        if not result.ok:
            log.error("Bloqueo de webs: %s", result.message)
            self._ui.notify(_("No se pudo cambiar el bloqueo de webs"),
                            result.message or _("La sesión sigue, sin bloquear webs."))
            return
        # si la sesión terminó mientras se aplicaba, se quita ya
        self._hosts_applied = applied and self._manager.active is not None
        if applied and not self._hosts_applied:
            self._remove_hosts()

    def app_blocked(self, name: str) -> None:
        if self._manager.active is None:
            return
        self._manager.record_distraction("app", name, self._clock())
        self._ui.notify(_("App bloqueada"),
                        _("{name} está bloqueada durante la sesión de estudio. ¡Sigue así!")
                        .format(name=name))
        self._publish(self._clock(), force=True)

    def _check_websites(self, now: float) -> None:
        if not self._hosts_applied or now < self._next_website_check:
            return
        self._next_website_check = now + WEBSITE_CHECK_SECONDS
        browsers = {exe_for_app_id(app) for app in self._cfg.video_apps} - {""}
        for _exe, title in self._titles(browsers):
            domain = blocked_domain_in_title(title, self._cfg.blocking.websites)
            if domain and now - self._website_seen.get(domain, -ATTEMPT_EVERY) >= ATTEMPT_EVERY:
                self._website_seen[domain] = now
                self._manager.record_distraction("website", domain, now)
                self._ui.notify(_("Web bloqueada"),
                                _("{domain} está bloqueada durante la sesión.").format(domain=domain))

    # ---- recordatorios ----------------------------------------------------------------------------
    def reminder_answered(self, kind: str, outcome: str) -> None:
        pending = self._wellness.pending
        if pending is None or pending.kind != kind:
            return
        self._wellness.answer(kind, outcome, self._clock())
        self._manager.record_break(kind, outcome)
        self._publish(self._clock(), force=True)

    def _ask_resume(self) -> None:
        old = self._resume_pending
        if old is not None and not self._busy():
            self._resume_pending = None
            self._ui.ask_resume(old, lambda yes: self._post(lambda: self._resume(old, yes)))

    def _tick_wellness(self, now: float) -> None:
        if self._wellness.pending is not None and self._busy():
            self._wellness.withdraw()  # empezó un juego con el aviso en pantalla: vuelve después
            self._ui.hide_reminder()
            self._publish(now, force=True)
        tick = self._wellness.tick(now)
        if tick.missed is not None:
            self._manager.record_break(tick.missed, "missed")
            self._ui.hide_reminder()
            self._publish(now, force=True)
        if tick.show is not None:
            reminder = tick.show
            self._manager.record_break_shown(reminder.kind)
            self._ui.show_reminder(reminder, lambda outcome: self._post(
                lambda: self.reminder_answered(reminder.kind, outcome)))
            self._publish(now, force=True)

    # ---- objetivos y rachas ------------------------------------------------------------------------
    def _check_goals(self, now: float) -> None:
        g = self._cfg.goals
        today = datetime.fromtimestamp(now).date()
        if g.daily_minutes > 0:
            key = f"daily:{today.isoformat()}"
            if key not in self._goals_done and self._today_minutes(now) >= g.daily_minutes:
                self._goal_reached(key, _("Objetivo del día cumplido"),
                                   _("Has estudiado {minutes} minutos hoy. ¡Bien hecho!")
                                   .format(minutes=g.daily_minutes))
        if g.weekly_subject_minutes:
            week = weekly_subject_minutes(self._records, today)
            session = self._manager.active
            if session is not None:  # lo que lleva la sesión en marcha cuenta para su asignatura
                week[session.subject] = week.get(session.subject, 0) + session.minutes(
                    self._session_end(session, now))
            monday = (today.toordinal() - today.weekday())
            for subject, target in g.weekly_subject_minutes:
                key = f"weekly:{subject}:{date.fromordinal(monday).isoformat()}"
                if key not in self._goals_done and week.get(subject, 0) >= target:
                    self._goal_reached(key, _("Objetivo semanal de {subject} cumplido")
                                       .format(subject=_(subject)),
                                       _("{minutes} minutos esta semana.").format(minutes=target))

    def _goal_reached(self, key: str, title: str, message: str) -> None:
        self._goals_done.add(key)
        self._stats.log_event(EventType.GOAL_ACHIEVED, {"goal": key})
        self._ui.notify(f"🎯 {title}", message)

    def _check_broken_streak(self, now: float) -> None:
        today = datetime.fromtimestamp(now).date()
        if not self.enabled or self._manager.streak_notice_day == today.isoformat():
            return
        lost = broken_streak(self._minutes_by_day, self._cfg.goals.streak_minimum_minutes, today)
        if lost >= 2:
            self._manager.mark_streak_notice(today.isoformat(), now)
            self._ui.notify(_("Racha perdida"),
                            _("Llevabas {days} días seguidos estudiando. ¡Hoy empiezas otra!")
                            .format(days=lost))

    # ---- cada vuelta del bucle -------------------------------------------------------------------------
    def tick(self) -> None:
        now = self._clock()
        day = datetime.fromtimestamp(now).date().isoformat()
        if day != self._day:
            self._day = day
            self._refresh_history()
            self._check_broken_streak(now)
            self._publish(now, force=True)
        self._ask_resume()
        session = self._manager.active
        if session is None:
            self._publish(now)
            return
        if session.manual:
            self._manager.touch(now)
        elif self._manager.should_auto_end(now):
            self.end_session(trigger="auto", at=session.last_seen)
            return
        self._tick_wellness(now)
        self._check_websites(now)
        if now >= self._next_goals_check:
            self._next_goals_check = now + GOALS_SECONDS
            self._check_goals(now)
        self._publish(now)

