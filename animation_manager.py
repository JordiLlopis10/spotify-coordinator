"""Animaciones de mostrar/ocultar el botón (fade, slide, fade_slide) a ~60 FPS con easing.

Cada animación interpola opacidad (`-alpha`) y posición (`geometry("+x+y")`) entre un
estado inicial y uno final, en función del tiempo transcurrido (no del número de
fotogramas), con ease-out. Se llama siempre desde el hilo de Tk; los fotogramas se
programan con `window.after()`. El reloj se inyecta para poder probarlo.

Mientras hay una animación en marcha se pide a Windows un temporizador de 1 ms: con el de
serie (saltos de 15,6 ms) `after(16)` espera dos saltos y salen ~50 FPS a tirones.
"""
from __future__ import annotations

import ctypes
import logging
import time
import tkinter as tk
from dataclasses import dataclass
from enum import Enum
from typing import Callable

from config import AnimationSettings

log = logging.getLogger("animation")

FRAME_MS = 16            # ~60 FPS
FRAME_TIMEOUT = 1.0      # s sin fotogramas -> se da la animación por atascada
SLIDE_OFFSET = (0, 60)   # px: por defecto entra/sale desplazándose hacia abajo


def timer_resolution(fine: bool) -> None:
    """timeBeginPeriod(1) / timeEndPeriod(1): cada begin lleva su end (lo cuenta Windows)."""
    try:
        winmm = ctypes.windll.winmm
    except (AttributeError, OSError):  # fuera de Windows
        return
    (winmm.timeBeginPeriod if fine else winmm.timeEndPeriod)(1)


class AnimationType(Enum):
    NONE = "none"
    FADE = "fade"
    SLIDE = "slide"
    FADE_SLIDE = "fade_slide"


def ease_out(t: float) -> float:
    """1 - (1 - t)^2, con t recortado a [0, 1]."""
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 2


def progress(elapsed: float, duration: float) -> float:
    """Fracción [0, 1] de la animación tras `elapsed` segundos."""
    if duration <= 0:
        return 1.0
    return min(max(elapsed / duration, 0.0), 1.0)


@dataclass(frozen=True)
class Tween:
    """De (alpha0, x0, y0) a (alpha1, x1, y1)."""
    alpha0: float
    alpha1: float
    x0: int
    y0: int
    x1: int
    y1: int

    def at(self, p: float) -> tuple[float, int, int]:
        """Valores con ease-out para la fracción p (recortada a [0, 1])."""
        e = ease_out(p)
        return (self.alpha0 + (self.alpha1 - self.alpha0) * e,
                round(self.x0 + (self.x1 - self.x0) * e),
                round(self.y0 + (self.y1 - self.y0) * e))


def show_tween(kind: AnimationType, x: int, y: int,
               offset: tuple[int, int] = SLIDE_OFFSET) -> Tween:
    """Aparecer en (x, y): desde transparente y/o desplazado `offset`."""
    fade = kind in (AnimationType.FADE, AnimationType.FADE_SLIDE)
    dx, dy = offset if kind in (AnimationType.SLIDE, AnimationType.FADE_SLIDE) else (0, 0)
    return Tween(0.0 if fade else 1.0, 1.0, x + dx, y + dy, x, y)


def hide_tween(kind: AnimationType, x: int, y: int,
               offset: tuple[int, int] = SLIDE_OFFSET) -> Tween:
    """Desaparecer desde (x, y): hacia transparente y/o desplazado `offset`."""
    fade = kind in (AnimationType.FADE, AnimationType.FADE_SLIDE)
    dx, dy = offset if kind in (AnimationType.SLIDE, AnimationType.FADE_SLIDE) else (0, 0)
    return Tween(1.0, 0.0 if fade else 1.0, x, y, x + dx, y + dy)


def corner_position(position: str, width: int, height: int,
                    work_area: tuple[int, int, int, int], margin: int) -> tuple[int, int]:
    """Esquina de `position` ("bottom_left", "top_right"...) dentro del área de trabajo."""
    left, top, right, bottom = work_area
    x = left + margin if position.endswith("left") else right - width - margin
    y = top + margin if position.startswith("top") else bottom - height - margin
    return x, y


