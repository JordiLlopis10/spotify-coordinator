"""Píldora flotante tkinter (topmost, sin bordes, en la esquina configurada).

Zona principal: reanudar Spotify. Zona "✕": descartar sin reproducir.
Clic derecho: menú de "No molestar". Aparece y desaparece con AnimationManager.
"""
from __future__ import annotations

import ctypes
import gc
import logging
import queue
import threading
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes
from typing import Any, Callable

from PIL import Image, ImageDraw, ImageTk

from animation_manager import AnimationManager, corner_position, slide_offset
from app_identity import app_icon
from config import AnimationSettings
from dnd_state import DoNotDisturbMode

log = logging.getLogger("ui")

MARGIN = 16
KEY = "#010203"          # color transparente (fuera de la píldora)
# Colores a juego con el dashboard y la ventana de configuración (cristal oscuro, verde-violeta)
BG = "#13151c"
BG_HOVER = "#1b1e28"
BORDER = "#2b2d35"        # borde de 1 px (blanco al 12 % sobre BG)
BORDER_HOVER = "#3a3d47"
GREEN = "#1fbf57"         # degradado del icono: verde arriba a la izquierda...
VIOLET = "#8f7ff0"        # ...violeta abajo a la derecha
GREEN_HOVER = "#2fd46a"
VIOLET_HOVER = "#a396f6"
SEPARATOR = "#2f323b"
CLOSE_FG = "#9aa0ad"
CLOSE_HOVER_BG = "#2a2e3a"
HEIGHT = 36
HEIGHT_TRACK = 46     # con segunda línea (canción)
MAX_TEXT = 240         # ancho máximo del texto en px a 96 dpi
SUBTEXT = "#b9bcc6"
PAD = 6
SLIDE_DISTANCE = 60    # px a 96 dpi


def _work_area() -> tuple[int, int, int, int]:
    """Área de trabajo (sin barra de tareas): left, top, right, bottom."""
    rect = wintypes.RECT()
    SPI_GETWORKAREA = 0x0030
    if ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        return rect.left, rect.top, rect.right, rect.bottom
    user32 = ctypes.windll.user32
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def _gradient_disc(size: int, start: str, stop: str) -> Image.Image:
    """Círculo con degradado diagonal (de arriba a la izquierda a abajo a la derecha)."""
    a, b = Image.new("RGB", (size, size), start), Image.new("RGB", (size, size), stop)
    down = Image.linear_gradient("L")                # 0 arriba -> 255 abajo
    right = down.transpose(Image.Transpose.ROTATE_90)  # 0 a la izquierda -> 255 a la derecha
    ramp = Image.blend(down, right, 0.5).resize((size, size))  # (x + y) / 2: en diagonal
    disc = Image.composite(b, a, ramp).convert("RGBA")
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    disc.putalpha(mask)
    return disc


def _render(w: int, h: int, pad: int, icon_d: int, close_w: int, scale: float,
            main_hover: bool, close_hover: bool) -> Image.Image:
    """Píldora con antialiasing: se dibuja a SS× y se reduce (tk Canvas no suaviza)."""
    SS = 8
    img = Image.new("RGBA", (w * SS, h * SS), (1, 2, 3, 0))
    d = ImageDraw.Draw(img)
    hover = main_hover or close_hover
    # borde de 1 px (a escala) y el cristal oscuro dentro
    d.rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), radius=h * SS // 2,
                        fill=BORDER_HOVER if hover else BORDER)
    b = max(SS, int(scale * SS))
    d.rounded_rectangle((b, b, w * SS - 1 - b, h * SS - 1 - b), radius=h * SS // 2 - b,
                        fill=BG_HOVER if hover else BG)
    # icono: círculo verde-violeta + triángulo de play
    top = (h - icon_d) / 2
    disc = _gradient_disc(icon_d * SS, *((GREEN_HOVER, VIOLET_HOVER) if main_hover
                                         else (GREEN, VIOLET)))
    img.alpha_composite(disc, (int(pad * SS), int(top * SS)))
    cx, cy, k = (pad + icon_d / 2) * SS, h * SS / 2, icon_d * 0.22 * SS
    d.polygon([(cx - k * 0.7, cy - k * 1.3), (cx - k * 0.7, cy + k * 1.3), (cx + k * 1.3, cy)],
              fill="white")
    # separador y botón ✕
    sep = (w - close_w) * SS
    d.line((sep, (top + 4 * scale) * SS, sep, (top + icon_d - 4 * scale) * SS), fill=SEPARATOR,
           width=max(SS, int(scale * SS)))
    x1, y1 = sep + 3 * scale * SS, (top + scale) * SS
    x2, y2 = (w - 7 * scale) * SS, (top + icon_d - scale) * SS
    if close_hover:
        d.ellipse((x1, y1, x2, y2), fill=CLOSE_HOVER_BG)
    mx, my, k = (x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) * 0.18
    fg = "white" if close_hover else CLOSE_FG
    lw = int(1.6 * SS * scale)
    d.line((mx - k, my - k, mx + k, my + k), fill=fg, width=lw)
    d.line((mx - k, my + k, mx + k, my - k), fill=fg, width=lw)
    # reducir con LANCZOS y aplanar sobre el color clave (lo que queda fuera es transparente)
    small = img.resize((w, h), Image.LANCZOS)
    final = Image.new("RGB", (w, h), KEY)
    final.paste(small, (0, 0), small)
    return final


