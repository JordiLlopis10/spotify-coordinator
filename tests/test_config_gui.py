import errno
import json
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import given
from strategies import configs

import config_gui
from config import Config, load_config, save_config
from config_gui import (ANIMATION_LABELS, POSITION_LABELS, ConfigGUI, config_from_form,
                        describe_write_error, form_from_config)
from statistics_manager import Event, EventType, StatisticsManager


# ---- puro -------------------------------------------------------------------------
@given(configs.filter(lambda c: c.button_text.strip()
                      and len(set(c.video_apps)) == len(c.video_apps)))
def test_form_round_trip(cfg):
    assert config_from_form(form_from_config(cfg)) == (cfg, {})


def test_defaults_round_trip():
    assert config_from_form(form_from_config(Config())) == (Config(), {})


def form(**changes):
    data = form_from_config(Config())
    data.update(changes)
    return data


@pytest.mark.parametrize("key, value", [
    ("wait_seconds", "abc"), ("wait_seconds", "0"), ("wait_seconds", "-1"),
    ("debounce_seconds", "inf"), ("poll_seconds", "nan"), ("button_timeout_seconds", ""),
    ("animation_duration_ms", "99"), ("animation_duration_ms", "2001"),
    ("animation_duration_ms", "300.5"), ("retention_days", "0"), ("retention_days", "x"),
    ("button_position", "middle"), ("animation_type", "spin"), ("log_level", "TRACE"),
    ("video_apps", []), ("video_apps", ["  "]), ("spotify_app", " "), ("button_text", "  "),
    ("video_apps", ["chrome", "fake\nINFO línea falsa"]), ("spotify_app", "spo\ttify"),
    ("button_text", "Reanudar\nSpotify"), ("button_text", "x" * 61),
    ("hotkey_config", "s"), ("hotkey_dnd", "ctrl+alt+s"), ("hotkey_dnd", "ctrl+alt+ñ"),
    ("hotkey_dnd_mode", "timed_custom"),
])
def test_invalid_field_is_reported(key, value):
    cfg, errors = config_from_form(form(**{key: value}))
    assert cfg is None
    assert list(errors) == [key]


def test_lenient_parsing():
    cfg, errors = config_from_form(form(wait_seconds="1,5", animation_duration_ms=" 400 ",
                                        video_apps=["Chrome ", "chrome", "", "MSEdge"],
                                        spotify_app=" Spotify "))
    assert errors == {}
    assert cfg.wait_seconds == 1.5
    assert cfg.ui.animation.duration_ms == 400
    assert cfg.video_apps == ("chrome", "msedge")
    assert cfg.spotify_app == "spotify"


def test_write_error_messages(tmp_path):
    path = tmp_path / "config.json"
    assert "permiso" in describe_write_error(PermissionError("denied"), path)
    assert "disco está lleno" in describe_write_error(OSError(errno.ENOSPC, "full"), path)
    assert "No se pudo guardar config.json" in describe_write_error(OSError("raro"), path)


# ---- ventana ----------------------------------------------------------------------
@pytest.fixture(scope="module")
def root():
    r = tk.Tk()
    r.withdraw()
    yield r
    r.destroy()


class Dialogs:
    """Sustituye messagebox/filedialog: registra las llamadas y responde lo preparado."""

    def __init__(self, monkeypatch):
        self.calls = []
        self.answers = {"askyesno": True, "askretrycancel": False}
        self.save_paths = []
        for name in ("showinfo", "showerror", "askyesno", "askretrycancel"):
            monkeypatch.setattr(config_gui.messagebox, name, self._record(name))
        monkeypatch.setattr(config_gui.filedialog, "asksaveasfilename",
                            lambda **kw: self.save_paths.pop(0) if self.save_paths else "")
        self.opened = []
        monkeypatch.setattr(config_gui.webbrowser, "open", self.opened.append)

    def _record(self, name):
        def fn(title, message, **kw):
            self.calls.append((name, title, message))
            return self.answers.get(name)
        return fn

    def names(self):
        return [c[0] for c in self.calls]


@pytest.fixture
def dialogs(monkeypatch):
    return Dialogs(monkeypatch)


