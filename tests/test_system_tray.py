import logging
import sys
import threading
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from dnd_manager import DoNotDisturbManager
from dnd_state import DoNotDisturbMode, DoNotDisturbState
from system_tray import (COLORS, ICON_SIZE, SystemTrayIcon, TrayStatus, format_minutes,
                         make_icon, status_text, tooltip, transition_notice)

T0 = datetime(2026, 6, 10, 14, 0).timestamp()
M = DoNotDisturbMode


class Clock:
    def __init__(self):
        self.t = T0

    def __call__(self):
        return self.t


class FakeIcon:
    """Sustituto de pystray.Icon: run() bloquea hasta stop(), como el real."""

    def __init__(self, name, icon, title, menu):
        self.name, self.icon, self.title, self.menu = name, icon, title, menu
        self.notifications = []
        self.stopped = threading.Event()
        self.menu_updates = 0

    def run(self):
        self.stopped.wait(5)

    def stop(self):
        self.stopped.set()

    def update_menu(self):
        self.menu_updates += 1

    def notify(self, message, title=None):
        self.notifications.append((title, message))


class Env:
    def __init__(self, tmp_path, **kw):
        self.clock = Clock()
        self.dnd = DoNotDisturbManager(tmp_path / "dnd_state.json", now=T0)
        self.calls = []
        self.icons = []

        def factory(*args):
            icon = FakeIcon(*args)
            self.icons.append(icon)
            return icon

        self.tray = SystemTrayIcon(
            self.dnd, on_config=lambda: self.calls.append("config"),
            on_stats=lambda: self.calls.append("stats"),
            on_exit=lambda: self.calls.append("exit"),
            clock=self.clock, icon_factory=factory, **kw)

    @property
    def icon(self):
        return self.icons[-1]

    def item(self, *path):
        """Busca un elemento del menú por su texto (y submenús)."""
        menu = self.icon.menu
        for i, text in enumerate(path):
            found = [it for it in menu.items if it.text == text]
            assert found, f"no hay '{text}' en {[it.text for it in menu.items]}"
            if i == len(path) - 1:
                return found[0]
            menu = found[0].submenu

    def click(self, *path):
        self.item(*path)(self.icon)


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    assert e.tray.start()
    yield e
    e.tray.stop()


