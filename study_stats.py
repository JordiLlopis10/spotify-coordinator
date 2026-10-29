"""Estadísticas de estudio (v2.0, tarea 8): todo sale de los eventos de events.json.

- Una sesión es un evento `study_session_ended` (lleva sus totales). `study_session_started`
  solo sirve para recuperar una sesión que no se cerró.
- Las distracciones y los descansos cuentan el día y la hora en que ocurrieron.
- Una sesión que cruza la medianoche reparte sus minutos entre los dos días (y entre horas).
"""
from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterable

from gamification import HistoryItem, SessionFact, split_by_day, week_start
from statistics_manager import Event, EventType
from storage import atomic_write_text

E = EventType
STUDY_EVENTS = {E.STUDY_STARTED, E.STUDY_ENDED, E.DISTRACTION_BLOCKED, E.BREAK_SHOWN,
                E.BREAK_ANSWERED, E.ACHIEVEMENT_UNLOCKED, E.GOAL_ACHIEVED}
CSV_COLUMNS = ["date", "start", "end", "subject", "topic", "platform", "trigger", "minutes",
               "focus_score", "app_distractions", "website_distractions", "breaks_done",
               "breaks_missed"]


@dataclass(frozen=True)
class SessionRecord:
    session_id: str
    subject: str
    topic: str
    platform: str
    trigger: str            # "auto", "manual", "recovered"
    started_at: float
    ended_at: float
    focus_score: float
    app_distractions: int = 0
    website_distractions: int = 0
    breaks_done: int = 0
    breaks_missed: int = 0

    @property
    def minutes(self) -> float:
        return max(0.0, self.ended_at - self.started_at) / 60

    def event_metadata(self) -> dict[str, Any]:
        return {"session_id": self.session_id, "subject": self.subject, "topic": self.topic,
                "platform": self.platform, "trigger": self.trigger,
                "started_at": self.started_at, "ended_at": self.ended_at,
                "minutes": self.minutes, "focus_score": self.focus_score,
                "app_distractions": self.app_distractions,
                "website_distractions": self.website_distractions,
                "breaks_done": self.breaks_done, "breaks_missed": self.breaks_missed}

    def fact(self) -> SessionFact:
        return SessionFact(self.started_at, self.ended_at, self.subject, self.minutes,
                           self.focus_score)


def _number(meta: dict[str, Any], key: str, default: float = 0) -> float:
    value = meta.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return default
    return value


def session_records(events: Iterable[Event]) -> list[SessionRecord]:
    """Sesiones terminadas, en orden de fin. Las que no traen minutos válidos se ignoran.
    El inicio y el fin salen de la metadata (el evento puede registrarse más tarde)."""
    out: list[SessionRecord] = []
    for e in events:
        if e.event_type is not E.STUDY_ENDED:
            continue
        meta = e.metadata
        minutes = _number(meta, "minutes", -1)
        if minutes < 0:
            continue
        ended_at = _number(meta, "ended_at", e.timestamp)
        started_at = _number(meta, "started_at", ended_at - minutes * 60)
        if started_at > ended_at:
            continue
        text = lambda key: str(meta.get(key, ""))  # noqa: E731
        out.append(SessionRecord(
            text("session_id"), text("subject") or "Sin categoría", text("topic"),
            text("platform"), text("trigger") or "auto", started_at, ended_at,
            max(0.0, min(100.0, _number(meta, "focus_score"))),
            *(int(max(0, _number(meta, k))) for k in ("app_distractions", "website_distractions",
                                                     "breaks_done", "breaks_missed"))))
    return sorted(out, key=lambda r: r.ended_at)


def split_by_hour(started_at: float, ended_at: float) -> list[tuple[datetime, float]]:
    """(inicio de la hora, minutos) de una sesión, hora a hora."""
    if ended_at <= started_at:
        return []
    out: list[tuple[datetime, float]] = []
    cur = started_at
    while cur < ended_at:  # instantes reales: el cambio de hora no descuadra los minutos
        local = datetime.fromtimestamp(cur)
        hour_start = local.replace(minute=0, second=0, microsecond=0)
        nxt = min(ended_at, cur + 3600 - (local - hour_start).total_seconds())
        out.append((local, (nxt - cur) / 60))
        cur = nxt
    return out


def _safe_cell(text: str) -> str:
    """Un nombre que empiece por = + - @ sería una fórmula al abrir el CSV en Excel."""
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


