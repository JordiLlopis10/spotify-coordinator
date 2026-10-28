"""Píldora flotante tkinter (topmost, sin bordes, abajo a la izquierda).

Zona principal: reanudar Spotify. Zona "✕": descartar sin reproducir.
"""
from __future__ import annotations

import ctypes
import logging
import queue
import threading
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes
from typing import Callable

from PIL import Image, ImageDraw, ImageTk

log = logging.getLogger("ui")

MARGIN = 16
KEY = "#010203"          # color transparente (fuera de la píldora)
BG = "#191414"           # negro Spotify
BG_HOVER = "#282828"
GREEN = "#1db954"
GREEN_HOVER = "#1ed760"
CLOSE_FG = "#8a8a8a"
CLOSE_HOVER_BG = "#3a3a3a"
HEIGHT = 36
HEIGHT_TRACK = 46     # con segunda línea (canción)
MAX_TEXT = 240         # ancho máximo del texto en px a 96 dpi
SUBTEXT = "#b3b3b3"
PAD = 6


def _work_area() -> tuple[int, int, int, int]:
    """Área de trabajo (sin barra de tareas): left, top, right, bottom."""
    rect = wintypes.RECT()
    SPI_GETWORKAREA = 0x0030
    if ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        return rect.left, rect.top, rect.right, rect.bottom
    user32 = ctypes.windll.user32
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def _render(w: int, h: int, pad: int, icon_d: int, close_w: int, scale: float,
            main_hover: bool, close_hover: bool) -> Image.Image:
    """Píldora con antialiasing mejorado: se dibuja a SS× y se reduce (tk Canvas no suaviza)."""
    SS = 8  # Aumentado de 4 a 8 para bordes más suaves
    img = Image.new("RGBA", (w * SS, h * SS), (1, 2, 3, 0))
    d = ImageDraw.Draw(img)
    pill = BG_HOVER if main_hover or close_hover else BG
    # Usar rounded_rectangle con antialiasing mejorado
    d.rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), radius=h * SS // 2, fill=pill)
    # círculo verde + triángulo de play
    top = (h - icon_d) / 2
    d.ellipse((pad * SS, top * SS, (pad + icon_d) * SS, (top + icon_d) * SS),
              fill=GREEN_HOVER if main_hover else GREEN)
    cx, cy, t = (pad + icon_d / 2) * SS, h * SS / 2, icon_d * 0.22 * SS
    d.polygon([(cx - t * 0.7, cy - t * 1.3), (cx - t * 0.7, cy + t * 1.3), (cx + t * 1.3, cy)],
              fill="white")
    # separador y botón ✕
    sep = (w - close_w) * SS
    d.line((sep, (top + 3 * scale) * SS, sep, (top + icon_d - 3 * scale) * SS), fill="#3a3a3a",
           width=max(SS, int(scale * SS)))
    x1, y1 = sep + 3 * scale * SS, (top + scale) * SS
    x2, y2 = (w - 7 * scale) * SS, (top + icon_d - scale) * SS
    d.ellipse((x1, y1, x2, y2), fill=CLOSE_HOVER_BG if close_hover else pill)
    mx, my, k = (x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) * 0.18
    fg = "white" if close_hover else CLOSE_FG
    lw = int(1.6 * SS * scale)
    d.line((mx - k, my - k, mx + k, my + k), fill=fg, width=lw)
    d.line((mx - k, my + k, mx + k, my - k), fill=fg, width=lw)
    # Reducir con LANCZOS para máxima calidad
    img_resized = img.resize((w, h), Image.LANCZOS)
    # Convertir a RGB con KEY como fondo
    final = Image.new("RGB", (w, h), KEY)
    final.paste(img_resized, (0, 0), img_resized)
    return final


