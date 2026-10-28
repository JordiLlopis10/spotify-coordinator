"""Diálogos de "No molestar" que piden un dato: minutos ("Otra duración…") u hora ("Hasta las…").

Se usan desde el hilo de Tk (el menú de la bandeja pasa la petición a ese hilo).
"""
from __future__ import annotations

import re
import time
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import messagebox, simpledialog
from typing import Callable

from dnd_manager import DoNotDisturbManager
from dnd_state import MAX_CUSTOM_MINUTES, MIN_CUSTOM_MINUTES, DoNotDisturbMode

TITLE = "No molestar"
DEFAULT_MINUTES = 45

# Opciones de los menús (bandeja y clic derecho en el botón): (texto, modo).
PRESETS = [
    ("Hasta que termine el vídeo", DoNotDisturbMode.SESSION),
    ("15 minutos", DoNotDisturbMode.TIMED_15),
    ("30 minutos", DoNotDisturbMode.TIMED_30),
    ("1 hora", DoNotDisturbMode.TIMED_60),
]
ASK = [  # necesitan un diálogo
    ("Otra duración…", DoNotDisturbMode.TIMED_CUSTOM),
    ("Hasta las…", DoNotDisturbMode.UNTIL_TIME),
]

_TIME = re.compile(r"\s*(\d{1,2})(?:\s*[:.h]\s*(\d{2}))?\s*", re.IGNORECASE)


def normalize_hhmm(text: str) -> str | None:
    """"18:30", "9:05", "21.15", "18h30" o "18" -> "HH:MM"; None si no es una hora válida."""
    match = _TIME.fullmatch(text)
    if match is None:
        return None
    hour, minute = int(match[1]), int(match[2] or 0)
    if hour > 23 or minute > 59:
        return None
    return f"{hour:02d}:{minute:02d}"


def ask_minutes(parent: tk.Misc) -> int | None:
    return simpledialog.askinteger(
        TITLE, f"¿Cuántos minutos? ({MIN_CUSTOM_MINUTES}-{MAX_CUSTOM_MINUTES})", parent=parent,
        minvalue=MIN_CUSTOM_MINUTES, maxvalue=MAX_CUSTOM_MINUTES, initialvalue=DEFAULT_MINUTES)


def ask_until_time(parent: tk.Misc, now: float) -> str | None:
    """Pide una hora hasta que sea válida o se cancele. Propone la próxima hora en punto."""
    initial = (datetime.fromtimestamp(now) + timedelta(hours=1)).strftime("%H:00")
    while True:
        text = simpledialog.askstring(TITLE, "¿Hasta qué hora? (HH:MM)", parent=parent,
                                      initialvalue=initial)
        if text is None:
            return None
        hhmm = normalize_hhmm(text)
        if hhmm is not None:
            return hhmm
        messagebox.showerror("Hora no válida", "Escribe la hora como HH:MM, por ejemplo 18:30.",
                             parent=parent)
        initial = text


def ask_and_enable(parent: tk.Misc, dnd: DoNotDisturbManager, mode: DoNotDisturbMode,
                   clock: Callable[[], float] = time.time) -> bool:
    """Pide el dato que necesite `mode` y activa el DND. False si se canceló.

    El instante de activación se toma al cerrar el diálogo, no al abrirlo.
    """
    if mode is DoNotDisturbMode.TIMED_CUSTOM:
        minutes = ask_minutes(parent)
        if minutes is None:
            return False
        dnd.enable(mode, clock(), minutes=minutes)
    elif mode is DoNotDisturbMode.UNTIL_TIME:
        target = ask_until_time(parent, clock())
        if target is None:
            return False
        dnd.enable(mode, clock(), target_time=target)
    else:
        dnd.enable(mode, clock())
    return True
