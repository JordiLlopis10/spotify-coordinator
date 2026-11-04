"""Diálogos de "No molestar" que piden un dato: minutos ("Otra duración…") u hora ("Hasta las…").

Se usan desde el hilo de Tk (el menú de la bandeja pasa la petición a ese hilo). Tienen el
aspecto de la ventana de configuración y del dashboard (tema oscuro o claro, botones rápidos,
el error se explica dentro del propio diálogo).
"""
from __future__ import annotations

import ctypes
import re
import time
import tkinter as tk
from datetime import datetime, timedelta
import tkinter.font as tkfont
from typing import Callable, TypeVar

from dnd_manager import DoNotDisturbManager
from dnd_state import MAX_CUSTOM_MINUTES, MIN_CUSTOM_MINUTES, DoNotDisturbMode
from i18n import N_, _

TITLE = N_("No molestar")
DEFAULT_MINUTES = 45
GA_ROOT = 2
GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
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
    (N_("Hasta que termine el vídeo"), DoNotDisturbMode.SESSION),
    (N_("15 minutos"), DoNotDisturbMode.TIMED_15),
    (N_("30 minutos"), DoNotDisturbMode.TIMED_30),
    (N_("1 hora"), DoNotDisturbMode.TIMED_60),
]
ASK = [  # necesitan un diálogo
    (N_("Otra duración…"), DoNotDisturbMode.TIMED_CUSTOM),
    (N_("Hasta las…"), DoNotDisturbMode.UNTIL_TIME),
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
    return prompt(parent, question=_("¿Cuántos minutos sin el botón?"),
                  initial=str(DEFAULT_MINUTES), presets=MINUTE_PRESETS, parse=parse_minutes,
                  theme=theme, error=_("Escribe un número de minutos entre {min} y {max}.").format(
                      min=MIN_CUSTOM_MINUTES, max=MAX_CUSTOM_MINUTES))


def ask_until_time(parent: tk.Misc, now: float, theme: str = "dark") -> str | None:
    """Pide una hora; propone la próxima hora en punto y las dos siguientes como atajos."""
    start = datetime.fromtimestamp(now).replace(minute=0, second=0, microsecond=0)
    hours = [(start + timedelta(hours=n)).strftime("%H:00") for n in (1, 2, 3)]
    return prompt(parent, question=_("¿Hasta qué hora?"), initial=hours[0],
                  presets=[(h, h) for h in hours], parse=normalize_hhmm, theme=theme,
                  error=_("Escribe la hora como HH:MM, por ejemplo 18:30."))


def never_activate(win: tk.Misc) -> None:
    """Que la ventana no se active nunca, ni al pulsarla: los avisos solo tienen botones, y
    activarlos le quitaría el foco a lo que estés usando (un juego se iría al escritorio)."""
    user32 = ctypes.windll.user32
    user32.GetAncestor.restype = ctypes.c_void_p
    user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    win.update_idletasks()
    hwnd = user32.GetAncestor(win.winfo_id(), GA_ROOT)
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE,
                             user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) | WS_EX_NOACTIVATE)


