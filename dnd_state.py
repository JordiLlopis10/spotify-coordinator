"""Modelo del modo "No molestar" (DND).

Los instantes son timestamps Unix de reloj real (`time.time()`), no `time.monotonic()`:
el estado se guarda en dnd_state.json y debe seguir siendo válido tras reiniciar.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Any


class DoNotDisturbMode(Enum):
    OFF = "off"
    SESSION = "session"        # hasta que termine la sesión de vídeo
    TIMED_15 = "timed_15"
    TIMED_30 = "timed_30"
    TIMED_60 = "timed_60"
    TIMED_CUSTOM = "timed_custom"  # duración elegida por el usuario (minutes)
    UNTIL_TIME = "until_time"  # hasta una hora del reloj ("HH:MM")


TIMED_DURATIONS: dict[DoNotDisturbMode, float] = {
    DoNotDisturbMode.TIMED_15: 15 * 60,
    DoNotDisturbMode.TIMED_30: 30 * 60,
    DoNotDisturbMode.TIMED_60: 60 * 60,
}

MIN_CUSTOM_MINUTES = 1
MAX_CUSTOM_MINUTES = 24 * 60

_HHMM = re.compile(r"(\d{2}):(\d{2})")


def parse_hhmm(text: str) -> tuple[int, int]:
    """"HH:MM" (00:00-23:59) -> (hora, minuto); ValueError si no es válido."""
    match = _HHMM.fullmatch(text) if isinstance(text, str) else None
    if match is None or int(match[1]) > 23 or int(match[2]) > 59:
        raise ValueError(f"Hora inválida (se espera HH:MM): {text!r}")
    return int(match[1]), int(match[2])


def check_minutes(minutes: object) -> int:
    """Duración de TIMED_CUSTOM: entero entre MIN y MAX_CUSTOM_MINUTES; ValueError si no."""
    if (isinstance(minutes, bool) or not isinstance(minutes, int)
            or not MIN_CUSTOM_MINUTES <= minutes <= MAX_CUSTOM_MINUTES):
        raise ValueError(f"Duración inválida (se esperan {MIN_CUSTOM_MINUTES}-"
                         f"{MAX_CUSTOM_MINUTES} minutos): {minutes!r}")
    return minutes


def next_occurrence(target_time: str, now: float) -> float:
    """Próxima vez (estrictamente después de `now`) que el reloj local marca `target_time`."""
    hour, minute = parse_hhmm(target_time)
    current = datetime.fromtimestamp(now)
    target = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= current:
        target += timedelta(days=1)
    return target.timestamp()


@dataclass(frozen=True)
class DoNotDisturbState:
    mode: DoNotDisturbMode
    enabled_at: float
    expires_at: float | None = None  # None en SESSION (y en OFF)
    target_time: str | None = None   # "HH:MM" solo en UNTIL_TIME
    minutes: int | None = None       # solo en TIMED_CUSTOM

    @classmethod
    def start(cls, mode: DoNotDisturbMode, now: float, target_time: str | None = None,
              minutes: int | None = None) -> DoNotDisturbState:
        """Estado recién activado en `now`, con su caducidad calculada.

        UNTIL_TIME necesita `target_time` ("HH:MM") y TIMED_CUSTOM, `minutes`.
        """
        if mode is DoNotDisturbMode.OFF:
            raise ValueError("OFF no se activa; se desactiva el DND")
        if mode is DoNotDisturbMode.UNTIL_TIME:
            if target_time is None:
                raise ValueError("UNTIL_TIME necesita target_time")
            return cls(mode, now, next_occurrence(target_time, now), target_time)
        if mode is DoNotDisturbMode.TIMED_CUSTOM:
            minutes = check_minutes(minutes)
            return cls(mode, now, now + minutes * 60, minutes=minutes)
        if mode in TIMED_DURATIONS:
            return cls(mode, now, now + TIMED_DURATIONS[mode])
        return cls(mode, now)  # SESSION

    def is_expired(self, now: float) -> bool:
        return self.expires_at is not None and now >= self.expires_at

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode.value,
            "enabled_at": self.enabled_at,
            "expires_at": self.expires_at,
            "target_time": self.target_time,
            "minutes": self.minutes,
        }

    @classmethod
    def from_dict(cls, data: Any) -> DoNotDisturbState:
        """Inverso de to_dict(); ValueError si los datos no son válidos."""
        if not isinstance(data, dict):
            raise ValueError("El estado DND debe ser un objeto JSON")
        mode = DoNotDisturbMode(data.get("mode"))  # ValueError si no existe
        enabled_at = _timestamp(data.get("enabled_at"), "enabled_at")
        expires_at = data.get("expires_at")
        if expires_at is not None:
            expires_at = _timestamp(expires_at, "expires_at")
        target_time = data.get("target_time")
        if target_time is not None:
            parse_hhmm(target_time)
        if mode is DoNotDisturbMode.UNTIL_TIME and target_time is None:
            raise ValueError("UNTIL_TIME necesita target_time")
        minutes = data.get("minutes")  # no existe en ficheros anteriores
        if mode is DoNotDisturbMode.TIMED_CUSTOM:
            check_minutes(minutes)
        else:
            minutes = None
        return cls(mode, enabled_at, expires_at, target_time, minutes)


def _timestamp(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} debe ser un número finito: {value!r}")
    return float(value)