class ButtonUI:
    """Ejecuta Tk en su propio hilo; show()/hide() son seguras desde cualquier hilo."""

    def __init__(self, text: str, on_click: Callable[[], None],
                 on_close: Callable[[], None],
                 on_interaction: Callable[[], None], *,
                 position: str = "bottom_left",
                 animation: AnimationSettings | None = None,
                 on_dnd: Callable[[DoNotDisturbMode], None] | None = None,
                 dnd_options: list[tuple[str, DoNotDisturbMode]] | None = None) -> None:
        """`on_dnd(modo)` se llama (en el hilo de Tk) al elegir una opción de `dnd_options`
        en el menú del clic derecho; sin `on_dnd` no hay menú."""
        self._text = text.lstrip("▶ ").strip() or text
        self._on_click = on_click
        self._on_close = on_close
        self._on_interaction = on_interaction
        self._position = position
        self._animation = animation or AnimationSettings(type="none")
        self._on_dnd = on_dnd
        self._dnd_options = dnd_options or []
        self._cmds: queue.Queue[tuple[str, Any]] = queue.Queue()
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

    def stop(self, timeout: float = 3.0) -> None:
        """Cierra el botón (y las ventanas hijas) y espera a que termine el hilo de Tk."""
        self._cmds.put(("quit", None))
        if self._thread.is_alive() and self._thread is not threading.current_thread():
            self._thread.join(timeout)

    def call(self, fn: Callable[[tk.Tk], None]) -> None:
        """Ejecuta `fn(root)` en el hilo de Tk (diálogos, ventana de configuración...)."""
        self._cmds.put(("call", fn))

    def configure(self, *, text: str | None = None, position: str | None = None,
                  animation: AnimationSettings | None = None) -> None:
        """Cambia texto/posición/animación en caliente; se aplica a la siguiente aparición."""
        self._cmds.put(("config", (text, position, animation)))

    # ---- hilo de Tk -----------------------------------------------------
    def _run(self) -> None:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass
        root = tk.Tk()
        root.withdraw()
        try:  # el icono de la app (no el de Python) en las ventanas Tk que se abran
            root.iconbitmap(default=str(app_icon()))
        except (tk.TclError, OSError):
            pass
        # Por defecto Tk escribe los errores de callbacks en stderr, que con pythonw no existe.
        root.report_callback_exception = lambda kind, value, tb: log.error(
            "Error en la interfaz", exc_info=(kind, value, tb))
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
        anim = AnimationManager(self._animation)
        menu = self._build_menu(root)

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
            if menu is not None:
                canvas.bind("<Button-3>", popup)

        def popup(e) -> None:
            self._on_interaction()
            try:
                menu.tk_popup(e.x_root, e.y_root)
            finally:
                menu.grab_release()

        def place() -> tuple[int, int]:
            root.update_idletasks()
            w, h = size
            x, y = corner_position(self._position, w, h, _work_area(), s(MARGIN))
            root.geometry(f"{w}x{h}+{x}+{y}")
            return x, y

        def offset() -> tuple[int, int]:
            return slide_offset(self._position, s(SLIDE_DISTANCE))

        def pump() -> None:
            try:
                while True:
                    cmd, arg = self._cmds.get_nowait()
                    if cmd == "show":
                        anim.cancel()
                        build(arg)
                        x, y = place()
                        # aplica ya el primer fotograma (transparente/desplazado) y luego se muestra
                        anim.animate_show(root, x, y, lambda: None, offset())
                        root.deiconify()
                        root.attributes("-topmost", True)
                        root.lift()
                    elif cmd == "hide":
                        if root.winfo_viewable():
                            anim.animate_hide(root, root.withdraw, offset())
                    elif cmd == "config":
                        text, position, animation = arg
                        if text is not None:
                            self._text = text.lstrip("▶ ").strip() or text
                        if position is not None:
                            self._position = position
                        if animation is not None:
                            self._animation = animation
                            anim.update_config(animation)
                    elif cmd == "call":
                        try:
                            arg(root)
                        except Exception:
                            log.exception("Error en una tarea del hilo de Tk")
                    elif cmd == "quit":
                        anim.cancel()
                        root.destroy()
                        return
            except queue.Empty:
                pass
            root.after(100, pump)

        root.after(100, pump)
        self._ready.set()
        root.mainloop()
        # Liberar aquí, en el hilo de Tk, todo lo que toca Tcl (raíz, fuentes, imágenes y los
        # closures que las referencian). Si lo recolectara el hilo principal al salir, Tcl
        # abortaría el proceso: "Tcl_AsyncDelete: async handler deleted by the wrong thread".
        root = canvas = font = small = anim = menu = None
        build = place = pump = popup = offset = fit = None  # noqa: F841
        gc.collect()

    def _build_menu(self, root: tk.Tk) -> tk.Menu | None:
        if self._on_dnd is None or not self._dnd_options:
            return None
        menu = tk.Menu(root, tearoff=False)
        menu.add_command(label="No molestar", state="disabled")
        menu.add_separator()
        for label, mode in self._dnd_options:
            menu.add_command(label=label, command=lambda m=mode: self._on_dnd(m))
        return menu
