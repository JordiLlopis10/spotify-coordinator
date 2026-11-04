"""La app entera de punta a punta (tarea 23): `main.amain()` con sus hilos reales.

Tk, pystray, atajos de teclado, el hilo de estadísticas y el bucle asyncio son los de verdad;
solo SMTC es falso (MockSMTC) y los datos van a una carpeta temporal. Los diálogos modales se
sustituyen por un registro y el reloj de `main` se puede adelantar (No molestar de 30 min).
Abre el botón y un icono en la bandeja unos segundos: `pytest -m "not e2e"` se los salta.
"""
import asyncio
import csv
import ctypes
import json
import logging
import os
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import config_gui
import main
import media
from config import Config, read_config
from config_gui import ANIMATION_LABELS
from dnd_state import DoNotDisturbMode as M
from hotkeys import HotkeyManager
from mock_smtc import PAUSED, PLAYING, MockSMTC
from system_tray import TrayStatus
from ui_harness import UITestHarness

pytestmark = pytest.mark.e2e

# Atajos poco usados para no chocar con los de la copia de la app que esté en marcha.
HOTKEYS = {"config": "ctrl+alt+shift+f22", "dnd": "ctrl+alt+shift+f23", "dnd_mode": "timed_15"}
VK = {"ctrl": 0x11, "alt": 0x12, "shift": 0x10, "f22": 0x85, "f23": 0x86}


def press(*keys):
    user32 = ctypes.windll.user32
    try:
        for k in keys:
            user32.keybd_event(VK[k], 0, 0, 0)
    finally:
        for k in reversed(keys):
            user32.keybd_event(VK[k], 0, 0x0002, 0)  # KEYEVENTF_KEYUP


def wait_for(check, timeout=5.0, what="la condición"):
    deadline = time.monotonic() + timeout
    while True:
        value = check()
        if value:
            return value
        if time.monotonic() > deadline:
            raise AssertionError(f"no se cumplió {what} en {timeout} s")
        time.sleep(0.05)


def base_config(**overrides):
    data = {"wait_seconds": 1, "debounce_seconds": 0.5, "button_timeout_seconds": 60,
            "poll_seconds": 1, "show_notifications": False, "hotkeys": HOTKEYS,
            "ui": {"button_position": "top_right", "language": "es",
                   "animation": {"type": "fade_slide", "duration_ms": 200}}}
    data.update(overrides)
    return json.dumps(data, indent=2)


