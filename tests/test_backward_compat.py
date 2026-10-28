"""Compatibilidad con la versión anterior (tarea 22).

`OLD_CONFIG` es el config.json de la rama main, antes de las mejoras. Los tests originales
(test_controller.py y test_ui_improvements.py) siguen sin cambios: solo se han añadido tests.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import (AnimationSettings, Config, HotkeySettings, StatisticsSettings, UISettings,
                    load_config_or_recover, read_config, save_config)
from config_gui import config_from_form, form_from_config
from dnd_manager import DoNotDisturbManager
from statistics_manager import StatisticsManager

OLD_CONFIG = """{
  "wait_seconds": 1,
  "debounce_seconds": 1,
  "button_timeout_seconds": 60,
  "poll_seconds": 1,
  "video_apps": ["chrome", "msedge", "firefox"],
  "spotify_app": "spotify",
  "button_text": "▶ Reanudar Spotify"
}
"""


def old_config(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(OLD_CONFIG, encoding="utf-8")
    return path


def test_old_config_keeps_its_values_and_gets_new_defaults(tmp_path):
    path = old_config(tmp_path)
    cfg, notice = load_config_or_recover(path)
    assert notice is None
    assert (cfg.wait_seconds, cfg.debounce_seconds, cfg.button_timeout_seconds,
            cfg.poll_seconds) == (1.0, 1.0, 60.0, 1.0)
    assert cfg.video_apps == ("chrome", "msedge", "firefox")
    assert (cfg.spotify_app, cfg.button_text) == ("spotify", "▶ Reanudar Spotify")
    assert cfg.ui == UISettings() and cfg.ui.animation == AnimationSettings()
    assert cfg.statistics == StatisticsSettings()
    assert cfg.hotkeys == HotkeySettings()
    assert (cfg.system_tray, cfg.show_notifications, cfg.log_level) == (True, True, "INFO")


def test_old_config_is_not_touched_on_startup(tmp_path):
    path = old_config(tmp_path)
    before = path.stat().st_mtime_ns
    load_config_or_recover(path)
    assert read_config(path) == load_config_or_recover(path)[0]
    assert path.read_text(encoding="utf-8") == OLD_CONFIG
    assert path.stat().st_mtime_ns == before
    assert not (tmp_path / "config.json.bak").exists()


def test_saving_migrates_to_the_new_format(tmp_path):
    """Al pulsar Guardar en la ventana, config.json gana las secciones nuevas sin perder nada."""
    path = old_config(tmp_path)
    cfg, _ = load_config_or_recover(path)
    saved, errors = config_from_form(form_from_config(cfg))
    assert errors == {} and saved == cfg
    save_config(saved, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    old = json.loads(OLD_CONFIG)
    assert {k: data[k] for k in old} == old
    assert {"ui", "statistics", "system_tray", "show_notifications", "log_level",
            "hotkeys"} <= set(data)
    assert read_config(path) == cfg


def test_first_run_after_update_without_new_files(tmp_path):
    """Sin dnd_state.json, events.json ni stats.db: No molestar apagado y estadísticas vacías."""
    dnd = DoNotDisturbManager(tmp_path / "dnd_state.json")
    assert dnd.get_state() is None
    stats = StatisticsManager(tmp_path / "events.json", tmp_path / "stats.db")
    summary = stats.get_summary(30)
    assert summary.total_button_shows == 0
    assert summary.most_used_video_app is None
    assert not (tmp_path / "dnd_state.json").exists()  # no se crea nada hasta que haga falta


def test_old_defaults_in_code_are_unchanged():
    """Quien no tenga config.json se encuentra lo mismo que antes."""
    cfg = Config()
    assert (cfg.wait_seconds, cfg.debounce_seconds, cfg.button_timeout_seconds,
            cfg.poll_seconds) == (5.0, 1.0, 60.0, 1.0)
    assert (cfg.video_apps, cfg.spotify_app, cfg.button_text) == (
        ("chrome", "msedge", "firefox"), "spotify", "▶ Reanudar Spotify")
