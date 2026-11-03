"""Sesiones de estudio (v2.0): modelos y estado persistido (tarea 3).

`StudySession` es inmutable: cada cambio (una distracción, un descanso, otro minuto de
actividad) crea una copia. `study_state.json` guarda la sesión en marcha y la última asignatura
elegida, para recuperarla si la app se cierra de golpe (19.4) y ofrecerla la próxima vez (2.5).
Los totales (horas, rachas, logros) no se guardan aquí: salen de events.json.
"""
from __future__ import annotations

import json
import logging
import math
import uuid
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Callable

from config import UNCATEGORIZED, StudySettings, clean_domain, clean_exe, clean_name
from gamification import focus_score
from statistics_manager import EventType
from storage import atomic_write_text, read_text_retrying
from study_stats import SessionRecord

log = logging.getLogger("study")

STATE_PATH = Path(__file__).with_name("study_state.json")
DISTRACTION_KINDS = ("app", "website")
SAVE_SECONDS = 60.0   # la sesión en marcha se guarda como mucho cada minuto (19.6)


@dataclass(frozen=True)
class StudySession:
    id: str
    subject: str
    topic: str
    platform: str           # "moodle", "custom:campus ucm"; "" si se empezó a mano sin plataforma
    started_at: float       # time.time()
    last_seen: float        # último momento con actividad (vídeo educativo o sesión manual)
    manual: bool = False    # empezada desde la bandeja: no termina sola
    app_distractions: int = 0
    website_distractions: int = 0
    breaks_done: int = 0
    breaks_missed: int = 0

    @classmethod
    def new(cls, subject: str, topic: str, platform: str, now: float,
            manual: bool = False) -> StudySession:
        return cls(uuid.uuid4().hex, clean_name(subject) or UNCATEGORIZED,
                   clean_name(topic) or "", platform, now, now, manual)

    @property
    def distractions(self) -> int:
        return self.app_distractions + self.website_distractions

    def seen(self, now: float) -> StudySession:
        return replace(self, last_seen=max(self.last_seen, now))

    def with_distraction(self, kind: str) -> StudySession:
        if kind not in DISTRACTION_KINDS:
            raise ValueError(f"tipo de distracción desconocido: {kind!r}")
        field_name = f"{kind}_distractions"
        return replace(self, **{field_name: getattr(self, field_name) + 1})

    def with_break(self, completed: bool) -> StudySession:
        if completed:
            return replace(self, breaks_done=self.breaks_done + 1)
        return replace(self, breaks_missed=self.breaks_missed + 1)

    def minutes(self, until: float) -> float:
        """Duración en minutos hasta `until` (nunca negativa)."""
        return max(0.0, until - self.started_at) / 60

    # ---- JSON ---------------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Any) -> StudySession | None:
        """None si `raw` no es una sesión válida (fichero tocado a mano o de otra versión)."""
        if not isinstance(raw, dict):
            return None
        try:
            started, last = float(raw["started_at"]), float(raw["last_seen"])
            counts = {k: int(raw.get(k, 0)) for k in ("app_distractions", "website_distractions",
                                                     "breaks_done", "breaks_missed")}
            session = cls(str(raw["id"]), clean_name(raw.get("subject")) or UNCATEGORIZED,
                          clean_name(raw.get("topic", "")) or "", str(raw.get("platform", "")),
                          started, last, bool(raw.get("manual", False)), **counts)
        except (KeyError, TypeError, ValueError):
            return None
        if (not math.isfinite(started) or not math.isfinite(last) or last < started
                or min(counts.values()) < 0):
            return None
        return session


@dataclass(frozen=True)
class SessionSummary:
    """Lo que se enseña al terminar una sesión (13.6)."""
    subject: str
    topic: str
    platform: str
    started_at: float
    ended_at: float
    focus_score: float
    app_distractions: int
    website_distractions: int
    breaks_done: int
    breaks_missed: int
    today_minutes: float = 0.0          # estudiado hoy, con esta sesión
    daily_goal_minutes: int = 0         # 0 = sin objetivo
    new_achievements: tuple[str, ...] = ()

    @property
    def minutes(self) -> float:
        return max(0.0, self.ended_at - self.started_at) / 60

    @property
    def distractions(self) -> int:
        return self.app_distractions + self.website_distractions