@pytest.fixture
def env(root, tmp_path, dialogs):
    path = tmp_path / "config.json"
    save_config(Config.from_dict({"wait_seconds": 1, "video_apps": ["chrome", "firefox"]}), path)
    applied, closed = [], []
    stats = StatisticsManager(tmp_path / "events.json", tmp_path / "stats.db")
    gui = ConfigGUI(root, path, on_apply=applied.append, stats=stats,
                    on_close=lambda: closed.append(True))
    gui.show()
    gui.window.withdraw()  # no hace falta verla
    yield gui, path, applied, closed
    gui.close()


def set_var(gui, key, value):
    gui._vars[key].set(value)


def test_loads_current_config(env):
    gui, path, *_ = env
    form = gui.read_form()
    assert form["wait_seconds"] == "1"
    assert form["video_apps"] == ["chrome", "firefox"]
    assert form["animation_type"] == "fade_slide"
    assert gui._vars["animation_type"].get() == ANIMATION_LABELS["fade_slide"]  # se ve traducido
    assert gui._vars["button_position"].get() == POSITION_LABELS["bottom_left"]


def test_has_six_tabs(env):
    gui, *_ = env
    assert gui._notebook.index("end") == 6


def test_live_validation_shows_error_next_to_field(env):
    gui, *_ = env
    set_var(gui, "wait_seconds", "abc")
    label = gui._error_labels["wait_seconds"][0]
    assert label.cget("text") == "Escribe un número (p. ej. 1.5)"
    assert gui._widgets["wait_seconds"][0].instate(["invalid"])
    set_var(gui, "wait_seconds", "2")
    assert label.cget("text") == ""
    assert not gui._widgets["wait_seconds"][0].instate(["invalid"])


def test_duration_shared_between_tabs(env):
    gui, *_ = env
    set_var(gui, "animation_duration_ms", "50")
    assert len(gui._error_labels["animation_duration_ms"]) == 2
    assert all(lbl.cget("text") for lbl in gui._error_labels["animation_duration_ms"])


def test_save_with_invalid_values_does_not_write(env, dialogs):
    gui, path, applied, closed = env
    before = path.read_text(encoding="utf-8")
    set_var(gui, "retention_days", "0")
    assert not gui.save_and_apply()
    assert dialogs.names() == ["showerror"]
    assert "Conservar eventos" in dialogs.calls[0][2]
    assert gui._notebook.index("current") == 5  # pestaña del primer error
    assert path.read_text(encoding="utf-8") == before
    assert applied == [] and closed == []


def test_save_writes_applies_and_closes(env, dialogs):
    gui, path, applied, closed = env
    set_var(gui, "wait_seconds", "2,5")
    set_var(gui, "button_position", POSITION_LABELS["top_right"])
    assert gui.save_and_apply()
    saved = load_config(path)
    assert saved.wait_seconds == 2.5
    assert saved.ui.button_position == "top_right"
    assert applied == [saved]
    assert closed == [True]
    assert gui.window is None
    assert dialogs.names() == ["showinfo"]
    assert not path.with_name("config.json.tmp").exists()


def test_apply_keeps_window_open_and_previews_animation_changes(env, monkeypatch):
    gui, path, applied, closed = env
    previews = []
    monkeypatch.setattr(gui, "preview_animation", lambda: previews.append(True))
    set_var(gui, "debounce_seconds", "3")
    assert gui.apply_without_closing()
    assert previews == []  # sin cambios de animación
    set_var(gui, "animation_type", ANIMATION_LABELS["fade"])
    assert gui.apply_without_closing()
    assert previews == [True]
    assert load_config(path).ui.animation.type == "fade"
    assert len(applied) == 2 and closed == []
    assert gui.window is not None


def test_write_failure_shows_reason(env, dialogs, monkeypatch):
    gui, path, applied, closed = env

    def denied(cfg, p):
        raise PermissionError("acceso denegado")

    monkeypatch.setattr(config_gui, "save_config", denied)
    assert not gui.save_and_apply()
    assert dialogs.calls[-1][0] == "showerror"
    assert "permiso" in dialogs.calls[-1][2]
    assert applied == [] and gui.window is not None


def test_restore_defaults_and_cancel(env):
    gui, path, applied, closed = env
    before = path.read_text(encoding="utf-8")
    gui.restore_defaults()
    assert gui.read_form() == form_from_config(Config())
    gui.close()
    assert closed == [True]
    assert path.read_text(encoding="utf-8") == before


