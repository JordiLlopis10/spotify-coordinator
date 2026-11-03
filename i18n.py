"""Idiomas (v2.0, tarea 26): español, que es el idioma del código, e inglés.

Como gettext: el texto en español es la clave. `_("Hoy: aún sin estudiar")` devuelve ese texto
en español y su traducción en inglés (`locales/en.json`). Un texto sin traducir sale en español
en vez de romper nada, y `tests/test_i18n.py` comprueba que no falte ninguno.

- Los textos con datos llevan huecos con nombre: `_("Racha: {days} días").format(days=3)`.
- `N_()` solo marca un texto para traducirlo más tarde (constantes del módulo, que se crean antes
  de saber el idioma): se traduce al mostrarlo, con `_()`.
- Las páginas (configuración y dashboard) reciben el catálogo y usan una `_()` igual en JS.
- Los mensajes del log no se traducen: son para diagnosticar, no para la interfaz.
"""
from __future__ import annotations

import ctypes
import json
import logging
from pathlib import Path

log = logging.getLogger("i18n")

LANGUAGES = ("es", "en")
AUTO = "auto"
SETTINGS = (AUTO, *LANGUAGES)  # valores de ui.language
LOCALES = Path(__file__).with_name("locales")
SOURCE = "es"  # el idioma de los textos del código
LOCALE_TAGS = {"es": "es-ES", "en": "en-GB"}  # para Intl en las páginas (fechas y números)

_current = SOURCE
_catalog: dict[str, str] = {}


def language_for(lang_id: int) -> str:
    """LANGID de Windows -> "es" si es español (de cualquier país), si no "en"."""
    return "es" if lang_id & 0x3FF == 0x0A else "en"  # LANG_SPANISH


def system_language() -> str:
    """El idioma de la interfaz de Windows."""
    try:
        return language_for(ctypes.windll.kernel32.GetUserDefaultUILanguage())
    except (OSError, AttributeError):
        return SOURCE


def resolve(setting: str) -> str:
    """"auto" -> el idioma de Windows; "es"/"en" tal cual; otra cosa -> el de Windows."""
    return setting if setting in LANGUAGES else system_language()


def load_catalog(lang: str) -> dict[str, str]:
    """{texto en español: traducción} del idioma ({} para el español)."""
    if lang == SOURCE:
        return {}
    try:
        data = json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log.error("No se pudieron leer los textos en %s (%s); uso el español", lang, exc)
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}


def set_language(setting: str) -> str:
    """Cambia el idioma de la interfaz ("auto", "es" o "en") y devuelve el que queda."""
    global _current, _catalog
    lang = resolve(setting)
    if lang != _current:
        _catalog = load_catalog(lang)
        _current = lang
    return _current


def language() -> str:
    return _current


def _(text: str) -> str:
    return _catalog.get(text, text)


def N_(text: str) -> str:
    """Marca un texto para traducirlo al mostrarlo (con `_()`)."""
    return text


def plural(count: int, one: str, many: str) -> str:
    """El texto en singular o plural, con `{n}` sustituido: plural(3, "{n} día", "{n} días")."""
    return _(one if count == 1 else many).format(n=format_number(count))


def format_number(value: float, decimals: int = 0) -> str:
    """1234.5 -> "1.234,5" en español y "1,234.5" en inglés."""
    text = f"{value:,.{decimals}f}"
    if _current == "es":
        text = text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
        if decimals == 0 and abs(value) < 10000:  # 4 cifras sin punto, como la RAE
            text = text.replace(".", "")
    return text


def page_strings() -> dict[str, object]:
    """Lo que necesitan las páginas: idioma, etiqueta de Intl y catálogo."""
    return {"lang": _current, "locale": LOCALE_TAGS[_current], "strings": dict(_catalog)}
