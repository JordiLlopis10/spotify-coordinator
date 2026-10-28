import json
import logging
import sys
from dataclasses import fields
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import given
from hypothesis import strategies as st
from strategies import configs

from hotkeys import normalize_hotkey

from config import (ANIMATION_TYPES, BUTTON_POSITIONS, HOTKEY_DND_MODES, LOG_LEVELS,
                    MAX_DURATION_MS, HotkeySettings, read_config,
                    MIN_DURATION_MS, AnimationSettings, Config, StatisticsSettings, UISettings,
                    load_config)

ROOT = Path(__file__).resolve().parent.parent

# ---- estrategias ----------------------------------------------------------
json_values = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats() | st.text(max_size=10),
    lambda children: st.lists(children, max_size=3)
    | st.dictionaries(st.text(max_size=10), children, max_size=3),
    max_leaves=10,
)


def section(cls, extra=st.nothing()):
    """Diccionarios con claves de `cls` (y alguna desconocida) y valores JSON cualesquiera."""
    keys = st.sampled_from([f.name for f in fields(cls)] + ["desconocida"])
    return st.dictionaries(keys, json_values | extra, max_size=6)


raw_configs = section(Config, section(UISettings, section(AnimationSettings))
                      | section(HotkeySettings)
                      | section(StatisticsSettings))


def assert_valid(cfg: Config) -> None:
    for value in (cfg.wait_seconds, cfg.debounce_seconds, cfg.button_timeout_seconds,
                  cfg.poll_seconds):
        assert isinstance(value, float) and 0 < value < float("inf")
    assert isinstance(cfg.video_apps, tuple) and cfg.video_apps
    assert all(isinstance(a, str) and a.strip() for a in cfg.video_apps)
    assert isinstance(cfg.spotify_app, str) and cfg.spotify_app
    assert isinstance(cfg.button_text, str)
    assert cfg.ui.button_position in BUTTON_POSITIONS
    assert cfg.ui.animation.type in ANIMATION_TYPES
    assert type(cfg.ui.animation.duration_ms) is int
    assert MIN_DURATION_MS <= cfg.ui.animation.duration_ms <= MAX_DURATION_MS
    assert type(cfg.statistics.retention_days) is int and cfg.statistics.retention_days >= 1
    for flag in (cfg.ui.animation.enabled, cfg.statistics.enabled, cfg.statistics.auto_cleanup,
                 cfg.system_tray, cfg.show_notifications):
        assert type(flag) is bool
    assert cfg.log_level in LOG_LEVELS
    for combo in (cfg.hotkeys.config, cfg.hotkeys.dnd):
        assert combo == "" or normalize_hotkey(combo) == combo
    assert not cfg.hotkeys.dnd or cfg.hotkeys.dnd != cfg.hotkeys.config
    assert cfg.hotkeys.dnd_mode in HOTKEY_DND_MODES


# ---- Property 1: round-trip ----------------------------------------------
@given(configs)
def test_config_round_trip(cfg):
    text = json.dumps(cfg.to_dict(), ensure_ascii=False)
    assert Config.from_dict(json.loads(text)) == cfg


# ---- Property 6: validación ----------------------------------------------
@given(raw_configs)
def test_from_dict_always_returns_valid_config(raw):
    assert_valid(Config.from_dict(raw))


@given(json_values)
def test_from_dict_accepts_any_json(raw):
    assert_valid(Config.from_dict(raw))


# ---- compatibilidad y casos concretos --------------------------------------
def test_defaults_are_valid():
    assert_valid(Config())


def test_old_config_without_new_fields(tmp_path):
    old = {"wait_seconds": 1, "debounce_seconds": 1, "button_timeout_seconds": 60,
           "poll_seconds": 1, "video_apps": ["Chrome", "msedge"], "spotify_app": "Spotify",
           "button_text": "▶ Reanudar Spotify"}
    path = tmp_path / "config.json"
    path.write_text(json.dumps(old), encoding="utf-8")
    cfg = load_config(path)
    assert cfg.wait_seconds == 1.0
    assert cfg.video_apps == ("chrome", "msedge")
    assert cfg.spotify_app == "spotify"
    assert cfg.ui == UISettings()
    assert cfg.statistics == StatisticsSettings()
    assert (cfg.system_tray, cfg.show_notifications, cfg.log_level) == (True, True, "INFO")


