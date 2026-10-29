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
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from config import UNCATEGORIZED, clean_name
from storage import atomic_write_text, read_text_retrying

log = logging.getLogger("study")

STATE_PATH = Path(__file__).with_name("study_state.json")
DISTRACTION_KINDS = ("app", "website")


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

    def to_dict(self) -> dict[str, Any]:
        return {"active": self.active.to_dict() if self.active else None,
                "last_subject": self.last_subject, "last_topic": self.last_topic}

    @classmethod
    def from_dict(cls, raw: Any) -> StudyState:
        if not isinstance(raw, dict):
            return cls()
        active = StudySession.from_dict(raw["active"]) if raw.get("active") else None
        if raw.get("active") and active is None:
            log.warning("La sesión guardada en study_state.json no es válida; se descarta")
        return cls(active, clean_name(raw.get("last_subject", "")) or "",
                   clean_name(raw.get("last_topic", "")) or "")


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
