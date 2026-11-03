"""Ventanas de las sesiones de estudio (tarea 15) con Tk real en el hilo principal."""
import sys
import time
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import study_dialogs as sd
from study_session import SessionSummary, StudySession
from wellness import Reminder

SUBJECTS = (("IA", ("Agentes", "RAG")), ("Mates", ()))


@pytest.fixture
def root():
    r = tk.Tk()
    r.withdraw()
    yield r
    r.destroy()


def widgets(win, cls):
    found, todo = [], [win]
    while todo:
        w = todo.pop()
        todo.extend(w.winfo_children())
        if isinstance(w, cls):
            found.append(w)
    return found


def click(card, text):
    card.win.update()  # dibujada: en una ventana sin dibujar los clics simulados se pierden
    label = next(w for w in widgets(card.win, tk.Label) if w.cget("text") == text)
    label.event_generate("<Button-1>")


def texts(card):
    return [w.cget("text") for w in widgets(card.win, tk.Label)]


def wait(root, condition, seconds=4.0):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "no pasó a tiempo"
        root.update()
        time.sleep(0.02)


def test_subject_defaults_and_choice(root):
    got = []
    card = sd.ask_subject(root, "The Big School", SUBJECTS, ("IA", "RAG"), 30, lambda *a: got.append(a))
    assert "Clase detectada en The Big School" in texts(card)
    card.win.update()
    card.win.event_generate("<Return>")  # la última elección viene marcada
    assert got == [(("IA", "RAG"), False)]


def test_pick_another_subject_and_topic(root):
    got = []
    card = sd.ask_subject(root, "", SUBJECTS, ("", ""), 30, lambda *a: got.append(a))
    assert "¿Qué vas a estudiar?" in texts(card)
    click(card, "IA")
    click(card, "Agentes")
    click(card, "Empezar")
    assert got == [(("IA", "Agentes"), False)]


def test_new_subject(root):
    got = []
    card = sd.ask_subject(root, "Moodle", SUBJECTS, ("IA", ""), 30, lambda *a: got.append(a))
    click(card, "+ Nueva…")
    root.update()
    entry = next(e for e in widgets(card.win, tk.Entry) if e.winfo_ismapped())
    entry.insert(0, "  Historia del arte ")
    click(card, "Empezar")
    assert got == [(("Historia del arte", ""), False)]


def test_not_now_and_close(root):
    got = []
    card = sd.ask_subject(root, "Moodle", SUBJECTS, ("", ""), 30, lambda *a: got.append(a))
    card.win.update()
    card.win.event_generate("<Escape>")
    card2 = sd.ask_subject(root, "Moodle", SUBJECTS, ("", ""), 30, lambda *a: got.append(a))
    click(card2, "✕")
    assert got == [(None, True), (None, True)]


# Feature: focus-study-assistant, Property 3 (en la ventana): Session Timeout Categorization
def test_no_answer_closes_alone(root):
    got = []
    card = sd.ask_subject(root, "Moodle", SUBJECTS, ("IA", ""), 1, lambda *a: got.append(a))
    wait(root, lambda: got)
    assert got == [(None, False)] and not card.win.winfo_exists()


@pytest.mark.parametrize("button, outcome", [("Hecho", "done"), ("Posponer 5 min", "snoozed"),
                                             ("✕", "missed")])
def test_reminder_buttons(root, button, outcome):
    got = []
    card = sd.show_reminder(root, Reminder("eye", "Descansa la vista", "20-20-20", 0, 5), got.append,
                            "light")
    assert "👁️ Descansa la vista" in texts(card)
    click(card, button)
    assert got == [outcome] and not card.win.winfo_exists()


# Feature: focus-study-assistant, Property 31: Session Summary Accuracy
def test_summary_shows_the_real_numbers(root):
    opened = []
    summary = SessionSummary("IA", "Agentes", "moodle", 0, 75 * 60, 92, 2, 1, 2, 1, 95, 120,
                             ("Primer paso",))
    card = sd.show_summary(root, summary, on_dashboard=lambda: opened.append(True))
    shown = texts(card)
    assert "IA · Agentes" in shown and "1 h 15 min de estudio" in shown
    assert "Enfoque 92/100" in shown and "3 distracciones evitadas" in shown
    assert "Descansos: 2 hechos, 1 sin hacer" in shown and "Hoy: 95/120 min" in shown
    assert "🏅 Nuevo logro: Primer paso" in shown
    click(card, "Ver estadísticas")
    assert opened == [True] and not card.win.winfo_exists()


def test_summary_without_distractions(root):
    card = sd.show_summary(root, SessionSummary("IA", "", "", 0, 600, 90, 0, 0, 0, 0))
    assert "Sin distracciones" in texts(card) and "IA" in texts(card)


@pytest.mark.parametrize("button, answer", [("Continuar", True), ("No", False), ("✕", False)])
def test_resume(root, button, answer):
    got = []
    session = StudySession.new("IA", "", "moodle", 0).seen(25 * 60)
    card = sd.ask_resume(root, session, got.append)
    assert any("guardados 25 min" in t for t in texts(card))
    click(card, button)
    assert got == [answer]
