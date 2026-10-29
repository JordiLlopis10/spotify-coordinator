import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import dnd_dialogs
from dnd_dialogs import ask_and_enable, normalize_hhmm
from dnd_manager import DoNotDisturbManager
from dnd_state import DoNotDisturbMode as M

T0 = datetime(2026, 6, 10, 14, 20).timestamp()


@pytest.mark.parametrize("text, expected", [
    ("18:30", "18:30"), ("9:05", "09:05"), (" 21.15 ", "21:15"), ("18h30", "18:30"),
    ("18", "18:00"), ("0", "00:00"), ("23:59", "23:59"),
    ("24:00", None), ("12:60", None), ("12:5", None), ("", None), ("mañana", None),
    ("123", None),
])
def test_normalize_hhmm(text, expected):
    assert normalize_hhmm(text) == expected


class Answers:
    """Sustituye el diálogo: devuelve parse(respuesta) para cada respuesta preparada."""

    def __init__(self, monkeypatch, *replies):
        self.replies, self.calls = list(replies), []
        monkeypatch.setattr(dnd_dialogs, "prompt", self._prompt)

    def _prompt(self, parent, **kw):
        self.calls.append(kw)
        reply = self.replies.pop(0)
        return None if reply is None else kw["parse"](reply)


@pytest.fixture
def dnd(tmp_path):
    return DoNotDisturbManager(tmp_path / "dnd_state.json", now=T0)


def test_custom_minutes(monkeypatch, dnd):
    answers = Answers(monkeypatch, "90")
    assert ask_and_enable(None, dnd, M.TIMED_CUSTOM, clock=lambda: T0, theme="light")
    assert dnd.get_state().minutes == 90
    assert answers.calls[0]["theme"] == "light"
    assert answers.calls[0]["initial"] == "45"


@pytest.mark.parametrize("text, minutes", [("1", 1), (" 1440 ", 1440), ("0", None),
                                           ("1441", None), ("media hora", None), ("", None)])
def test_parse_minutes(text, minutes):
    assert dnd_dialogs.parse_minutes(text) == minutes


def test_until_time(monkeypatch, dnd):
    answers = Answers(monkeypatch, "18h30")
    assert ask_and_enable(None, dnd, M.UNTIL_TIME, clock=lambda: T0)
    assert dnd.get_state().target_time == "18:30"
    call = answers.calls[0]
    assert call["initial"] == "15:00"  # próxima hora en punto (son las 14:20)
    assert [v for _, v in call["presets"]] == ["15:00", "16:00", "17:00"]


@pytest.mark.parametrize("mode", [M.TIMED_CUSTOM, M.UNTIL_TIME])
def test_cancel_changes_nothing(monkeypatch, dnd, mode):
    Answers(monkeypatch, None)
    assert not ask_and_enable(None, dnd, mode, clock=lambda: T0)
    assert dnd.get_state() is None


def test_activation_time_is_taken_after_the_dialog(monkeypatch, dnd):
    times = iter([T0 + 30])  # el usuario tardó 30 s en contestar
    Answers(monkeypatch, "10")
    ask_and_enable(None, dnd, M.TIMED_CUSTOM, clock=lambda: next(times))
    assert dnd.get_state().enabled_at == T0 + 30


# ---- el diálogo de verdad (Tk en el hilo principal) ------------------------------------------
@pytest.fixture
def root():
    import tkinter as tk
    r = tk.Tk()
    r.withdraw()
    yield r
    r.destroy()


def dialog(root):
    import tkinter as tk
    return next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))


def widgets(win, cls):
    found, todo = [], [win]
    while todo:
        w = todo.pop()
        todo.extend(w.winfo_children())
        if isinstance(w, cls):
            found.append(w)
    return found


def run_dialog(root, steps, **kw):
    """Abre prompt() y va ejecutando `steps(win)` con el diálogo ya visible."""
    def later():
        for step in steps:
            step(dialog(root))
    root.after(300, later)
    defaults = dict(question="¿Cuántos?", initial="45", presets=[("15 min", "15")],
                    parse=dnd_dialogs.parse_minutes, error="Número no válido")
    return dnd_dialogs.prompt(root, **{**defaults, **kw})


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_real_dialog_accepts_typed_value(root, theme):
    import tkinter as tk

    def type_and_enter(win):
        entry = widgets(win, tk.Entry)[0]
        entry.delete(0, "end")
        entry.insert(0, "abc")
        win.event_generate("<Return>")
        win.update()
        errors = [w.cget("text") for w in widgets(win, tk.Label) if w.cget("text") == "Número no válido"]
        assert errors, "el error se muestra dentro del diálogo"
        assert win.winfo_exists()  # sigue abierto
        entry.delete(0, "end")
        entry.insert(0, "20")
        win.event_generate("<Return>")
    assert run_dialog(root, [type_and_enter], theme=theme) == 20


def test_real_dialog_quick_button_and_escape(root):
    import tkinter as tk

    def click_chip(win):
        chip = next(w for w in widgets(win, tk.Label) if w.cget("text") == "15 min")
        chip.event_generate("<Button-1>")
    assert run_dialog(root, [click_chip]) == 15
    assert run_dialog(root, [lambda win: win.event_generate("<Escape>")]) is None


def test_modes_without_input(dnd):
    assert ask_and_enable(None, dnd, M.TIMED_15, clock=lambda: T0)
    assert dnd.get_state().mode is M.TIMED_15
