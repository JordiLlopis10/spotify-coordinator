"""Ventana de configuración nueva (settings_window.py + settings.html).

La API que llama la página se prueba sin ventana; la ventana real se abre en un proceso
aparte (marca `e2e`) para comprobar que carga, que no se abren dos y que se cierra limpia.
"""
import ctypes
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest

import settings_window as sw
from config import Config, UISettings, read_config, save_config
from config_gui import form_from_config
from statistics_manager import EventType, StatisticsManager


@pytest.fixture
def api(tmp_path):
    save_config(Config(wait_seconds=2.0), tmp_path / "config.json")
    return sw.SettingsApi(tmp_path / "config.json", tmp_path / "events.json",
                          tmp_path / "stats.db", tmp_path / "estadisticas.html")


def test_available():
    assert sw.available()


def test_load(api):
    data = api.load()
    assert data["form"] == form_from_config(Config(wait_seconds=2.0))
    assert data["defaults"] == form_from_config(Config())
    assert ("fade", "Fundido") in [tuple(o) for o in data["options"]["animation_type"]]
    assert {o[0] for o in data["options"]["theme"]} == {"dark", "light"}
    assert data["hotkeys"] == {"hotkey_config": "Ctrl+Alt+S", "hotkey_dnd": ""}
    assert data["limits"]["duration_ms"] == [100, 2000]


def test_validate_and_save(api, tmp_path):
    form = api.load()["form"]
    assert api.validate(form) == {}
    bad = {**form, "wait_seconds": "abc", "button_text": "a\nb"}
    assert set(api.validate(bad)) == {"wait_seconds", "button_text"}
    result = api.save(bad)
    assert not result["ok"] and set(result["errors"]) == {"wait_seconds", "button_text"}
    assert read_config(tmp_path / "config.json").wait_seconds == 2.0  # no se tocó
    good = {**form, "wait_seconds": "3,5", "theme": "light", "video_apps": ["Chrome", "vlc"]}
    result = api.save(good)
    assert result["ok"]
    saved = read_config(tmp_path / "config.json")
    assert (saved.wait_seconds, saved.ui.theme, saved.video_apps) == (3.5, "light", ("chrome", "vlc"))
    assert result["form"]["wait_seconds"] == "3.5"  # normalizado para la página


def test_save_error_is_explained(tmp_path):
    api = sw.SettingsApi(tmp_path / "no_existe" / "config.json")
    result = api.save(form_from_config(Config()))
    assert not result["ok"] and result["errors"] == {} and result["message"]


def test_describe_hotkey(api):
    assert api.describe_hotkey("alt+ctrl+s") == {"ok": True, "value": "ctrl+alt+s", "text": "Ctrl+Alt+S"}
    assert api.describe_hotkey("") == {"ok": True, "value": "", "text": ""}
    assert api.describe_hotkey("s")["ok"] is False


def test_statistics_actions(api, tmp_path, monkeypatch):
    stats = StatisticsManager(tmp_path / "events.json", tmp_path / "stats.db")
    stats.log_event(EventType.BUTTON_SHOWN, {"video_app": "chrome"})
    stats.log_event(EventType.BUTTON_ACCEPTED, {"decision_time": 2.0})
    stats.flush()
    summary = api.summary()
    assert summary["ok"] and summary["summary"]["total_button_shows"] == 1

    opened = []
    monkeypatch.setattr(sw.webbrowser, "open", opened.append)
    assert api.open_dashboard() == {"ok": True}
    assert opened == [(tmp_path / "estadisticas.html").resolve().as_uri()]

    class Window:
        def __init__(self, answer):
            self.answer = answer

        def create_file_dialog(self, *args, **kwargs):
            return self.answer

    api._window = Window(None)
    assert api.export_csv() == {"ok": False, "cancelled": True}
    api._window = Window((str(tmp_path / "datos.csv"),))
    assert api.export_csv() == {"ok": True, "name": "datos.csv"}
    assert (tmp_path / "datos.csv").read_text(encoding="utf-8").startswith("date,")

    assert api.clear_old_events("0")["ok"] is False
    assert api.clear_old_events("x")["ok"] is False
    assert api.clear_old_events(90) == {"ok": True, "removed": 0}


