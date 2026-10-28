"""Banco de pruebas para el botón real (tarea 18.2): capturas, comparación, hover y clic.

ButtonUI vive en su propio hilo de Tk; todo lo que toca Tk pasa por `run()`, que lo ejecuta
allí con `ui.call()` y espera el resultado. Las capturas son de la pantalla de verdad
(PIL.ImageGrab), así que miden lo que vería el usuario: fuentes, DPI y composición de Windows.
"""
from __future__ import annotations

import ctypes
import os
import threading
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageChops, ImageGrab

from ui import KEY

REFERENCE_DIR = Path(__file__).resolve().parent / "visual"
UPDATE = os.environ.get("UPDATE_VISUAL") == "1"  # regenerar las referencias


class UITestHarness:
    def __init__(self, ui) -> None:
        self.ui = ui

    # ---- hilo de Tk -------------------------------------------------------
    def run(self, fn: Callable[[tk.Tk], Any], timeout: float = 5.0) -> Any:
        """`fn(root)` en el hilo de Tk; devuelve su resultado o relanza su excepción."""
        done = threading.Event()
        box: dict[str, Any] = {}

        def task(root: tk.Tk) -> None:
            try:
                box["value"] = fn(root)
            except BaseException as exc:  # se relanza en el hilo del test
                box["error"] = exc
            finally:
                done.set()

        self.ui.call(task)
        if not done.wait(timeout):
            raise TimeoutError("el hilo de Tk no respondió")
        if "error" in box:
            raise box["error"]
        return box.get("value")

    @staticmethod
    def _canvas(root: tk.Tk) -> tk.Canvas:
        return next(w for w in root.winfo_children() if isinstance(w, tk.Canvas))

    def wait_until(self, check: Callable[[tk.Tk], bool], timeout: float = 3.0) -> None:
        end = time.monotonic() + timeout
        while not self.run(check):
            if time.monotonic() > end:
                raise TimeoutError("la condición no se cumplió a tiempo")
            time.sleep(0.02)

    def wait_shown(self, timeout: float = 3.0) -> None:
        """Visible y con la animación de entrada terminada (alpha 1)."""
        self.wait_until(lambda root: bool(root.winfo_viewable())
                        and float(root.attributes("-alpha")) >= 1.0, timeout)

    def wait_hidden(self, timeout: float = 3.0) -> None:
        self.wait_until(lambda root: not root.winfo_viewable(), timeout)

    def rect(self) -> tuple[int, int, int, int]:
        """left, top, right, bottom de la ventana del botón en píxeles de pantalla."""
        def read(root: tk.Tk):
            root.update_idletasks()
            x, y = root.winfo_rootx(), root.winfo_rooty()
            return x, y, x + root.winfo_width(), y + root.winfo_height()
        return self.run(read)

    def size(self) -> tuple[int, int]:
        left, top, right, bottom = self.rect()
        return right - left, bottom - top

    def alpha(self) -> float:
        return self.run(lambda root: float(root.attributes("-alpha")))

    # ---- eventos ----------------------------------------------------------
    def _point(self, root: tk.Tk, zone: str) -> tuple[int, int]:
        """Centro de la zona: "main" (reanudar) o "close" (✕). La ✕ ocupa el final derecho."""
        canvas = self._canvas(root)
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if zone == "main":
            return w // 3, h // 2
        if zone == "close":
            return w - max(4, h // 3), h // 2
        raise ValueError(zone)

    def _event(self, sequence: str, zone: str | None) -> None:
        def fire(root: tk.Tk) -> None:
            canvas = self._canvas(root)
            if zone is None:
                canvas.event_generate(sequence)
            else:
                x, y = self._point(root, zone)
                canvas.event_generate(sequence, x=x, y=y)
            root.update_idletasks()
        self.run(fire)

    def hover(self, zone: str) -> None:
        self._event("<Motion>", zone)

    def leave(self) -> None:
        self._event("<Leave>", None)

    def click(self, zone: str) -> None:
        self._event("<Button-1>", zone)

    def right_click(self, zone: str = "main") -> None:
        self._event("<Button-3>", zone)

    # ---- capturas ---------------------------------------------------------
    def cursor_inside(self) -> bool:
        """Si el ratón real está encima, sus eventos se mezclarían con los simulados."""
        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        left, top, right, bottom = self.rect()
        return left <= pt.x < right and top <= pt.y < bottom

    def capture(self, *, opaque: bool = True, settle: float = 0.15) -> Image.Image:
        """Captura de pantalla del botón.

        `opaque`: quita un momento el color transparente para que las esquinas salgan con
        su color clave y no con lo que haya detrás (escritorio, otras ventanas).
        """
        if opaque:
            self.run(lambda root: root.attributes("-transparentcolor", ""))
        try:
            time.sleep(settle)  # que Windows componga el último fotograma
            bbox = self.rect()
            return ImageGrab.grab(bbox=bbox, all_screens=True).convert("RGB")
        finally:
            if opaque:
                self.run(lambda root: root.attributes("-transparentcolor", KEY))

    def capture_area(self, bbox: tuple[int, int, int, int]) -> Image.Image:
        return ImageGrab.grab(bbox=bbox, all_screens=True).convert("RGB")


# ---- comparación de imágenes ---------------------------------------------------------------
def diff_ratio(a: Image.Image, b: Image.Image, tolerance: int = 8) -> float:
    """Fracción de píxeles en los que algún canal difiere más de `tolerance` (0-255).

    La tolerancia absorbe el ruido del antialiasing; el hover más sutil (fondo #191414 →
    #282828) cambia 20 en el canal que más se mueve.
    """
    if a.size != b.size:
        return 1.0
    r, g, b_ = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).split()
    diff = ImageChops.lighter(ImageChops.lighter(r, g), b_)  # el canal que más cambia
    changed = sum(diff.point(lambda v: 255 if v > tolerance else 0).histogram()[255:])
    return changed / (a.width * a.height)


def mean_error(a: Image.Image, b: Image.Image) -> float:
    """Diferencia media por canal (0-255)."""
    diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
    hist = diff.histogram()
    total = sum(i * n for channel in range(3) for i, n in enumerate(hist[channel * 256:][:256]))
    return total / (a.width * a.height * 3)


def blend(background: Image.Image, foreground: Image.Image, alpha: float) -> Image.Image:
    return Image.blend(background.convert("RGB"), foreground.convert("RGB"), alpha)


class ReferenceMissing(Exception):
    """No había imagen de referencia: se ha guardado la actual."""


def compare_with_reference(image: Image.Image, name: str, threshold: float = 0.01,
                           tolerance: int = 8) -> float:
    """Compara con tests/visual/<name>.png (como mucho `threshold` de píxeles distintos).

    Si falta la referencia (o UPDATE_VISUAL=1) se guarda la actual y se lanza ReferenceMissing
    para que el test se marque como saltado en vez de pasar sin comprobar nada.
    """
    path = REFERENCE_DIR / f"{name}.png"
    if UPDATE or not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path)
        raise ReferenceMissing(f"referencia guardada en {path}")
    reference = Image.open(path)
    ratio = diff_ratio(image, reference, tolerance)
    if ratio > threshold:
        failed = REFERENCE_DIR / "failed" / f"{name}.png"
        failed.parent.mkdir(parents=True, exist_ok=True)
        image.save(failed)
        raise AssertionError(f"{name}: {ratio:.2%} de píxeles distintos (máx. {threshold:.0%});"
                             f" captura en {failed}")
    return ratio
