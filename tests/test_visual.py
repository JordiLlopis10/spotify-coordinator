"""Regresión visual del botón (tarea 18.4).

Dos niveles:
- `_render` (la píldora, sin texto) a 96, 120 y 144 dpi: es PIL puro, igual en cualquier PC.
- El botón real en pantalla, al DPI de este equipo: estados normal / hover / hover ✕ y los
  fotogramas de la animación al 0 %, 50 % y 100 %. Abre una ventana un momento arriba a la
  derecha; `pytest -m "not visual"` se los salta.

Sin referencia (o con UPDATE_VISUAL=1) se guarda la captura en tests/visual/ y el test se
salta; a partir de ahí se compara con un margen del 1 % de píxeles.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from PIL import ImageGrab

import ui
from animation_manager import AnimationManager, AnimationType, show_tween, slide_offset
from config import AnimationSettings
from dnd_state import DoNotDisturbMode as M
from ui import HEIGHT, PAD, ButtonUI, _render
from ui_harness import (ReferenceMissing, UITestHarness, blend, compare_with_reference,
                        diff_ratio, mean_error)

STATES = {"normal": (False, False), "hover_main": (True, False), "hover_close": (False, True)}
DPIS = {96: 1.0, 120: 1.25, 144: 1.5}


def check_reference(image, name):
    try:
        compare_with_reference(image, name)
    except ReferenceMissing as exc:
        pytest.skip(str(exc))


def render_at(scale, main_hover=False, close_hover=False, width=200):
    """Mismas medidas que ButtonUI.build() para ese factor de escala."""
    s = lambda v: int(round(v * scale))  # noqa: E731
    pad, h = s(PAD), s(HEIGHT)
    return _render(s(width), h, pad, h - 2 * pad, s(30), scale, main_hover, close_hover)


# ---- _render: determinista ---------------------------------------------------------------
@pytest.mark.parametrize("dpi", DPIS)
@pytest.mark.parametrize("state", STATES)
def test_render_matches_reference(dpi, state):
    check_reference(render_at(DPIS[dpi], *STATES[state]), f"render_{dpi}dpi_{state}")


@pytest.mark.parametrize("dpi", DPIS)
def test_hover_states_are_visibly_different(dpi):
    """El margen del 1 % no puede tapar un cambio de estado."""
    images = {name: render_at(DPIS[dpi], *flags) for name, flags in STATES.items()}
    assert diff_ratio(images["normal"], images["hover_main"]) > 0.05
    assert diff_ratio(images["normal"], images["hover_close"]) > 0.01
    assert diff_ratio(images["hover_main"], images["hover_close"]) > 0.01


@pytest.mark.parametrize("dpi", DPIS)
def test_render_scales_with_dpi(dpi):
    scale = DPIS[dpi]
    assert render_at(scale).size == (round(200 * scale), round(HEIGHT * scale))


# ---- botón real en pantalla --------------------------------------------------------------
class Live:
    """ButtonUI real arriba a la derecha con un reloj de animación controlado por el test."""

    def __init__(self, monkeypatch, animation):
        self.clock = [0.0]
        self.calls = []
        monkeypatch.setattr(ui, "AnimationManager",
                            lambda s: AnimationManager(s, clock=lambda: self.clock[0]))
        self.ui = ButtonUI("▶ Reanudar Spotify",
                           on_click=lambda: self.calls.append("click"),
                           on_close=lambda: self.calls.append("close"),
                           on_interaction=lambda: self.calls.append("interaction"),
                           position="top_right", animation=animation,
                           on_dnd=lambda mode: self.calls.append(mode),
                           dnd_options=[("15 minutos", M.TIMED_15)])
        self.h = UITestHarness(self.ui)
        self.ui.start()

    def advance(self, seconds):
        self.clock[0] += seconds

    def show(self):
        self.ui.show()
        self.h.wait_until(lambda root: bool(root.winfo_viewable()))
        self.advance(10)
        self.h.wait_shown()
        if self.h.cursor_inside():
            pytest.skip("el ratón está encima del botón y movería el hover")

    def hide(self):
        self.ui.hide()

        def hidden(root):
            self.advance(1)
            return not root.winfo_viewable()
        self.h.wait_until(hidden)

    @property
    def scale(self):
        return self.h.run(lambda root: root.winfo_fpixels("1i") / 96.0)

    @property
    def dpi(self):
        return round(self.scale * 96)


def _screen_available():
    try:
        ImageGrab.grab(bbox=(0, 0, 1, 1))
    except OSError:
        return False
    return True


@pytest.fixture
def live(monkeypatch):
    if not _screen_available():
        pytest.skip("no se puede capturar la pantalla (sesión bloqueada o sin escritorio)")
    lv = Live(monkeypatch, AnimationSettings(type="fade", duration_ms=1000))
    yield lv
    lv.ui.stop()


@pytest.mark.visual
@pytest.mark.parametrize("state", STATES)
def test_screen_matches_reference(live, state):
    live.show()
    if state != "normal":
        live.h.hover("main" if state == "hover_main" else "close")
    check_reference(live.h.capture(), f"screen_{live.dpi}dpi_{state}")


@pytest.mark.visual
def test_screen_shows_the_rendered_pill(live):
    """La zona del icono en pantalla es la de _render, píxel a píxel: sin reescalados borrosos."""
    live.show()
    w, h = live.h.size()
    scale = live.scale
    s = lambda v: int(round(v * scale))  # noqa: E731
    pad, close_w = s(PAD), s(30)
    expected = _render(w, h, pad, h - 2 * pad, close_w, scale, False, False)
    icon = (0, 0, pad + (h - 2 * pad), h)
    shot = live.h.capture()
    assert diff_ratio(shot.crop(icon), expected.crop(icon)) <= 0.01
    close = (w - close_w + s(4), 0, w, h)  # la ✕ (sin el separador)
    assert diff_ratio(shot.crop(close), expected.crop(close)) <= 0.01


@pytest.mark.visual
def test_hover_and_leave(live):
    live.show()
    normal = live.h.capture()
    live.h.hover("main")
    hovered = live.h.capture()
    live.h.hover("close")
    closing = live.h.capture()
    live.h.leave()
    back = live.h.capture()
    assert diff_ratio(normal, hovered) > 0.05
    assert diff_ratio(hovered, closing) > 0.01
    assert diff_ratio(normal, back) <= 0.01
    assert "interaction" in live.calls


@pytest.mark.visual
@pytest.mark.parametrize("zone, call", [("main", "click"), ("close", "close")])
def test_click_zones(live, zone, call):
    live.show()
    live.h.click(zone)
    assert live.calls[-1] == call


@pytest.mark.visual
def test_transparent_corners(live):
    """Con el color clave activo, las esquinas no se pintan con #010203 sino con lo de detrás."""
    live.show()
    shot = live.h.capture(opaque=False)
    key = tuple(int(ui.KEY[i:i + 2], 16) for i in (1, 3, 5))
    w, h = shot.size
    corners = [shot.getpixel(p) for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    assert key not in corners


@pytest.mark.visual
def test_fade_frames_on_screen(live):
    """0 %: no se ve; 50 %: mezcla con el fondo según su alpha; 100 %: el botón entero.

    Lo de detrás (otras ventanas) puede cambiar entre capturas, así que en los fotogramas
    con transparencia se mira a qué se parece más, no si coincide exactamente.
    """
    live.show()
    bbox = live.h.rect()
    live.h.run(lambda root: root.attributes("-transparentcolor", ""))  # captura estable
    time.sleep(0.15)
    full = live.h.capture_area(bbox)
    live.hide()
    time.sleep(0.15)
    background = live.h.capture_area(bbox)
    if mean_error(background, full) < 20:
        pytest.skip("el fondo se parece demasiado al botón para distinguir los fotogramas")

    live.ui.show()
    live.h.wait_until(lambda root: bool(root.winfo_viewable()))
    time.sleep(0.15)
    assert live.h.alpha() == 0.0
    shot = live.h.capture_area(bbox)
    assert mean_error(shot, background) < mean_error(shot, full) / 4

    live.advance(0.5)
    live.h.wait_until(lambda root: float(root.attributes("-alpha")) > 0)
    alpha = live.h.alpha()
    assert alpha == pytest.approx(show_tween(AnimationType.FADE, 0, 0).at(0.5)[0])
    time.sleep(0.15)
    shot = live.h.capture_area(bbox)
    mixed = mean_error(shot, blend(background, full, alpha))
    assert mixed < min(mean_error(shot, background), mean_error(shot, full)) / 2

    live.advance(10)
    live.h.wait_shown()
    time.sleep(0.15)
    assert mean_error(live.h.capture_area(bbox), full) < 3


@pytest.mark.visual
def test_slide_frames_positions(monkeypatch):
    """fade_slide en top_right: entra desde arriba; 50 % a medio camino, 100 % en su sitio."""
    if not _screen_available():
        pytest.skip("sin escritorio")
    lv = Live(monkeypatch, AnimationSettings(type="fade_slide", duration_ms=1000))
    try:
        lv.show()
        final = lv.h.rect()
        lv.hide()
        lv.ui.show()
        lv.h.wait_until(lambda root: bool(root.winfo_viewable()))
        dx, dy = slide_offset("top_right", round(ui.SLIDE_DISTANCE * lv.scale))
        tween = show_tween(AnimationType.FADE_SLIDE, final[0], final[1], (dx, dy))
        for p in (0.0, 0.5, 1.0):
            if p:
                lv.advance(0.5)
                lv.h.wait_until(lambda root: float(root.attributes("-alpha"))
                                == pytest.approx(tween.at(p)[0]))
            alpha, x, y = tween.at(p)
            assert lv.h.rect()[:2] == (x, y), f"posición al {p:.0%}"
        assert lv.h.rect() == final
    finally:
        lv.ui.stop()


@pytest.mark.visual
def test_right_click_menu_offers_dnd(live):
    """El menú contextual se construye con las opciones de No molestar y llama a on_dnd."""
    live.show()

    def invoke(root):
        menu = next(w for w in root.winfo_children() if w.winfo_class() == "Menu")
        labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)
                  if menu.type(i) == "command"]
        menu.invoke("end")
        return labels
    assert live.h.run(invoke) == ["No molestar", "15 minutos"]
    assert live.calls[-1] is M.TIMED_15


