"""Juegos a pantalla completa: ninguna ventana de la app sale encima ni les quita el foco.

Un recordatorio salió en plena partida de Rocket League y, al pulsar su ✕, el juego perdió el
primer plano (se reprodujo con un clic real).
"""
import ctypes
import subprocess
import sys
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import dnd_dialogs
import fullscreen
import study_dialogs
from fullscreen import fullscreen_app
from statistics_manager import EventType as E
from test_study_coordinator import CAMPUS, Rig
from wellness import Reminder

GAME = """
import tkinter as tk
root = tk.Tk()
root.attributes("-fullscreen", True)
root.after(200, root.focus_force)
root.after(8000, root.destroy)
root.mainloop()
"""


def wait_until(check, seconds=4.0):
    deadline = time.monotonic() + seconds
    while not check() and time.monotonic() < deadline:
        time.sleep(0.05)
    return check()


@pytest.fixture
def game():
    """Una ventana a pantalla completa en primer plano, en otro proceso (como un juego)."""
    proc = subprocess.Popen([sys.executable, "-c", GAME])
    try:
        if not wait_until(lambda: fullscreen.notification_state() in fullscreen.FULLSCREEN_STATES):
            pytest.skip("Windows no dejó poner la ventana de prueba en primer plano")
        yield proc
    finally:
        proc.kill()
        proc.wait(5)


@pytest.fixture
def root():
    window = tk.Tk()
    window.withdraw()
    window.update()
    yield window
    window.destroy()


def reminder():
    return Reminder("hydration", "Hora de beber agua", "Bebe un vaso de agua.", time.time(), 15)


# ---- detección -------------------------------------------------------------------------------------
@pytest.mark.parametrize("state, exe, ignore, expected", [
    (5, "rocketleague.exe", (), False),               # Windows acepta avisos: no hay pantalla completa
    (0, "rocketleague.exe", (), False),               # no se pudo saber: se sigue como siempre
    (2, "rocketleague.exe", ("chrome.exe",), True),   # pantalla completa sin bordes
    (3, "rocketleague.exe", (), True),                # Direct3D exclusivo
    (4, "powerpnt.exe", (), True),                    # presentación
    (7, "juego.exe", (), True),                       # app de la Store
    (2, "chrome.exe", ("chrome.exe", "msedge.exe"), False),  # un vídeo a pantalla completa
    (2, "chrome.exe", ("Chrome.EXE",), False),
])
def test_fullscreen_app(monkeypatch, state, exe, ignore, expected):
    monkeypatch.setattr(fullscreen, "notification_state", lambda: state)
    monkeypatch.setattr(fullscreen, "foreground_exe", lambda: exe)
    assert fullscreen_app(ignore) is expected


@pytest.mark.visual
def test_real_fullscreen_window_is_detected(game):
    assert fullscreen_app()
    exe = fullscreen.foreground_exe()
    assert exe.startswith("python") and not fullscreen_app([exe])
    game.kill()
    game.wait(5)
    assert wait_until(lambda: fullscreen.foreground_exe() != exe or not fullscreen_app())


# ---- el asistente espera a que acabe el juego ------------------------------------------------------
def busy_rig(tmp_path):
    r = Rig(tmp_path)
    r.coord.startup()
    return r


def test_reminders_wait_for_the_game_to_end(tmp_path):
    r = busy_rig(tmp_path)
    r.coord.start_session("IA", manual=True)
    r.busy = True
    r.advance(25 * 60)
    assert r.fake.reminders == [] and r.events(E.BREAK_SHOWN) == []
    r.busy = False
    r.advance(30)
    assert [rem.kind for rem, _done in r.fake.reminders] == ["eye"]


def test_reminder_on_screen_goes_away_if_a_game_starts(tmp_path):
    r = busy_rig(tmp_path)
    r.coord.start_session("IA", manual=True)
    r.advance(20 * 60 + 30)
    assert len(r.fake.reminders) == 1 and r.coord.status.reminder_pending
    r.busy = True
    r.advance(30)
    assert r.fake.hidden == 1 and not r.coord.status.reminder_pending
    assert r.coord.active.breaks_missed == 0  # no cuenta como ignorado
    r.advance(10 * 60)
    assert len(r.fake.reminders) == 1
    r.busy = False
    r.advance(90)
    assert len(r.fake.reminders) == 2


