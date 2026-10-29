"""Carga y validación de config.json.

Todo campo que falte o sea inválido toma su valor por defecto (con un aviso en el log),
así un config.json antiguo sin las secciones nuevas sigue funcionando.
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from hotkeys import normalize_hotkey
from storage import atomic_write_text, read_text_retrying

log = logging.getLogger("config")

CONFIG_PATH = Path(__file__).with_name("config.json")

ANIMATION_TYPES = ("none", "fade", "slide", "fade_slide")
BUTTON_POSITIONS = ("bottom_left", "bottom_right", "top_left", "top_right")
THEMES = ("dark", "light")  # ventanas de la app y tema inicial del dashboard
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
HOTKEY_DND_MODES = ("session", "timed_15", "timed_30", "timed_60")  # valores de DoNotDisturbMode
MIN_DURATION_MS = 100
MAX_DURATION_MS = 2000
MAX_APP_ID = 256        # los app id reales rondan los 50 caracteres
MAX_BUTTON_TEXT = 60


def clean_app_id(text: Any) -> str | None:
    """App id normalizado (minúsculas, sin espacios alrededor) o None si no vale.

    No valen: vacío, más de MAX_APP_ID caracteres o caracteres de control (un salto de línea
    permitiría escribir líneas falsas en el log).
    """
    if not isinstance(text, str):
        return None
    app = text.strip().lower()
    if not app or len(app) > MAX_APP_ID or not app.isprintable():
        return None
    return app


def clean_button_text(text: Any) -> str | None:
    """Texto del botón o None si no vale: vacío, demasiado largo o con saltos de línea
    o tabuladores (el botón es de una sola línea)."""
    if not isinstance(text, str) or not text.strip():
        return None
    if len(text) > MAX_BUTTON_TEXT or not text.isprintable():
        return None
    return text


@dataclass(frozen=True)
class AnimationSettings:
    type: str = "fade_slide"  # uno de ANIMATION_TYPES
    duration_ms: int = 300
    enabled: bool = True

    @classmethod
    def from_dict(cls, raw: Any) -> AnimationSettings:
        where = "ui.animation."
        values = _section(cls, raw, where)
        if values is None:
            return cls()
        _check_choice(values, "type", where, ANIMATION_TYPES, str.lower)
        _check_int(values, "duration_ms", where, MIN_DURATION_MS, MAX_DURATION_MS)
        _check_bool(values, where, "enabled")
        return cls(**values)


@dataclass(frozen=True)
class StatisticsSettings:
    enabled: bool = True
    retention_days: int = 90
    auto_cleanup: bool = True

    @classmethod
    def from_dict(cls, raw: Any) -> StatisticsSettings:
        where = "statistics."
        values = _section(cls, raw, where)
        if values is None:
            return cls()
        _check_int(values, "retention_days", where, 1)
        _check_bool(values, where, "enabled", "auto_cleanup")
        return cls(**values)


@dataclass(frozen=True)
class UISettings:
    button_position: str = "bottom_left"  # uno de BUTTON_POSITIONS
    animation: AnimationSettings = field(default_factory=AnimationSettings)
    theme: str = "dark"                   # uno de THEMES

    @classmethod
    def from_dict(cls, raw: Any) -> UISettings:
        where = "ui."
        values = _section(cls, raw, where)
        if values is None:
            return cls()
        _check_choice(values, "button_position", where, BUTTON_POSITIONS, str.lower)
        _check_choice(values, "theme", where, THEMES, str.lower)
        if "animation" in values:
            values["animation"] = AnimationSettings.from_dict(values["animation"])
        return cls(**values)


@dataclass(frozen=True)
class HotkeySettings:
    """Atajos globales ("ctrl+alt+s"; "" = sin atajo)."""
    config: str = "ctrl+alt+s"   # abrir la configuración
    dnd: str = ""                # activar/desactivar No molestar
    dnd_mode: str = "session"    # modo que activa ese atajo (uno de HOTKEY_DND_MODES)

    @classmethod
    def from_dict(cls, raw: Any) -> HotkeySettings:
        where = "hotkeys."
        values = _section(cls, raw, where)
        if values is None:
            return cls()
        for key in ("config", "dnd"):
            if key in values:
                try:
                    if not isinstance(values[key], str):
                        raise ValueError
                    values[key] = normalize_hotkey(values[key])
                except ValueError:
                    _drop(values, key, where, 'un atajo como "ctrl+alt+s" o ""')
        if values.get("dnd") and values.get("dnd") == values.get("config", cls.config):
            _drop(values, "dnd", where, "distinto del atajo de configuración")
        _check_choice(values, "dnd_mode", where, HOTKEY_DND_MODES, str.lower)
        return cls(**values)


@dataclass(frozen=True)
class Config:
    wait_seconds: float = 5.0
    debounce_seconds: float = 1.0
    button_timeout_seconds: float = 60.0
    poll_seconds: float = 1.0
    video_apps: tuple[str, ...] = field(default=("chrome", "msedge", "firefox"))
    spotify_app: str = "spotify"
    button_text: str = "▶ Reanudar Spotify"
    ui: UISettings = field(default_factory=UISettings)
    statistics: StatisticsSettings = field(default_factory=StatisticsSettings)
    system_tray: bool = True
    show_notifications: bool = True
    log_level: str = "INFO"  # uno de LOG_LEVELS
    hotkeys: HotkeySettings = field(default_factory=HotkeySettings)

    def to_dict(self) -> dict[str, Any]:
        """Diccionario listo para json.dump (las tuplas pasan a listas)."""
        data = asdict(self)
        data["video_apps"] = list(self.video_apps)
        return data

    @classmethod
    def from_dict(cls, raw: Any) -> Config:
        values = _section(cls, raw, "")
        if values is None:
            return cls()

        if "video_apps" in values:
            apps = values["video_apps"]
            cleaned = [clean_app_id(a) for a in apps] if isinstance(apps, list) else []
            if not cleaned or None in cleaned:
                _drop(values, "video_apps", "", "una lista no vacía de app ids (textos de una "
                      f"línea, de hasta {MAX_APP_ID} caracteres)")
            else:
                values["video_apps"] = tuple(dict.fromkeys(cleaned))
        if "spotify_app" in values:
            app = clean_app_id(values["spotify_app"])
            if app is None:
                _drop(values, "spotify_app", "", "un app id (texto de una línea no vacío)")
            else:
                values["spotify_app"] = app
        if "button_text" in values:
            if clean_button_text(values["button_text"]) is None:
                _drop(values, "button_text", "",
                      f"un texto de una línea de hasta {MAX_BUTTON_TEXT} caracteres")

        for key in ("wait_seconds", "debounce_seconds", "button_timeout_seconds", "poll_seconds"):
            if key in values:
                try:
                    if isinstance(values[key], bool):
                        raise TypeError
                    number = float(values[key])
                    if not 0 < number < float("inf"):
                        raise ValueError
                    values[key] = number
                except (TypeError, ValueError, OverflowError):
                    log.error("%s debe ser un número positivo; uso el valor por defecto", key)
                    del values[key]

        if "ui" in values:
            values["ui"] = UISettings.from_dict(values["ui"])
        if "statistics" in values:
            values["statistics"] = StatisticsSettings.from_dict(values["statistics"])
        if "hotkeys" in values:
            values["hotkeys"] = HotkeySettings.from_dict(values["hotkeys"])
        _check_bool(values, "", "system_tray", "show_notifications")
        _check_choice(values, "log_level", "", LOG_LEVELS, str.upper)
        return cls(**values)


def read_config(path: Path = CONFIG_PATH) -> Config | None:
    """Como load_config, pero None si el fichero falta o no es JSON legible.

    Para la recarga en caliente: un config.json a medio editar no debe devolver la
    aplicación a los valores por defecto.
    """
    try:  # -sig: admite BOM (Bloc de notas)
        raw = json.loads(read_text_retrying(path, encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:  # JSONDecodeError y UnicodeDecodeError son ValueError
        log.error("%s ilegible (%s)", path.name, exc)
        return None
    return Config.from_dict(raw)


def load_config_or_recover(path: Path = CONFIG_PATH) -> tuple[Config, str | None]:
    """Al arrancar: si config.json está dañado (no es JSON o no es un objeto), lo copia a
    config.json.bak, escribe uno nuevo con los valores por defecto y devuelve un aviso
    para el usuario. Devuelve (config, aviso o None)."""
    if not path.exists():
        log.warning("No existe %s; uso valores por defecto", path.name)
        return Config(), None
    try:
        data = path.read_bytes()
    except OSError as exc:  # p. ej. bloqueado: no se toca el fichero
        log.error("No se pudo leer %s (%s); uso valores por defecto", path.name, exc)
        return Config(), None
    try:
        raw = json.loads(data.decode("utf-8-sig"))
        if not isinstance(raw, dict):
            raise ValueError("el contenido no es un objeto JSON {...}")
    except ValueError as exc:
        where = (f" (línea {exc.lineno}, columna {exc.colno})"
                 if isinstance(exc, json.JSONDecodeError) else "")
        log.error("%s dañado%s: %s", path.name, where, exc)
        backup = path.with_name(path.name + ".bak")
        try:
            backup.write_bytes(data)
            save_config(Config(), path)
        except OSError as write_exc:
            log.error("No se pudo reparar %s: %s", path.name, write_exc)
            return Config(), (f"{path.name} está dañado{where} y no se pudo reparar "
                              f"({write_exc}). Se usan los valores por defecto.")
        log.warning("Copia del dañado en %s; %s nuevo con valores por defecto",
                    backup.name, path.name)
        return Config(), (f"{path.name} estaba dañado{where}.\n\nSe ha guardado una copia en "
                          f"{backup.name} y se ha creado uno nuevo con los valores por defecto.")
    return Config.from_dict(raw), None


def load_config(path: Path = CONFIG_PATH) -> Config:
    """Lee el JSON; si falta o es inválido, usa los valores por defecto."""
    if not path.exists():
        log.warning("No existe %s; uso valores por defecto", path.name)
        return Config()
    cfg = read_config(path)
    if cfg is None:
        log.error("config.json ilegible; uso valores por defecto")
        return Config()
    return cfg


def save_config(cfg: Config, path: Path = CONFIG_PATH) -> None:
    """Escritura atómica de config.json. Propaga OSError."""
    atomic_write_text(path, json.dumps(cfg.to_dict(), indent=2, ensure_ascii=False) + "\n")


# ---- validación ---------------------------------------------------------
# `where` es el prefijo de la sección ("" en la raíz, "ui.animation." ...) para los mensajes.

def _section(cls: type, raw: Any, where: str) -> dict[str, Any] | None:
    """Campos conocidos de `raw`, o None si no es un objeto JSON."""
    if not isinstance(raw, dict):
        log.error("%s debe ser un objeto JSON; uso los valores por defecto",
                  where.rstrip(".") or "config.json")
        return None
    known = {f.name for f in fields(cls)}
    for key in raw.keys() - known:
        log.warning("Clave desconocida en config.json: %s%s", where, key)
    return {k: v for k, v in raw.items() if k in known}


def _drop(values: dict[str, Any], key: str, where: str, expected: str) -> None:
    log.error("%s%s debe ser %s; uso el valor por defecto", where, key, expected)
    del values[key]


def _check_bool(values: dict[str, Any], where: str, *keys: str) -> None:
    for key in keys:
        if key in values and not isinstance(values[key], bool):
            _drop(values, key, where, "true o false")


def _check_choice(values: dict[str, Any], key: str, where: str,
                  options: tuple[str, ...], normalize) -> None:
    if key not in values:
        return
    value = values[key]
    if isinstance(value, str) and normalize(value.strip()) in options:
        values[key] = normalize(value.strip())
    else:
        _drop(values, key, where, "uno de: " + ", ".join(options))


def _check_int(values: dict[str, Any], key: str, where: str,
               lo: int, hi: int | None = None) -> None:
    """Acepta enteros (también 300.0); los guarda como int."""
    if key not in values:
        return
    value = values[key]
    integral = (isinstance(value, int) and not isinstance(value, bool)) or (
        isinstance(value, float) and value.is_integer())
    ok = integral and value >= lo and (hi is None or value <= hi)
    if ok:
        values[key] = int(value)
    else:
        _drop(values, key, where,
              f"un entero entre {lo} y {hi}" if hi is not None else f"un entero >= {lo}")
