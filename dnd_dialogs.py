"""Diálogos de "No molestar" que piden un dato: minutos ("Otra duración…") u hora ("Hasta las…").

Se usan desde el hilo de Tk (el menú de la bandeja pasa la petición a ese hilo). Tienen el
aspecto de la ventana de configuración y del dashboard (tema oscuro o claro, botones rápidos,
el error se explica dentro del propio diálogo).
"""
from __future__ import annotations

import re
import time
import tkinter as tk
from datetime import datetime, timedelta
import tkinter.font as tkfont
from typing import Callable, TypeVar

from dnd_manager import DoNotDisturbManager
from dnd_state import MAX_CUSTOM_MINUTES, MIN_CUSTOM_MINUTES, DoNotDisturbMode

TITLE = "No molestar"
DEFAULT_MINUTES = 45
MINUTE_PRESETS = [("15 min", "15"), ("30 min", "30"), ("45 min", "45"), ("1 h", "60"),
                  ("1 h 30", "90"), ("2 h", "120")]

# Los mismos colores que settings.html y el dashboard.
PALETTES = {
    "dark": {"bg": "#13151c", "border": "#2b2d35", "field": "#1b1e28", "chip": "#1b1e28",
             "chip_hover": "#242836", "text": "#f2f3f5", "muted": "#8a8f9c", "accent": "#19a34a",
             "accent_hover": "#1fb554", "danger": "#ff7b7b"},
    "light": {"bg": "#ffffff", "border": "#d5d8df", "field": "#eef0f4", "chip": "#eef0f4",
              "chip_hover": "#e2e5eb", "text": "#0e1015", "muted": "#5f6472", "accent": "#138a3d",
              "accent_hover": "#159946", "danger": "#c42b1c"},
}

T = TypeVar("T")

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


def parse_minutes(text: str) -> int | None:
    try:
        minutes = int(text.strip())
    except ValueError:
        return None
    return minutes if MIN_CUSTOM_MINUTES <= minutes <= MAX_CUSTOM_MINUTES else None


def ask_minutes(parent: tk.Misc, theme: str = "dark") -> int | None:
    return prompt(parent, question="¿Cuántos minutos sin el botón?", initial=str(DEFAULT_MINUTES),
                  presets=MINUTE_PRESETS, parse=parse_minutes, theme=theme,
                  error=f"Escribe un número de minutos entre {MIN_CUSTOM_MINUTES} y "
                        f"{MAX_CUSTOM_MINUTES}.")


def ask_until_time(parent: tk.Misc, now: float, theme: str = "dark") -> str | None:
    """Pide una hora; propone la próxima hora en punto y las dos siguientes como atajos."""
    start = datetime.fromtimestamp(now).replace(minute=0, second=0, microsecond=0)
    hours = [(start + timedelta(hours=n)).strftime("%H:00") for n in (1, 2, 3)]
    return prompt(parent, question="¿Hasta qué hora?", initial=hours[0],
                  presets=[(h, h) for h in hours], parse=normalize_hhmm, theme=theme,
                  error="Escribe la hora como HH:MM, por ejemplo 18:30.")


