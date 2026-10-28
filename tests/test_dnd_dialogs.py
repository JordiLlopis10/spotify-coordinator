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
    def __init__(self, monkeypatch, integers=(), strings=()):
        self.integers, self.strings, self.errors, self.prompts = list(integers), list(strings), [], []
        monkeypatch.setattr(dnd_dialogs.simpledialog, "askinteger", self._int)
        monkeypatch.setattr(dnd_dialogs.simpledialog, "askstring", self._str)
        monkeypatch.setattr(dnd_dialogs.messagebox, "showerror",
                            lambda *a, **kw: self.errors.append(a))

    def _int(self, title, prompt, **kw):
        self.prompts.append(kw)
        return self.integers.pop(0)

    def _str(self, title, prompt, **kw):
        self.prompts.append(kw)
        return self.strings.pop(0)


@pytest.fixture
def dnd(tmp_path):
    return DoNotDisturbManager(tmp_path / "dnd_state.json", now=T0)


def test_custom_minutes(monkeypatch, dnd):
    answers = Answers(monkeypatch, integers=[90])
    assert ask_and_enable(None, dnd, M.TIMED_CUSTOM, clock=lambda: T0)
    assert dnd.get_state().minutes == 90
    assert answers.prompts[0]["minvalue"] == 1 and answers.prompts[0]["maxvalue"] == 1440


def test_until_time_retries_until_valid(monkeypatch, dnd):
    answers = Answers(monkeypatch, strings=["25:00", "18h30"])
    assert ask_and_enable(None, dnd, M.UNTIL_TIME, clock=lambda: T0)
    assert dnd.get_state().target_time == "18:30"
    assert len(answers.errors) == 1
    assert answers.prompts[0]["initialvalue"] == "15:00"  # próxima hora en punto
    assert answers.prompts[1]["initialvalue"] == "25:00"  # se conserva lo escrito


@pytest.mark.parametrize("mode, answers", [(M.TIMED_CUSTOM, {"integers": [None]}),
                                           (M.UNTIL_TIME, {"strings": [None]})])
def test_cancel_changes_nothing(monkeypatch, dnd, mode, answers):
    Answers(monkeypatch, **answers)
    assert not ask_and_enable(None, dnd, mode, clock=lambda: T0)
    assert dnd.get_state() is None


def test_activation_time_is_taken_after_the_dialog(monkeypatch, dnd):
    times = iter([T0 + 30])  # el usuario tardó 30 s en contestar
    Answers(monkeypatch, integers=[10])
    ask_and_enable(None, dnd, M.TIMED_CUSTOM, clock=lambda: next(times))
    assert dnd.get_state().enabled_at == T0 + 30


def test_modes_without_input(dnd):
    assert ask_and_enable(None, dnd, M.TIMED_15, clock=lambda: T0)
    assert dnd.get_state().mode is M.TIMED_15