def test_project_config_json_loads_cleanly(caplog):
    with caplog.at_level(logging.WARNING, logger="config"):
        cfg = load_config(ROOT / "config.json")
    assert caplog.records == []
    assert_valid(cfg)


def test_nested_sections_parsed():
    cfg = Config.from_dict({
        "ui": {"button_position": "TOP_RIGHT",
               "animation": {"type": "Fade", "duration_ms": 500.0, "enabled": False}},
        "statistics": {"enabled": False, "retention_days": 30, "auto_cleanup": False},
        "system_tray": False,
        "show_notifications": False,
        "log_level": "debug",
    })
    assert cfg.ui == UISettings("top_right", AnimationSettings("fade", 500, False))
    assert cfg.statistics == StatisticsSettings(False, 30, False)
    assert (cfg.system_tray, cfg.show_notifications, cfg.log_level) == (False, False, "DEBUG")


def test_invalid_values_fall_back_one_by_one(caplog):
    cfg = Config.from_dict({
        "wait_seconds": True,
        "debounce_seconds": "inf",
        "ui": {"button_position": "middle", "animation": {"duration_ms": 50, "type": "fade"}},
        "statistics": {"retention_days": 0, "enabled": "yes"},
        "log_level": "VERBOSE",
    })
    assert cfg.wait_seconds == Config.wait_seconds
    assert cfg.debounce_seconds == Config.debounce_seconds
    assert cfg.ui.button_position == "bottom_left"
    assert cfg.ui.animation == AnimationSettings(type="fade")  # el resto, por defecto
    assert cfg.statistics == StatisticsSettings()
    assert cfg.log_level == "INFO"
    assert len([r for r in caplog.records if r.levelno == logging.ERROR]) == 7


def test_section_that_is_not_an_object():
    cfg = Config.from_dict({"ui": "bottom_right", "statistics": [1, 2]})
    assert cfg.ui == UISettings()
    assert cfg.statistics == StatisticsSettings()


def test_empty_or_blank_video_apps_rejected():
    # una entrada vacía no reconoce ninguna app: es un error de configuración
    assert Config.from_dict({"video_apps": []}).video_apps == Config.video_apps
    assert Config.from_dict({"video_apps": ["chrome", " "]}).video_apps == Config.video_apps
    assert Config.from_dict({"spotify_app": "  "}).spotify_app == "spotify"


@pytest.mark.parametrize("raw, field", [
    ({"video_apps": ["chrome", "evil\nINFO main: línea falsa"]}, "video_apps"),
    ({"video_apps": ["x" * 257]}, "video_apps"),
    ({"video_apps": ["chrome", 3]}, "video_apps"),
    ({"spotify_app": "spo\ttify"}, "spotify_app"),
    ({"spotify_app": ["spotify"]}, "spotify_app"),
    ({"button_text": "Reanudar\nSpotify"}, "button_text"),
    ({"button_text": "x" * 61}, "button_text"),
    ({"button_text": ""}, "button_text"),
])
def test_unsafe_texts_fall_back_to_defaults(raw, field):
    assert getattr(Config.from_dict(raw), field) == getattr(Config(), field)


def test_app_ids_are_normalised_and_deduplicated():
    cfg = Config.from_dict({"video_apps": [" Chrome ", "chrome", "MSEdge"], "spotify_app": "Spotify"})
    assert cfg.video_apps == ("chrome", "msedge")
    assert cfg.spotify_app == "spotify"
    assert Config.from_dict({"button_text": "▶ Música 🎵"}).button_text == "▶ Música 🎵"


def test_unknown_keys_warned(caplog):
    with caplog.at_level(logging.WARNING, logger="config"):
        Config.from_dict({"foo": 1, "ui": {"animation": {"bar": 2}}})
    messages = [r.getMessage() for r in caplog.records]
    assert "Clave desconocida en config.json: foo" in messages
    assert "Clave desconocida en config.json: ui.animation.bar" in messages