class ButtonUI:
    """Ejecuta Tk en su propio hilo; show()/hide() son seguras desde cualquier hilo."""

    def __init__(self, text: str, on_click: Callable[[], None],
                 on_close: Callable[[], None],
                 on_interaction: Callable[[], None]) -> None:
        self._text = text.lstrip("▶ ").strip() or text
        self._on_click = on_click
        self._on_close = on_close
        self._on_interaction = on_interaction
        self._cmds: queue.Queue[tuple[str, str | None]] = queue.Queue()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="tk-ui", daemon=True)

    def start(self) -> None:
        self._thread.start()
        self._ready.wait(5)

    def show(self, track: str | None = None) -> None:
        """track: "Artista — Canción" que se mostrará como información (sin interacción)."""
        self._cmds.put(("show", track))

    def hide(self) -> None:
        self._cmds.put(("hide", None))

    def stop(self) -> None:
        self._cmds.put(("quit", None))

    # ---- hilo de Tk -----------------------------------------------------
    def _run(self) -> None:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass
        root = tk.Tk()
        root.withdraw()
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg=KEY)
        root.attributes("-transparentcolor", KEY)

        scale = root.winfo_fpixels("1i") / 96.0
        s = lambda v: int(round(v * scale))  # noqa: E731
        font = tkfont.Font(family="Segoe UI Semibold", size=10)
        small = tkfont.Font(family="Segoe UI", size=9)
        pad, close_w = s(PAD), s(30)
        canvas: tk.Canvas | None = None
        size = [0, 0]

        def fit(text: str, f: tkfont.Font, limit: int) -> str:
            if f.measure(text) <= limit:
                return text
            while text and f.measure(text + "…") > limit:
                text = text[:-1]
            return text.rstrip() + "…"

        def build(track: str | None) -> None:
            nonlocal canvas
            if canvas is not None:
                canvas.destroy()
            h = s(HEIGHT_TRACK if track else HEIGHT)
            icon_d = s(HEIGHT) - 2 * pad
            sub = fit(track, small, s(MAX_TEXT)) if track else None
            text_w = max(font.measure(self._text), small.measure(sub) if sub else 0)
            w = pad + icon_d + s(10) + text_w + s(14) + close_w
            size[:] = [w, h]
            canvas = tk.Canvas(root, width=w, height=h, bg=KEY, highlightthickness=0, bd=0)
            canvas.pack()

            sep_x = w - close_w
            imgs = {(m, c): ImageTk.PhotoImage(
                        _render(w, h, pad, icon_d, close_w, scale, m, c))
                    for m in (False, True) for c in (False, True)}
            bg_item = canvas.create_image(0, 0, image=imgs[(False, False)], anchor="nw")
            tx = pad + icon_d + s(10)
            if sub:
                canvas.create_text(tx, h / 2 - s(8), text=self._text, font=font,
                                   fill="white", anchor="w")
                canvas.create_text(tx, h / 2 + s(9), text=sub, font=small,
                                   fill=SUBTEXT, anchor="w")
            else:
                canvas.create_text(tx, h / 2, text=self._text, font=font,
                                   fill="white", anchor="w")
            state = {"main": False, "close": False}

            def refresh() -> None:
                canvas.itemconfigure(bg_item, image=imgs[(state["main"], state["close"])])

            def hover_at(x: float) -> None:
                on_close = x >= sep_x
                state["close"], state["main"] = on_close, not on_close
                refresh()
                canvas.configure(cursor="hand2")
                self._on_interaction()

            def leave(_e=None) -> None:
                state["main"] = state["close"] = False
                refresh()

            def click(e) -> None:
                (self._on_close if e.x >= sep_x else self._on_click)()

            canvas.bind("<Motion>", lambda e: hover_at(e.x))
            canvas.bind("<Enter>", lambda e: hover_at(e.x))
            canvas.bind("<Leave>", leave)
            canvas.bind("<Button-1>", click)

        def place() -> None:
            root.update_idletasks()
            left, _t, _r, bottom = _work_area()
            w, h = size
            # Cambiado: ahora posiciona en la esquina inferior IZQUIERDA
            root.geometry(f"{w}x{h}+{left + s(MARGIN)}+{bottom - h - s(MARGIN)}")

        def pump() -> None:
            try:
                while True:
                    cmd, arg = self._cmds.get_nowait()
                    if cmd == "show":
                        build(arg)
                        place()
                        root.deiconify()
                        root.attributes("-topmost", True)
                        root.lift()
                    elif cmd == "hide":
                        root.withdraw()
                    elif cmd == "quit":
                        root.destroy()
                        return
            except queue.Empty:
                pass
            root.after(100, pump)

        root.after(100, pump)
        self._ready.set()
        root.mainloop()