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
import json
import logging
import sys
import time
import webbrowser
from ctypes import wintypes
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

import distraction_blocker
import platforms
import programs
from app_identity import app_icon, use_app_identity
from config import (CONFIG_PATH, HOTKEY_DND_MODES, LIMITS, LOG_LEVELS, MAX_BUTTON_TEXT,
                    MAX_DURATION_MS, MIN_DURATION_MS, Config, clean_exe, load_config,
                    save_config)
from config_gui import (ANIMATION_LABELS, DND_MODE_LABELS, LABELS, LANGUAGE_LABELS,
                        POSITION_LABELS, THEME_LABELS, config_from_form, describe_write_error,
                        form_from_config)
from hotkeys import format_hotkey, normalize_hotkey
from i18n import N_, _, page_strings, set_language
from gamification import ACHIEVEMENTS, streak, unlocked
from statistics_manager import DB_PATH, EVENTS_PATH, StatisticsManager
from study_session import STATE_PATH
from study_stats import STUDY_EVENTS, aggregate_study, export_study_csv, history_items

log = logging.getLogger("settings")

TITLE = N_("Configuración · Spotify Coordinator")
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
                 db_path: Path = DB_PATH, dashboard_path: Path = DASHBOARD_FILE,
                 study_state_path: Path = STATE_PATH,
                 request_path: Path = distraction_blocker.REQUEST_FILE,
                 result_path: Path = distraction_blocker.RESULT_FILE) -> None:
        self._config_path = Path(config_path)
        self._events_path, self._db_path = Path(events_path), Path(db_path)
        self._dashboard_path = Path(dashboard_path)
        self._study_state_path = Path(study_state_path)
        self._programs: list[dict[str, Any]] | None = None  # list_programs(), una vez
        self._hosts = distraction_blocker.HostsBlocker(request_path, result_path)
        self._stats_manager: StatisticsManager | None = None
        self._window: Any = None

    def _stats(self) -> StatisticsManager:
        if self._stats_manager is None:  # se crea al primer uso: abrir la ventana va antes
            self._stats_manager = StatisticsManager(self._events_path, self._db_path)
        return self._stats_manager

    # ---- formulario -------------------------------------------------------
    def load(self) -> dict[str, Any]:
        """Lo que necesita la página. También al cambiar de idioma: la página vuelve a pedirlo."""
        cfg = load_config(self._config_path)
        set_language(cfg.ui.language)
        log.info("Página cargada")  # la página ya corre su JavaScript

        def options(labels: dict[str, str]) -> list[tuple[str, str]]:
            return [(value, _(text)) for value, text in labels.items()]
        return {
            "form": form_from_config(cfg),
            "defaults": form_from_config(Config()),
            "labels": {key: _(text) for key, text in LABELS.items()},
            "options": {
                "animation_type": options(ANIMATION_LABELS),
                "button_position": options(POSITION_LABELS),
                "theme": options(THEME_LABELS),
                "language": options(LANGUAGE_LABELS),
                "hotkey_dnd_mode": [(m, _(DND_MODE_LABELS[m])) for m in HOTKEY_DND_MODES],
                "log_level": [(level, level.capitalize()) for level in LOG_LEVELS],
            },
            "i18n": page_strings(),
            "limits": {"duration_ms": [MIN_DURATION_MS, MAX_DURATION_MS],
                       "button_text": MAX_BUTTON_TEXT, **{k: list(v) for k, v in LIMITS.items()}},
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
            cfg = load_config(self._config_path)
            self._stats().generate_html_dashboard(self._dashboard_path, SUMMARY_DAYS, cfg.ui.theme,
                                                  cfg if cfg.study.enabled else None)
        except OSError as exc:
            return {"ok": False, "message": describe_write_error(exc, self._dashboard_path)}
        webbrowser.open(self._dashboard_path.resolve().as_uri())
        return {"ok": True}

    def export_csv(self) -> dict[str, Any]:
        import webview

        chosen = self._window.create_file_dialog(
            webview.SAVE_DIALOG, save_filename=f"estadisticas_{date.today():%Y%m%d}.csv",
            file_types=("CSV (*.csv)", _("Todos los archivos") + " (*.*)"))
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
            return {"ok": False, "message": _("Escribe un número de días mayor que 0")}
        try:
            removed = self._stats().clear_old_events(days)
        except TimeoutError:
            return {"ok": False,
                    "message": _("La app está escribiendo estadísticas; prueba otra vez")}
        return {"ok": True, "removed": removed}

    # ---- v2.0: estudio ---------------------------------------------------------
    def detect_now(self, custom: Any = None) -> dict[str, Any]:
        """¿Hay ahora una clase en el navegador o una reunión? Con las palabras clave que haya
        en el formulario (aún sin guardar), para probarlas."""
        cfg = load_config(self._config_path)
        keywords = [k for k in custom if isinstance(k, str)] if isinstance(custom, list)             else list(cfg.study.custom_platforms)
        browsers = {platforms.exe_for_app_id(a) for a in cfg.video_apps} - {""}
        windows = platforms.window_titles(browsers | set(platforms.DESKTOP_MEETINGS))
        found = (platforms.classify([t for exe, t in windows if exe in browsers], keywords)
                 or platforms.classify_meeting(windows))
        return {"platform": found.name if found else None}

    def achievements(self) -> dict[str, Any]:
        """Logros (conseguidos con su fecha y pendientes), racha y horas, para la sección
        Objetivos."""
        cfg = load_config(self._config_path)
        events = self._stats().read_events()
        when, history = unlocked(history_items(events), cfg.goals.streak_minimum_minutes,
                                 cfg.goals.daily_minutes)
        agg = aggregate_study(events)
        s = streak(agg.minutes_by_day(), cfg.goals.streak_minimum_minutes, date.today())
        return {
            "items": [{"id": a.id, "title": _(a.title), "description": _(a.description),
                       "icon": a.icon, "unlocked_at": when.get(a.id)} for a in ACHIEVEMENTS],
            "streak": s.current, "longest": s.longest, "hours": round(history.minutes / 60, 1),
            "sessions": history.sessions,
        }

    def task_status(self) -> dict[str, Any]:
        return {"installed": distraction_blocker.task_installed()}

    def change_task(self, install: bool) -> dict[str, Any]:
        """Instala o quita el permiso del bloqueo de webs (Windows pregunta). Espera a que el
        usuario conteste (hasta 2 min)."""
        install = bool(install)
        if not distraction_blocker.change_task(install):
            return {"ok": False, "installed": distraction_blocker.task_installed(),
                    "message": _("No se pudo pedir el permiso a Windows")}
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            if distraction_blocker.task_installed() == install:
                return {"ok": True, "installed": install}
            time.sleep(0.5)
        installed = distraction_blocker.task_installed()
        return {"ok": installed == install, "installed": installed,
                "message": _("Windows no confirmó el cambio (¿se canceló el aviso?)")}

    def list_programs(self) -> dict[str, Any]:
        """Programas para elegir qué bloquear (menú Inicio + abiertos), con nombre e icono. Se
        leen una vez por ventana: la primera tarda unos segundos."""
        if self._programs is None:
            self._programs = [p.to_dict() for p in programs.list_programs()]
        return {"ok": True, "programs": self._programs}

    def pick_exe(self) -> dict[str, Any]:
        import webview

        chosen = self._window.create_file_dialog(
            webview.OPEN_DIALOG, file_types=(_("Programas") + " (*.exe)",))
        if not chosen:
            return {"ok": False, "cancelled": True}
        name = clean_exe(chosen[0] if not isinstance(chosen, str) else chosen)
        return {"ok": name is not None, "name": name or "",
                "message": "" if name else _("No es un programa .exe válido")}

    def export_study_csv(self) -> dict[str, Any]:
        import webview

        chosen = self._window.create_file_dialog(
            webview.SAVE_DIALOG, save_filename=f"sesiones_{date.today():%Y%m%d}.csv",
            file_types=("CSV (*.csv)", _("Todos los archivos") + " (*.*)"))
        if not chosen:
            return {"ok": False, "cancelled": True}
        path = Path(chosen if isinstance(chosen, str) else chosen[0])
        try:
            export_study_csv(aggregate_study(self._stats().read_events()).records, path)
        except OSError as exc:
            return {"ok": False, "message": describe_write_error(exc, path)}
        return {"ok": True, "name": path.name}

    def delete_study_data(self) -> dict[str, Any]:
        """Borra todo lo de estudio (sesiones, distracciones, descansos, logros, objetivos y la
        sesión guardada) y quita un bloqueo de webs que quedara. Lo de Spotify se queda."""
        try:
            removed = self._stats().delete_events(STUDY_EVENTS)
            self._study_state_path.unlink(missing_ok=True)
        except (OSError, TimeoutError) as exc:
            return {"ok": False, "message": _("No se pudo borrar ({error})").format(error=exc)}
        if distraction_blocker.task_installed() and distraction_blocker.hosts_has_section():
            self._hosts.remove()
        return {"ok": True, "removed": removed}

    def export_profile(self) -> dict[str, Any]:
        import webview

        chosen = self._window.create_file_dialog(
            webview.SAVE_DIALOG, save_filename="perfil_spotify_coordinator.json",
            file_types=(_("Perfil") + " (*.json)",))
        if not chosen:
            return {"ok": False, "cancelled": True}
        path = Path(chosen if isinstance(chosen, str) else chosen[0])
        try:
            save_config(load_config(self._config_path), path)
        except OSError as exc:
            return {"ok": False, "message": describe_write_error(exc, path)}
        return {"ok": True, "name": path.name}

    def import_profile(self) -> dict[str, Any]:
        """Carga un perfil en el formulario (validado); no se guarda hasta pulsar Guardar."""
        import webview

        chosen = self._window.create_file_dialog(webview.OPEN_DIALOG,
                                                 file_types=(_("Perfil") + " (*.json)",))
        if not chosen:
            return {"ok": False, "cancelled": True}
        path = Path(chosen[0] if not isinstance(chosen, str) else chosen)
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            return {"ok": False, "message": _("No es un perfil válido ({error})").format(error=exc)}
        if not isinstance(raw, dict):
            return {"ok": False, "message": _("No es un perfil válido")}
        return {"ok": True, "form": form_from_config(Config.from_dict(raw)), "name": path.name}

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
        if (title.value == _(TITLE) and cls.value.startswith("WindowsForms")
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


def _use_app_icon(window: Any) -> None:
    """La ventana de pywebview (WinForms) llevaría el icono de pythonw.exe: el de la app."""
    try:
        from System.Drawing import Icon  # pythonnet, lo usa pywebview en Windows

        window.native.Icon = Icon(str(app_icon()))
    except Exception as exc:  # noqa: BLE001 - solo es el icono
        log.debug("Sin el icono de la app en la ventana: %s", exc)


def run(api: SettingsApi) -> None:
    import webview

    use_app_identity()
    theme = load_config(api._config_path).ui.theme
    api._window = webview.create_window(
        _(TITLE), html=page_html(theme), js_api=api, width=SIZE[0], height=SIZE[1],
        min_size=MIN_SIZE, background_color=BACKGROUND.get(theme, BACKGROUND["dark"]),
        frameless=True, easy_drag=False)  # barra de título propia (la nativa sale con el color de Windows)
    api._window.events.before_show += lambda: _use_app_icon(api._window)
    webview.start()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--events", type=Path, default=EVENTS_PATH)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--dashboard", type=Path, default=DASHBOARD_FILE)
    parser.add_argument("--study-state", type=Path, default=STATE_PATH)
    parser.add_argument("--request", type=Path, default=distraction_blocker.REQUEST_FILE)
    parser.add_argument("--result", type=Path, default=distraction_blocker.RESULT_FILE)
    args = parser.parse_args(argv)
    set_language(load_config(args.config).ui.language)  # el título de la ventana ya traducido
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
        run(SettingsApi(args.config, args.events, args.db, args.dashboard, args.study_state,
                        args.request, args.result))
    except Exception:
        log.exception("No se pudo abrir la ventana de configuración")
        return 1
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(mutex))
    return 0


if __name__ == "__main__":
    sys.exit(main())
