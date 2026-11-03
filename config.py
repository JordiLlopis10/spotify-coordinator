"""Carga y validación de config.json.

Todo campo que falte o sea inválido toma su valor por defecto (con un aviso en el log),
así un config.json antiguo sin las secciones nuevas sigue funcionando. Las secciones de la
v2.0 (`study`, `blocking`, `wellness`, `goals`) están desactivadas por defecto: sin tocarlas,
la app hace exactamente lo mismo que la v1.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from hotkeys import normalize_hotkey
from i18n import SETTINGS as LANGUAGES
from i18n import N_, _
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
MAX_NAME = 60           # asignaturas, temas y palabras clave de plataformas
DEFAULT_BUTTON_TEXT = N_("▶ Reanudar Spotify")
UNCATEGORIZED = N_("Sin categoría")  # dato guardado en español; se traduce al mostrarlo
# (mínimo, máximo) de los ajustes numéricos de la v2.0, compartidos con la ventana
LIMITS = {
    "prompt_timeout_seconds": (5, 300),
    "auto_end_minutes": (1, 240),
    "check_seconds": (1, 30),
    "eye_minutes": (5, 60),
    "posture_minutes": (15, 120),
    "hydration_minutes": (30, 180),
    "snooze_minutes": (1, 60),
    "daily_minutes": (0, 1440),
    "weekly_minutes": (1, 10080),
    "streak_minimum_minutes": (1, 600),
}
BREAK_KINDS = ("eye", "posture", "hydration")
_DOMAIN = re.compile(r"^(\*\.)?([a-z0-9-]+\.)+[a-z0-9-]+$")
_EXE = re.compile(r"^[^\\/:*?\"<>|]+\.exe$")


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


def clean_name(text: Any) -> str | None:
    """Asignatura, tema o palabra clave: una línea, sin espacios alrededor, 1-60 caracteres."""
    if not isinstance(text, str):
        return None
    name = " ".join(text.split())  # espacios repetidos o tabuladores -> uno
    if not name or len(name) > MAX_NAME or not name.isprintable():
        return None
    return name


def clean_domain(text: Any) -> str | None:
    """"https://www.Reddit.com/r/x" -> "reddit.com"; "*.reddit.com" se admite. None si no vale.

    Solo nombres (letras, números, guiones y puntos): lo que acaba en el fichero hosts.
    """
    if not isinstance(text, str):
        return None
    value = text.strip().lower()
    value = re.sub(r"^[a-z]+://", "", value).split("/", 1)[0].split("?", 1)[0].split(":", 1)[0]
    if value.startswith("www."):
        value = value[4:]
    if len(value) > 253 or not _DOMAIN.match(value):
        return None
    return value


def clean_exe(text: Any) -> str | None:
    """"C:\\Juegos\\Steam.exe" o "steam" -> "steam.exe". None si no vale."""
    if not isinstance(text, str):
        return None
    name = text.strip().replace("/", "\\").rsplit("\\", 1)[-1].lower()
    if name and not name.endswith(".exe"):
        name += ".exe"
    if len(name) > MAX_NAME or not name.isprintable() or not _EXE.match(name):
        return None
    return name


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
    language: str = "auto"                # "auto" (el de Windows), "es" o "en"

    @classmethod
    def from_dict(cls, raw: Any) -> UISettings:
        where = "ui."
        values = _section(cls, raw, where)
        if values is None:
            return cls()
        _check_choice(values, "button_position", where, BUTTON_POSITIONS, str.lower)
        _check_choice(values, "theme", where, THEMES, str.lower)
        _check_choice(values, "language", where, LANGUAGES, str.lower)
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


# ---- v2.0: asistente de estudio ----------------------------------------------------------
@dataclass(frozen=True)
class StudySettings:
    """Sesiones de estudio. `subjects`: ((asignatura, (temas...)), ...) en el orden del usuario."""
    enabled: bool = False
    subjects: tuple[tuple[str, tuple[str, ...]], ...] = ()
    custom_platforms: tuple[str, ...] = ()   # palabras clave extra ("campus ucm")
    auto_start: bool = True                  # empezar al detectar una plataforma educativa
    prompt_timeout_seconds: int = 30         # sin respuesta -> UNCATEGORIZED
    auto_end_minutes: int = 15               # sin vídeo educativo tanto tiempo -> fin

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["subjects"] = {name: list(topics) for name, topics in self.subjects}
        data["custom_platforms"] = list(self.custom_platforms)
        return data

    @classmethod
    def from_dict(cls, raw: Any) -> StudySettings:
        where = "study."
        values = _section(cls, raw, where)
        if values is None:
            return cls()
        if "subjects" in values:
            subjects = _subjects(values["subjects"])
            if subjects is None:
                _drop(values, "subjects", where, '{"Asignatura": ["Tema", ...], ...} con '
                      f"nombres de una línea de hasta {MAX_NAME} caracteres")
            else:
                values["subjects"] = subjects
        _check_list(values, "custom_platforms", where, clean_name, "palabras clave de una línea")
        _check_bool(values, where, "enabled", "auto_start")
        for key in ("prompt_timeout_seconds", "auto_end_minutes"):
            _check_int(values, key, where, *LIMITS[key])
        return cls(**values)

    def topics(self, subject: str) -> tuple[str, ...]:
        return next((topics for name, topics in self.subjects if name == subject), ())


@dataclass(frozen=True)
class BlockingSettings:
    """Bloqueo de distracciones durante las sesiones."""
    enabled: bool = False
    apps: tuple[str, ...] = ()        # "discord.exe"
    websites: tuple[str, ...] = ()    # "reddit.com", "*.tiktok.com"
    block_websites: bool = False      # necesita la tarea con permisos (una vez)
    check_seconds: int = 2

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["apps"], data["websites"] = list(self.apps), list(self.websites)
        return data

    @classmethod
    def from_dict(cls, raw: Any) -> BlockingSettings:
        where = "blocking."
        values = _section(cls, raw, where)
        if values is None:
            return cls()
        _check_list(values, "apps", where, clean_exe, 'nombres de programa ("discord.exe")')
        _check_list(values, "websites", where, clean_domain, 'dominios ("reddit.com")')
        _check_bool(values, where, "enabled", "block_websites")
        _check_int(values, "check_seconds", where, *LIMITS["check_seconds"])
        return cls(**values)


@dataclass(frozen=True)
class WellnessSettings:
    """Recordatorios durante las sesiones: vista (20-20-20), postura y agua."""
    enabled: bool = True
    eye_enabled: bool = True
    eye_minutes: int = 20
    eye_snooze_minutes: int = 5
    posture_enabled: bool = True
    posture_minutes: int = 45
    posture_snooze_minutes: int = 10
    hydration_enabled: bool = True
    hydration_minutes: int = 60
    hydration_snooze_minutes: int = 15

    @classmethod
    def from_dict(cls, raw: Any) -> WellnessSettings:
        where = "wellness."
        values = _section(cls, raw, where)
        if values is None:
            return cls()
        _check_bool(values, where, "enabled", *(f"{k}_enabled" for k in BREAK_KINDS))
        for kind in BREAK_KINDS:
            _check_int(values, f"{kind}_minutes", where, *LIMITS[f"{kind}_minutes"])
            _check_int(values, f"{kind}_snooze_minutes", where, *LIMITS["snooze_minutes"])
        return cls(**values)

    def interval(self, kind: str) -> int:
        return getattr(self, f"{kind}_minutes")

    def snooze(self, kind: str) -> int:
        return getattr(self, f"{kind}_snooze_minutes")

    def active(self, kind: str) -> bool:
        return self.enabled and getattr(self, f"{kind}_enabled")


@dataclass(frozen=True)
class GoalsSettings:
    """Objetivos y rachas. 0 minutos = sin objetivo diario."""
    daily_minutes: int = 0
    weekly_subject_minutes: tuple[tuple[str, int], ...] = ()
    streak_minimum_minutes: int = 30

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["weekly_subject_minutes"] = dict(self.weekly_subject_minutes)
        return data

    @classmethod
    def from_dict(cls, raw: Any) -> GoalsSettings:
        where = "goals."
        values = _section(cls, raw, where)
        if values is None:
            return cls()
        _check_int(values, "daily_minutes", where, *LIMITS["daily_minutes"])
        _check_int(values, "streak_minimum_minutes", where, *LIMITS["streak_minimum_minutes"])
        if "weekly_subject_minutes" in values:
            goals = _weekly_goals(values["weekly_subject_minutes"])
            if goals is None:
                lo, hi = LIMITS["weekly_minutes"]
                _drop(values, "weekly_subject_minutes", where,
                      f'{{"Asignatura": minutos}} con minutos entre {lo} y {hi}')
            else:
                values["weekly_subject_minutes"] = goals
        return cls(**values)


@dataclass(frozen=True)
class Config:
    wait_seconds: float = 5.0
    debounce_seconds: float = 1.0
    button_timeout_seconds: float = 60.0
    poll_seconds: float = 1.0
    video_apps: tuple[str, ...] = field(default=("chrome", "msedge", "firefox"))
    spotify_app: str = "spotify"
    button_text: str = DEFAULT_BUTTON_TEXT  # el de por defecto se muestra traducido
    ui: UISettings = field(default_factory=UISettings)
    statistics: StatisticsSettings = field(default_factory=StatisticsSettings)
    system_tray: bool = True
    show_notifications: bool = True
    log_level: str = "INFO"  # uno de LOG_LEVELS
    hotkeys: HotkeySettings = field(default_factory=HotkeySettings)
    study: StudySettings = field(default_factory=StudySettings)
    blocking: BlockingSettings = field(default_factory=BlockingSettings)
    wellness: WellnessSettings = field(default_factory=WellnessSettings)
    goals: GoalsSettings = field(default_factory=GoalsSettings)

    def to_dict(self) -> dict[str, Any]:
        """Diccionario listo para json.dump (las tuplas pasan a listas u objetos)."""
        data = asdict(self)
        data["video_apps"] = list(self.video_apps)
        data["study"] = self.study.to_dict()
        data["blocking"] = self.blocking.to_dict()
        data["goals"] = self.goals.to_dict()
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
        for key, section in (("study", StudySettings), ("blocking", BlockingSettings),
                             ("wellness", WellnessSettings), ("goals", GoalsSettings)):
            if key in values:
                values[key] = section.from_dict(values[key])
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
        where = (_(" (línea {line}, columna {column})").format(line=exc.lineno, column=exc.colno)
                 if isinstance(exc, json.JSONDecodeError) else "")
        log.error("%s dañado%s: %s", path.name, where, exc)
        backup = path.with_name(path.name + ".bak")
        try:
            backup.write_bytes(data)
            save_config(Config(), path)
        except OSError as write_exc:
            log.error("No se pudo reparar %s: %s", path.name, write_exc)
            return Config(), _("{file} está dañado{where} y no se pudo reparar ({error}). Se "
                               "usan los valores por defecto.").format(
                file=path.name, where=where, error=write_exc)
        log.warning("Copia del dañado en %s; %s nuevo con valores por defecto",
                    backup.name, path.name)
        return Config(), _("{file} estaba dañado{where}.\n\nSe ha guardado una copia en {backup} "
                           "y se ha creado uno nuevo con los valores por defecto.").format(
            file=path.name, where=where, backup=backup.name)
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


def _check_list(values: dict[str, Any], key: str, where: str, clean, expected: str) -> None:
    """Lista de textos que `clean` normaliza; sin duplicados. Si alguno no vale, por defecto."""
    if key not in values:
        return
    items = values[key]
    cleaned = [clean(item) for item in items] if isinstance(items, list) else None
    if cleaned is None or None in cleaned:
        _drop(values, key, where, f"una lista de {expected}")
    else:
        values[key] = tuple(dict.fromkeys(cleaned))


def _subjects(raw: Any) -> tuple[tuple[str, tuple[str, ...]], ...] | None:
    if not isinstance(raw, dict):
        return None
    result: dict[str, tuple[str, ...]] = {}
    for name, topics in raw.items():
        subject = clean_name(name)
        if subject is None or not isinstance(topics, list):
            return None
        cleaned = [clean_name(t) for t in topics]
        if None in cleaned:
            return None
        if subject.casefold() not in {s.casefold() for s in result}:
            result[subject] = tuple(dict.fromkeys(cleaned))
    return tuple(result.items())


def _weekly_goals(raw: Any) -> tuple[tuple[str, int], ...] | None:
    if not isinstance(raw, dict):
        return None
    lo, hi = LIMITS["weekly_minutes"]
    result: dict[str, int] = {}
    for name, minutes in raw.items():
        subject = clean_name(name)
        integral = (isinstance(minutes, int) and not isinstance(minutes, bool)) or (
            isinstance(minutes, float) and minutes.is_integer())
        if subject is None or not integral or not lo <= minutes <= hi:
            return None
        result[subject] = int(minutes)
    return tuple(result.items())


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
