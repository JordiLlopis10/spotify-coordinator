"""Ventana de configuración (ttk, pestañas) que edita y valida config.json.

La conversión formulario <-> Config (`form_from_config` / `config_from_form`) es pura y
se prueba sin Tk. La ventana se crea y se usa desde el hilo de Tk (el mismo que
ButtonUI). También se puede abrir sola: `python config_gui.py`.
"""
from __future__ import annotations

import ctypes
import errno
import logging
import math
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable

from PIL import ImageTk

import ui
from animation_manager import AnimationManager, corner_position, slide_offset
from config import (ANIMATION_TYPES, BUTTON_POSITIONS, CONFIG_PATH, DEFAULT_BUTTON_TEXT,
                    HOTKEY_DND_MODES, LOG_LEVELS, MAX_BUTTON_TEXT, MAX_DURATION_MS,
                    MIN_DURATION_MS, THEMES, AnimationSettings, Config, HotkeySettings,
                    StatisticsSettings, UISettings, clean_app_id, clean_button_text, load_config,
                    save_config)
import study_form
from hotkeys import normalize_hotkey
from i18n import SETTINGS as LANGUAGES
from i18n import N_, _
from statistics_manager import StatisticsManager, format_summary

log = logging.getLogger("config_gui")

TITLE = N_("Configuración · Spotify Coordinator")
PREVIEW_HOLD_MS = 700  # tiempo visible del botón de muestra entre mostrar y ocultar
SUMMARY_DAYS = 30
ERROR_FG = "#c42b1c"
MUTED_FG = "#5f5f5f"

POSITION_LABELS = {
    "bottom_left": N_("Abajo a la izquierda"),
    "bottom_right": N_("Abajo a la derecha"),
    "top_left": N_("Arriba a la izquierda"),
    "top_right": N_("Arriba a la derecha"),
}
ANIMATION_LABELS = {
    "none": N_("Sin animación"),
    "fade": N_("Fundido"),
    "slide": N_("Deslizar"),
    "fade_slide": N_("Fundido + deslizar"),
}
THEME_LABELS = {"dark": N_("Oscuro"), "light": N_("Claro")}
# Los idiomas, cada uno en su idioma (no se traducen): quien no entiende el actual encuentra el suyo.
LANGUAGE_LABELS = {"auto": N_("Automático (el de Windows)"), "es": "Español", "en": "English"}
DND_MODE_LABELS = {
    "session": N_("Hasta que termine el vídeo"),
    "timed_15": N_("15 minutos"),
    "timed_30": N_("30 minutos"),
    "timed_60": N_("1 hora"),
}
SECONDS_FIELDS = {
    "wait_seconds": N_("Espera tras pausar el vídeo (s)"),
    "debounce_seconds": N_("Filtro de parpadeos (s)"),
    "button_timeout_seconds": N_("Autocierre del botón (s)"),
    "poll_seconds": N_("Comprobación de respaldo cada (s)"),
}
LABELS = {
    **SECONDS_FIELDS,
    "button_text": N_("Texto del botón"),
    "video_apps": N_("Apps de vídeo"),
    "spotify_app": N_("App de música"),
    "animation_type": N_("Tipo de animación"),
    "animation_duration_ms": N_("Duración de la animación (ms)"),
    "animation_enabled": N_("Animar el botón"),
    "button_position": N_("Posición del botón"),
    "theme": N_("Tema de las ventanas"),
    "language": N_("Idioma"),
    "log_level": N_("Nivel de detalle del log"),
    "system_tray": N_("Mostrar icono en la bandeja"),
    "show_notifications": N_("Mostrar notificaciones"),
    "statistics_enabled": N_("Recoger estadísticas de uso"),
    "retention_days": N_("Conservar eventos (días)"),
    "auto_cleanup": N_("Borrar automáticamente los eventos antiguos"),
    "hotkey_config": N_("Atajo: abrir esta ventana"),
    "hotkey_dnd": N_("Atajo: No molestar (activar/desactivar)"),
    "hotkey_dnd_mode": N_("Al activarlo con el atajo"),
}
BOOL_FIELDS = ("animation_enabled", "system_tray", "show_notifications", "statistics_enabled",
               "auto_cleanup")