def test_add_and_remove_apps(env):
    gui, *_ = env
    gui._apps.selection_set(0, "end")
    gui._apps.delete(0, "end")
    gui._on_change()
    assert gui._error_labels["video_apps"][0].cget("text") == "Añade al menos una app de vídeo"
    gui._apps.insert("end", "msedge")
    gui._on_change()
    assert gui._error_labels["video_apps"][0].cget("text") == ""


def test_preview_button_disabled_without_animation(env):
    gui, *_ = env
    assert gui._preview_button.instate(["!disabled"])
    set_var(gui, "animation_type", ANIMATION_LABELS["none"])
    assert gui._preview_button.instate(["disabled"])
    set_var(gui, "animation_type", ANIMATION_LABELS["slide"])
    set_var(gui, "animation_enabled", False)
    assert gui._preview_button.instate(["disabled"])


def test_preview_runs_and_cleans_up(env, root):
    gui, *_ = env
    set_var(gui, "animation_duration_ms", "100")
    gui.preview_animation()
    assert gui.previewing
    deadline = time.monotonic() + 5
    while gui.previewing and time.monotonic() < deadline:
        root.update()
        time.sleep(0.01)
    assert not gui.previewing


def test_close_during_preview(env, root):
    gui, *_ = env
    gui.preview_animation()
    root.update()
    gui.close()
    assert not gui.previewing
    root.update()


def test_stats_summary_and_exports(env, dialogs, tmp_path):
    gui, *_ = env
    gui._stats.log_event(EventType.BUTTON_SHOWN, {"video_app": "chrome"})
    gui._stats_summary()
    assert "Botones mostrados: 1" in dialogs.calls[-1][2]

    dialogs.save_paths = [str(tmp_path / "s.csv")]
    gui._stats_export_csv()
    assert (tmp_path / "s.csv").exists()

    dialogs.save_paths = [str(tmp_path / "d.html")]
    gui._stats_dashboard()
    assert (tmp_path / "d.html").exists()
    assert dialogs.opened == [(tmp_path / "d.html").resolve().as_uri()]


def test_export_failure_offers_retry(env, dialogs, tmp_path):
    gui, *_ = env
    dialogs.answers["askretrycancel"] = True
    dialogs.save_paths = [str(tmp_path / "no_existe" / "s.csv"), str(tmp_path / "ok.csv")]
    gui._stats_export_csv()
    assert "askretrycancel" in dialogs.names()
    assert (tmp_path / "ok.csv").exists()


def test_clear_old_events_uses_form_retention(env, dialogs):
    gui, *_ = env
    stats = gui._stats
    stats._queue.put(Event(time.time() - 40 * 86400, EventType.BUTTON_SHOWN))
    set_var(gui, "retention_days", "30")
    gui._stats_clear()
    assert "30 días" in dialogs.calls[0][2]
    assert dialogs.calls[-1][2] == "Eventos borrados: 1"


def test_stats_buttons_disabled_without_manager(root, tmp_path, dialogs):
    gui = ConfigGUI(root, tmp_path / "config.json")
    gui.show()
    gui.window.withdraw()
    try:
        tab = gui._notebook.nametowidget(gui._notebook.tabs()[5])
        buttons = [w for frame in tab.winfo_children() if isinstance(frame, ttk.Frame)
                   for w in frame.winfo_children()]
        assert buttons and all(b.instate(["disabled"]) for b in buttons)
        assert gui.read_form() == form_from_config(Config())  # sin config.json: por defecto
    finally:
        gui.close()


def test_saved_file_is_readable_json(env):
    gui, path, *_ = env
    assert gui.save_and_apply()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["ui"]["animation"]["type"] == "fade_slide"


def test_hotkeys_are_normalized():
    cfg, errors = config_from_form(form(hotkey_config=" Alt+Ctrl+K ", hotkey_dnd="ctrl+shift+d",
                                        hotkey_dnd_mode="timed_30"))
    assert errors == {}
    assert (cfg.hotkeys.config, cfg.hotkeys.dnd, cfg.hotkeys.dnd_mode) == \
        ("ctrl+alt+k", "ctrl+shift+d", "timed_30")
    cfg, _ = config_from_form(form(hotkey_config="", hotkey_dnd=""))
    assert (cfg.hotkeys.config, cfg.hotkeys.dnd) == ("", "")
