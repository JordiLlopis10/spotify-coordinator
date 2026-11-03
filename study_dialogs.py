"""Ventanas de las sesiones de estudio (v2.0, tarea 15), con el estilo de la app (`Card`).

Se crean en el hilo de Tk (main.py las pide con `ui.call`). Ninguna es modal: el botón de
Spotify, la bandeja y los atajos siguen funcionando mientras están abiertas. Cada una llama a su
`done` una sola vez (también si se cierra sola por tiempo).
"""
from __future__ import annotations

import tkinter as tk
from typing import Callable

from config import UNCATEGORIZED, clean_name
from dnd_dialogs import Card
from i18n import _, plural
from study_session import SessionSummary, StudySession
from system_tray import format_minutes
from wellness import Reminder

ICONS = {"eye": "👁️", "posture": "🧍", "hydration": "💧"}
SUMMARY_SECONDS = 60     # el resumen se cierra solo
RESUME_SECONDS = 60      # sin respuesta: no se continúa
CHIPS_PER_ROW = 3


def _once(done: Callable) -> Callable:
    called = []

    def wrapper(*args):
        if not called:
            called.append(True)
            done(*args)
    return wrapper


def _chip_grid(card: Card, parent: tk.Frame, items: list[tuple[str, Callable[[], None], bool]]):
    for child in parent.winfo_children():
        child.destroy()
    for i, (text, command, selected) in enumerate(items):
        card.chip(parent, text, command, selected=selected).grid(
            row=i // CHIPS_PER_ROW, column=i % CHIPS_PER_ROW, sticky="w",
            padx=(0, card.s(6)), pady=(0, card.s(6)))


def ask_subject(parent: tk.Misc, platform_name: str,
                subjects: tuple[tuple[str, tuple[str, ...]], ...], default: tuple[str, str],
                timeout: int, done: Callable[[tuple[str, str] | None, bool], None],
                theme: str = "dark") -> Card:
    """¿Qué asignatura y tema? `done((asignatura, tema), False)`; sin respuesta en `timeout`
    segundos, `done(None, False)` («Sin categoría»); «Ahora no» o ✕, `done(None, True)`."""
    done = _once(done)
    card = Card(parent, _("Sesión de estudio"), theme, on_close=lambda: decline())
    win, s = card.win, card.s
    known = {name: topics for name, topics in subjects}
    if default[0] and default[0] not in known:
        known = {default[0]: (), **known}
    chosen = {"subject": default[0] if default[0] in known else next(iter(known), ""),
              "topic": default[1] if default[0] in known else ""}
    left = {"seconds": timeout}

    card.label(_("Clase detectada en {platform}").format(platform=_(platform_name))
               if platform_name else _("¿Qué vas a estudiar?"), card.big, pady=(s(6), s(2)))
    card.label(_("Elige la asignatura y, si quieres, el tema."), color="muted", pady=(0, s(10)))
    card.label(_("ASIGNATURA"), card.small, "muted", pady=(0, s(4)))
    subject_grid = card.row()
    new_subject, _invalid = card.entry("", pady=(0, s(6)))
    new_subject.master.pack_forget()
    card.label(_("TEMA"), card.small, "muted", pady=(s(6), s(4)))
    topic_grid = card.row()
    new_topic, _invalid = card.entry("", pady=(0, s(6)))
    new_topic.master.pack_forget()
    countdown = card.label("", color="muted", pady=(s(8), s(12)))
    buttons = card.row()

    def pick_subject(name: str) -> None:
        chosen["subject"], chosen["topic"] = name, ""
        new_subject.master.pack_forget()
        draw()

    def pick_topic(name: str) -> None:
        chosen["topic"] = name
        new_topic.master.pack_forget()
        draw()

    def typing(entry: tk.Entry, grid: tk.Frame) -> None:
        entry.master.pack(fill="x", after=grid, pady=(0, s(6)))
        entry.focus_force()

    def draw() -> None:
        _chip_grid(card, subject_grid, [
            *((name, lambda n=name: pick_subject(n), name == chosen["subject"]) for name in known),
            (_("+ Nueva…"), lambda: typing(new_subject, subject_grid), False)])
        topics = known.get(chosen["subject"], ())
        _chip_grid(card, topic_grid, [
            (_("Sin tema"), lambda: pick_topic(""), chosen["topic"] == ""),
            *((t, lambda t=t: pick_topic(t), t == chosen["topic"]) for t in topics),
            (_("+ Nuevo…"), lambda: typing(new_topic, topic_grid), False)])

    def choice() -> tuple[str, str]:
        subject = clean_name(new_subject.get()) if new_subject.master.winfo_ismapped() else None
        topic = clean_name(new_topic.get()) if new_topic.master.winfo_ismapped() else None
        return (subject or chosen["subject"] or UNCATEGORIZED,
                topic if topic is not None else (chosen["topic"] if not subject else ""))

    def start() -> None:
        result = choice()
        win.destroy()
        done(result, False)

    def decline() -> None:
        win.destroy()
        done(None, True)

    def tick() -> None:
        if not win.winfo_exists():
            return
        if left["seconds"] <= 0:
            win.destroy()
            done(None, False)
            return
        countdown.configure(text=_("Sin respuesta en {seconds} s se guarda como «{name}».").format(
            seconds=left["seconds"], name=_(UNCATEGORIZED)))
        left["seconds"] -= 1
        win.after(1000, tick)

    card.chip(buttons, _("Empezar"), start, primary=True).pack(side="right")
    card.chip(buttons, _("Ahora no"), decline).pack(side="right", padx=(0, s(8)))
    win.bind("<Return>", lambda _e: start())
    win.bind("<Escape>", lambda _e: decline())
    draw()
    tick()
    card.show()
    return card