ANIMATION_FIELDS = ("animation_type", "animation_duration_ms", "animation_enabled",
                    "button_position")


# ---- formulario <-> Config (puro) ----------------------------------------------------
def _number_text(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else repr(value)


def form_from_config(cfg: Config) -> dict[str, Any]:
    """Valores del formulario: textos para lo que se escribe, bool para casillas, lista de apps."""
    return {
        **{key: _number_text(getattr(cfg, key)) for key in SECONDS_FIELDS},
        "button_text": (_(cfg.button_text) if cfg.button_text == DEFAULT_BUTTON_TEXT
                        else cfg.button_text),
        "video_apps": list(cfg.video_apps),
        "spotify_app": cfg.spotify_app,
        "animation_type": cfg.ui.animation.type,
        "animation_duration_ms": str(cfg.ui.animation.duration_ms),
        "animation_enabled": cfg.ui.animation.enabled,
        "button_position": cfg.ui.button_position,
        "theme": cfg.ui.theme,
        "language": cfg.ui.language,
        "log_level": cfg.log_level,
        "system_tray": cfg.system_tray,
        "show_notifications": cfg.show_notifications,
        "statistics_enabled": cfg.statistics.enabled,
        "retention_days": str(cfg.statistics.retention_days),
        "auto_cleanup": cfg.statistics.auto_cleanup,
        "hotkey_config": cfg.hotkeys.config,
        "hotkey_dnd": cfg.hotkeys.dnd,
        "hotkey_dnd_mode": cfg.hotkeys.dnd_mode,
        **study_form.form_from_config(cfg),  # v2.0: la ventana Tk no los muestra pero los conserva
    }


def config_from_form(form: dict[str, Any]) -> tuple[Config | None, dict[str, str]]:
    """(Config, {}) si todo es válido; si no, (None, {campo: mensaje})."""
    errors: dict[str, str] = {}

    def positive(key: str) -> float | None:
        text = str(form[key]).strip().replace(",", ".")  # admite coma decimal
        try:
            value = float(text)
        except ValueError:
            errors[key] = _("Escribe un número (p. ej. 1.5)")
            return None
        if not 0 < value < math.inf:
            errors[key] = _("Debe ser mayor que 0")
            return None
        return value

    def integer(key: str, lo: int, hi: int | None = None) -> int | None:
        try:
            value = int(str(form[key]).strip())
        except ValueError:
            errors[key] = _("Escribe un número entero")
            return None
        if value < lo or (hi is not None and value > hi):
            errors[key] = (_("Entre {min} y {max}").format(min=lo, max=hi) if hi is not None
                           else _("Al menos {min}").format(min=lo))
            return None
        return value

    def choice(key: str, options: tuple[str, ...]) -> str | None:
        if form[key] not in options:
            errors[key] = _("Elige una opción de la lista")
            return None
        return form[key]

    seconds = {key: positive(key) for key in SECONDS_FIELDS}
    apps = [clean_app_id(str(a)) for a in form["video_apps"] if str(a).strip()]
    if None in apps:
        errors["video_apps"] = _("Hay un nombre no válido (una línea, sin tabuladores)")
    elif not apps:
        errors["video_apps"] = _("Añade al menos una app de vídeo")
    apps = list(dict.fromkeys(apps))
    spotify = clean_app_id(str(form["spotify_app"]))
    if spotify is None:
        errors["spotify_app"] = (_("No puede estar vacío") if not str(form["spotify_app"]).strip()
                                 else _("Nombre no válido (una línea, sin tabuladores)"))
    text = str(form["button_text"])
    if text == _(DEFAULT_BUTTON_TEXT):  # el de por defecto, traducido: se guarda el original
        text = DEFAULT_BUTTON_TEXT
    if not text.strip():
        errors["button_text"] = _("No puede estar vacío")
    elif clean_button_text(text) is None:
        errors["button_text"] = _("Una sola línea, de hasta {max} caracteres").format(
            max=MAX_BUTTON_TEXT)
    kind = choice("animation_type", ANIMATION_TYPES)
    duration = integer("animation_duration_ms", MIN_DURATION_MS, MAX_DURATION_MS)
    position = choice("button_position", BUTTON_POSITIONS)
    theme = choice("theme", THEMES)
    language = choice("language", LANGUAGES) if "language" in form else "auto"
    level = choice("log_level", LOG_LEVELS)
    retention = integer("retention_days", 1)

    def hotkey(key: str) -> str | None:
        try:
            return normalize_hotkey(str(form[key]))
        except ValueError:
            errors[key] = _("Ejemplo: ctrl+alt+s (vacío = sin atajo)")
            return None

    hotkey_config, hotkey_dnd = hotkey("hotkey_config"), hotkey("hotkey_dnd")
    if hotkey_dnd and hotkey_dnd == hotkey_config:
        errors["hotkey_dnd"] = _("Ya es el atajo de esta ventana")
    dnd_mode = choice("hotkey_dnd_mode", HOTKEY_DND_MODES)
    sections = study_form.sections_from_form(form, errors)
    if errors:
        return None, errors
    return Config(
        **seconds,
        video_apps=tuple(apps),
        spotify_app=spotify,
        button_text=text,
        ui=UISettings(position, AnimationSettings(kind, duration,
                                                  bool(form["animation_enabled"])), theme,
                      language),
        statistics=StatisticsSettings(bool(form["statistics_enabled"]), retention,
                                      bool(form["auto_cleanup"])),
        system_tray=bool(form["system_tray"]),
        show_notifications=bool(form["show_notifications"]),
        log_level=level,
        hotkeys=HotkeySettings(hotkey_config, hotkey_dnd, dnd_mode),
        **sections,
    ), {}


def describe_write_error(exc: OSError, path: Path) -> str:
    """Mensaje para el usuario según la causa (permisos, disco lleno, otra)."""
    if isinstance(exc, PermissionError):
        return _("No hay permiso para escribir {file}.\nComprueba que no esté abierto en otro "
                 "programa ni sincronizándose (OneDrive) y vuelve a intentarlo.\n\nDetalle: "
                 "{error}").format(file=path.name, error=exc)
    if exc.errno == errno.ENOSPC:
        return _("El disco está lleno: libera espacio y vuelve a intentarlo.")
    return _("No se pudo guardar {file}:\n{error}").format(file=path.name, error=exc)


# ---- ventana -----------------------------------------------------------------------
class ConfigGUI:
    def __init__(self, master: tk.Misc, config_path: Path = CONFIG_PATH, *,
                 on_apply: Callable[[Config], None] | None = None,
                 stats: StatisticsManager | None = None,
                 on_close: Callable[[], None] | None = None) -> None:
        """`on_apply(cfg)` tras guardar (Guardar o Aplicar) para aplicarla en caliente."""
        self._master = master
        self._path = Path(config_path)
        self._on_apply = on_apply
        self._stats = stats
        self._on_close = on_close
        self._saved = load_config(self._path)
        self._win: tk.Toplevel | None = None
        self._loading = False
        self._preview: tk.Toplevel | None = None
        self._preview_anim: AnimationManager | None = None
        self._preview_after: str | None = None

    @property
    def window(self) -> tk.Toplevel | None:
        return self._win

    def show(self) -> None:
        """Abre la ventana (o la trae al frente si ya está abierta)."""
        if self._win is None:
            self._saved = load_config(self._path)
            self._build()
            self._load(form_from_config(self._saved))
        self._win.deiconify()
        self._win.lift()
        self._win.focus_force()

    def hide(self) -> None:
        if self._win is not None:
            self._win.withdraw()

    def close(self) -> None:
        """Cierra sin guardar (Cancelar, Esc o la X). La ventana se destruye."""
        if self._win is None:
            return
        self._cancel_preview()
        self._win.destroy()
        self._win = None
        if self._on_close is not None:
            self._on_close()

    # ---- acciones -------------------------------------------------------
    def save_and_apply(self) -> bool:
        """Guardar: valida, escribe config.json, aplica y cierra. False si no se guardó."""
        if self._commit() is None:
            return False
        messagebox.showinfo(_("Configuración guardada"), _("Los cambios se han guardado."),
                            parent=self._win)
        self.close()
        return True

    def apply_without_closing(self) -> bool:
        """Aplicar: como Guardar pero sin cerrar; si cambió la animación, la muestra."""
        before = (self._saved.ui.animation, self._saved.ui.button_position)
        cfg = self._commit()
        if cfg is None:
            return False
        self._set_status(_("Cambios guardados y aplicados"))
        if (cfg.ui.animation, cfg.ui.button_position) != before:
            self.preview_animation()
        return True

    def restore_defaults(self) -> None:
        """Pone los valores por defecto en el formulario (no se guardan hasta Guardar/Aplicar)."""
        self._load(form_from_config(Config()))
        self._set_status(_("Valores por defecto cargados (sin guardar)"))

    def preview_animation(self) -> None:
        """Muestra y oculta un botón de muestra con la animación y posición del formulario."""
        form = self.read_form()
        _cfg, errors = config_from_form(form)
        if any(key in errors for key in ANIMATION_FIELDS):
            self._set_status(_("Corrige la animación para verla"))
            return
        settings = AnimationSettings(form["animation_type"], int(form["animation_duration_ms"]),
                                     bool(form["animation_enabled"]))
        self._show_preview(settings, form["button_position"], form["button_text"])

    def _commit(self) -> Config | None:
        cfg, errors = self._validate()
        if cfg is None:
            first = next(iter(errors))
            self._notebook.select(self._tab_of[first])
            lines = "\n".join(f"• {_(LABELS[k])}: {msg}" for k, msg in errors.items())
            messagebox.showerror(_("Revisa la configuración"),
                                 _("Hay valores no válidos:\n\n{lines}").format(lines=lines),
                                 parent=self._win)
            return None
        try:
            save_config(cfg, self._path)
        except OSError as exc:
            log.error("No se pudo guardar %s: %s", self._path, exc)
            messagebox.showerror(_("No se pudo guardar"), describe_write_error(exc, self._path),
                                 parent=self._win)
            return None
        log.info("Configuración guardada en %s", self._path.name)
        self._saved = cfg
        if self._on_apply is not None:
            self._on_apply(cfg)
        return cfg

    # ---- formulario -----------------------------------------------------
    def read_form(self) -> dict[str, Any]:
        # lo que esta ventana no muestra (v2.0) sale de lo guardado, para no perderlo al guardar
        form: dict[str, Any] = form_from_config(self._saved)
        for key, var in self._vars.items():
            value = var.get()
            labels = self._display.get(key)
            if labels is not None:  # combobox con textos traducidos
                value = next((code for code, label in labels.items() if label == value), value)
            form[key] = value
        form["video_apps"] = list(self._apps.get(0, "end"))
        return form

    def _load(self, form: dict[str, Any]) -> None:
        self._loading = True
        try:
            for key, var in self._vars.items():
                labels = self._display.get(key)
                var.set(labels.get(form[key], form[key]) if labels else form[key])
            self._apps.delete(0, "end")
            for app in form["video_apps"]:
                self._apps.insert("end", app)
        finally:
            self._loading = False
        self._validate()

    def _validate(self) -> tuple[Config | None, dict[str, str]]:
        """Valida todo el formulario y muestra cada error junto a su campo."""
        form = self.read_form()
        cfg, errors = config_from_form(form)
        for key, labels in self._error_labels.items():
            for label in labels:
                label.configure(text=errors.get(key, ""))
        for key, widgets in self._widgets.items():
            for widget in widgets:
                widget.state(["invalid"] if key in errors else ["!invalid"])
        can_preview = (not any(k in errors for k in ANIMATION_FIELDS)
                       and bool(form["animation_enabled"]) and form["animation_type"] != "none")
        self._preview_button.state(["!disabled"] if can_preview else ["disabled"])
        return cfg, errors

    def _on_change(self, *_args: Any) -> None:
        if not self._loading:
            self._validate()
            self._set_status("")

    def _set_status(self, text: str) -> None:
        if self._win is not None:
            self._status.set(text)

    # ---- construcción ---------------------------------------------------
    def _build(self) -> None:
        win = self._win = tk.Toplevel(self._master)
        win.title(_(TITLE))
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.bind("<Escape>", lambda _e: self.close())
        self._vars: dict[str, tk.Variable] = {
            key: tk.BooleanVar(win) if key in BOOL_FIELDS else tk.StringVar(win)
            for key in LABELS if key != "video_apps"}
        self._display = {key: {value: _(text) for value, text in labels.items()}
                         for key, labels in (("animation_type", ANIMATION_LABELS),
                                             ("button_position", POSITION_LABELS),
                                             ("hotkey_dnd_mode", DND_MODE_LABELS),
                                             ("theme", THEME_LABELS),
                                             ("language", LANGUAGE_LABELS))}
        self._error_labels: dict[str, list[ttk.Label]] = {}
        self._widgets: dict[str, list[ttk.Widget]] = {}
        self._tab_of: dict[str, int] = {}
        self._rows: dict[ttk.Frame, int] = {}

        outer = ttk.Frame(win, padding=12)
        outer.pack(fill="both", expand=True)
        self._notebook = ttk.Notebook(outer)
        self._notebook.pack(fill="both", expand=True)

        general = self._tab(_("General"))
        for key in ("wait_seconds", "debounce_seconds", "button_timeout_seconds"):
            self._spin(general, key, 0.5, 3600, 0.5)
        self._field(general, "button_text", ttk.Entry(general, width=30,
                                                      textvariable=self._vars["button_text"]))
        self._combo(general, "theme", list(self._display["theme"].values()))
        self._combo(general, "language", list(self._display["language"].values()))

        timing = self._tab(_("Tiempos"))
        self._spin(timing, "poll_seconds", 0.25, 60, 0.25)
        self._spin(timing, "animation_duration_ms", MIN_DURATION_MS, MAX_DURATION_MS, 50)
        self._note(timing, _("La duración de la animación es la misma que en «Botón y animación»."))

        self._build_apps_tab()

        anim = self._tab(_("Botón y animación"))
        self._combo(anim, "animation_type", list(self._display["animation_type"].values()))
        self._spin(anim, "animation_duration_ms", MIN_DURATION_MS, MAX_DURATION_MS, 50)
        self._combo(anim, "button_position", list(self._display["button_position"].values()))
        self._check(anim, "animation_enabled")
        self._preview_button = ttk.Button(anim, text=_("Vista previa"), command=self.preview_animation)
        self._preview_button.grid(row=self._next_row(anim), column=1, sticky="w", pady=(8, 0))

        advanced = self._tab(_("Avanzado"))
        self._combo(advanced, "log_level", list(LOG_LEVELS))
        self._check(advanced, "system_tray")
        self._check(advanced, "show_notifications")
        self._note(advanced, _("«--debug» al arrancar tiene prioridad sobre el nivel de log."))
        for key in ("hotkey_config", "hotkey_dnd"):
            self._field(advanced, key, ttk.Entry(advanced, width=20,
                                                 textvariable=self._vars[key]))
        self._combo(advanced, "hotkey_dnd_mode", list(self._display["hotkey_dnd_mode"].values()))
        self._note(advanced, _("Atajos para todo Windows, p. ej. ctrl+alt+s o ctrl+shift+f9 "
                             "(vacío = sin atajo). Si otro programa ya usa uno, se avisa y "
                             "se sigue sin él."))

        self._build_stats_tab()

        bar = ttk.Frame(outer, padding=(0, 10, 0, 0))
        bar.pack(fill="x")
        ttk.Button(bar, text=_("Restaurar valores por defecto"),
                   command=self.restore_defaults).pack(side="left")
        self._status = tk.StringVar(win)
        ttk.Label(bar, textvariable=self._status, foreground=MUTED_FG).pack(side="left", padx=10)
        ttk.Button(bar, text=_("Guardar"), default="active",
                   command=self.save_and_apply).pack(side="right")
        ttk.Button(bar, text=_("Aplicar"), command=self.apply_without_closing).pack(side="right",
                                                                                padx=6)
        ttk.Button(bar, text=_("Cancelar"), command=self.close).pack(side="right")

        for var in self._vars.values():
            var.trace_add("write", self._on_change)

    def _build_apps_tab(self) -> None:
        tab = self._tab(_("Aplicaciones"))
        row = self._next_row(tab)
        ttk.Label(tab, text=_(LABELS["video_apps"])).grid(row=row, column=0, sticky="nw", pady=4)
        box = ttk.Frame(tab)
        box.grid(row=row, column=1, sticky="w", pady=4)
        self._apps = tk.Listbox(box, height=6, width=28, activestyle="none", exportselection=False)
        self._apps.grid(row=0, column=0, columnspan=2, sticky="w")
        new_app = tk.StringVar(tab)
        entry = ttk.Entry(box, textvariable=new_app, width=20)
        entry.grid(row=1, column=0, sticky="w", pady=(6, 0))

        def add(_event: Any = None) -> None:
            app = new_app.get().strip().lower()
            if app and app not in self._apps.get(0, "end"):
                self._apps.insert("end", app)
                self._on_change()
            new_app.set("")

        def remove() -> None:
            for index in reversed(self._apps.curselection()):
                self._apps.delete(index)
            self._on_change()

        entry.bind("<Return>", add)
        buttons = ttk.Frame(box)
        buttons.grid(row=1, column=1, sticky="w", pady=(6, 0), padx=(6, 0))
        ttk.Button(buttons, text=_("Añadir"), command=add).pack(side="left")
        ttk.Button(buttons, text=_("Quitar"), command=remove).pack(side="left", padx=(6, 0))
        self._error(tab, "video_apps", row)
        self._tab_of["video_apps"] = self._notebook.index("end") - 1
        self._note(tab, _("Se busca el texto dentro del identificador de cada app, en minúsculas. "
                        "Firefox usa un identificador raro: cópialo del log."))
        self._field(tab, "spotify_app", ttk.Entry(tab, width=20,
                                                  textvariable=self._vars["spotify_app"]))

    def _build_stats_tab(self) -> None:
        tab = self._tab(_("Estadísticas"))
        self._check(tab, "statistics_enabled")
        self._spin(tab, "retention_days", 1, 3650, 1)
        self._check(tab, "auto_cleanup")
        actions = ttk.Frame(tab)
        actions.grid(row=self._next_row(tab), column=0, columnspan=3, sticky="w", pady=(10, 0))
        for text, command in ((_("Ver resumen"), self._stats_summary),
                              (_("Exportar CSV…"), self._stats_export_csv),
                              (_("Generar dashboard…"), self._stats_dashboard),
                              (_("Borrar eventos antiguos"), self._stats_clear)):
            button = ttk.Button(actions, text=text, command=command)
            button.pack(side="left", padx=(0, 6))
            if self._stats is None:
                button.state(["disabled"])
        self._note(tab, _("Los datos se guardan solo en este equipo (events.json y stats.db). "
                        "No se registra qué canción suena."))

    # ---- piezas del formulario --------------------------------------------
    def _tab(self, title: str) -> ttk.Frame:
        frame = ttk.Frame(self._notebook, padding=12)
        frame.columnconfigure(2, minsize=220)
        self._notebook.add(frame, text=title)
        return frame

    def _next_row(self, frame: ttk.Frame) -> int:
        row = self._rows.get(frame, 0)
        self._rows[frame] = row + 1
        return row

    def _field(self, frame: ttk.Frame, key: str, widget: ttk.Widget) -> None:
        row = self._next_row(frame)
        ttk.Label(frame, text=_(LABELS[key])).grid(row=row, column=0, sticky="w", pady=4,
                                                padx=(0, 12))
        widget.grid(row=row, column=1, sticky="w", pady=4)
        self._widgets.setdefault(key, []).append(widget)
        self._error(frame, key, row)
        self._tab_of.setdefault(key, self._notebook.index("end") - 1)

    def _error(self, frame: ttk.Frame, key: str, row: int) -> None:
        label = ttk.Label(frame, foreground=ERROR_FG, wraplength=220)
        label.grid(row=row, column=2, sticky="w", padx=(10, 0))
        self._error_labels.setdefault(key, []).append(label)

    def _spin(self, frame: ttk.Frame, key: str, lo: float, hi: float, step: float) -> None:
        self._field(frame, key, ttk.Spinbox(frame, from_=lo, to=hi, increment=step, width=10,
                                            textvariable=self._vars[key]))

    def _combo(self, frame: ttk.Frame, key: str, values: list[str]) -> None:
        self._field(frame, key, ttk.Combobox(frame, values=values, state="readonly", width=24,
                                             textvariable=self._vars[key]))

    def _check(self, frame: ttk.Frame, key: str) -> None:
        ttk.Checkbutton(frame, text=_(LABELS[key]), variable=self._vars[key]).grid(
            row=self._next_row(frame), column=0, columnspan=2, sticky="w", pady=4)

    def _note(self, frame: ttk.Frame, text: str) -> None:
        ttk.Label(frame, text=text, foreground=MUTED_FG, wraplength=460).grid(
            row=self._next_row(frame), column=0, columnspan=3, sticky="w", pady=(8, 0))

    # ---- vista previa -----------------------------------------------------
    def _show_preview(self, settings: AnimationSettings, position: str, text: str) -> None:
        self._cancel_preview()
        top = self._preview = tk.Toplevel(self._win)
        top.withdraw()
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.configure(bg=ui.KEY)
        top.attributes("-transparentcolor", ui.KEY)
        scale = top.winfo_fpixels("1i") / 96.0
        s = lambda v: int(round(v * scale))  # noqa: E731
        font = tkfont.Font(top, family="Segoe UI Semibold", size=10)
        label = text.lstrip("▶ ").strip() or text
        h, pad, close_w = s(ui.HEIGHT), s(ui.PAD), s(30)
        icon_d = h - 2 * pad
        w = pad + icon_d + s(10) + font.measure(label) + s(14) + close_w
        image = ImageTk.PhotoImage(ui._render(w, h, pad, icon_d, close_w, scale, False, False),
                                   master=top)
        canvas = tk.Canvas(top, width=w, height=h, bg=ui.KEY, highlightthickness=0, bd=0)
        canvas.pack()
        canvas.create_image(0, 0, image=image, anchor="nw")
        canvas.create_text(pad + icon_d + s(10), h / 2, text=label, font=font, fill="white",
                           anchor="w")
        canvas.image = image  # evita que el recolector borre la imagen
        x, y = corner_position(position, w, h, ui._work_area(), s(ui.MARGIN))
        offset = slide_offset(position)
        top.geometry(f"{w}x{h}+{x}+{y}")
        anim = self._preview_anim = AnimationManager(settings)

        def finish() -> None:
            if self._preview is top:
                self._cancel_preview()

        def hide() -> None:
            self._preview_after = None
            if self._preview is top:
                anim.animate_hide(top, finish, offset)

        def hold() -> None:
            self._preview_after = top.after(PREVIEW_HOLD_MS, hide)

        anim.animate_show(top, x, y, hold, offset)
        top.deiconify()

    def _cancel_preview(self) -> None:
        anim, self._preview_anim = self._preview_anim, None
        if anim is not None:
            anim.cancel()
        top, self._preview = self._preview, None
        after, self._preview_after = self._preview_after, None
        if top is not None:
            try:
                if after is not None:
                    top.after_cancel(after)
                top.destroy()
            except tk.TclError:
                pass

    @property
    def previewing(self) -> bool:
        return self._preview is not None

    # ---- estadísticas -----------------------------------------------------
    def _stats_summary(self) -> None:
        summary = self._stats.get_summary(SUMMARY_DAYS)
        messagebox.showinfo(_("Estadísticas"), format_summary(summary, SUMMARY_DAYS),
                            parent=self._win)

    def _stats_export_csv(self) -> None:
        path = self._export("csv", _("Exportar estadísticas"), [("CSV", "*.csv")],
                            lambda p: self._stats.export_csv(p, SUMMARY_DAYS))
        if path is not None:
            self._set_status(_("Exportado a {file}").format(file=path.name))

    def _stats_dashboard(self) -> None:
        path = self._export("html", _("Guardar dashboard"), [(_("Página web"), "*.html")],
                            lambda p: self._stats.generate_html_dashboard(p, SUMMARY_DAYS))
        if path is not None:
            webbrowser.open(path.resolve().as_uri())

    def _export(self, ext: str, title: str, types: list[tuple[str, str]],
                write: Callable[[Path], None]) -> Path | None:
        """Pide dónde guardar; si falla, ofrece elegir otra ruta. None si se cancela."""
        while True:
            chosen = filedialog.asksaveasfilename(
                parent=self._win, title=title, defaultextension=f".{ext}",
                filetypes=[*types, (_("Todos los archivos"), "*.*")],
                initialfile=f"estadisticas_{date.today():%Y%m%d}.{ext}")
            if not chosen:
                return None
            path = Path(chosen)
            try:
                write(path)
                return path
            except OSError as exc:
                log.error("No se pudo exportar a %s: %s", path, exc)
                if not messagebox.askretrycancel(
                        _("No se pudo exportar"),
                        describe_write_error(exc, path) + _("\n\n¿Elegir otra ubicación?"),
                        parent=self._win):
                    return None

    def _stats_clear(self) -> None:
        try:
            days = int(str(self._vars["retention_days"].get()).strip())
        except ValueError:
            days = self._saved.statistics.retention_days
        days = max(days, 1)
        if not messagebox.askyesno(_("Borrar eventos antiguos"),
                                   _("¿Borrar los eventos de hace más de {days} días?")
                                   .format(days=days),
                                   parent=self._win):
            return
        removed = self._stats.clear_old_events(days)
        self._stats.aggregate()
        messagebox.showinfo(_("Borrar eventos antiguos"),
                            _("Eventos borrados: {count}").format(count=removed),
                            parent=self._win)


def main() -> None:
    """Abre solo la ventana de configuración, sin el resto de la aplicación."""
    logging.basicConfig(level=logging.INFO)
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    root.withdraw()
    gui = ConfigGUI(root, stats=StatisticsManager(), on_close=root.destroy)
    gui.show()
    root.mainloop()


if __name__ == "__main__":
    main()
