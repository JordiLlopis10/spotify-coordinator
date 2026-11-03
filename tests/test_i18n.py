"""Idiomas (tarea 26): español e inglés en la bandeja, los diálogos, los avisos, la ventana de
configuración y el dashboard."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import i18n
from i18n import _, format_number, plural, set_language
from i18n_catalog import ROOT, all_texts, placeholders

EN = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))


# ---- el catálogo ---------------------------------------------------------------------------------
def test_every_text_has_an_english_translation():
    missing = {text: where for text, where in all_texts().items() if text not in EN}
    assert not missing, f"textos sin traducir (añádelos a locales/en.json): {missing}"


def test_no_translation_is_left_over():
    used = set(all_texts())
    assert not [text for text in EN if text not in used], "traducciones que ya no se usan"


def test_translations_keep_their_placeholders():
    bad = [(k, v) for k, v in EN.items() if placeholders(k) != placeholders(v) or not v.strip()]
    assert not bad


def test_translations_are_not_left_in_spanish():
    """Una traducción idéntica al original solo vale si no tiene nada que traducir."""
    same = [k for k, v in EN.items() if k == v and re.search(r"[a-záéíóúñ]{4,}", k)
            and k not in ("General", "Error", "Error: {error}", "discord.exe…", "reddit.com…")]
    assert not same, same


# ---- elegir el idioma ------------------------------------------------------------------------------
@pytest.mark.parametrize("lang_id, expected", [(0x0C0A, "es"), (0x080A, "es"), (0x040A, "es"),
                                               (0x0409, "en"), (0x0809, "en"), (0x040C, "en")])
def test_windows_language(lang_id, expected):
    """Cualquier español (España, México…) -> español; lo demás, inglés."""
    assert i18n.language_for(lang_id) == expected


def test_auto_uses_the_windows_language(monkeypatch):
    monkeypatch.setattr(i18n, "system_language", lambda: "en")
    assert set_language("auto") == "en" and _("Salir") == "Exit"
    assert set_language("es") == "es" and _("Salir") == "Salir"
    assert set_language("fr") == "en"  # desconocido: el de Windows


def test_config_language_is_validated():
    from config import Config

    assert Config.from_dict({"ui": {"language": "EN"}}).ui.language == "en"
    assert Config.from_dict({"ui": {"language": "klingon"}}).ui.language == "auto"
    assert Config().ui.language == "auto"


def test_untranslated_text_falls_back_to_spanish():
    set_language("en")
    assert _("Un texto que no está en el catálogo") == "Un texto que no está en el catálogo"


def test_numbers_and_plurals_follow_the_language():
    set_language("es")
    assert (format_number(1234.5, 1), plural(1, "{n} día", "{n} días")) == ("1.234,5", "1 día")
    set_language("en")
    assert (format_number(1234.5, 1), plural(3, "{n} día", "{n} días")) == ("1,234.5", "3 days")
    assert i18n.page_strings()["locale"] == "en-GB"


# ---- la interfaz en inglés -------------------------------------------------------------------------
def test_tray_texts_in_english():
    from dnd_state import DoNotDisturbMode, DoNotDisturbState
    from system_tray import TrayStatus, dnd_duration_text, status_text, transition_notice

    set_language("en")
    assert status_text(None, None, 0) == "Active"
    state = DoNotDisturbState(DoNotDisturbMode.TIMED_30, 0, 1800)
    assert status_text(state, None, 0) == "Paused (30 min left)"
    assert dnd_duration_text(state) == "For 30 min"
    assert transition_notice((TrayStatus.ACTIVE, None), (TrayStatus.PAUSED, state), None) == (
        "Do not disturb on", "For 30 min")


def test_menu_follows_a_language_change(tmp_path):
    """El menú de la bandeja cambia de idioma sin reiniciar (sus textos se piden al mostrarlo)."""
    from test_system_tray import Env

    e = Env(tmp_path)
    assert e.tray.start()
    try:
        texts = lambda: [i.text for i in e.icon.menu.items]  # noqa: E731
        assert "Salir" in texts()
        set_language("en")
        assert "Exit" in texts() and "Do not disturb" in texts()
    finally:
        e.tray.stop()


def test_achievements_and_reminders_in_english():
    from gamification import BY_ID
    from wellness import MESSAGES

    set_language("en")
    assert _(BY_ID["first_session"].title) == "First step"
    assert _(MESSAGES["hydration"][0]) == "Time for some water"


def test_validation_errors_in_english():
    from config import Config
    from config_gui import config_from_form, form_from_config

    set_language("en")
    form = form_from_config(Config())
    form["retention_days"] = "x"
    form["blocked_websites"] = ["no es un dominio"]
    _cfg, errors = config_from_form(form)
    assert errors["retention_days"] == "Enter a whole number"
    assert errors["blocked_websites"] == "“no es un dominio” is not a valid domain (reddit.com)"


def test_settings_page_in_english(tmp_path):
    from config import Config, UISettings
    from test_settings_page import OUT, run_page

    cfg = Config(ui=UISettings(language="en"))
    steps = """
  document.querySelectorAll("#nav button")[2].click();
""" + OUT % """{nav: [...document.querySelectorAll("#nav button span")].map(s => s.textContent),
     h1: document.querySelector(".section h1").textContent,
     save: document.getElementById("save").textContent, lang: document.documentElement.lang,
     language: S.init.options.language.map(o => o[1])}"""
    out, _dom, console = run_page(tmp_path, cfg, steps)
    assert console == []
    assert out["nav"][:4] == ["General", "Study", "Blocking", "Wellbeing"]
    assert (out["h1"], out["save"], out["lang"]) == ("Blocking", "Save", "en")
    assert out["language"] == ["Automatic (Windows language)", "Español", "English"]


def test_dashboard_in_english(tmp_path):
    from config import Config, StudySettings
    from statistics_manager import EventType as E
    from statistics_manager import StatisticsManager
    from test_dashboard_render import T0, render

    stats = StatisticsManager(tmp_path / "events.json", tmp_path / "stats.db", clock=lambda: T0)
    stats.log_event(E.STUDY_ENDED, {"session_id": "s", "subject": "Sin categoría", "minutes": 30,
                                    "started_at": T0 - 1800, "ended_at": T0, "focus_score": 90})
    set_language("en")
    out = tmp_path / "dashboard.html"
    stats.generate_html_dashboard(out, study=Config(study=StudySettings(enabled=True)))
    dom, console = render(tmp_path, out)
    dom = re.sub(r"<script>.*?</script>", "", dom, flags=re.S)  # lo visible, sin el catálogo
    assert console == []
    assert "Study statistics" in dom and "Minutes per day" in dom and ">Uncategorized<" in dom
    assert ">Mon<" in dom and "First step" in dom and 'lang="en"' in dom
    assert "Estadísticas" not in dom and "Sin categoría<" not in dom


def test_default_button_text_is_shown_translated_but_stored_in_spanish():
    from config import DEFAULT_BUTTON_TEXT, Config
    from config_gui import config_from_form, form_from_config

    set_language("en")
    form = form_from_config(Config())
    assert form["button_text"] == "▶ Resume Spotify"
    cfg, errors = config_from_form(form)
    assert errors == {} and cfg.button_text == DEFAULT_BUTTON_TEXT  # al volver al español, también vale
    form["button_text"] = "Música"
    assert config_from_form(form)[0].button_text == "Música"  # uno propio, tal cual