def show_reminder(parent: tk.Misc, reminder: Reminder, done: Callable[[str], None],
                  theme: str = "dark", corner: str = "bottom_right") -> Card:
    """Aviso de descanso, sin quitar el foco. «Hecho» -> "done", «Posponer» -> "snoozed",
    ✕ -> "missed" (descartado)."""
    done = _once(done)
    card = Card(parent, _("Descanso"), theme, on_close=lambda: answer("missed"))
    win, s = card.win, card.s
    card.label(f"{ICONS.get(reminder.kind, '⏰')} {_(reminder.title)}", card.big,
               pady=(s(6), s(4)))
    card.label(_(reminder.advice), color="muted", pady=(0, s(14)))
    buttons = card.row()

    def answer(outcome: str) -> None:
        win.destroy()
        done(outcome)

    card.chip(buttons, _("Hecho"), lambda: answer("done"), primary=True).pack(side="right")
    card.chip(buttons, _("Posponer {minutes} min").format(minutes=reminder.snooze_minutes),
              lambda: answer("snoozed")).pack(side="right", padx=(0, s(8)))
    card.show(corner, focus=False)
    return card


def show_summary(parent: tk.Misc, summary: SessionSummary, theme: str = "dark",
                 corner: str = "bottom_right",
                 on_dashboard: Callable[[], None] | None = None) -> Card:
    card = Card(parent, _("Sesión terminada"), theme)
    win, s = card.win, card.s
    name = _(summary.subject) + (f" · {summary.topic}" if summary.topic else "")
    card.label(name, card.big, pady=(s(6), s(2)))
    card.label(_("{duration} de estudio").format(
        duration=format_minutes(max(1, round(summary.minutes)))), color="muted", pady=(0, s(10)))
    card.label(_("Enfoque {score}/100").format(score=round(summary.focus_score)), card.big,
               "accent", pady=(0, s(8)))
    distractions = summary.distractions
    card.label(_("Sin distracciones") if not distractions else
               plural(distractions, "{n} distracción evitada", "{n} distracciones evitadas"))
    if summary.breaks_done or summary.breaks_missed:
        done_text = plural(summary.breaks_done, "Descansos: {n} hecho", "Descansos: {n} hechos")
        if summary.breaks_missed:
            done_text += _(", {n} sin hacer").format(n=summary.breaks_missed)
        card.label(done_text)
    if summary.daily_goal_minutes:
        card.label(_("Hoy: {done}/{goal} min").format(done=round(summary.today_minutes),
                                                      goal=summary.daily_goal_minutes))
    for title in summary.new_achievements:
        card.label(_("🏅 Nuevo logro: {title}").format(title=_(title)), card.bold, pady=(s(4), 0))
    buttons = card.row(pady=(s(14), 0))
    card.chip(buttons, _("Cerrar"), win.destroy, primary=True).pack(side="right")
    if on_dashboard is not None:
        card.chip(buttons, _("Ver estadísticas"),
                  lambda: (win.destroy(), on_dashboard())).pack(side="right", padx=(0, s(8)))
    win.after(SUMMARY_SECONDS * 1000, lambda: win.winfo_exists() and win.destroy())
    card.show(corner, focus=False)
    return card


def ask_resume(parent: tk.Misc, session: StudySession, done: Callable[[bool], None],
               theme: str = "dark") -> Card:
    """Tras un cierre inesperado: ¿continuar la sesión? Sin respuesta en 60 s, no."""
    done = _once(done)
    card = Card(parent, _("Sesión de estudio"), theme, on_close=lambda: answer(False))
    win, s = card.win, card.s
    minutes = round(session.minutes(session.last_seen))
    card.label(_("La app se cerró con una sesión en marcha"), card.big, pady=(s(6), s(4)))
    card.label(_("{subject}: guardados {duration}. ¿Empiezas otra sesión con la misma "
                 "asignatura?").format(subject=_(session.subject),
                                       duration=format_minutes(max(1, minutes))),
               color="muted", pady=(0, s(14)))
    buttons = card.row()

    def answer(yes: bool) -> None:
        if win.winfo_exists():
            win.destroy()
        done(yes)

    card.chip(buttons, _("Continuar"), lambda: answer(True), primary=True).pack(side="right")
    card.chip(buttons, _("No"), lambda: answer(False)).pack(side="right", padx=(0, s(8)))
    win.after(RESUME_SECONDS * 1000, lambda: answer(False))
    card.show()
    return card
