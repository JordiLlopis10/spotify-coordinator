"""Seguridad entre hilos (tarea 19): asyncio, Tk, pystray, atajos y el hilo de estadísticas.

Regla de la app: cada biblioteca solo se toca desde su hilo (Tk en "tk-ui", pystray en
"tray"); los demás hilos encolan. Estos tests llaman desde muchos hilos a la vez y
comprueban dónde acaba ejecutándose cada cosa.
"""
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import given, settings, strategies as st

import system_tray
import ui
from animation_manager import AnimationManager
from config import AnimationSettings, Config, read_config, save_config
from dnd_manager import DoNotDisturbManager
from dnd_state import DoNotDisturbMode as M
from statistics_manager import EventType, StatisticsManager
from system_tray import SystemTrayIcon, TrayStatus


def run_threads(n, target, *args):
    """Lanza n hilos a la vez (con una barrera) y espera a que acaben; relanza sus errores."""
    barrier = threading.Barrier(n)
    errors = []

    def body(i):
        try:
            barrier.wait()
            target(i, *args)
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=body, args=(i,), name=f"otro-{i}") for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert not any(t.is_alive() for t in threads), "algún hilo se quedó bloqueado"
    if errors:
        raise errors[0]


# ---- 19.1 / Property 9: la cola de estadísticas no pierde ni duplica -------------------------
@settings(max_examples=25, deadline=None)
@given(per_thread=st.lists(st.integers(0, 60), min_size=1, max_size=8))
def test_concurrent_events_are_written_exactly_once(per_thread):
    with tempfile.TemporaryDirectory() as tmp:
        stats = StatisticsManager(Path(tmp) / "events.json", Path(tmp) / "stats.db")
        stats.start()  # el hilo de fondo escribe lotes mientras los demás encolan

        def log(i):
            for k in range(per_thread[i]):
                stats.log_event(EventType.BUTTON_SHOWN, {"decision_time": i * 1000 + k})
                if k % 20 == 0:
                    stats.read_events()  # lecturas (con flush) a la vez que se escribe

        run_threads(len(per_thread), log)
        stats.stop()
        ids = [e.metadata["decision_time"] for e in stats.read_events()]
        assert sorted(ids) == sorted(i * 1000 + k for i, n in enumerate(per_thread)
                                     for k in range(n))


# ---- 19.2: la bandeja solo se toca desde su hilo (pystray real) ---------------------------
@pytest.fixture
def real_tray(tmp_path, monkeypatch):
    dnd = DoNotDisturbManager(tmp_path / "dnd_state.json")
    tray = SystemTrayIcon(dnd, on_config=lambda: None, on_stats=lambda: None,
                          on_exit=lambda: None, notifications=False)
    applied = []  # (qué, hilo) de cada llamada a pystray
    real_factory = system_tray.pystray.Icon

    def factory(*args):
        icon = real_factory(*args)
        update_menu = icon.update_menu

        def recorded():
            applied.append(("menu", threading.current_thread().name))
            update_menu()
        icon.update_menu = recorded
        return icon

    tray._factory = factory
    assert tray.start()
    deadline = time.monotonic() + 5
    while not (tray._icon.visible and tray._icon._hwnd):
        assert time.monotonic() < deadline, "el icono no llegó a mostrarse"
        time.sleep(0.02)
    yield tray, dnd, applied
    tray.stop()


def wait_for(check, timeout=3.0):
    deadline = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < deadline
        time.sleep(0.02)


def test_tray_updates_run_on_the_tray_thread(real_tray):
    tray, dnd, applied = real_tray
    applied.clear()

    def hammer(i):
        for k in range(5):
            if i % 3 == 0:
                tray.set_error("fallo" if k % 2 else None)
            elif i % 3 == 1:
                dnd.enable(M.TIMED_15, time.time()) if k % 2 else dnd.disable()
            else:
                tray.refresh()

    run_threads(9, hammer)
    tray.set_error(None)
    dnd.disable()
    wait_for(lambda: tray._calls.empty() and applied)
    time.sleep(0.1)
    assert {thread for _, thread in applied} == {"tray"}
    assert tray._shown[0] is TrayStatus.ACTIVE
    assert tray._icon.icon is tray._images[TrayStatus.ACTIVE]


def test_menu_is_not_rebuilt_while_open(real_tray, monkeypatch):
    tray, _, applied = real_tray
    monkeypatch.setattr(system_tray, "MENU_RETRY_SECONDS", 0.05)
    applied.clear()
    monkeypatch.setattr(system_tray, "menu_open", lambda: True)
    tray.refresh()
    wait_for(lambda: tray._menu_dirty)
    assert applied == []
    monkeypatch.setattr(system_tray, "menu_open", lambda: False)
    # sin más llamadas: el hilo de refresco lo reintenta al poco
    wait_for(lambda: not tray._menu_dirty and applied)
    assert applied[0] == ("menu", "tray")


