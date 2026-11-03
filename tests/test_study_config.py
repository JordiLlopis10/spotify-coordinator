"""Configuración de la v2.0: secciones study, blocking, wellness y goals (tarea 1)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from config import (UNCATEGORIZED, BlockingSettings, Config, GoalsSettings, StudySettings,
                    WellnessSettings, clean_domain, clean_exe, clean_name, read_config,
                    save_config)
from config_gui import config_from_form, form_from_config


def test_everything_new_is_off_by_default():
    cfg = Config()
    assert not cfg.study.enabled and not cfg.blocking.enabled and not cfg.blocking.block_websites
    assert cfg.goals.daily_minutes == 0 and cfg.study.subjects == ()
    assert UNCATEGORIZED == "Sin categoría"


def test_v1_config_gets_v2_defaults():
    v1 = {"wait_seconds": 1, "video_apps": ["chrome"], "button_text": "▶ Reanudar Spotify"}
    cfg = Config.from_dict(v1)
    assert (cfg.study, cfg.blocking, cfg.wellness, cfg.goals) == (
        StudySettings(), BlockingSettings(), WellnessSettings(), GoalsSettings())


def test_json_shape_is_friendly(tmp_path):
    cfg = Config.from_dict({
        "study": {"enabled": True, "subjects": {"Matemáticas": ["Cálculo"], "IA": []}},
        "goals": {"daily_minutes": 120, "weekly_subject_minutes": {"IA": 300}},
    })
    save_config(cfg, tmp_path / "config.json")
    data = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert data["study"]["subjects"] == {"Matemáticas": ["Cálculo"], "IA": []}
    assert data["goals"]["weekly_subject_minutes"] == {"IA": 300}
    assert read_config(tmp_path / "config.json") == cfg
    assert cfg.study.topics("Matemáticas") == ("Cálculo",) and cfg.study.topics("Otra") == ()


@pytest.mark.parametrize("text, name", [("  Cálculo   I ", "Cálculo I"), ("a\tb", "a b"),
                                        ("", None), ("x" * 61, None), (3, None)])
def test_clean_name(text, name):
    assert clean_name(text) == name


@pytest.mark.parametrize("text, domain", [
    ("reddit.com", "reddit.com"), ("https://www.Reddit.com/r/x?y=1", "reddit.com"),
    ("*.tiktok.com", "*.tiktok.com"), ("youtube.com:443", "youtube.com"),
    ("reddit", None), ("a b.com", None), ("evil.com\n127.0.0.1 bank.com", None),
    ("*.", None), ("", None),
])
def test_clean_domain(text, domain):
    assert clean_domain(text) == domain


@pytest.mark.parametrize("text, exe", [
    ("Discord.exe", "discord.exe"), ("steam", "steam.exe"), (r"C:\Juegos\Steam.exe", "steam.exe"),
    ("C:/x/y.exe", "y.exe"), ("a?b", None), ("", None),
])
def test_clean_exe(text, exe):
    assert clean_exe(text) == exe


@pytest.mark.parametrize("raw, field", [
    ({"study": {"subjects": ["Matemáticas"]}}, "subjects"),
    ({"study": {"subjects": {"": []}}}, "subjects"),
    ({"study": {"subjects": {"Mates": ["ok", "x" * 61]}}}, "subjects"),
    ({"study": {"prompt_timeout_seconds": 2}}, "prompt_timeout_seconds"),
    ({"study": {"auto_start": "sí"}}, "auto_start"),
    ({"blocking": {"apps": ["ok.exe", "a?b"]}}, "apps"),
    ({"blocking": {"websites": ["reddit"]}}, "websites"),
    ({"wellness": {"eye_minutes": 2}}, "eye_minutes"),
    ({"wellness": {"posture_snooze_minutes": 0}}, "posture_snooze_minutes"),
    ({"goals": {"weekly_subject_minutes": {"IA": 0}}}, "weekly_subject_minutes"),
    ({"goals": {"daily_minutes": -5}}, "daily_minutes"),
])
def test_invalid_values_use_the_default(raw, field):
    section = next(iter(raw))
    loaded = getattr(Config.from_dict(raw), section)
    assert getattr(loaded, field) == getattr(getattr(Config(), section), field)


def test_duplicates_are_removed():
    cfg = Config.from_dict({
        "study": {"subjects": {"IA": ["Redes", "Redes"], "ia": ["otra"]}},
        "blocking": {"apps": ["Steam", "steam.exe"], "websites": ["reddit.com", "www.reddit.com"]},
    })
    assert cfg.study.subjects == (("IA", ("Redes",)),)  # la segunda «ia» es la misma
    assert cfg.blocking.apps == ("steam.exe",)
    assert cfg.blocking.websites == ("reddit.com",)


def test_wellness_helpers():
    w = WellnessSettings(posture_enabled=False)
    assert (w.interval("eye"), w.snooze("eye")) == (20, 5)
    assert w.active("eye") and not w.active("posture")
    assert not WellnessSettings(enabled=False).active("eye")


# ---- formulario (ventana web y Tk) ----------------------------------------------------------
def form(**changes):
    return {**form_from_config(Config()), **changes}


@pytest.mark.parametrize("key, value", [
    ("subjects", [{"name": "", "topics": []}]),
    ("subjects", [{"name": "IA", "topics": []}, {"name": "ia", "topics": []}]),
    ("subjects", [{"name": "IA", "topics": ["x" * 61]}]),
    ("custom_platforms", ["ok", "x" * 61]),
    ("blocked_apps", ["a?b"]),
    ("blocked_websites", ["reddit"]),
    ("weekly_goals", [{"subject": "IA", "minutes": "0"}]),
    ("weekly_goals", [{"subject": "", "minutes": "60"}]),
    ("eye_minutes", "2"), ("hydration_snooze_minutes", "x"), ("daily_goal_minutes", "1441"),
    ("prompt_timeout_seconds", "abc"), ("check_seconds", "0"),
])
def test_invalid_v2_field_is_reported(key, value):
    cfg, errors = config_from_form(form(**{key: value}))
    assert cfg is None and list(errors) == [key]


def test_v2_form_values():
    cfg, errors = config_from_form(form(
        study_enabled=True,
        subjects=[{"name": " Matemáticas ", "topics": ["Cálculo", "", "Cálculo"]}],
        blocked_apps=["Discord", ""], blocked_websites=["https://www.reddit.com/"],
        weekly_goals=[{"subject": "Matemáticas", "minutes": " 300 "}],
        daily_goal_minutes="120", eye_minutes="25"))
    assert errors == {}
    assert cfg.study.subjects == (("Matemáticas", ("Cálculo",)),)
    assert cfg.blocking.apps == ("discord.exe",) and cfg.blocking.websites == ("reddit.com",)
    assert cfg.goals.weekly_subject_minutes == (("Matemáticas", 300),)
    assert (cfg.goals.daily_minutes, cfg.wellness.eye_minutes) == (120, 25)


def test_tk_window_keeps_the_v2_settings(tmp_path):
    """La ventana Tk de respaldo no muestra la v2.0: al guardar no debe borrarla."""
    import tkinter as tk
    from unittest import mock

    from config_gui import ConfigGUI

    path = tmp_path / "config.json"
    original = Config.from_dict({"study": {"enabled": True, "subjects": {"IA": ["Redes"]}},
                                 "goals": {"daily_minutes": 90}})
    save_config(original, path)
    root = tk.Tk()
    root.withdraw()
    try:
        with mock.patch("config_gui.messagebox"):
            gui = ConfigGUI(root, path, on_apply=lambda cfg: None)
            gui.show()
            gui._vars["wait_seconds"].set("7")
            assert gui.save_and_apply()
    finally:
        root.destroy()
    saved = read_config(path)
    assert saved.wait_seconds == 7.0
    assert (saved.study, saved.goals) == (original.study, original.goals)