class RunningApp:
    def __init__(self, tmp_path, monkeypatch, caplog, config_text, settings="tk"):
        self.caplog = caplog
        self.files = main.AppFiles.in_folder(tmp_path)
        if config_text is not None:
            self.files.config.write_text(config_text, encoding="utf-8")
        self.smtc = MockSMTC.install(monkeypatch)
        self.launched = []  # ventanas de configuración nuevas lanzadas (otro proceso)
        if settings == "tk":  # estos tests manejan la ventana Tk, que corre dentro de la app
            monkeypatch.setattr(main.settings_window, "available", lambda: False)
        else:
            monkeypatch.setattr(main.subprocess, "Popen", lambda cmd, **kw: (
                self.launched.append(cmd), SimpleNamespace(poll=lambda: None))[1])
        self.offset = [0.0]  # segundos que se adelanta el reloj de main
        monkeypatch.setattr(main, "time", SimpleNamespace(
            time=lambda: time.time() + self.offset[0],
            monotonic=lambda: time.monotonic() + self.offset[0]))
        self.dialogs = []  # (tipo, título, texto) en vez de diálogos modales
        for name in ("showinfo", "showwarning"):
            monkeypatch.setattr(main.messagebox, name, lambda title, text, _n=name, **kw:
                                self.dialogs.append((_n, title, text)))
        # un juego abierto en el PC que pasa los tests no debe cambiar lo que hacen
        monkeypatch.setattr(main, "fullscreen_app", lambda ignore=(): False)
        self.notices = []  # notificaciones de la bandeja (aunque estén desactivadas)
        monkeypatch.setattr(main, "show_toast", lambda title, message: True)  # nada en pantalla
        real_notify = main.SystemTrayIcon.show_notification
        monkeypatch.setattr(main.SystemTrayIcon, "show_notification",
                            lambda tray, title, message: (self.notices.append((title, message)),
                                                          real_notify(tray, title, message)))
        self.opened = []
        monkeypatch.setattr(main.webbrowser, "open", self.opened.append)
        monkeypatch.setattr(config_gui.webbrowser, "open", self.opened.append)
        self.trays, self.buttons, self.guis = [], [], []
        for name, seen in (("SystemTrayIcon", self.trays), ("ButtonUI", self.buttons),
                           ("ConfigGUI", self.guis)):
            monkeypatch.setattr(main, name, self._recording(getattr(main, name), seen))
        # el bloqueo de webs de la app de prueba no mira el hosts ni la tarea del sistema (que
        # pueden ser los de tu bloqueo de verdad): para ella no hay tarea ni sección en el hosts
        real_coordinator = main.StudyCoordinator

        def coordinator(*args, **kwargs):
            kwargs.setdefault("hosts_task_installed", lambda: False)
            kwargs.setdefault("hosts_section_present", lambda: False)
            return real_coordinator(*args, **kwargs)
        monkeypatch.setattr(main, "StudyCoordinator", coordinator)
        self.error = None
        self.expected_errors = []  # trozos de mensajes de ERROR que el test provoca a propósito
        self.thread = threading.Thread(target=self._run, name="app-main")

    def expect_error(self, fragment):
        self.expected_errors.append(fragment)

    @staticmethod
    def _recording(cls, seen):
        """Subclase que apunta cada instancia que crea main, para poder manejarla."""
        def __init__(obj, *args, **kwargs):
            cls.__init__(obj, *args, **kwargs)
            seen.append(obj)
        return type(cls.__name__, (cls,), {"__init__": __init__})

    def _run(self):
        try:
            asyncio.run(main.amain(self.files))
        except BaseException as exc:
            self.error = exc

    def start(self):
        self.thread.start()
        wait_for(lambda: "Vigilando sesiones multimedia" in self.caplog.text, 10,
                 "que la app arranque")
        if self.trays:
            wait_for(lambda: self.tray._icon is not None and self.tray._icon.visible,
                     what="que aparezca el icono de la bandeja")
        self.harness = UITestHarness(self.button)
        return self

    @property
    def tray(self):
        return self.trays[0]

    @property
    def button(self):
        return self.buttons[0]

    def menu(self, *path):
        """Pulsa un elemento del menú de la bandeja, en el hilo de pystray como el real."""
        items = self.tray._icon.menu.items
        for i, text in enumerate(path):
            found = [it for it in items if it.text.split("\t")[0] == text]
            assert found, f"no hay '{text}' en {[it.text for it in items]}"
            if i < len(path) - 1:
                items = found[0].submenu.items
        done = threading.Event()
        self.tray._in_tray_thread(lambda icon: (found[0](icon), done.set()))
        assert done.wait(5)

    def button_visible(self):
        return self.harness.run(lambda root: bool(root.winfo_viewable()))

    def config_window(self):
        """La ventana de configuración ya abierta (en el hilo de Tk)."""
        wait_for(lambda: self.guis and self.harness.run(
            lambda root: self.guis[-1]._win is not None and
            bool(self.guis[-1]._win.winfo_viewable())), what="que se abra la configuración")
        return self.guis[-1]

    def stop(self):
        if self.thread.is_alive():
            self.menu("Salir")
            self.thread.join(15)
        assert not self.thread.is_alive(), "la app no terminó al pulsar Salir"
        if self.error is not None:
            raise self.error