def test_late_answer_to_a_withdrawn_reminder_is_ignored(tmp_path):
    r = busy_rig(tmp_path)
    r.coord.start_session("IA", manual=True)
    r.advance(20 * 60 + 30)
    done = r.fake.reminders[0][1]
    r.busy = True
    r.advance(30)
    done("done")
    assert r.coord.active.breaks_done == 0


def test_subject_is_not_asked_during_a_game(tmp_path):
    r = busy_rig(tmp_path)
    r.busy = True
    r.coord.detected(CAMPUS, True)
    assert r.fake.asked == []
    r.busy = False
    r.coord.detected(CAMPUS, True)
    assert len(r.fake.asked) == 1


def test_summary_is_a_windows_notice_during_a_game(tmp_path):
    r = busy_rig(tmp_path)
    r.coord.start_session("IA", manual=True)
    r.advance(10 * 60)
    r.busy = True
    r.coord.end_session()
    assert r.fake.summaries == []
    assert ("Sesión terminada", "10 min de estudio") in r.fake.notices


def test_resume_question_waits_for_the_game_to_end(tmp_path):
    r = busy_rig(tmp_path)
    r.coord.start_session("IA", manual=True)
    r.advance(10 * 60)
    r.now += 3600  # la app se cerró de golpe; otra arranca con el mismo estado
    r.busy = True
    again = r.make()
    again.startup()
    again.tick()
    assert r.fake.resume_asked == []
    r.busy = False
    again.tick()
    again.tick()
    assert len(r.fake.resume_asked) == 1


# ---- las ventanas de aviso no se activan -------------------------------------------------------------
def extended_style(win):
    user32 = ctypes.windll.user32
    user32.GetAncestor.restype = ctypes.c_void_p
    user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    return user32.GetWindowLongPtrW(user32.GetAncestor(win.winfo_id(), 2), -20)


def test_reminder_never_activates_but_the_subject_dialog_does(root):
    card = study_dialogs.show_reminder(root, reminder(), lambda outcome: None)
    assert extended_style(card.win) & dnd_dialogs.WS_EX_NOACTIVATE
    typing = study_dialogs.ask_subject(root, "Moodle", (("IA", ()),), ("IA", ""), 30,
                                       lambda choice, declined: None)
    assert not extended_style(typing.win) & dnd_dialogs.WS_EX_NOACTIVATE  # ahí hay que escribir


def find_text(widget, text):
    for child in widget.winfo_children():
        try:
            if child.cget("text") == text:
                return child
        except tk.TclError:
            pass
        found = find_text(child, text)
        if found is not None:
            return found
    return None


@pytest.mark.visual
def test_real_click_answers_the_reminder_and_the_game_keeps_the_foreground(root, game):
    """Un clic de verdad: el botón responde y el juego sigue delante."""
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    before = user32.GetForegroundWindow()
    answers = []
    card = study_dialogs.show_reminder(root, reminder(), answers.append, "dark", "top_left")
    root.update()
    button = find_text(card.win, "Hecho")
    x = button.winfo_rootx() + button.winfo_width() // 2
    y = button.winfo_rooty() + button.winfo_height() // 2
    saved = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(saved))
    try:
        user32.SetCursorPos(x, y)
        root.update()
        user32.mouse_event(0x0002, 0, 0, 0, 0)  # botón izquierdo abajo
        user32.mouse_event(0x0004, 0, 0, 0, 0)  # y arriba
        deadline = time.monotonic() + 2
        while not answers and time.monotonic() < deadline:
            root.update()
            time.sleep(0.02)
    finally:
        user32.SetCursorPos(saved.x, saved.y)
    assert answers == ["done"]
    assert user32.GetForegroundWindow() == before