class Card:
    """Ventana sin marco con el estilo de la app: borde de 1 px, cabecera arrastrable con su
    título en versalitas y ✕, y botones-chip. La usan estos diálogos y los de estudio."""

    def __init__(self, parent: tk.Misc, title: str, theme: str = "dark",
                 on_close: Callable[[], None] | None = None) -> None:
        self.c = c = PALETTES.get(theme, PALETTES["dark"])
        self.win = win = tk.Toplevel(parent)
        win.withdraw()
        win.overrideredirect(True)  # sin barra de Windows: cabecera propia, como la configuración
        win.attributes("-topmost", True)
        win.configure(bg=c["border"])  # 1 px de borde alrededor del cuerpo
        scale = win.winfo_fpixels("1i") / 96.0
        self.s = lambda v: int(round(v * scale))  # noqa: E731
        self.small = tkfont.Font(win, family="Segoe UI Semibold", size=8)
        self.font = tkfont.Font(win, family="Segoe UI", size=10)
        self.bold = tkfont.Font(win, family="Segoe UI Semibold", size=10)
        self.big = tkfont.Font(win, family="Segoe UI Semibold", size=14)
        self.entry_font = tkfont.Font(win, family="Segoe UI", size=13)
        self.body = tk.Frame(win, bg=c["bg"], padx=self.s(22), pady=self.s(16))
        self.body.pack(padx=1, pady=1, fill="both", expand=True)
        head = tk.Frame(self.body, bg=c["bg"])
        head.pack(fill="x")
        tk.Label(head, text=title.upper(), bg=c["bg"], fg=c["muted"], font=self.small).pack(
            side="left")
        close = tk.Label(head, text="✕", bg=c["bg"], fg=c["muted"], font=self.font,
                         cursor="hand2")
        close.pack(side="right")
        close.bind("<Button-1>", lambda _e: (on_close or win.destroy)())
        drag = {"x": 0, "y": 0}  # arrastrar desde la cabecera
        head.bind("<ButtonPress-1>", lambda e: drag.update(x=e.x_root - win.winfo_x(),
                                                             y=e.y_root - win.winfo_y()))
        head.bind("<B1-Motion>",
                  lambda e: win.geometry(f"+{e.x_root - drag['x']}+{e.y_root - drag['y']}"))

    def label(self, text: str, font=None, color: str = "text", **pack) -> tk.Label:
        widget = tk.Label(self.body, text=text, bg=self.c["bg"], fg=self.c[color],
                          font=font or self.font, anchor="w", justify="left",
                          wraplength=self.s(340))
        widget.pack(fill="x", **pack)
        return widget

    def row(self, **pack) -> tk.Frame:
        frame = tk.Frame(self.body, bg=self.c["bg"])
        frame.pack(fill="x", **pack)
        return frame

    def chip(self, master: tk.Misc, text: str, command: Callable[[], None],
             primary: bool = False, selected: bool = False) -> tk.Label:
        c = self.c
        if primary:
            bg, hover, fg = c["accent"], c["accent_hover"], "#ffffff"
        elif selected:
            bg, hover, fg = c["accent"], c["accent_hover"], "#ffffff"
        else:
            bg, hover, fg = c["chip"], c["chip_hover"], c["text"]
        label = tk.Label(master, text=text, bg=bg, fg=fg,
                         font=self.font if primary else self.small,
                         padx=self.s(12), pady=self.s(5), cursor="hand2")
        label.bind("<Enter>", lambda _e: label.configure(bg=hover))
        label.bind("<Leave>", lambda _e: label.configure(bg=bg))
        label.bind("<Button-1>", lambda _e: command())
        return label

    def entry(self, initial: str = "", **pack) -> tuple[tk.Entry, Callable[[bool], None]]:
        """Campo de texto con borde; el segundo valor marca o desmarca el error."""
        c = self.c
        field = tk.Frame(self.body, bg=c["field"], highlightthickness=1,
                         highlightbackground=c["accent"], padx=self.s(10))
        field.pack(fill="x", **pack)
        entry = tk.Entry(field, font=self.entry_font, bg=c["field"], fg=c["text"],
                         insertbackground=c["text"], relief="flat", highlightthickness=0,
                         width=18)
        entry.insert(0, initial)
        entry.pack(fill="x", ipady=self.s(6))
        border = {"color": c["accent"]}
        entry.bind("<FocusIn>", lambda _e: field.configure(highlightbackground=border["color"]))
        entry.bind("<FocusOut>", lambda _e: field.configure(highlightbackground=c["border"]))

        def invalid(bad: bool) -> None:
            border["color"] = c["danger"] if bad else c["accent"]
            field.configure(highlightbackground=border["color"])
        return entry, invalid

    def show(self, corner: str | None = None, focus: bool = True) -> None:
        """Centrada (diálogos) o en una esquina (avisos: "bottom_right"...), sin tapar la
        barra de tareas."""
        win = self.win
        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        if corner is None:
            x, y = (win.winfo_screenwidth() - w) // 2, (win.winfo_screenheight() - h) // 3
        else:
            from animation_manager import corner_position
            from ui import _work_area
            x, y = corner_position(corner, w, h, _work_area(), self.s(16))
        win.geometry(f"+{x}+{y}")
        win.deiconify()
        win.lift()
        if focus:
            win.focus_force()
        else:
            never_activate(win)


def prompt(parent: tk.Misc, *, question: str, initial: str, presets: list[tuple[str, str]],
           parse: Callable[[str], T | None], error: str, theme: str = "dark") -> T | None:
    """Diálogo modal con el estilo de la app. Devuelve `parse(texto)` o None si se cancela.

    Mientras el texto no sea válido (`parse` devuelve None), muestra `error` y sigue abierto.
    Un botón rápido rellena el campo y acepta.
    """
    card = Card(parent, _(TITLE), theme)
    win, s = card.win, card.s
    result: dict[str, T] = {}
    card.label(question, card.big, pady=(s(6), s(12)))
    entry, invalid = card.entry(initial)
    message = card.label("", color="danger", pady=(s(6), 0))

    def accept() -> None:
        value = parse(entry.get())
        if value is None:
            message.configure(text=error)
            invalid(True)
            entry.focus_set()
            entry.select_range(0, "end")
            return
        result["value"] = value
        win.destroy()

    def use(text: str) -> None:
        entry.delete(0, "end")
        entry.insert(0, text)
        accept()

    quick = card.row(pady=(s(4), s(16)))
    for text, value in presets:
        card.chip(quick, text, lambda v=value: use(v)).pack(side="left", padx=(0, s(6)))
    buttons = card.row()
    card.chip(buttons, _("Activar"), accept, primary=True).pack(side="right")
    card.chip(buttons, _("Cancelar"), win.destroy).pack(side="right", padx=(0, s(8)))
    win.bind("<Return>", lambda _e: accept())
    win.bind("<KP_Enter>", lambda _e: accept())
    win.bind("<Escape>", lambda _e: win.destroy())
    card.show()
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