@pytest.fixture
def make_app(tmp_path, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    apps = []

    def make(config_text=base_config(), settings="tk"):
        apps.append(RunningApp(tmp_path, monkeypatch, caplog, config_text, settings))
        return apps[-1]

    yield make
    for running in apps:
        running.stop()
    expected = [f for running in apps for f in running.expected_errors]
    errors = [r for r in caplog.records if r.levelno >= logging.ERROR
              and not any(f in r.getMessage() for f in expected)]
    assert not errors, [r.getMessage() for r in errors]


# ---- 23.1: uso diario -----------------------------------------------------------------------
def test_daily_use(make_app, tmp_path, monkeypatch):
    app = make_app()
    spotify = app.smtc.add_session("Spotify.exe", PLAYING, title="Canción", artist="Grupo")
    chrome = app.smtc.add_session("chrome.exe", PAUSED)
    app.start()
    assert app.tray._shown[0] is TrayStatus.ACTIVE

    # empieza el vídeo: Spotify se pausa solo
    chrome.set_status(PLAYING)
    wait_for(lambda: spotify.status == PAUSED, what="que se pause Spotify")
    # el vídeo se pausa: aparece el botón (con su animación) y se acepta
    chrome.set_status(PAUSED)
    app.harness.wait_shown(timeout=5)
    app.harness.click("main")
    wait_for(lambda: spotify.status == PLAYING, what="que Spotify reanude")
    app.harness.wait_hidden()
    assert spotify.commands == ["pause", "play"]

    # No molestar 30 min desde la bandeja: Spotify se sigue pausando, pero no hay botón
    app.menu("No molestar", "30 minutos")
    wait_for(lambda: app.tray._shown[0] is TrayStatus.PAUSED)
    assert json.loads(app.files.dnd_state.read_text(encoding="utf-8"))["mode"] == "timed_30"
    chrome.set_status(PLAYING)
    wait_for(lambda: spotify.status == PAUSED)
    chrome.set_status(PAUSED)
    time.sleep(2.5)  # más que wait + debounce
    assert not app.button_visible()

    # pasan 31 minutos: caduca y, como el vídeo sigue en pausa, aparece el botón
    app.offset[0] += 31 * 60
    app.harness.wait_shown(timeout=5)
    wait_for(lambda: app.tray._shown[0] is TrayStatus.ACTIVE)
    app.harness.click("close")
    app.harness.wait_hidden()

    # estadísticas desde la bandeja: abre el dashboard con los datos de este uso
    app.menu("Estadísticas…")
    wait_for(lambda: app.opened, what="que se abra el dashboard")
    assert app.opened[0] == app.files.dashboard.resolve().as_uri()
    html = app.files.dashboard.read_text(encoding="utf-8")
    start = html.index("const DATA = ") + len("const DATA = ")
    month = json.loads(html[start:html.index(";\n", start)])["ranges"]["30"]["summary"]
    assert (month["total_button_shows"], month["total_accepts"], month["total_dismissals"],
            month["dnd_usage_count"]) == (2, 1, 1, 1)

    # exportar CSV desde la ventana de configuración
    export = tmp_path / "export.csv"
    monkeypatch.setattr(config_gui.filedialog, "asksaveasfilename", lambda **kw: str(export))
    app.menu("Configuración…")
    gui = app.config_window()
    app.harness.run(lambda root: gui._stats_export_csv())
    rows = list(csv.reader(export.open(encoding="utf-8")))
    assert rows[0][:3] == ["date", "button_shows", "accepts"]
    assert sum(int(r[1]) for r in rows[1:]) == 2


def test_dnd_hotkey(make_app):
    app = make_app()
    app.smtc.add_session("Spotify.exe", PAUSED)
    app.start()
    press("ctrl", "alt", "shift", "f23")
    wait_for(lambda: app.tray._shown[0] is TrayStatus.PAUSED, what="el No molestar del atajo")
    assert app.tray._shown[1].mode is M.TIMED_15
    press("ctrl", "alt", "shift", "f23")
    wait_for(lambda: app.tray._shown[0] is TrayStatus.ACTIVE)


# ---- 23.2: cambios de configuración -------------------------------------------------------
def test_configuration_changes_from_the_window(make_app):
    app = make_app()
    app.smtc.add_session("Spotify.exe", PAUSED)
    app.start()
    press("ctrl", "alt", "shift", "f22")  # atajo de la configuración
    gui = app.config_window()

    def change(root):
        gui._vars["animation_type"].set(ANIMATION_LABELS["fade"])
        gui._vars["button_text"].set("▶ Seguir con la música")
        gui.preview_animation()
        return gui.save_and_apply()

    assert app.harness.run(change)
    saved = read_config(app.files.config)
    assert saved.ui.animation.type == "fade"
    assert saved.button_text == "▶ Seguir con la música"
    # el botón lo aplica (en su hilo) en cuanto el bucle principal recibe la configuración
    wait_for(lambda: app.harness.run(lambda root: app.button._animation.type == "fade"),
             what="que el botón use la animación nueva")
    assert app.button._text == "Seguir con la música"
    assert app.harness.run(lambda root: gui._win is None)  # Guardar cierra la ventana


def test_config_opens_the_new_settings_window(make_app):
    """Atajo y bandeja lanzan settings_window.py con las rutas de esta app (otro proceso)."""
    app = make_app(settings="web")
    app.start()
    press("ctrl", "alt", "shift", "f22")
    wait_for(lambda: app.launched, what="que se lance la ventana nueva")
    app.menu("Configuración…")
    wait_for(lambda: len(app.launched) == 2)
    cmd = app.launched[0]
    assert Path(cmd[0]).name.lower() == "pythonw.exe" and cmd[1].endswith("settings_window.py")
    args = dict(zip(cmd[2::2], cmd[3::2]))
    assert args == {"--config": str(app.files.config), "--events": str(app.files.events),
                    "--db": str(app.files.db), "--dashboard": str(app.files.dashboard),
                    "--study-state": str(app.files.study_state),
                    "--request": str(app.files.blocking_request),
                    "--result": str(app.files.blocking_result)}
    assert app.guis == []  # no se abrió la de Tk


def test_hand_edited_config_is_reloaded(make_app):
    app = make_app()
    app.start()
    data = json.loads(app.files.config.read_text(encoding="utf-8"))
    data["ui"]["button_position"] = "top_left"
    data["hotkeys"]["dnd"] = ""
    app.files.config.write_text(json.dumps(data), encoding="utf-8")
    wait_for(lambda: app.harness.run(lambda root: app.button._position == "top_left"), 6,
             "la recarga en caliente")
    wait_for(lambda: "Configuración actualizada" in app.caplog.text)
    # un config.json a medio editar no devuelve la app a los valores por defecto
    app.files.config.write_text('{"ui": {"button_position": ', encoding="utf-8")
    time.sleep(main.CONFIG_CHECK_SECONDS + 0.5)
    assert app.harness.run(lambda root: app.button._position) == "top_left"
    app.expect_error("config.json ilegible")


# ---- 23.3: recuperación de errores --------------------------------------------------------
def test_corrupt_config_is_backed_up_and_user_is_told(make_app):
    broken = '{\n  "wait_seconds": 1,\n  "video_apps": ["chrome",]\n}\n'
    app = make_app(broken)
    app.start()
    kind, title, text = wait_for(lambda: app.dialogs, what="el aviso al usuario")[0]
    assert kind == "showwarning"
    assert "línea 3" in text
    backup = app.files.config.with_name("config.json.bak")
    assert backup.read_text(encoding="utf-8") == broken
    assert read_config(app.files.config) == Config()  # nuevo config.json por defecto
    assert app.trays and app.tray._shown[0] is TrayStatus.ACTIVE  # la app funciona


def test_media_controls_unavailable_at_startup(make_app, monkeypatch):
    """SMTC no responde al arrancar: icono rojo, la app sigue y se recupera sola al reintentar."""
    app = make_app()
    smtc = app.smtc
    attempts = []

    async def flaky_request():
        attempts.append(1)
        if len(attempts) == 1:
            raise OSError("RPC server unavailable")
        return smtc

    monkeypatch.setattr(media, "Manager", SimpleNamespace(request_async=flaky_request))
    monkeypatch.setattr(main, "WATCHER_RETRY_SECONDS", 0.5)
    spotify = smtc.add_session("Spotify.exe", PLAYING)
    chrome = smtc.add_session("chrome.exe", PAUSED)
    app.thread.start()
    wait_for(lambda: app.trays and app.tray._shown and app.tray._shown[0] is TrayStatus.ERROR,
             what="el icono rojo")
    wait_for(lambda: app.tray._shown[0] is TrayStatus.ACTIVE, what="la recuperación")
    app.harness = UITestHarness(app.button)
    chrome.set_status(PLAYING)
    wait_for(lambda: spotify.status == PAUSED, what="que funcione tras recuperarse")
    app.expect_error("No se pudo acceder a los controles multimedia")


def test_hotkey_taken_by_another_program(make_app):
    other = HotkeyManager()  # "otro programa" que ya tiene el atajo de la configuración
    assert other.start({HOTKEYS["config"]: lambda: None}) == {HOTKEYS["config"]: True}
    try:
        app = make_app()
        app.start()
        title, message = wait_for(lambda: app.notices, what="el aviso del atajo")[0]
        assert title == "Atajo no disponible"
        assert "Ctrl+Alt+Shift+F22" in message
    finally:
        other.stop()


def test_second_copy_is_refused():
    first = main.acquire_single_instance()  # None si ya corre la app de verdad en este PC
    try:
        assert main.acquire_single_instance() is None
    finally:
        if first is not None:
            ctypes.windll.kernel32.CloseHandle(first)



def test_shortcut_launch_with_the_app_running_says_so(monkeypatch):
    """Doble clic en el acceso directo con la app ya abierta: un aviso, no silencio."""
    shown = []
    monkeypatch.setattr(main, "acquire_single_instance", lambda: None)
    monkeypatch.setattr(main, "already_running_notice", lambda: shown.append(True))
    monkeypatch.setattr(main, "setup_logging", lambda: None)
    monkeypatch.setattr(main, "install_excepthooks", lambda: None)
    monkeypatch.setattr(main.sys, "argv", ["main.py"])
    assert main.main() == 1 and shown == []  # arranque con Windows o run.bat: solo al log
    monkeypatch.setattr(main.sys, "argv", ["main.py", "--shortcut"])
    assert main.main() == 1 and shown == [True]


def test_desktop_shortcut_points_to_the_app(tmp_path):
    import subprocess

    import install_startup

    link = tmp_path / "Spotify Coordinator.lnk"
    install_startup.create(link, shortcut_flag=True)
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:SC_LINK);"
              "$s.TargetPath;$s.Arguments;$s.WorkingDirectory;$s.IconLocation")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True,
                         text=True, env=dict(os.environ, SC_LINK=str(link)), check=True)
    target, args, folder, icon = out.stdout.strip().splitlines()
    assert Path(target).name.lower() == "pythonw.exe"
    assert args == f'"{install_startup.HERE / "main.py"}" --shortcut'
    assert Path(folder) == install_startup.HERE
    assert icon == f"{install_startup.ICON},0" and install_startup.ICON.exists()

