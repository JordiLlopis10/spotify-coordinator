"""Ventana de configuración moderna: settings.html en una ventana nativa (pywebview + WebView2).

Corre en su propio proceso: pywebview necesita el hilo principal, que en la app es de asyncio.
La abre main.py (`pythonw settings_window.py --config ... --events ... --db ... --dashboard ...`)
y guarda en config.json con escritura atómica; la app lo recarga sola (main.py lo mira cada 2 s).
Valida con las mismas funciones que la ventana Tk (`form_from_config` / `config_from_form`),
que sigue siendo la alternativa si pywebview o WebView2 no están disponibles.

    python settings_window.py            # abrirla a mano
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import logging
import sys
import webbrowser
from ctypes import wintypes
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

from config import (CONFIG_PATH, HOTKEY_DND_MODES, LOG_LEVELS, MAX_BUTTON_TEXT,
                    MAX_DURATION_MS, MIN_DURATION_MS, Config, load_config, save_config)
from config_gui import (ANIMATION_LABELS, DND_MODE_LABELS, LABELS, POSITION_LABELS, THEME_LABELS,
                        config_from_form, describe_write_error, form_from_config)
from hotkeys import format_hotkey, normalize_hotkey
from statistics_manager import DB_PATH, EVENTS_PATH, StatisticsManager

log = logging.getLogger("settings")

TITLE = "Configuración · Spotify Coordinator"
PAGE = Path(__file__).with_name("settings.html")
DASHBOARD_FILE = Path(__file__).with_name("estadisticas.html")
LOG_FILE = Path(__file__).with_name("settings_window.log")
SUMMARY_DAYS = 30
SIZE = (980, 720)
MIN_SIZE = (760, 560)
BACKGROUND = {"dark": "#0a0b0f", "light": "#f3f4f7"}  # mientras carga la página


def available() -> bool:
    """¿Se puede usar esta ventana? (si no, main.py abre la de Tk)."""
    try:
        import webview  # noqa: F401
    except ImportError:
        return False
    return PAGE.is_file()


class SettingsApi:
    """Lo que la página llama con `pywebview.api.<método>()`. Devuelve siempre JSON.

    Solo los métodos públicos se exponen a la página; el estado va en atributos con `_`.
    """

    def __init__(self, config_path: Path = CONFIG_PATH, events_path: Path = EVENTS_PATH,
                 db_path: Path = DB_PATH, dashboard_path: Path = DASHBOARD_FILE) -> None:
        self._config_path = Path(config_path)
        self._events_path, self._db_path = Path(events_path), Path(db_path)
        self._dashboard_path = Path(dashboard_path)
        self._stats_manager: StatisticsManager | None = None
        self._window: Any = None

    def _stats(self) -> StatisticsManager:
        if self._stats_manager is None:  # se crea al primer uso: abrir la ventana va antes
            self._stats_manager = StatisticsManager(self._events_path, self._db_path)
        return self._stats_manager

    # ---- formulario -------------------------------------------------------
    def load(self) -> dict[str, Any]:
        cfg = load_config(self._config_path)
        log.info("Página cargada")  # la página ya corre su JavaScript
        return {
            "form": form_from_config(cfg),
            "defaults": form_from_config(Config()),
            "labels": LABELS,
            "options": {
                "animation_type": list(ANIMATION_LABELS.items()),
                "button_position": list(POSITION_LABELS.items()),
                "theme": list(THEME_LABELS.items()),
                "hotkey_dnd_mode": [(m, DND_MODE_LABELS[m]) for m in HOTKEY_DND_MODES],
                "log_level": [(level, level.capitalize()) for level in LOG_LEVELS],
            },
            "limits": {"duration_ms": [MIN_DURATION_MS, MAX_DURATION_MS],
                       "button_text": MAX_BUTTON_TEXT},
            "hotkeys": self._hotkey_texts(cfg),
            "default_hotkeys": self._hotkey_texts(Config()),
        }

    def _hotkey_texts(self, cfg: Config) -> dict[str, str]:
        return {"hotkey_config": self.describe_hotkey(cfg.hotkeys.config)["text"],
                "hotkey_dnd": self.describe_hotkey(cfg.hotkeys.dnd)["text"]}

    def validate(self, form: dict[str, Any]) -> dict[str, str]:
        """{campo: mensaje} con los errores (vacío si todo vale)."""
        return config_from_form(form)[1]

    def save(self, form: dict[str, Any]) -> dict[str, Any]:
        cfg, errors = config_from_form(form)
        if errors:
            return {"ok": False, "errors": errors}
        try:
            save_config(cfg, self._config_path)
        except OSError as exc:
            log.error("No se pudo guardar %s: %s", self._config_path, exc)
            return {"ok": False, "errors": {},
                    "message": describe_write_error(exc, self._config_path)}
        log.info("Configuración guardada")
        return {"ok": True, "form": form_from_config(cfg)}

    def describe_hotkey(self, text: str) -> dict[str, Any]:
        """"ctrl+alt+s" -> {"ok": True, "value": "ctrl+alt+s", "text": "Ctrl+Alt+S"}."""
        try:
            value = normalize_hotkey(str(text))
        except ValueError as exc:
            return {"ok": False, "value": str(text), "text": str(text), "message": str(exc)}
        return {"ok": True, "value": value, "text": format_hotkey(value) if value else ""}

    # ---- estadísticas -----------------------------------------------------
    def summary(self) -> dict[str, Any]:
        try:
            return {"ok": True, "days": SUMMARY_DAYS,
                    "summary": asdict(self._stats().get_summary(SUMMARY_DAYS))}
        except Exception as exc:  # una base de datos rara no debe impedir configurar
            log.exception("No se pudo calcular el resumen")
            return {"ok": False, "message": str(exc)}

    def open_dashboard(self) -> dict[str, Any]:
        try:
            theme = load_config(self._config_path).ui.theme
            self._stats().generate_html_dashboard(self._dashboard_path, SUMMARY_DAYS, theme)
        except OSError as exc:
            return {"ok": False, "message": describe_write_error(exc, self._dashboard_path)}
        webbrowser.open(self._dashboard_path.resolve().as_uri())
        return {"ok": True}

    def export_csv(self) -> dict[str, Any]:
        import webview

        chosen = self._window.create_file_dialog(
            webview.SAVE_DIALOG, save_filename=f"estadisticas_{date.today():%Y%m%d}.csv",
            file_types=("CSV (*.csv)", "Todos los archivos (*.*)"))
        if not chosen:
            return {"ok": False, "cancelled": True}
        path = Path(chosen if isinstance(chosen, str) else chosen[0])
        try:
            self._stats().export_csv(path, SUMMARY_DAYS)
        except OSError as exc:
            return {"ok": False, "message": describe_write_error(exc, path)}
        return {"ok": True, "name": path.name}

    def clear_old_events(self, days: Any) -> dict[str, Any]:
        try:
            days = int(days)
            if days < 1:
                raise ValueError
        except (TypeError, ValueError):
            return {"ok": False, "message": "Escribe un número de días mayor que 0"}
        try:
            removed = self._stats().clear_old_events(days)
        except TimeoutError:
            return {"ok": False, "message": "La app está escribiendo estadísticas; prueba otra vez"}
        return {"ok": True, "removed": removed}

    # ---- ventana -----------------------------------------------------------
    def close(self) -> None:
        if self._window is not None:
            self._window.destroy()

    def minimize(self) -> None:
        if self._window is not None:
            self._window.minimize()


# ---- una sola ventana -----------------------------------------------------------------------
def _mutex_name(config_path: Path) -> str:
    key = hashlib.sha1(str(config_path.resolve()).lower().encode("utf-8")).hexdigest()[:16]
    return f"Local\\SpotifyCoordinator.settings.{key}"


def find_windows(pids: set[int] | None = None) -> list[int]:
    """Ventanas de esta página (WinForms de pywebview; la de Tk se titula igual), opcionalmente
    solo las de esos procesos."""
    user32 = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _lparam):
        title = ctypes.create_unicode_buffer(256)
        cls = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, title, 256)
        user32.GetClassNameW(hwnd, cls, 256)
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if (title.value == TITLE and cls.value.startswith("WindowsForms")
                and (pids is None or owner.value in pids)):
            found.append(hwnd)
        return True

    user32.EnumWindows(visit, 0)
    return found


def _focus_existing() -> bool:
    user32 = ctypes.windll.user32
    for hwnd in find_windows():
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        return True
    return False


def page_html(theme: str) -> str:
    """settings.html con el tema inicial ya puesto (sin parpadeo al cargar)."""
    html = PAGE.read_text(encoding="utf-8")
    return html.replace('data-theme="dark"', f'data-theme="{theme}"', 1)  # theme ∈ THEMES


def run(api: SettingsApi) -> None:
    import webview

    theme = load_config(api._config_path).ui.theme
    api._window = webview.create_window(
        TITLE, html=page_html(theme), js_api=api, width=SIZE[0], height=SIZE[1],
        min_size=MIN_SIZE, background_color=BACKGROUND.get(theme, BACKGROUND["dark"]),
        frameless=True, easy_drag=False)  # barra de título propia (la nativa sale con el color de Windows)
    webview.start()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--events", type=Path, default=EVENTS_PATH)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--dashboard", type=Path, default=DASHBOARD_FILE)
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO, filename=LOG_FILE if sys.stderr is None else None, filemode="w",
        encoding="utf-8", format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel32.CreateMutexW(None, False, _mutex_name(args.config))
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS: ya está abierta
        _focus_existing()
        return 0
    try:
        run(SettingsApi(args.config, args.events, args.db, args.dashboard))
    except Exception:
        log.exception("No se pudo abrir la ventana de configuración")
        return 1
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(mutex))
    return 0


if __name__ == "__main__":
    sys.exit(main())