@dataclass(frozen=True)
class StudyState:
    active: StudySession | None = None
    last_subject: str = ""
    last_topic: str = ""
    streak_notice_day: str = ""   # "YYYY-MM-DD" del último aviso de racha perdida (uno al día)

    def to_dict(self) -> dict[str, Any]:
        return {"active": self.active.to_dict() if self.active else None,
                "last_subject": self.last_subject, "last_topic": self.last_topic,
                "streak_notice_day": self.streak_notice_day}

    @classmethod
    def from_dict(cls, raw: Any) -> StudyState:
        if not isinstance(raw, dict):
            return cls()
        active = StudySession.from_dict(raw["active"]) if raw.get("active") else None
        if raw.get("active") and active is None:
            log.warning("La sesión guardada en study_state.json no es válida; se descarta")
        notice = raw.get("streak_notice_day", "")
        return cls(active, clean_name(raw.get("last_subject", "")) or "",
                   clean_name(raw.get("last_topic", "")) or "",
                   notice if isinstance(notice, str) and len(notice) == 10 else "")


def load_state(path: Path = STATE_PATH) -> StudyState:
    """Estado guardado; vacío si no hay o está dañado (se aparta como .corrupt)."""
    try:
        raw = json.loads(read_text_retrying(path, encoding="utf-8"))
    except FileNotFoundError:
        return StudyState()
    except (OSError, ValueError) as exc:
        log.error("%s ilegible (%s); se empieza sin sesión guardada", path.name, exc)
        try:
            path.replace(path.with_name(path.name + ".corrupt"))
        except OSError:
            pass
        return StudyState()
    return StudyState.from_dict(raw)


def save_state(state: StudyState, path: Path = STATE_PATH) -> bool:
    """Escritura atómica. False si falla (la sesión sigue en memoria)."""
    try:
        atomic_write_text(path, json.dumps(state.to_dict(), ensure_ascii=False, indent=1) + "\n")
    except OSError as exc:
        log.error("No se pudo guardar %s (%s)", path.name, exc)
        return False
    return True


# ---- gestor de la sesión (tarea 5) ----------------------------------------------------------
LogEvent = Callable[[EventType, dict[str, Any]], None]


def sanitize_target(kind: str, target: str) -> str:
    """Lo único que se guarda de una distracción: el dominio (sin ruta ni consulta) o el nombre
    del .exe (sin carpeta). "?" si no se puede reducir a eso."""
    clean = clean_domain(target) if kind == "website" else clean_exe(target)
    return clean or "?"