# ---- v2.0: una sesión de estudio entera ---------------------------------------------------------
def study_config_text():
    data = json.loads(base_config())
    data["study"] = {"enabled": True, "subjects": {"Desarrollo con IA": ["Agentes"]}}
    data["goals"] = {"daily_minutes": 20}
    return json.dumps(data)


def test_study_session_end_to_end(make_app, monkeypatch):
    import study_dialogs
    from study_stats import session_records

    asked, reminders, summaries = [], [], []

    def fake_ask(root, name, subjects, default, timeout, done, theme):
        asked.append((name, subjects, default))
        done(("Desarrollo con IA", "Agentes"), False)

    def fake_reminder(root, reminder, done, theme, corner):
        reminders.append((reminder.kind, corner))
        done("done")
        return SimpleNamespace(win=SimpleNamespace(winfo_exists=lambda: False))

    monkeypatch.setattr(study_dialogs, "ask_subject", fake_ask)
    monkeypatch.setattr(study_dialogs, "show_reminder", fake_reminder)
    monkeypatch.setattr(study_dialogs, "show_summary",
                        lambda root, summary, theme, corner, on_dashboard: summaries.append(summary))
    monkeypatch.setattr(main.platforms, "window_titles", lambda exes: [])  # no mirar tus ventanas
    app = make_app(study_config_text())
    app.smtc.add_session("Spotify.exe", PAUSED)
    chrome = app.smtc.add_session("chrome.exe", PAUSED, title="Clase 4: agentes",
                                  artist="The Big School")
    app.start()
    wait_for(lambda: app.tray._shown and app.tray._shown[0] is TrayStatus.IDLE,
             what="el icono gris (estudio activado, sin sesión)")

    chrome.set_status(PLAYING)  # la clase empieza: se detecta y se pregunta la asignatura
    wait_for(lambda: asked, timeout=15, what="la pregunta de la asignatura")
    assert asked[0][0] == "The Big School"
    wait_for(lambda: app.tray._shown[0] is TrayStatus.ACTIVE, what="el icono verde (estudiando)")

    app.offset[0] += 21 * 60  # 21 minutos de clase: recordatorio de la vista
    wait_for(lambda: reminders, timeout=10, what="el recordatorio")
    assert reminders[0] == ("eye", "top_left")  # enfrente del botón (arriba a la derecha)

    app.menu("Terminar sesión (Desarrollo con IA · 21 min)")
    wait_for(lambda: summaries, what="el resumen")
    summary = summaries[0]
    assert (summary.subject, summary.topic, summary.platform) == (
        "Desarrollo con IA", "Agentes", "thebigschool")
    assert summary.breaks_done == 1 and summary.minutes >= 20
    assert "Primer paso" in summary.new_achievements
    titles = [t for t, _ in app.notices]
    assert "🎓 Logro: Primer paso" in titles and "🎯 Objetivo del día cumplido" in titles
    (record,) = session_records(main_stats_events(app))
    assert record.subject == "Desarrollo con IA" and record.trigger == "auto"  # empezó sola
    wait_for(lambda: app.tray._shown[0] is TrayStatus.IDLE)