@dataclass
class StudyDay:
    date: str
    minutes: float = 0.0
    sessions: int = 0
    scores: list[float] = field(default_factory=list)
    app_distractions: int = 0
    website_distractions: int = 0
    breaks_done: int = 0
    breaks_missed: int = 0
    subjects: dict[str, float] = field(default_factory=dict)

    @property
    def avg_focus(self) -> float | None:
        return sum(self.scores) / len(self.scores) if self.scores else None

    @property
    def distractions(self) -> int:
        return self.app_distractions + self.website_distractions


@dataclass
class StudyAggregate:
    days: dict[str, StudyDay] = field(default_factory=dict)
    hours: list[float] = field(default_factory=lambda: [0.0] * 24)       # minutos por hora
    weekdays: list[float] = field(default_factory=lambda: [0.0] * 7)     # lunes = 0
    subjects: dict[str, float] = field(default_factory=dict)
    topics: dict[str, dict[str, float]] = field(default_factory=dict)    # asignatura -> tema
    records: list[SessionRecord] = field(default_factory=list)

    @property
    def minutes(self) -> float:
        return sum(d.minutes for d in self.days.values())

    def day(self, key: str) -> StudyDay:
        if key not in self.days:
            self.days[key] = StudyDay(key)
        return self.days[key]

    def minutes_by_day(self) -> dict[date, float]:
        return {date.fromisoformat(k): d.minutes for k, d in self.days.items() if d.minutes}


def aggregate_study(events: Iterable[Event]) -> StudyAggregate:
    events = list(events)
    agg = StudyAggregate(records=session_records(events))
    for r in agg.records:
        parts = split_by_day(r.started_at, r.ended_at)
        for day, minutes in parts:
            d = agg.day(day.isoformat())
            d.minutes += minutes
            d.subjects[r.subject] = d.subjects.get(r.subject, 0) + minutes
            agg.weekdays[day.weekday()] += minutes
        end_day = agg.day(datetime.fromtimestamp(r.ended_at).date().isoformat())
        end_day.sessions += 1
        end_day.scores.append(r.focus_score)
        for when, minutes in split_by_hour(r.started_at, r.ended_at):
            agg.hours[when.hour] += minutes
        agg.subjects[r.subject] = agg.subjects.get(r.subject, 0) + r.minutes
        topics = agg.topics.setdefault(r.subject, {})
        topics[r.topic] = topics.get(r.topic, 0) + r.minutes
    for e in events:
        if e.event_type is E.DISTRACTION_BLOCKED:
            d = agg.day(datetime.fromtimestamp(e.timestamp).date().isoformat())
            if e.metadata.get("kind") == "website":
                d.website_distractions += 1
            else:
                d.app_distractions += 1
        elif e.event_type is E.BREAK_ANSWERED:
            d = agg.day(datetime.fromtimestamp(e.timestamp).date().isoformat())
            outcome = e.metadata.get("outcome")
            if outcome == "done":
                d.breaks_done += 1
            elif outcome == "missed":
                d.breaks_missed += 1
    return agg


def weekly_subject_minutes(records: Iterable[SessionRecord], day: date) -> dict[str, float]:
    """Minutos por asignatura en la semana (de lunes a domingo) que contiene `day`."""
    first = week_start(day)
    last = first + timedelta(days=6)
    out: dict[str, float] = {}
    for r in records:
        for d, minutes in split_by_day(r.started_at, r.ended_at):
            if first <= d <= last:
                out[r.subject] = out.get(r.subject, 0) + minutes
    return out


def history_items(events: Iterable[Event]) -> list[HistoryItem]:
    """El historial que miran los logros: sesiones, distracciones y descansos hechos."""
    items = [HistoryItem(r.ended_at, session=r.fact()) for r in session_records(events)]
    for e in events:
        if e.event_type is E.DISTRACTION_BLOCKED:
            items.append(HistoryItem(e.timestamp, distraction=True))
        elif e.event_type is E.BREAK_ANSWERED and e.metadata.get("outcome") == "done":
            items.append(HistoryItem(e.timestamp, break_done=True))
    return items


def export_study_csv(records: Iterable[SessionRecord], path: Path) -> None:
    """Una fila por sesión. Escritura atómica; propaga OSError."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for r in records:
        start, end = datetime.fromtimestamp(r.started_at), datetime.fromtimestamp(r.ended_at)
        writer.writerow([start.date().isoformat(), start.strftime("%H:%M"), end.strftime("%H:%M"),
                         _safe_cell(r.subject), _safe_cell(r.topic), r.platform, r.trigger,
                         f"{r.minutes:.1f}",
                         f"{r.focus_score:.0f}", r.app_distractions, r.website_distractions,
                         r.breaks_done, r.breaks_missed])
    atomic_write_text(Path(path), buf.getvalue())