def test_page_gets_the_configured_theme():
    assert 'data-theme="light"' in sw.page_html("light")
    assert 'data-theme="dark"' in sw.page_html("dark")


def test_one_window_per_config_file(tmp_path):
    assert sw._mutex_name(tmp_path / "a.json") != sw._mutex_name(tmp_path / "b.json")
    assert sw._mutex_name(tmp_path / "a.json") == sw._mutex_name(tmp_path / "A.JSON")


# ---- la ventana de verdad, en otro proceso -------------------------------------------------


def process_tree(pid):
    """El proceso y sus hijos: el python.exe de un venv es un lanzador que arranca el real."""
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          f"(Get-CimInstance Win32_Process -Filter 'ParentProcessId={pid}').ProcessId"],
                         capture_output=True, text=True).stdout
    return {pid, *(int(x) for x in out.split())}


@pytest.mark.e2e
def test_real_window_opens_once_and_closes(tmp_path):
    save_config(Config(ui=UISettings(theme="light")), tmp_path / "config.json")
    cmd = [sys.executable, str(ROOT / "settings_window.py"), "--config", str(tmp_path / "config.json"),
           "--events", str(tmp_path / "events.json"), "--db", str(tmp_path / "stats.db"),
           "--dashboard", str(tmp_path / "estadisticas.html")]
    env = {**os.environ, "PYTHONUTF8": "1"}  # el log del hijo, en UTF-8
    first = subprocess.Popen(cmd, stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env)
    try:
        deadline = time.monotonic() + 20
        while not sw.find_windows(process_tree(first.pid)):
            assert first.poll() is None, first.stderr.read()
            assert time.monotonic() < deadline, "la ventana no apareció"
            time.sleep(0.1)
        pids = process_tree(first.pid)
        (hwnd,) = sw.find_windows(pids)
        assert ctypes.windll.user32.IsWindowVisible(hwnd)
        second = subprocess.run(cmd, capture_output=True, timeout=20, env=env)  # ya abierta: se va
        assert second.returncode == 0
        assert first.poll() is None and sw.find_windows(pids) == [hwnd]
        time.sleep(2)  # que la página termine de cargar y llame a Python
        ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        assert first.wait(15) == 0
    finally:
        if first.poll() is None:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(first.pid)], capture_output=True)
    log = first.stderr.read()
    assert "Página cargada" in log  # el JavaScript de la página llegó a llamar a Python
    assert "Traceback" not in log


# ---- v2.0 -----------------------------------------------------------------------------------
import distraction_blocker  # noqa: E402
from config import BlockingSettings, StudySettings  # noqa: E402
from statistics_manager import EventType as E  # noqa: E402


@pytest.fixture
def api2(tmp_path):
    cfg = Config(study=StudySettings(enabled=True, subjects=(("IA", ("RAG",)),)),
                 blocking=BlockingSettings(enabled=True, apps=("discord.exe",)))
    save_config(cfg, tmp_path / "config.json")
    return sw.SettingsApi(tmp_path / "config.json", tmp_path / "events.json", tmp_path / "stats.db",
                          tmp_path / "estadisticas.html", tmp_path / "study_state.json",
                          tmp_path / "req.json", tmp_path / "res.json")


def test_load_has_v2_fields_and_limits(api2):
    data = api2.load()
    assert data["form"]["subjects"] == [{"name": "IA", "topics": ["RAG"]}]
    assert data["form"]["blocked_apps"] == ["discord.exe"]
    assert data["limits"]["eye_minutes"] == [5, 60]