def main_stats_events(app):
    from statistics_manager import StatisticsManager

    return StatisticsManager(app.files.events, app.files.db).read_events()


def test_a_broken_study_assistant_does_not_stop_spotify(make_app, monkeypatch):
    """22.3: un fallo inesperado del asistente va al log (una vez) con un aviso, y la app sigue
    pausando y reanudando Spotify."""
    def broken(*args):
        raise RuntimeError("detector roto")

    monkeypatch.setattr(main.platforms, "detect", broken)
    app = make_app(study_config_text())
    app.expect_error("Error en el asistente de estudio")
    spotify = app.smtc.add_session("Spotify.exe", PLAYING, title="Canción", artist="Grupo")
    chrome = app.smtc.add_session("chrome.exe", PAUSED)
    app.start()
    wait_for(lambda: "detector roto" in app.caplog.text, timeout=15, what="el fallo en el log")
    chrome.set_status(PLAYING)
    wait_for(lambda: spotify.status == PAUSED, what="que Spotify se pause igualmente")
    chrome.set_status(PAUSED)
    app.harness.wait_shown(timeout=5)
    app.harness.click("main")
    wait_for(lambda: spotify.status == PLAYING, what="que Spotify reanude")
    time.sleep(6)  # otra vuelta de detección con el mismo fallo: no se repite
    failures = [r for r in app.caplog.records if "Error en el asistente" in r.getMessage()]
    assert len(failures) == 1 and failures[0].exc_info is not None  # con su traza
    assert [t for t, _ in app.notices].count("Asistente de estudio") == 1