def test_menu_open_is_false_without_a_menu():
    result = []
    t = threading.Thread(target=lambda: result.append(system_tray.menu_open()))
    t.start()
    t.join()
    assert result == [False]


# ---- 19.4: ButtonUI y su animación solo en el hilo de Tk ----------------------------------
def test_button_commands_from_many_threads_run_on_tk_thread(monkeypatch):
    seen = []

    class Recording(AnimationManager):
        def animate_show(self, *args, **kwargs):
            seen.append(threading.current_thread().name)
            super().animate_show(*args, **kwargs)

        def animate_hide(self, *args, **kwargs):
            seen.append(threading.current_thread().name)
            super().animate_hide(*args, **kwargs)

    monkeypatch.setattr(ui, "AnimationManager", Recording)
    button = ui.ButtonUI("Reanudar", lambda: None, lambda: None, lambda: None,
                         position="top_right", animation=AnimationSettings(duration_ms=50))
    button.start()
    try:
        def spam(i):
            for k in range(4):
                if (i + k) % 2:
                    button.show()
                else:
                    button.hide()
                button.configure(text=f"Reanudar {i}")
                time.sleep(0.01)

        run_threads(6, spam)
        button.hide()
        done = threading.Event()
        button.call(lambda root: done.set())  # la cola es FIFO: todo lo anterior ya pasó
        assert done.wait(5)
    finally:
        button.stop()
    assert seen and set(seen) == {"tk-ui"}


# ---- 19.3: config.json escrito y leído a la vez --------------------------------------------
def test_hot_reload_never_reads_a_half_written_config(tmp_path):
    path = tmp_path / "config.json"
    a, b = Config(wait_seconds=1.0), Config(wait_seconds=7.0, video_apps=("chrome",) * 1)
    save_config(a, path)
    seen = []

    def work(i):
        for k in range(60):
            if i == 0:
                save_config(a if k % 2 else b, path)  # Guardar desde la ventana
            else:
                seen.append(read_config(path))      # recarga en caliente cada 2 s

    run_threads(3, work)
    assert seen and all(c in (a, b) for c in seen), {type(c) for c in seen}


# ---- DND: listeners que vuelven a entrar desde varios hilos ----------------------------------
def test_dnd_concurrent_toggles_do_not_deadlock(tmp_path):
    dnd = DoNotDisturbManager(tmp_path / "dnd_state.json")
    notified = []
    dnd.add_listener(lambda state: (notified.append(state), dnd.is_active(time.time())))

    def toggle(i):
        for k in range(20):
            if (i + k) % 2:
                dnd.enable(M.TIMED_30, time.time())
            else:
                dnd.disable()

    run_threads(8, toggle)
    dnd.disable()
    assert not dnd.is_active(time.time())
    assert notified[-1] is None


def test_refresh_during_a_real_open_menu(real_tray):
    """Menú emergente real abierto en el hilo de la bandeja: un refresco desde otro hilo
    llega (el bucle modal del menú despacha mensajes) pero no destruye el menú visible."""
    import ctypes
    from ctypes import wintypes

    tray, _, applied = real_tray
    user32 = ctypes.windll.user32
    user32.TrackPopupMenuEx.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int,
                                        ctypes.c_int, wintypes.HWND, ctypes.c_void_p]
    TIMERPROC = ctypes.WINFUNCTYPE(None, wintypes.HWND, wintypes.UINT, ctypes.c_size_t,
                                   wintypes.DWORD)
    seen = {}
    done = threading.Event()

    def open_menu(icon):
        hmenu, _ = icon._menu_handle
        ticks = []

        def on_timer(hwnd, msg, timer_id, when):
            ticks.append(1)
            if len(ticks) == 1:
                seen["open"] = system_tray.menu_open()
                applied.clear()
                threading.Thread(target=tray.refresh).start()  # llega con el menú abierto
            elif tray._menu_dirty or len(ticks) > 20:
                seen["dirty"] = tray._menu_dirty
                seen["rebuilt_while_open"] = bool(applied)
                user32.EndMenu()

        proc = TIMERPROC(on_timer)
        timer = user32.SetTimer(None, 0, 50, proc)
        user32.SetForegroundWindow(icon._hwnd)
        user32.TrackPopupMenuEx(hmenu, 0x0100, 10, 10, icon._menu_hwnd, None)  # TPM_RETURNCMD
        user32.KillTimer(None, timer)
        seen["after"] = system_tray.menu_open()
        done.set()

    tray._calls.put(open_menu)
    tray._post(tray._icon)
    assert done.wait(5)
    assert seen == {"open": True, "dirty": True, "rebuilt_while_open": False, "after": False}
    wait_for(lambda: not tray._menu_dirty)  # reconstruido al poco de cerrarse
    assert applied and applied[-1] == ("menu", "tray")