def test_detect_now(api2, monkeypatch):
    import platforms

    windows = [("chrome.exe", "Clase 3 – Campus Studium - Google Chrome")]
    monkeypatch.setattr(platforms, "window_titles", lambda exes: [w for w in windows if w[0] in exes])
    assert api2.detect_now([]) == {"platform": None}
    assert api2.detect_now(["Studium"]) == {"platform": "Studium"}      # palabra del formulario
    windows.append(("ms-teams.exe", "Reunión | Microsoft Teams"))
    assert api2.detect_now(None) == {"platform": "Microsoft Teams"}


def test_achievements(api2, tmp_path):
    stats = StatisticsManager(tmp_path / "events.json", tmp_path / "stats.db")
    now = time.time()
    stats.log_event(E.STUDY_ENDED, {"subject": "IA", "minutes": 50.0, "started_at": now - 3000,
                                    "ended_at": now, "focus_score": 100.0})
    stats.flush()
    data = api2.achievements()
    by_id = {a["id"]: a for a in data["items"]}
    assert by_id["first_session"]["unlocked_at"] and by_id["hours_10"]["unlocked_at"] is None
    assert (data["streak"], data["sessions"]) == (1, 1) and data["hours"] == pytest.approx(0.8, abs=0.05)


def test_permission_task(api2, monkeypatch):
    state = {"installed": False}
    monkeypatch.setattr(distraction_blocker, "task_installed", lambda: state["installed"])
    assert api2.task_status() == {"installed": False}

    def change(install):
        state["installed"] = install  # el usuario acepta el aviso de Windows
        return True
    monkeypatch.setattr(distraction_blocker, "change_task", change)
    assert api2.change_task(True) == {"ok": True, "installed": True}
    monkeypatch.setattr(distraction_blocker, "change_task", lambda install: False)
    assert api2.change_task(False)["ok"] is False


class Dialog:
    def __init__(self, answer):
        self.answer = answer

    def create_file_dialog(self, *args, **kwargs):
        return self.answer


def test_pick_exe(api2):
    api2._window = Dialog((r"C:\Juegos\Steam.exe",))
    assert api2.pick_exe() == {"ok": True, "name": "steam.exe", "message": ""}
    api2._window = Dialog(None)
    assert api2.pick_exe()["cancelled"]


def test_export_study_csv_and_profiles(api2, tmp_path):
    api2._window = Dialog(str(tmp_path / "sesiones.csv"))
    assert api2.export_study_csv() == {"ok": True, "name": "sesiones.csv"}
    api2._window = Dialog(str(tmp_path / "perfil.json"))
    assert api2.export_profile() == {"ok": True, "name": "perfil.json"}
    api2._window = Dialog((str(tmp_path / "perfil.json"),))
    imported = api2.import_profile()
    assert imported["ok"] and imported["form"]["subjects"] == [{"name": "IA", "topics": ["RAG"]}]
    (tmp_path / "malo.json").write_text("[1, 2]", encoding="utf-8")
    api2._window = Dialog((str(tmp_path / "malo.json"),))
    assert api2.import_profile()["ok"] is False
    (tmp_path / "roto.json").write_text("{", encoding="utf-8")
    api2._window = Dialog((str(tmp_path / "roto.json"),))
    assert "No es un perfil" in api2.import_profile()["message"]


def test_delete_study_data_keeps_spotify(api2, tmp_path, monkeypatch):
    monkeypatch.setattr(distraction_blocker, "task_installed", lambda: False)
    stats = StatisticsManager(tmp_path / "events.json", tmp_path / "stats.db")
    stats.log_event(E.BUTTON_SHOWN, {"video_app": "chrome"})
    stats.log_event(E.STUDY_STARTED, {"subject": "IA"})
    stats.log_event(E.DISTRACTION_BLOCKED, {"kind": "app", "target": "discord.exe"})
    stats.flush()
    (tmp_path / "study_state.json").write_text("{}", encoding="utf-8")
    assert api2.delete_study_data() == {"ok": True, "removed": 2}
    assert [e.event_type for e in stats.read_events()] == [E.BUTTON_SHOWN]
    assert not (tmp_path / "study_state.json").exists()