class StudySessionManager:
    """Una sesión como mucho. Registra los eventos y guarda el estado; no sabe nada de Tk,
    de Windows ni de cuándo hay vídeo: eso lo decide quien lo usa (StudyCoordinator)."""

    def __init__(self, log_event: LogEvent, settings: StudySettings = StudySettings(),
                 state_path: Path = STATE_PATH) -> None:
        self._log = log_event
        self._settings = settings
        self._path = Path(state_path)
        self._state = load_state(self._path)
        self._saved_at = 0.0

    @property
    def active(self) -> StudySession | None:
        return self._state.active

    @property
    def last_choice(self) -> tuple[str, str]:
        """(asignatura, tema) que se ofrecen por defecto: la última elección real."""
        return self._state.last_subject, self._state.last_topic

    def update_settings(self, settings: StudySettings) -> None:
        self._settings = settings

    @property
    def streak_notice_day(self) -> str:
        return self._state.streak_notice_day

    def mark_streak_notice(self, day: str, now: float) -> None:
        self._state = replace(self._state, streak_notice_day=day)
        self._save(now)

    def _save(self, now: float) -> None:
        if save_state(self._state, self._path):
            self._saved_at = now

    # ---- ciclo de vida -------------------------------------------------------------------
    def start(self, subject: str, topic: str, platform: str, now: float,
              manual: bool = False) -> StudySession:
        """Empieza una sesión (si ya hay una, la devuelve sin tocarla). Sin asignatura (el
        diálogo caducó) -> "Sin categoría", que no cuenta como última elección."""
        if self._state.active is not None:
            return self._state.active
        session = StudySession.new(subject, topic, platform, now, manual)
        last = ((session.subject, session.topic) if session.subject != UNCATEGORIZED
                else self.last_choice)
        self._state = replace(self._state, active=session, last_subject=last[0], last_topic=last[1])
        self._log(EventType.STUDY_STARTED, {
            "session_id": session.id, "subject": session.subject, "topic": session.topic,
            "platform": session.platform, "trigger": "manual" if manual else "auto"})
        self._save(now)
        log.info("Sesión de estudio empezada (%s)", "manual" if manual else "automática")
        return session

    def end(self, now: float, trigger: str | None = None) -> SessionRecord | None:
        """Termina la sesión en `now` y registra sus totales. None si no había ninguna."""
        session = self._state.active
        if session is None:
            return None
        ended_at = max(now, session.started_at)
        record = SessionRecord(
            session.id, session.subject, session.topic, session.platform,
            trigger or ("manual" if session.manual else "auto"), session.started_at, ended_at,
            focus_score(session.minutes(ended_at), session.distractions, session.breaks_missed),
            session.app_distractions, session.website_distractions, session.breaks_done,
            session.breaks_missed)
        self._log(EventType.STUDY_ENDED, record.event_metadata())
        self._state = replace(self._state, active=None)
        self._save(now)
        log.info("Sesión de estudio terminada: %.0f min, enfoque %.0f", record.minutes,
                 record.focus_score)
        return record

    def touch(self, now: float) -> None:
        """Hay actividad (vídeo educativo o sesión manual): se guarda como mucho cada minuto."""
        session = self._state.active
        if session is None:
            return
        self._state = replace(self._state, active=session.seen(now))
        if now - self._saved_at >= SAVE_SECONDS:
            self._save(now)

    def should_auto_end(self, now: float) -> bool:
        """Las sesiones automáticas terminan tras `auto_end_minutes` sin actividad."""
        session = self._state.active
        return (session is not None and not session.manual
                and now - session.last_seen >= self._settings.auto_end_minutes * 60)

    def auto_end(self, now: float) -> SessionRecord | None:
        """Termina con la hora de la última actividad, no la de la comprobación."""
        session = self._state.active
        if session is None or not self.should_auto_end(now):
            return None
        return self.end(session.last_seen)

    def recover(self) -> StudySession | None:
        """Al arrancar: una sesión que quedó abierta (la app se cerró de golpe) se cierra con su
        última actividad guardada (se pierde como mucho SAVE_SECONDS) y se devuelve para
        ofrecer continuarla."""
        session = self._state.active
        if session is None:
            return None
        self.end(session.last_seen, trigger="recovered")
        log.warning("Recuperada una sesión de estudio que no se cerró")
        return session

    # ---- lo que pasa durante la sesión --------------------------------------------------------
    def record_distraction(self, kind: str, target: str, now: float) -> None:
        session = self._state.active
        if session is None:
            return
        self._state = replace(self._state, active=session.with_distraction(kind).seen(now))
        self._log(EventType.DISTRACTION_BLOCKED, {"session_id": session.id, "kind": kind,
                                                 "target": sanitize_target(kind, target)})

    def record_break_shown(self, kind: str) -> None:
        session = self._state.active
        if session is not None:
            self._log(EventType.BREAK_SHOWN, {"session_id": session.id, "kind": kind})

    def record_break(self, kind: str, outcome: str) -> None:
        """"done" y "missed" cuentan para la sesión; "snoozed" solo queda registrado."""
        session = self._state.active
        if session is None:
            return
        if outcome in ("done", "missed"):
            self._state = replace(self._state, active=session.with_break(outcome == "done"))
        self._log(EventType.BREAK_ANSWERED, {"session_id": session.id, "kind": kind,
                                             "outcome": outcome})
