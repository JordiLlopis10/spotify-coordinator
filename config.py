"""Carga y validación de config.json."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, fields
from pathlib import Path

log = logging.getLogger("config")

CONFIG_PATH = Path(__file__).with_name("config.json")


@dataclass(frozen=True)
class Config:
    wait_seconds: float = 5.0
    debounce_seconds: float = 1.0
    button_timeout_seconds: float = 60.0
    poll_seconds: float = 1.0
    video_apps: tuple[str, ...] = field(default=("chrome", "msedge", "firefox"))
    spotify_app: str = "spotify"
    button_text: str = "▶ Reanudar Spotify"


def load_config(path: Path = CONFIG_PATH) -> Config:
    """Lee el JSON; si falta o es inválido, usa los valores por defecto."""
    if not path.exists():
        log.warning("No existe %s; uso valores por defecto", path.name)
        return Config()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        log.error("config.json ilegible (%s); uso valores por defecto", exc)
        return Config()

    known = {f.name for f in fields(Config)}
    for key in raw.keys() - known:
        log.warning("Clave desconocida en config.json: %s", key)
    values = {k: v for k, v in raw.items() if k in known}

    if "video_apps" in values:
        apps = values["video_apps"]
        if not isinstance(apps, list) or not all(isinstance(a, str) for a in apps):
            log.error("video_apps debe ser una lista de textos; uso el valor por defecto")
            del values["video_apps"]
        else:
            values["video_apps"] = tuple(a.lower() for a in apps)
    if "spotify_app" in values:
        values["spotify_app"] = str(values["spotify_app"]).lower()

    for key in ("wait_seconds", "debounce_seconds", "button_timeout_seconds", "poll_seconds"):
        if key in values:
            try:
                number = float(values[key])
                if number <= 0:
                    raise ValueError
                values[key] = number
            except (TypeError, ValueError):
                log.error("%s debe ser un número positivo; uso el valor por defecto", key)
                del values[key]
    return Config(**values)