def prompt(parent: tk.Misc, *, question: str, initial: str, presets: list[tuple[str, str]],
           parse: Callable[[str], T | None], error: str, theme: str = "dark") -> T | None:
    """Diálogo modal con el estilo de la app. Devuelve `parse(texto)` o None si se cancela.

    Mientras el texto no sea válido (`parse` devuelve None), muestra `error` y sigue abierto.
    Un botón rápido rellena el campo y acepta.
    """
    c = PALETTES.get(theme, PALETTES["dark"])
    win = tk.Toplevel(parent)
    win.withdraw()
    win.overrideredirect(True)  # sin barra de Windows: cabecera propia, como la configuración
    win.attributes("-topmost", True)
    win.configure(bg=c["border"])  # 1 px de borde alrededor del cuerpo
    scale = win.winfo_fpixels("1i") / 96.0
    s = lambda v: int(round(v * scale))  # noqa: E731
    small = tkfont.Font(win, family="Segoe UI Semibold", size=8)
    body_font = tkfont.Font(win, family="Segoe UI", size=10)
    big = tkfont.Font(win, family="Segoe UI Semibold", size=14)
    entry_font = tkfont.Font(win, family="Segoe UI", size=13)
    result: dict[str, T] = {}

    body = tk.Frame(win, bg=c["bg"], padx=s(22), pady=s(16))
    body.pack(padx=1, pady=1, fill="both", expand=True)
    head = tk.Frame(body, bg=c["bg"])
    head.pack(fill="x")
    tk.Label(head, text=TITLE.upper(), bg=c["bg"], fg=c["muted"], font=small).pack(side="left")
    close = tk.Label(head, text="✕", bg=c["bg"], fg=c["muted"], font=body_font, cursor="hand2")
    close.pack(side="right")
    tk.Label(body, text=question, bg=c["bg"], fg=c["text"], font=big, anchor="w").pack(
        fill="x", pady=(s(6), s(12)))

    field = tk.Frame(body, bg=c["field"], highlightthickness=1, highlightbackground=c["accent"],
                     padx=s(10))  # el marco lleva el borde; dentro, margen para el texto
    field.pack(fill="x")
    entry = tk.Entry(field, font=entry_font, bg=c["field"], fg=c["text"], insertbackground=c["text"],
                     relief="flat", highlightthickness=0, width=18)
    entry.insert(0, initial)
    entry.pack(fill="x", ipady=s(6))
    border = {"color": c["accent"]}
    entry.bind("<FocusIn>", lambda _e: field.configure(highlightbackground=border["color"]))
    entry.bind("<FocusOut>", lambda _e: field.configure(highlightbackground=c["border"]))
    message = tk.Label(body, text="", bg=c["bg"], fg=c["danger"], font=body_font, anchor="w",
                       justify="left", wraplength=s(300))
    message.pack(fill="x", pady=(s(6), 0))

    def chip(master: tk.Misc, text: str, command: Callable[[], None], primary: bool = False):
        bg, hover = (c["accent"], c["accent_hover"]) if primary else (c["chip"], c["chip_hover"])
        label = tk.Label(master, text=text, bg=bg, fg="#ffffff" if primary else c["text"],
                         font=small if not primary else body_font, padx=s(12), pady=s(5),
                         cursor="hand2")
        label.bind("<Enter>", lambda _e: label.configure(bg=hover))
        label.bind("<Leave>", lambda _e: label.configure(bg=bg))
        label.bind("<Button-1>", lambda _e: command())
        return label

    def accept() -> None:
        value = parse(entry.get())
        if value is None:
            message.configure(text=error)
            border["color"] = c["danger"]
            field.configure(highlightbackground=c["danger"])
            entry.focus_set()
            entry.select_range(0, "end")
            return
        result["value"] = value
        win.destroy()

    def use(text: str) -> None:
        entry.delete(0, "end")
        entry.insert(0, text)
        accept()

    quick = tk.Frame(body, bg=c["bg"])
    quick.pack(fill="x", pady=(s(4), s(16)))
    for text, value in presets:
        chip(quick, text, lambda v=value: use(v)).pack(side="left", padx=(0, s(6)))
    buttons = tk.Frame(body, bg=c["bg"])
    buttons.pack(fill="x")
    chip(buttons, "Activar", accept, primary=True).pack(side="right")
    chip(buttons, "Cancelar", win.destroy).pack(side="right", padx=(0, s(8)))

    close.bind("<Button-1>", lambda _e: win.destroy())
    win.bind("<Return>", lambda _e: accept())
    win.bind("<KP_Enter>", lambda _e: accept())
    win.bind("<Escape>", lambda _e: win.destroy())
    drag = {"x": 0, "y": 0}  # arrastrar desde la cabecera
    head.bind("<ButtonPress-1>", lambda e: drag.update(x=e.x_root - win.winfo_x(),
                                                         y=e.y_root - win.winfo_y()))
    head.bind("<B1-Motion>", lambda e: win.geometry(f"+{e.x_root - drag['x']}+{e.y_root - drag['y']}"))

    win.update_idletasks()
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    win.geometry(f"+{(win.winfo_screenwidth() - w) // 2}+{(win.winfo_screenheight() - h) // 3}")
    win.deiconify()
    win.lift()
    win.focus_force()
    entry.focus_set()
    entry.select_range(0, "end")
    win.grab_set()
    win.wait_window()
    return result.get("value")


def ask_and_enable(parent: tk.Misc, dnd: DoNotDisturbManager, mode: DoNotDisturbMode,
                   clock: Callable[[], float] = time.time, theme: str = "dark") -> bool:
    """Pide el dato que necesite `mode` y activa el DND. False si se canceló.

    El instante de activación se toma al cerrar el diálogo, no al abrirlo.
    """
    if mode is DoNotDisturbMode.TIMED_CUSTOM:
        minutes = ask_minutes(parent, theme)
        if minutes is None:
            return False
        dnd.enable(mode, clock(), minutes=minutes)
    elif mode is DoNotDisturbMode.UNTIL_TIME:
        target = ask_until_time(parent, clock(), theme)
        if target is None:
            return False
        dnd.enable(mode, clock(), target_time=target)
    else:
        dnd.enable(mode, clock())
    return True