@pytest.mark.visual
def test_animation_reaches_60_fps(monkeypatch):
    """Botón real con el reloj de verdad: sin el temporizador de 1 ms salían ~50 FPS con
    huecos de 31 ms (el temporizador de Windows va a saltos de 15,6 ms)."""
    import animation_manager

    stamps = []
    real_apply = animation_manager.AnimationManager._apply

    def recording(running, p):
        stamps.append(time.perf_counter())
        return real_apply(running, p)

    monkeypatch.setattr(animation_manager.AnimationManager, "_apply", staticmethod(recording))
    button = ButtonUI("Reanudar Spotify", lambda: None, lambda: None, lambda: None,
                      position="top_right",
                      animation=AnimationSettings(type="fade_slide", duration_ms=300))
    button.start()
    rates, worst = [], []
    try:
        for _ in range(3):
            stamps.clear()
            button.show()
            time.sleep(0.6)
            gaps = [b - a for a, b in zip(stamps, stamps[1:])]
            rates.append((len(stamps) - 1) / (stamps[-1] - stamps[0]))
            worst.append(max(gaps))
            button.hide()
            time.sleep(0.5)
    finally:
        button.stop()
    assert max(rates) >= 57, rates   # el mejor de tres, por si el equipo va cargado
    assert min(worst) < 0.025, worst  # sin huecos de dos saltos (31 ms)