# ---- 24.2-24.5: el asistente de estudio en la app entera ------------------------------------------
def study_config_with(**sections):
    data = json.loads(study_config_text())
    data.update(sections)
    return json.dumps(data)


def ten_oclock_offset():
    """Segundos que hay que adelantar el reloj de main para que sean las 10:00 (hoy o mañana):
    así una sesión de 21 minutos nunca cruza la medianoche, y el reloj solo va hacia delante."""
    from datetime import datetime, timedelta

    now = datetime.now()
    target = now.replace(hour=10, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target.timestamp() - now.timestamp()


def ping_copy(tmp_path):
    """Una copia de ping.exe con un nombre único, y cómo lanzarla (sin ventana, 60 s)."""
    import shutil
    import subprocess
    import uuid

    import distraction_blocker

    exe = tmp_path / f"fsa_e2e_{uuid.uuid4().hex[:8]}.exe"
    shutil.copy(r"C:\Windows\System32\PING.EXE", exe)
    return exe, lambda: subprocess.Popen([str(exe), "-n", "60", "127.0.0.1"],
                                         stdout=subprocess.DEVNULL,
                                         creationflags=distraction_blocker.CREATE_NO_WINDOW)


def menu_texts(app):
    return [i.text(i) if callable(i.text) else i.text for i in app.tray._icon.menu.items]


def end_session_from_tray(app, text):
    """«Terminar sesión (…)» en cuanto la bandeja muestre ese texto (se refresca al momento
    siguiente de adelantar el reloj)."""
    wait_for(lambda: text in menu_texts(app), what=f"«{text}» en la bandeja")
    app.menu(text)


def test_manual_session_from_the_tray_blocks_a_real_app(make_app, monkeypatch, tmp_path):
    """24.2: sesión manual desde la bandeja; una app real de la lista se cierra solo durante la
    sesión."""
    import study_dialogs
    from study_stats import session_records

    summaries = []
    monkeypatch.setattr(study_dialogs, "show_summary",
                        lambda root, summary, theme, corner, on_dashboard: summaries.append(summary))
    exe, launch = ping_copy(tmp_path)
    app = make_app(study_config_with(
        blocking={"enabled": True, "apps": [exe.name], "check_seconds": 1},
        wellness={"enabled": False}))
    app.smtc.add_session("Spotify.exe", PAUSED)
    app.start()
    wait_for(lambda: app.tray._shown[0] is TrayStatus.IDLE, what="el icono gris")
    before = launch()
    try:
        time.sleep(1.5)
        assert before.poll() is None  # sin sesión no se cierra nada
        app.menu("Empezar sesión de estudio", "Desarrollo con IA", "Agentes")
        wait_for(lambda: app.tray._shown[0] is TrayStatus.ACTIVE, what="el icono verde")
        wait_for(lambda: before.poll() is not None, timeout=5, what="que se cierre la app bloqueada")
        wait_for(lambda: any(t == "App bloqueada" and exe.name.lower() in m for t, m in app.notices),
                 what="el aviso de app bloqueada")
        end_session_from_tray(app, "Terminar sesión (Desarrollo con IA · 1 min)")
        wait_for(lambda: summaries, what="el resumen")
        assert summaries[0].app_distractions == 1 and summaries[0].topic == "Agentes"
        after = launch()  # sin sesión otra vez: ya no se bloquea
        time.sleep(2.5)
        assert after.poll() is None
        after.kill()
    finally:
        if before.poll() is None:
            before.kill()
    events = main_stats_events(app)
    (record,) = session_records(events)
    assert record.trigger == "manual" and record.app_distractions == 1
    targets = [e.metadata["target"] for e in events if e.event_type.value == "distraction_blocked"]
    assert targets == [exe.name.lower()]


def test_reminder_snooze_and_do_not_disturb(make_app, monkeypatch):
    """24.3: el recordatorio sale a su hora, «Luego» lo pospone, y con No molestar espera."""
    import study_dialogs

    shown = []

    def fake_reminder(root, reminder, done, theme, corner):
        shown.append((reminder.kind, done))
        return SimpleNamespace(win=SimpleNamespace(winfo_exists=lambda: False))

    monkeypatch.setattr(study_dialogs, "show_reminder", fake_reminder)
    monkeypatch.setattr(study_dialogs, "show_summary", lambda *a, **kw: None)
    app = make_app(study_config_with(wellness={"posture_enabled": False,
                                               "hydration_enabled": False}))
    app.smtc.add_session("Spotify.exe", PAUSED)
    app.start()
    app.menu("Empezar sesión de estudio", "Desarrollo con IA", "Sin tema")
    wait_for(lambda: app.tray._shown[0] is TrayStatus.ACTIVE)

    app.offset[0] += 20 * 60 + 5  # 20 min: vista
    wait_for(lambda: shown, timeout=5, what="el recordatorio de la vista")
    assert shown[0][0] == "eye"
    wait_for(lambda: app.tray._shown[0] is TrayStatus.PAUSED, what="amarillo con el aviso")
    shown.pop()[1]("snoozed")  # «Luego»: vuelve en 5 minutos
    wait_for(lambda: app.tray._shown[0] is TrayStatus.ACTIVE)
    app.offset[0] += 4 * 60
    time.sleep(1)
    assert shown == []
    app.offset[0] += 65
    wait_for(lambda: shown, timeout=5, what="el recordatorio pospuesto")
    shown.pop()[1]("done")

    app.menu("No molestar", "Hasta que termine el vídeo")  # los recordatorios esperan
    app.offset[0] += 21 * 60
    time.sleep(1.5)
    assert shown == []
    app.menu("Reanudar ahora")
    wait_for(lambda: shown, timeout=5, what="el recordatorio tras No molestar")
    shown.pop()[1]("done")
    outcomes = lambda: [e.metadata["outcome"] for e in main_stats_events(app)  # noqa: E731
                        if e.event_type.value == "break_reminder_answered"]
    wait_for(lambda: outcomes() == ["snoozed", "done", "done"], timeout=15,
             what="las tres respuestas en events.json")


def test_achievements_streak_and_goal_over_three_days(make_app, monkeypatch):
    """24.4: tres días seguidos cumpliendo el objetivo (reloj adelantado): logros, racha y
    objetivo en los avisos, la bandeja y el dashboard."""
    import study_dialogs

    monkeypatch.setattr(study_dialogs, "show_summary", lambda *a, **kw: None)
    app = make_app(study_config_with(goals={"daily_minutes": 20, "streak_minimum_minutes": 15},
                                     wellness={"enabled": False}))
    app.offset[0] = ten_oclock_offset()
    app.smtc.add_session("Spotify.exe", PAUSED)
    app.start()
    for day in range(3):
        if day:
            app.offset[0] += 24 * 3600 - 21 * 60  # al día siguiente, a las 10:00
        app.menu("Empezar sesión de estudio", "Desarrollo con IA", "Agentes")
        wait_for(lambda: app.tray._shown[0] is TrayStatus.ACTIVE)
        app.offset[0] += 21 * 60
        wait_for(lambda: sum(t == "🎯 Objetivo del día cumplido" for t, _ in app.notices) == day + 1,
                 timeout=5, what=f"el objetivo del día {day + 1}")
        end_session_from_tray(app, "Terminar sesión (Desarrollo con IA · 21 min)")
        wait_for(lambda: app.tray._shown[0] is TrayStatus.IDLE)
    titles = [t for t, _ in app.notices]
    for achievement in ("🎓 Logro: Primer paso", "✅ Logro: Objetivo cumplido",
                        "🔥 Logro: En marcha"):
        assert titles.count(achievement) == 1, achievement
    texts = menu_texts(app)
    assert "Racha: 3 días 🔥" in texts and "Hoy: 21/20 min (100 %)" in texts, texts

    app.menu("Estadísticas…")
    wait_for(lambda: app.opened, what="el dashboard")
    html = app.files.dashboard.read_text(encoding="utf-8")
    start = html.index("const DATA = ") + len("const DATA = ")
    study = json.loads(html[start:html.index(";\n", start)])["study"]
    # (el dashboard calcula «hoy» con la fecha real, y el test adelantó días: la racha se mira
    # en la bandeja; aquí, que estén las sesiones y los logros)
    assert study["ranges"]["90"]["summary"]["sessions"] == 3
    unlocked = {a["id"] for a in study["achievements"] if a["unlocked_at"]}
    assert {"first_session", "goal_first", "streak_3"} <= unlocked


def test_session_survives_an_app_crash(make_app, monkeypatch):
    """24.5: la app se cierra de golpe con una sesión en marcha; al volver a abrirla se guarda
    lo estudiado (sin el tiempo que estuvo cerrada) y se ofrece continuar."""
    import study_dialogs
    from study_coordinator import StudyCoordinator
    from study_stats import session_records

    resumed = []
    monkeypatch.setattr(study_dialogs, "show_summary", lambda *a, **kw: None)
    monkeypatch.setattr(study_dialogs, "ask_resume",
                        lambda root, session, done, theme: (resumed.append(session), done(True)))
    config_text = study_config_with(wellness={"enabled": False})
    first = make_app(config_text)
    first.smtc.add_session("Spotify.exe", PAUSED)
    first.start()
    first.menu("Empezar sesión de estudio", "Desarrollo con IA", "Agentes")
    wait_for(lambda: first.tray._shown[0] is TrayStatus.ACTIVE)
    first.offset[0] += 10 * 60
    time.sleep(1)  # unas vueltas: la sesión queda guardada en study_state.json
    with monkeypatch.context() as crash:  # «se cierra de golpe»: sin cerrar la sesión
        crash.setattr(StudyCoordinator, "shutdown", lambda self: None)
        first.stop()
    assert json.loads(first.files.study_state.read_text(encoding="utf-8"))["active"]

    second = make_app(config_text)
    second.offset[0] = first.offset[0] + 3600  # se vuelve a abrir una hora después
    second.smtc.add_session("Spotify.exe", PAUSED)
    second.caplog.clear()  # start() espera su «Vigilando…», no el de la primera
    second.start()
    wait_for(lambda: resumed, what="la pregunta de continuar")
    assert (resumed[0].subject, resumed[0].topic) == ("Desarrollo con IA", "Agentes")
    wait_for(lambda: second.tray._shown[0] is TrayStatus.ACTIVE, what="la sesión continuada")
    (recovered,) = session_records(main_stats_events(second))
    assert recovered.trigger == "recovered" and 9 <= recovered.minutes <= 11  # sin la hora perdida
    second.offset[0] += 5 * 60
    end_session_from_tray(second, "Terminar sesión (Desarrollo con IA · 5 min)")
    wait_for(lambda: len(session_records(main_stats_events(second))) == 2, what="la sesión nueva")


def test_no_button_over_a_fullscreen_game(make_app, monkeypatch):
    """Con un juego a pantalla completa Spotify se pausa igual, pero el botón espera a que acabe."""
    playing, asked = [True], []

    def in_game(ignore=()):
        asked.append(set(ignore))
        return playing[0]

    app = make_app()
    monkeypatch.setattr(main, "fullscreen_app", in_game)
    spotify = app.smtc.add_session("Spotify.exe", PLAYING, title="Canción", artist="Grupo")
    chrome = app.smtc.add_session("chrome.exe", PAUSED)
    app.start()
    chrome.set_status(PLAYING)
    wait_for(lambda: spotify.status == PAUSED, what="que Spotify se pause igualmente")
    chrome.set_status(PAUSED)
    time.sleep(2.5)  # más que wait + debounce
    assert not app.button_visible()
    assert "chrome.exe" in asked[-1]  # el navegador no cuenta: ahí el botón hace falta
    playing[0] = False
    app.harness.wait_shown(timeout=5)