def slide_offset(position: str, distance: int = SLIDE_OFFSET[1]) -> tuple[int, int]:
    """Desplazamiento del slide: entra/sale por el borde de pantalla más cercano."""
    return (0, -distance) if position.startswith("top") else (0, distance)


class _Running:
    def __init__(self, window: tk.Misc, tween: Tween) -> None:
        self.window = window
        self.tween = tween
        self.after_id: str | None = None
        self.fine_timer = False  # pidió el temporizador de 1 ms y aún no lo devolvió

    def release(self) -> None:
        if self.fine_timer:
            self.fine_timer = False
            timer_resolution(False)


class AnimationManager:
    def __init__(self, settings: AnimationSettings,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._settings = settings
        self._clock = clock
        self._running: _Running | None = None

    def update_config(self, settings: AnimationSettings) -> None:
        """Se aplica a las animaciones siguientes (no a la que esté en curso)."""
        self._settings = settings

    @property
    def kind(self) -> AnimationType:
        return AnimationType(self._settings.type) if self._settings.enabled else AnimationType.NONE

    @property
    def busy(self) -> bool:
        return self._running is not None

    def animate_show(self, window: tk.Tk | tk.Toplevel, final_x: int, final_y: int,
                     on_complete: Callable[[], None],
                     offset: tuple[int, int] = SLIDE_OFFSET) -> None:
        """Lleva la ventana a (final_x, final_y) totalmente visible.

        El primer fotograma se aplica antes de volver: el llamador puede hacer
        `deiconify()` justo después sin que se vea un parpadeo a opacidad completa.
        """
        self._run(window, show_tween(self.kind, final_x, final_y, offset), on_complete)

    def animate_hide(self, window: tk.Tk | tk.Toplevel, on_complete: Callable[[], None],
                     offset: tuple[int, int] = SLIDE_OFFSET) -> None:
        """Desde la posición actual de la ventana; `on_complete` debe ocultarla (withdraw)."""
        x, y = window.winfo_x(), window.winfo_y()
        self._run(window, hide_tween(self.kind, x, y, offset), on_complete)

    def cancel(self) -> None:
        """Detiene la animación en curso dejando la ventana en su estado final.

        No se llama a su `on_complete`: quien cancela es quien decide qué viene después.
        """
        running, self._running = self._running, None
        if running is None:
            return
        if running.after_id is not None:
            try:
                running.window.after_cancel(running.after_id)
            except tk.TclError:
                pass
        running.release()
        self._apply(running, 1.0)

    # ---- interno --------------------------------------------------------
    def _run(self, window: tk.Misc, tween: Tween, on_complete: Callable[[], None]) -> None:
        self.cancel()
        running = _Running(window, tween)
        duration = self._settings.duration_ms / 1000
        if self.kind is AnimationType.NONE or duration <= 0:
            if self._apply(running, 1.0):
                on_complete()
            return
        self._running = running
        timer_resolution(True)
        running.fine_timer = True
        start = last = self._clock()

        def step() -> None:
            nonlocal last
            if self._running is not running:  # cancelada entre fotogramas
                return
            now = self._clock()
            p = progress(now - start, duration)
            if p < 1.0 and now - last > FRAME_TIMEOUT:
                log.error("Animación atascada (%.1f s sin fotogramas); se completa sin animar",
                          now - last)
                p = 1.0
            last = now
            if not self._apply(running, p):
                self._running = None
                running.release()
                return
            if p >= 1.0:
                self._running = None
                running.release()
                on_complete()
                return
            running.after_id = window.after(FRAME_MS, step)

        step()

    @staticmethod
    def _apply(running: _Running, p: float) -> bool:
        """Pinta el fotograma p; False si la ventana ya no existe."""
        alpha, x, y = running.tween.at(p)
        try:
            running.window.attributes("-alpha", alpha)
            running.window.geometry(f"+{x}+{y}")
        except tk.TclError as exc:
            log.debug("Ventana destruida durante la animación: %s", exc)
            return False
        return True