# ---- funciones puras --------------------------------------------------------
def test_icons_are_cached_and_coloured():
    for status in TrayStatus:
        img = make_icon(status)
        assert img.size == (ICON_SIZE, ICON_SIZE)
        r, g, b, a = img.getpixel((ICON_SIZE // 2, 8))  # borde del círculo, sin símbolo
        assert a > 200
        assert "#%02x%02x%02x" % (r, g, b) == COLORS[status]


@pytest.mark.parametrize("minutes, text", [(1, "1 min"), (45, "45 min"), (60, "1 h"),
                                           (80, "1 h 20 min"), (1440, "24 h")])
def test_format_minutes(minutes, text):
    assert format_minutes(minutes) == text


def test_status_texts():
    assert status_text(None, None, T0) == "Activo"
    assert status_text(DoNotDisturbState.start(M.SESSION, T0), None, T0) == \
        "En pausa hasta que termine el vídeo"
    assert status_text(DoNotDisturbState.start(M.UNTIL_TIME, T0, "15:30"), None, T0) == \
        "En pausa hasta las 15:30"
    timed = DoNotDisturbState.start(M.TIMED_30, T0)
    assert status_text(timed, None, T0) == "En pausa (quedan 30 min)"
    assert status_text(timed, None, T0 + 29 * 60 + 30) == "En pausa (quedan 1 min)"
    custom = DoNotDisturbState.start(M.TIMED_CUSTOM, T0, minutes=95)
    assert status_text(custom, None, T0 + 60) == "En pausa (quedan 1 h 34 min)"
    assert status_text(timed, "Spotify no responde", T0) == "Error: Spotify no responde"


def test_tooltip_is_truncated_to_windows_limit():
    assert len(tooltip(None, "x" * 500, T0)) == 127


def test_transition_notices():
    active, timed = (TrayStatus.ACTIVE, None), DoNotDisturbState.start(M.TIMED_15, T0)
    paused = (TrayStatus.PAUSED, timed)
    assert transition_notice(active, paused, None) == ("No molestar activado", "Durante 15 min")
    assert transition_notice(paused, paused, None) is None
    assert transition_notice(paused, active, None)[0] == "Vigilancia reanudada"
    assert transition_notice(active, (TrayStatus.ERROR, None), "sin Spotify") == \
        ("Error", "sin Spotify")
    assert transition_notice((TrayStatus.ERROR, None), active, None)[0] == "Funcionando de nuevo"
    custom = DoNotDisturbState.start(M.TIMED_CUSTOM, T0, minutes=90)
    assert transition_notice(paused, (TrayStatus.PAUSED, custom), None) == \
        ("No molestar activado", "Durante 1 h 30 min")


# ---- icono ------------------------------------------------------------------
def test_starts_active(env):
    assert env.tray.running
    assert env.icon.title == "Spotify Coordinator: Activo"
    assert env.icon.icon is env.tray._images[TrayStatus.ACTIVE]
    assert env.item("Estado: Activo").default


def test_dnd_from_menu_pauses_and_notifies(env):
    env.click("No molestar", "30 minutos")
    assert env.icon.icon is env.tray._images[TrayStatus.PAUSED]
    assert env.icon.title == "Spotify Coordinator: En pausa (quedan 30 min)"
    assert env.icon.notifications == [("No molestar activado", "Durante 30 min")]
    assert env.item("Reanudar ahora").visible


def test_tooltip_counts_down_and_expiry_resumes(env):
    env.click("No molestar", "15 minutos")
    env.clock.t = T0 + 5 * 60
    env.tray.refresh()
    assert env.icon.title.endswith("(quedan 10 min)")
    env.clock.t = T0 + 15 * 60
    env.tray.refresh()
    assert env.icon.icon is env.tray._images[TrayStatus.ACTIVE]
    assert env.icon.notifications[-1][0] == "Vigilancia reanudada"
    assert not env.item("Reanudar ahora").visible


def test_resume_now(env):
    env.click("No molestar", "Hasta que termine el vídeo")
    env.click("Reanudar ahora")
    assert env.dnd.get_state() is None
    assert env.icon.title == "Spotify Coordinator: Activo"


def test_dnd_changed_elsewhere_updates_tray(env):
    """p. ej. desde el menú del botón (otro hilo): llega por el listener del DND."""
    t = threading.Thread(target=lambda: env.dnd.enable(M.UNTIL_TIME, T0, "18:00"))
    t.start()
    t.join()
    assert env.icon.title == "Spotify Coordinator: En pausa hasta las 18:00"
    assert env.item("Estado: En pausa hasta las 18:00")


def test_error_state(env):
    env.tray.set_error("Spotify no responde")
    assert env.icon.icon is env.tray._images[TrayStatus.ERROR]
    assert env.icon.notifications[-1] == ("Error", "Spotify no responde")
    env.tray.set_error(None)
    assert env.icon.icon is env.tray._images[TrayStatus.ACTIVE]
    assert env.icon.notifications[-1][0] == "Funcionando de nuevo"


def test_show_status_item_notifies_current_status(env):
    env.click("Estado: Activo")
    assert env.icon.notifications[-1] == ("Spotify Coordinator", "Activo")


def test_callbacks(env):
    env.click("Configuración…")
    env.click("Estadísticas…")
    env.click("Salir")
    assert env.calls == ["config", "stats", "exit"]
    texts = [it.text for it in env.icon.menu.items]
    assert "Abrir dashboard…" not in texts  # «Estadísticas…» ya abre el dashboard


def test_shortcut_label(tmp_path):
    e = Env(tmp_path)
    assert e.tray.start()
    try:
        e.tray.config_shortcut = "Ctrl+Alt+S"
        e.click("Configuración…\tCtrl+Alt+S")
        assert e.calls == ["config"]
    finally:
        e.tray.stop()


def test_custom_options_only_with_dialog(tmp_path, env):
    texts = [it.text for it in env.item("No molestar").submenu.items]
    assert "Otra duración…" not in texts
    asked = []
    (tmp_path / "otro").mkdir()
    other = Env(tmp_path / "otro", ask_dnd=asked.append)
    assert other.tray.start()
    try:
        other.click("No molestar", "Otra duración…")
        other.click("No molestar", "Hasta las…")
        assert asked == [M.TIMED_CUSTOM, M.UNTIL_TIME]
    finally:
        other.tray.stop()


def test_notifications_can_be_disabled(tmp_path):
    e = Env(tmp_path, notifications=False)
    assert e.tray.start()
    try:
        e.click("No molestar", "1 hora")
        e.tray.show_notification("Hola", "mundo")
        assert e.icon.notifications == []
        e.click("Estado: En pausa (quedan 1 h)")  # pedido explícitamente: sí se muestra
        assert len(e.icon.notifications) == 1
    finally:
        e.tray.stop()


def test_creation_failure_is_reported(tmp_path, caplog):
    def broken(*args):
        raise OSError("Shell_NotifyIcon falló")

    tray = SystemTrayIcon(DoNotDisturbManager(tmp_path / "d.json"), on_config=lambda: None,
                          on_stats=lambda: None, on_exit=lambda: None, icon_factory=broken)
    with caplog.at_level(logging.ERROR, logger="tray"):
        assert not tray.start()
    assert not tray.running
    assert any("No se pudo crear" in r.getMessage() for r in caplog.records)
    tray.refresh()  # sin icono: no hace nada
    tray.stop()


def test_stop_removes_icon_and_joins_threads(tmp_path):
    e = Env(tmp_path)
    assert e.tray.start()
    threads = (e.tray._thread, e.tray._refresher)
    e.tray.stop()
    assert e.icon.stopped.is_set()
    assert not any(t.is_alive() for t in threads)
    assert not e.tray.running
    e.dnd.enable(M.TIMED_15, T0)  # ya parado: el listener no falla


def test_concurrent_refresh(env):
    errors = []

    def worker():
        try:
            for _ in range(50):
                env.tray.refresh()
                env.tray.set_error(None)
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []


# ---- Property 5: el icono refleja siempre el estado lógico ------------------
from hypothesis import given, settings, strategies as st  # noqa: E402

OPS = st.lists(st.one_of(
    st.tuples(st.just("enable"), st.sampled_from([M.SESSION, M.TIMED_15, M.TIMED_30])),
    st.tuples(st.just("disable"), st.none()),
    st.tuples(st.just("error"), st.sampled_from(["SMTC no responde", "Otro fallo"])),
    st.tuples(st.just("error"), st.none()),
    st.tuples(st.just("wait"), st.integers(1, 40 * 60)),
), max_size=12)


@settings(max_examples=40, deadline=None)
@given(ops=OPS)
def test_icon_always_matches_logical_state(ops):
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(Path(tmp))
        assert e.tray.start()
        error = None
        try:
            for op, arg in ops:
                if op == "enable":
                    e.dnd.enable(arg, e.clock())
                elif op == "disable":
                    e.dnd.disable()
                elif op == "error":
                    error = arg
                    e.tray.set_error(arg)
                else:
                    e.clock.t += arg
                    e.tray.refresh()  # lo que hace el hilo de refresco cada pocos segundos
                active = e.dnd.is_active(e.clock())
                expected = (TrayStatus.ERROR if error else
                            TrayStatus.PAUSED if active else TrayStatus.ACTIVE)
                state = e.dnd.get_state() if active else None
                assert e.icon.icon is e.tray._images[expected], (op, arg)
                assert e.icon.title == tooltip(state, error, e.clock())
        finally:
            e.tray.stop()


# ---- v2.0: sesiones de estudio en la bandeja --------------------------------------------------
from study_coordinator import StudyStatus  # noqa: E402
from system_tray import status_of, study_text  # noqa: E402

SUBJECTS = (("IA", ("Agentes", "RAG")), ("Mates", ()))


def study_env(tmp_path, **status):
    holder = {"status": StudyStatus(enabled=True, subjects=SUBJECTS, **status)}
    calls = []
    e = Env(tmp_path, study_status=lambda: holder["status"],
            on_start_study=lambda s, t: calls.append(("start", s, t)),
            on_end_study=lambda: calls.append(("end",)))
    assert e.tray.start()
    return e, holder, calls


def visible_texts(menu):
    return [it.text for it in menu if it.visible]


def test_study_off_looks_like_v1(env):
    assert "Empezar sesión de estudio" not in visible_texts(env.icon.menu)
    assert status_of(None, None, StudyStatus()) is TrayStatus.ACTIVE
    assert study_text(StudyStatus()) == "" and study_text(None) == ""


def test_idle_menu_offers_subjects(tmp_path):
    e, holder, calls = study_env(tmp_path, daily_goal=120, today_minutes=30, streak=4)
    try:
        texts = visible_texts(e.icon.menu)
        assert "Empezar sesión de estudio" in texts and not any(t.startswith("Terminar") for t in texts)
        assert "Hoy: 30/120 min (25 %)" in texts and "Racha: 4 días 🔥" in texts
        start = e.item("Empezar sesión de estudio").submenu
        assert visible_texts(start) == ["IA", "Mates", "Sin categoría"]
        e.click("Empezar sesión de estudio", "IA", "RAG")
        e.click("Empezar sesión de estudio", "Mates")
        e.click("Empezar sesión de estudio", "Sin categoría")
        assert calls == [("start", "IA", "RAG"), ("start", "Mates", ""), ("start", "", "")]
        assert e.icon.icon is e.tray._images[TrayStatus.IDLE]  # gris: sin sesión
    finally:
        e.tray.stop()


def test_studying_menu_icon_and_tooltip(tmp_path):
    e, holder, calls = study_env(tmp_path, active=True, subject="IA", topic="RAG", minutes=45,
                                 focus_score=95, today_minutes=78, daily_goal=120, streak=5)
    try:
        e.tray.refresh()
        assert e.icon.icon is e.tray._images[TrayStatus.ACTIVE]  # verde: estudiando
        assert e.icon.title == ("Spotify Coordinator: Estudiando IA (RAG) · 45 min · enfoque 95 · "
                                "hoy 78/120 min · racha 5")
        assert len(e.icon.title) <= 127
        e.click("Terminar sesión (IA · 45 min)")
        assert calls == [("end",)]
        holder["status"] = StudyStatus(True, True, "IA", "RAG", 0, 46, 95, 79, 120, 5, True, SUBJECTS)
        e.tray.refresh()
        assert e.icon.icon is e.tray._images[TrayStatus.PAUSED]  # amarillo: recordatorio
        holder["status"] = StudyStatus(True, True, "IA", "RAG", 0, 47, 95, 80, 120, 5, False, SUBJECTS)
        before = len(e.icon.notifications)
        e.tray.refresh()
        assert len(e.icon.notifications) == before  # responder el aviso no es «Vigilancia reanudada»
    finally:
        e.tray.stop()


def test_idle_tooltip_with_progress():
    assert study_text(StudyStatus(True, today_minutes=0)) == ""
    assert study_text(StudyStatus(True, today_minutes=75, streak=2)) == "hoy 1 h 15 min · racha 2"
    assert len(tooltip(None, None, T0, StudyStatus(True, True, "x" * 60, "y" * 60, 0, 600, 80,
                                                   600, 900, 300))) == 127


def test_app_icon_is_the_dashboard_logo():
    from system_tray import make_app_icon

    img = make_app_icon(64)
    assert img.size == (64, 64) and img.mode == "RGBA"
    assert img.getpixel((0, 0))[3] == 0                 # esquinas redondeadas, transparentes
    assert img.getpixel((32, 32))[:3] == (255, 255, 255)  # el ▶ blanco
    green, violet = img.getpixel((14, 14)), img.getpixel((50, 50))
    assert green[1] > green[2] and violet[2] > violet[1]  # degradado verde → violeta


def test_notices_use_the_windows_toast_and_fall_back(tmp_path):
    """Los avisos salen como notificación de Windows (con el nombre de la app); si no se puede,
    con el aviso clásico de la bandeja."""
    toasts, ok = [], [True]

    def toast(title, message):
        toasts.append((title, message))
        return ok[0]

    e = Env(tmp_path, toast=toast)
    assert e.tray.start()
    try:
        e.tray.show_notification("App bloqueada", "discord.exe")
        assert toasts == [("App bloqueada", "discord.exe")] and e.icon.notifications == []
        ok[0] = False
        e.tray.show_notification("Otra", "vez")
        assert e.icon.notifications == [("Otra", "vez")]
    finally:
        e.tray.stop()