def test_top_level_not_an_object(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    assert load_config(path) == Config()


def test_missing_or_broken_file(tmp_path):
    assert load_config(tmp_path / "no_existe.json") == Config()
    broken = tmp_path / "config.json"
    broken.write_text("{ esto no es json", encoding="utf-8")
    assert load_config(broken) == Config()


def test_to_dict_is_plain_json():
    data = Config().to_dict()
    assert data["video_apps"] == ["chrome", "msedge", "firefox"]
    assert data["ui"]["animation"]["duration_ms"] == 300
    json.dumps(data)


def test_save_config_round_trip(tmp_path):
    from config import save_config

    cfg = Config.from_dict({"wait_seconds": 2, "ui": {"button_position": "top_right"}})
    path = tmp_path / "config.json"
    save_config(cfg, path)
    assert load_config(path) == cfg
    assert "▶" in path.read_text(encoding="utf-8")  # ensure_ascii=False: legible a mano


def test_hotkeys_section():
    cfg = Config.from_dict({"hotkeys": {"config": "Alt + Ctrl + K", "dnd": "ctrl+alt+d",
                                        "dnd_mode": "TIMED_30"}})
    assert cfg.hotkeys == HotkeySettings("ctrl+alt+k", "ctrl+alt+d", "timed_30")
    assert Config().hotkeys == HotkeySettings("ctrl+alt+s", "", "session")


def test_invalid_hotkeys_fall_back(caplog):
    cfg = Config.from_dict({"hotkeys": {"config": "s", "dnd": 5, "dnd_mode": "timed_custom"}})
    assert cfg.hotkeys == HotkeySettings()
    assert len([r for r in caplog.records if r.levelname == "ERROR"]) == 3


def test_dnd_hotkey_cannot_repeat_config_hotkey():
    cfg = Config.from_dict({"hotkeys": {"dnd": "ctrl+alt+s"}})  # el de config por defecto
    assert cfg.hotkeys.dnd == ""
    cfg = Config.from_dict({"hotkeys": {"config": "", "dnd": "ctrl+alt+s"}})
    assert cfg.hotkeys == HotkeySettings("", "ctrl+alt+s", "session")


def test_read_config_distinguishes_broken_file(tmp_path):
    path = tmp_path / "config.json"
    assert read_config(path) is None
    path.write_text("{ a medio editar", encoding="utf-8")
    assert read_config(path) is None
    assert load_config(path) == Config()
    path.write_text('{"wait_seconds": 3}', encoding="utf-8")
    assert read_config(path).wait_seconds == 3.0


# ---- recuperación de un config.json dañado (tarea 16.2) ---------------------------------
from config import load_config_or_recover  # noqa: E402


def test_recover_broken_json(tmp_path):
    path = tmp_path / "config.json"
    broken = '{\n  "wait_seconds": 1,\n  "video_apps": ["chrome",]\n}'
    path.write_text(broken, encoding="utf-8")
    cfg, notice = load_config_or_recover(path)
    assert cfg == Config()
    assert "línea 3" in notice and "config.json.bak" in notice
    assert (tmp_path / "config.json.bak").read_text(encoding="utf-8") == broken
    assert load_config(path) == Config()  # el nuevo es válido
    assert load_config_or_recover(path) == (Config(), None)


def test_recover_non_object_and_bad_encoding(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("[1, 2]", encoding="utf-8")
    assert load_config_or_recover(path)[1] is not None
    path.write_bytes(b'{"button_text": "\xff\xfe"}')  # no es UTF-8
    cfg, notice = load_config_or_recover(path)
    assert cfg == Config() and notice is not None
    assert (tmp_path / "config.json.bak").read_bytes() == b'{"button_text": "\xff\xfe"}'


def test_bom_is_not_damage(tmp_path):
    """El Bloc de notas puede guardar con BOM: no debe tratarse como fichero dañado."""
    path = tmp_path / "config.json"
    path.write_bytes(b"\xef\xbb\xbf" + b'{"wait_seconds": 2}')
    assert load_config_or_recover(path) == (Config(wait_seconds=2.0), None)
    assert read_config(path) == Config(wait_seconds=2.0)
    assert not (tmp_path / "config.json.bak").exists()


def test_recover_reports_when_it_cannot_repair(tmp_path, monkeypatch):
    import config as config_module

    path = tmp_path / "config.json"
    path.write_text("{ roto", encoding="utf-8")

    def denied(cfg, p):
        raise PermissionError("acceso denegado")

    monkeypatch.setattr(config_module, "save_config", denied)
    cfg, notice = load_config_or_recover(path)
    assert cfg == Config()
    assert "no se pudo reparar" in notice


def test_valid_file_and_missing_file_need_no_notice(tmp_path):
    path = tmp_path / "config.json"
    assert load_config_or_recover(path) == (Config(), None)
    assert not path.exists()  # no se inventa uno
    path.write_text('{"wait_seconds": 1}', encoding="utf-8")
    assert load_config_or_recover(path) == (Config(wait_seconds=1.0), None)
