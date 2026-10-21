"""Píldora flotante tkinter (topmost, sin bordes, abajo a la derecha).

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
PAD = 6


def _work_area() -> tuple[int, int, int, int]:
    """Área de trabajo (sin barra de tareas): left, top, right, bottom."""
    rect = wintypes.RECT()
    SPI_GETWORKAREA = 0x0030
    if ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        return rect.left, rect.top, rect.right, rect.bottom
    user32 = ctypes.windll.user32
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def _rounded(canvas: tk.Canvas, x1, y1, x2, y2, r, **kw) -> int:
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(pts, smooth=True, **kw)


class ButtonUI:
    """Ejecuta Tk en su propio hilo; show()/hide() son seguras desde cualquier hilo."""

    def __init__(self, text: str, on_click: Callable[[], None],
                 on_close: Callable[[], None],
                 on_interaction: Callable[[], None]) -> None:
        self._text = text.lstrip("▶ ").strip() or text
        self._on_click = on_click
        self._on_close = on_close
        self._on_interaction = on_interaction
        self._cmds: queue.Queue[str] = queue.Queue()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="tk-ui", daemon=True)

    def start(self) -> None:
        self._thread.start()
        self._ready.wait(5)

    def show(self) -> None:
        self._cmds.put("show")

    def hide(self) -> None:
        self._cmds.put("hide")

    def stop(self) -> None:
        self._cmds.put("quit")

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
        h, pad = s(HEIGHT), s(PAD)
        icon_d = h - 2 * pad
        text_w = font.measure(self._text)
        close_w = s(30)
        w = pad + icon_d + s(10) + text_w + s(14) + close_w

        canvas = tk.Canvas(root, width=w, height=h, bg=KEY, highlightthickness=0, bd=0)
        canvas.pack()

        radius = h // 2
        pill = _rounded(canvas, 0, 0, w, h, radius, fill=BG, tags=("main",))
        cx, cy = pad + icon_d / 2, h / 2
        circle = canvas.create_oval(pad, pad, pad + icon_d, h - pad, fill=GREEN,
                                    outline="", tags=("main",))
        t = icon_d * 0.22  # triángulo de "play" centrado ópticamente
        canvas.create_polygon(cx - t * 0.7, cy - t * 1.3, cx - t * 0.7, cy + t * 1.3,
                              cx + t * 1.3, cy, fill="white", outline="", tags=("main",))
        canvas.create_text(pad + icon_d + s(10), cy, text=self._text, font=font,
                           fill="white", anchor="w", tags=("main",))
        sep_x = w - close_w
        canvas.create_line(sep_x, pad + s(3), sep_x, h - pad - s(3), fill="#3a3a3a",
                           tags=("main",))
        close_bg = canvas.create_oval(sep_x + s(3), pad + s(1), w - s(7), h - pad - s(1),
                                      fill=BG, outline="", tags=("close",))
        close_txt = canvas.create_text((sep_x + s(3) + w - s(7)) / 2, cy, text="✕",
                                       font=tkfont.Font(family="Segoe UI Symbol", size=9),
                                       fill=CLOSE_FG, tags=("close",))

        def set_main(hover: bool) -> None:
            canvas.itemconfigure(pill, fill=BG_HOVER if hover else BG)
            canvas.itemconfigure(circle, fill=GREEN_HOVER if hover else GREEN)

        def set_close(hover: bool) -> None:
            canvas.itemconfigure(close_bg, fill=CLOSE_HOVER_BG if hover else BG_HOVER_IF_MAIN[0])
            canvas.itemconfigure(close_txt, fill="white" if hover else CLOSE_FG)

        BG_HOVER_IF_MAIN = [BG]

        def enter_main(_e=None) -> None:
            BG_HOVER_IF_MAIN[0] = BG_HOVER
            set_main(True)
            canvas.configure(cursor="hand2")
            self._on_interaction()

        def leave_main(_e=None) -> None:
            BG_HOVER_IF_MAIN[0] = BG
            set_main(False)
            canvas.itemconfigure(close_bg, fill=BG)

        def enter_close(_e=None) -> None:
            set_close(True)
            canvas.configure(cursor="hand2")
            self._on_interaction()

        def leave_close(_e=None) -> None:
            set_close(False)

        canvas.tag_bind("main", "<Enter>", enter_main)
        canvas.tag_bind("main", "<Leave>", leave_main)
        canvas.tag_bind("main", "<Motion>", lambda _e: self._on_interaction())
        canvas.tag_bind("main", "<Button-1>", lambda _e: self._on_click())
        canvas.tag_bind("close", "<Enter>", enter_close)
        canvas.tag_bind("close", "<Leave>", leave_close)
        canvas.tag_bind("close", "<Button-1>", lambda _e: self._on_close())

        def place() -> None:
            root.update_idletasks()
            _l, _t, right, bottom = _work_area()
            root.geometry(f"{w}x{h}+{right - w - s(MARGIN)}+{bottom - h - s(MARGIN)}")

        def pump() -> None:
            try:
                while True:
                    cmd = self._cmds.get_nowait()
                    if cmd == "show":
                        leave_main()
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
