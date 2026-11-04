"""Recordatorios de bienestar durante las sesiones de estudio (v2.0, tarea 6).

Un temporizador por tipo (vista, postura, agua). Lógica pura con reloj inyectado: `tick(now)`
dice qué mostrar y qué caducó; la interfaz solo enseña el aviso y devuelve la respuesta.

- Solo hay un recordatorio a la vez; si vencen varios, el siguiente sale `GAP_SECONDS` después
  de responder al anterior.
- Sin respuesta en `ANSWER_SECONDS`, cuenta como no hecho y se programa el siguiente.
- Con No molestar no se muestra ninguno; al acabar, salen los que vencieron mientras tanto.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from config import BREAK_KINDS, WellnessSettings
from i18n import N_

ANSWER_SECONDS = 120.0   # sin respuesta en este tiempo -> no hecho
GAP_SECONDS = 60.0       # entre dos recordatorios seguidos
OUTCOMES = ("done", "snoozed", "missed")

MESSAGES = {  # se traducen al mostrarlos
    "eye": (N_("Descansa la vista"),
            N_("Regla 20-20-20: mira algo a unos 6 metros durante 20 segundos.")),
    "posture": (N_("Muévete un poco"),
                N_("Levántate, estira cuello y hombros y camina un par de minutos.")),
    "hydration": (N_("Hora de beber agua"), N_("Bebe un vaso de agua.")),
}


@dataclass(frozen=True)
class Reminder:
    kind: str           # uno de BREAK_KINDS
    title: str
    advice: str
    shown_at: float
    snooze_minutes: int


@dataclass(frozen=True)
class Tick:
    show: Reminder | None = None   # enséñalo ahora
    missed: str | None = None      # este tipo caducó sin respuesta: ocúltalo y regístralo


class WellnessMonitor:
    def __init__(self, settings: WellnessSettings,
                 is_dnd_active: Callable[[], bool] = lambda: False) -> None:
        self._settings = settings
        self._dnd = is_dnd_active
        self._due: dict[str, float] = {}       # tipo -> cuándo toca
        self._pending: Reminder | None = None  # el que se está mostrando
        self._quiet_until = 0.0                 # hueco tras responder

    @property
    def running(self) -> bool:
        return bool(self._due) or self._pending is not None

    @property
    def pending(self) -> Reminder | None:
        return self._pending

    def start(self, now: float) -> None:
        self._due = {kind: now + self._settings.interval(kind) * 60
                     for kind in BREAK_KINDS if self._settings.active(kind)}
        self._pending = None
        self._quiet_until = 0.0

    def stop(self) -> None:
        self._due.clear()
        self._pending = None

    def update_settings(self, settings: WellnessSettings, now: float) -> None:
        """Intervalos nuevos en caliente: lo que ya estaba programado se recalcula desde ahora
        si el intervalo cambió; los tipos apagados se quitan y los encendidos empiezan a contar."""
        old, self._settings = self._settings, settings
        if not self.running:
            return
        for kind in BREAK_KINDS:
            if not settings.active(kind):
                self._due.pop(kind, None)
            elif kind not in self._due or old.interval(kind) != settings.interval(kind):
                self._due[kind] = now + settings.interval(kind) * 60
        if self._pending is not None and not settings.active(self._pending.kind):
            self._pending = None

    def next_due(self, kind: str) -> float | None:
        return self._due.get(kind)

    def tick(self, now: float) -> Tick:
        if self._pending is not None:
            if now - self._pending.shown_at >= ANSWER_SECONDS:
                kind = self._pending.kind
                self.answer(kind, "missed", now)
                return Tick(missed=kind)
            return Tick()
        if not self._due or self._dnd() or now < self._quiet_until:
            return Tick()
        kind = min((k for k in BREAK_KINDS if k in self._due and self._due[k] <= now),
                   key=lambda k: self._due[k], default=None)
        if kind is None:
            return Tick()
        title, advice = MESSAGES[kind]
        self._pending = Reminder(kind, title, advice, now, self._settings.snooze(kind))
        return Tick(show=self._pending)

    def withdraw(self) -> None:
        """Retira el aviso que está en pantalla sin contarlo: vuelve a salir cuando se pueda."""
        self._pending = None

    def answer(self, kind: str, outcome: str, now: float) -> None:
        """"done" o "missed" -> el siguiente en un intervalo; "snoozed" -> en `snooze` minutos."""
        if outcome not in OUTCOMES:
            raise ValueError(f"respuesta desconocida: {outcome!r}")
        if self._pending is None or self._pending.kind != kind:
            return  # respuesta tardía a un aviso que ya caducó
        self._pending = None
        self._quiet_until = now + GAP_SECONDS
        if kind in self._due:
            minutes = (self._settings.snooze(kind) if outcome == "snoozed"
                       else self._settings.interval(kind))
            self._due[kind] = now + minutes * 60
