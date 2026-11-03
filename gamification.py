"""Gamificación (v2.0, tarea 7): puntuación de enfoque, rachas, objetivos y logros.

Todo son funciones puras sobre el historial (sesiones terminadas, distracciones y descansos
que salen de events.json). No se guarda nada aparte: un logro "se desbloqueó" en el momento
del historial en que se cumplió su condición, así que la fecha es siempre la misma y un logro
conseguido no se pierde nunca (Property 21).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Callable, Iterable

from i18n import N_

# ---- puntuación de enfoque (11.1-11.5) ------------------------------------------------------
BASE_SCORE = 80.0
DISTRACTION_PENALTY = 5.0
LONG_SESSION_MINUTES = 45
LONG_SESSION_BONUS = 10.0
BREAKS_BONUS = 5.0
NO_DISTRACTIONS_BONUS = 5.0


def focus_score(minutes: float, distractions: int, breaks_missed: int) -> float:
    """0-100. Base 80; -5 por distracción; +10 si dura 45 min o más; +5 si no se ignoró ningún
    recordatorio de descanso de los que aparecieron; +5 sin distracciones."""
    score = BASE_SCORE - DISTRACTION_PENALTY * max(0, distractions)
    if minutes >= LONG_SESSION_MINUTES:
        score += LONG_SESSION_BONUS
    if breaks_missed <= 0:
        score += BREAKS_BONUS
    if distractions <= 0:
        score += NO_DISTRACTIONS_BONUS
    return max(0.0, min(100.0, score))


def average(values: Iterable[float]) -> float | None:
    values = list(values)
    return sum(values) / len(values) if values else None


# ---- rachas (10.2, 10.4) ---------------------------------------------------------------------
@dataclass(frozen=True)
class Streak:
    current: int        # días seguidos que acaban hoy o ayer (hoy aún se puede estudiar)
    longest: int
    last_day: date | None


def qualifying_days(minutes_by_day: dict[date, float], minimum: float) -> list[date]:
    return sorted(d for d, m in minutes_by_day.items() if m >= minimum)


def streak(minutes_by_day: dict[date, float], minimum: float, today: date) -> Streak:
    days = [d for d in qualifying_days(minutes_by_day, minimum) if d <= today]
    if not days:
        return Streak(0, 0, None)
    longest = run = 1
    for prev, cur in zip(days, days[1:]):
        run = run + 1 if (cur - prev).days == 1 else 1
        longest = max(longest, run)
    current = run if (today - days[-1]).days <= 1 else 0
    return Streak(current, longest, days[-1])


def broken_streak(minutes_by_day: dict[date, float], minimum: float, today: date) -> int:
    """Días de la racha que se perdió ayer (se estudió anteayer, ayer no); 0 si no se perdió."""
    yesterday = today - timedelta(days=1)
    before = streak(minutes_by_day, minimum, yesterday - timedelta(days=1))
    if before.last_day != yesterday - timedelta(days=1):
        return 0
    return before.current if minutes_by_day.get(yesterday, 0) < minimum else 0


# ---- objetivos (8.1-8.5, 9.1-9.5) ------------------------------------------------------------
def progress(done_minutes: float, target_minutes: float) -> float:
    """0-1. Sin objetivo (0) cuenta como 0."""
    if target_minutes <= 0:
        return 0.0
    return max(0.0, min(1.0, done_minutes / target_minutes))


def week_start(day: date) -> date:
    """Lunes de la semana de `day` (los objetivos semanales se reinician el lunes a las 00:00)."""
    return day - timedelta(days=day.weekday())


def goal_rate(minutes_by_day: dict[date, float], target: float, first: date, last: date) -> float:
    """Fracción de días entre `first` y `last` (incluidos) con el objetivo diario cumplido."""
    if target <= 0 or last < first:
        return 0.0
    total = (last - first).days + 1
    done = sum(1 for n in range(total)
               if minutes_by_day.get(first + timedelta(days=n), 0) >= target)
    return done / total


# ---- historial para los logros -------------------------------------------------------------------
@dataclass(frozen=True)
class SessionFact:
    """Lo que la gamificación necesita de una sesión terminada."""
    started_at: float
    ended_at: float
    subject: str
    minutes: float
    focus_score: float


@dataclass
class History:
    """Acumulados que miran los logros; se rellena en orden cronológico con `add_*`."""
    sessions: int = 0
    minutes: float = 0.0
    minutes_by_day: dict[date, float] = field(default_factory=dict)
    minutes_by_subject: dict[str, float] = field(default_factory=dict)
    scores_by_day: dict[date, list[float]] = field(default_factory=dict)
    perfect_sessions: int = 0
    high_focus_run: int = 0          # sesiones seguidas con 90 o más
    best_high_focus_run: int = 0
    longest_session: float = 0.0
    early_sessions: int = 0          # empezadas antes de las 8:00
    late_sessions: int = 0           # terminadas a las 23:00 o más tarde
    distractions: int = 0
    breaks_done: int = 0
    streak_minimum: float = 30.0
    daily_goal: float = 0.0

    def add_session(self, s: SessionFact) -> None:
        self.sessions += 1
        self.minutes += s.minutes
        self.minutes_by_subject[s.subject] = self.minutes_by_subject.get(s.subject, 0) + s.minutes
        for day, minutes in split_by_day(s.started_at, s.ended_at):
            self.minutes_by_day[day] = self.minutes_by_day.get(day, 0) + minutes
        self.scores_by_day.setdefault(datetime.fromtimestamp(s.ended_at).date(), []).append(
            s.focus_score)
        self.perfect_sessions += s.focus_score >= 100
        self.high_focus_run = self.high_focus_run + 1 if s.focus_score >= 90 else 0
        self.best_high_focus_run = max(self.best_high_focus_run, self.high_focus_run)
        self.longest_session = max(self.longest_session, s.minutes)
        self.early_sessions += datetime.fromtimestamp(s.started_at).hour < 8
        self.late_sessions += datetime.fromtimestamp(s.ended_at).hour >= 23

    def add_distraction(self) -> None:
        self.distractions += 1

    def add_break(self) -> None:
        self.breaks_done += 1

    # ---- derivados ---------------------------------------------------------------------
    def longest_streak(self) -> int:
        days = qualifying_days(self.minutes_by_day, self.streak_minimum)
        if not days:
            return 0
        return streak(self.minutes_by_day, self.streak_minimum, days[-1]).longest

    def best_day_minutes(self) -> float:
        return max(self.minutes_by_day.values(), default=0.0)

    def goal_days(self) -> int:
        if self.daily_goal <= 0:
            return 0
        return sum(1 for m in self.minutes_by_day.values() if m >= self.daily_goal)

    def goal_run(self) -> int:
        if self.daily_goal <= 0:
            return 0
        return streak(self.minutes_by_day, self.daily_goal,
                      max(self.minutes_by_day, default=date.min)).longest

    def high_focus_days_run(self) -> int:
        """Días de calendario seguidos con una media de enfoque de 90 o más."""
        good = {d: 1.0 for d, scores in self.scores_by_day.items()
                if sum(scores) / len(scores) >= 90}
        return streak(good, 1, max(good)).longest if good else 0


def split_by_day(started_at: float, ended_at: float) -> list[tuple[date, float]]:
    """Minutos de una sesión repartidos por día (una sesión que cruza la medianoche cuenta en
    los dos días)."""
    if ended_at <= started_at:
        return []
    parts: list[tuple[date, float]] = []
    cur = started_at
    while cur < ended_at:  # con instantes reales: un cambio de hora no gana ni pierde minutos
        day = datetime.fromtimestamp(cur).date()
        midnight = datetime.combine(day + timedelta(days=1), datetime.min.time()).timestamp()
        nxt = min(ended_at, midnight)
        parts.append((day, (nxt - cur) / 60))
        cur = nxt
    return [(d, m) for d, m in parts if m > 0]


# ---- logros (10.1, 10.7) -------------------------------------------------------------------------
@dataclass(frozen=True)
class Achievement:
    id: str
    title: str
    description: str
    category: str                      # "constancia", "tiempo", "enfoque", "bienestar"...
    icon: str
    check: Callable[[History], bool] = field(compare=False, repr=False)


def _a(id_, title, description, category, icon, check) -> Achievement:
    return Achievement(id_, title, description, category, icon, check)


ACHIEVEMENTS: tuple[Achievement, ...] = (
    _a("first_session", N_("Primer paso"), N_("Termina tu primera sesión de estudio"),
       "sesiones", "🎓", lambda h: h.sessions >= 1),
    _a("sessions_10", N_("Buen ritmo"), N_("Termina 10 sesiones"), "sesiones", "📘",
       lambda h: h.sessions >= 10),
    _a("sessions_50", N_("Habitual"), N_("Termina 50 sesiones"), "sesiones", "📚",
       lambda h: h.sessions >= 50),
    _a("hours_1", N_("Primera hora"), N_("Estudia 1 hora en total"), "tiempo", "⏱️",
       lambda h: h.minutes >= 60),
    _a("hours_10", N_("Aprendiz dedicado"), N_("Estudia 10 horas en total"), "tiempo", "📖",
       lambda h: h.minutes >= 600),
    _a("hours_50", N_("Buscador de conocimiento"), N_("Estudia 50 horas en total"), "tiempo", "🎯",
       lambda h: h.minutes >= 3000),
    _a("hours_100", N_("Maestro"), N_("Estudia 100 horas en total"), "tiempo", "🏆",
       lambda h: h.minutes >= 6000),
    _a("streak_3", N_("En marcha"), N_("Estudia 3 días seguidos"), "constancia", "🔥",
       lambda h: h.longest_streak() >= 3),
    _a("streak_7", N_("Semana completa"), N_("Estudia 7 días seguidos"), "constancia", "⭐",
       lambda h: h.longest_streak() >= 7),
    _a("streak_14", N_("Imparable"), N_("Estudia 14 días seguidos"), "constancia", "🌠",
       lambda h: h.longest_streak() >= 14),
    _a("streak_30", N_("Mes de hierro"), N_("Estudia 30 días seguidos"), "constancia", "💎",
       lambda h: h.longest_streak() >= 30),
    _a("perfect_focus", N_("Enfoque láser"), N_("Termina una sesión con 100 de enfoque"),
       "enfoque", "✨", lambda h: h.perfect_sessions >= 1),
    _a("focus_run_5", N_("En la zona"), N_("5 sesiones seguidas con 90 o más de enfoque"),
       "enfoque", "🧠", lambda h: h.best_high_focus_run >= 5),
    _a("focus_champion", N_("Campeón del enfoque"), N_("7 días seguidos con una media de 90 o más"),
       "enfoque", "🌟", lambda h: h.high_focus_days_run() >= 7),
    _a("distractions_10", N_("Escudo"), N_("Evita 10 distracciones"), "distracciones", "🛡️",
       lambda h: h.distractions >= 10),
    _a("distractions_50", N_("Sin distracciones"), N_("Evita 50 distracciones"),
       "distracciones", "🧱", lambda h: h.distractions >= 50),
    _a("distractions_200", N_("Voluntad de hierro"), N_("Evita 200 distracciones"),
       "distracciones", "💪", lambda h: h.distractions >= 200),
    _a("breaks_10", N_("Cuerpo y mente"), N_("Haz 10 descansos de los recordatorios"),
       "bienestar", "🧘", lambda h: h.breaks_done >= 10),
    _a("breaks_100", N_("Hábitos sanos"), N_("Haz 100 descansos de los recordatorios"),
       "bienestar", "💧", lambda h: h.breaks_done >= 100),
    _a("long_session", N_("Concentración profunda"), N_("Una sesión de 2 horas o más"),
       "sesiones", "⛰️", lambda h: h.longest_session >= 120),
    _a("marathon_day", N_("Maratón"), N_("Estudia 4 horas en un mismo día"), "tiempo", "🏃",
       lambda h: h.best_day_minutes() >= 240),
    _a("early_bird", N_("Madrugador"), N_("Empieza una sesión antes de las 8:00"), "horarios", "🌅",
       lambda h: h.early_sessions >= 1),
    _a("night_owl", N_("Búho nocturno"), N_("Termina una sesión a partir de las 23:00"),
       "horarios", "🦉", lambda h: h.late_sessions >= 1),
    _a("explorer", N_("Explorador"), N_("Estudia 3 asignaturas distintas"), "asignaturas", "🧭",
       lambda h: len(h.minutes_by_subject) >= 3),
    _a("subject_master", N_("Especialista"), N_("Estudia 20 horas de una misma asignatura"),
       "asignaturas",
       "🎖️", lambda h: max(h.minutes_by_subject.values(), default=0) >= 1200),
    _a("goal_first", N_("Objetivo cumplido"), N_("Cumple tu objetivo diario por primera vez"),
       "objetivos",
       "✅", lambda h: h.goal_days() >= 1),
    _a("goal_week", N_("Semana de objetivos"), N_("Cumple tu objetivo diario 7 días seguidos"),
       "objetivos", "📅", lambda h: h.goal_run() >= 7),
)
BY_ID = {a.id: a for a in ACHIEVEMENTS}


@dataclass(frozen=True)
class HistoryItem:
    """Un hecho del historial, en orden: una sesión terminada, una distracción o un descanso."""
    timestamp: float
    session: SessionFact | None = None
    distraction: bool = False
    break_done: bool = False


def unlocked(items: Iterable[HistoryItem], streak_minimum: float = 30,
             daily_goal: float = 0) -> tuple[dict[str, float], History]:
    """{id del logro: momento del desbloqueo} recorriendo el historial en orden, y el historial
    acumulado al final."""
    history = History(streak_minimum=streak_minimum, daily_goal=daily_goal)
    when: dict[str, float] = {}
    for item in sorted(items, key=lambda i: i.timestamp):
        if item.session is not None:
            history.add_session(item.session)
        if item.distraction:
            history.add_distraction()
        if item.break_done:
            history.add_break()
        for achievement in ACHIEVEMENTS:
            if achievement.id not in when and achievement.check(history):
                when[achievement.id] = item.timestamp
    return when, history


def new_achievements(before: dict[str, float], after: dict[str, float]) -> list[Achievement]:
    """Los logros que aparecen en `after` y no estaban en `before`, en orden de desbloqueo."""
    return [BY_ID[i] for i in sorted(after.keys() - before.keys(), key=after.__getitem__)]
