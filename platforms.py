"""Detección de plataformas educativas (v2.0, tarea 2).

Windows (SMTC) no da la URL de lo que suena: solo el app id ("chrome.exe") y los datos del
vídeo (título, artista). La plataforma se deduce de esos textos y de los títulos de las
ventanas del navegador ("Curso: Redes | Campus Virtual - Google Chrome"), comparando palabras
clave sin distinguir mayúsculas ni acentos.

Privacidad (17.3): los textos se comparan en memoria y nunca se guardan, ni se escriben en el
log, ni salen de este módulo; fuera solo sale el identificador de la plataforma ("moodle").
"""
from __future__ import annotations

import ctypes
import logging
import re
import unicodedata
from ctypes import wintypes
from dataclasses import dataclass
from typing import Iterable

from i18n import N_

log = logging.getLogger("platforms")


@dataclass(frozen=True)
class Platform:
    id: str                       # va a las estadísticas: "moodle", "custom:campus ucm"
    name: str                     # para mostrar: "Moodle"
    keywords: tuple[str, ...]     # se buscan como palabras completas en los textos


# Orden = prioridad si varias coinciden (las más concretas primero).
KNOWN_PLATFORMS = (
    Platform("thebigschool", "The Big School", ("the big school", "thebigschool")),
    Platform("udemy", "Udemy", ("udemy",)),
    Platform("coursera", "Coursera", ("coursera",)),
    Platform("edx", "edX", ("edx",)),
    Platform("khan", "Khan Academy", ("khan academy",)),
    Platform("domestika", "Domestika", ("domestika",)),
    Platform("platzi", "Platzi", ("platzi",)),
    Platform("linkedin_learning", "LinkedIn Learning", ("linkedin learning",)),
    Platform("moodle", "Moodle", ("moodle",)),
    Platform("canvas", "Canvas", ("canvas lms", "instructure")),
    Platform("blackboard", "Blackboard", ("blackboard",)),
    Platform("campus", N_("Campus virtual"), ("campus virtual", "aula virtual", "campus online",
                                         "virtual campus")),
    Platform("meet", "Google Meet", ("google meet", "meet google com")),
)
# Clases por videollamada con app de escritorio: no salen en los controles multimedia de
# Windows, así que se miran sus ventanas, y solo cuentan las de una reunión (Teams o Zoom
# tienen ventanas abiertas todo el día: chat, calendario...).
DESKTOP_MEETINGS = {
    "zoom.exe": Platform("zoom", "Zoom", ("zoom meeting", "reunion de zoom", "reunion zoom")),
    "ms-teams.exe": Platform("teams", "Microsoft Teams", ("reunion", "meeting", "llamada",
                                                          "call")),
    "teams.exe": Platform("teams", "Microsoft Teams", ("reunion", "meeting", "llamada", "call")),
}
NAMES = {p.id: p.name for p in (*KNOWN_PLATFORMS, *DESKTOP_MEETINGS.values())}


def normalize(text: str) -> str:
    """Minúsculas, sin acentos y con los signos convertidos en espacios: "Reunión-de ZOOM" ->
    "reunion de zoom". Así "Campus Virtual" casa con "campus  virtual" o "Campus-virtual"."""
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def _contains(haystack: str, keyword: str) -> bool:
    needle = normalize(keyword)
    return bool(needle) and f" {needle} " in f" {haystack} "


def custom_platform(keyword: str) -> Platform:
    return Platform(f"custom:{normalize(keyword)}", keyword, (keyword,))


def classify(texts: Iterable[str], custom: Iterable[str] = ()) -> Platform | None:
    """La plataforma que aparece en `texts` (títulos de vídeo y de ventanas), o None.

    Las palabras clave del usuario (`custom`) tienen prioridad sobre las conocidas.
    """
    haystacks = [normalize(t) for t in texts if t]
    for platform in [*(custom_platform(k) for k in custom), *KNOWN_PLATFORMS]:
        if any(_contains(h, k) for h in haystacks for k in platform.keywords):
            return platform
    return None


# ---- títulos de ventanas (Windows) -----------------------------------------------------------
def window_titles(exe_names: Iterable[str]) -> list[tuple[str, str]]:
    """(ejecutable, título) de las ventanas visibles de los procesos con esos nombres.

    En Chrome y Edge cada ventana se titula con su pestaña activa; con varias ventanas se
    miran todas. Devuelve [] si algo falla (la detección es una ayuda, no imprescindible).
    """
    import psutil

    wanted = {name.lower() for name in exe_names}
    if not wanted:
        return []
    user32 = ctypes.windll.user32
    names: dict[int, str] = {}
    titles: list[tuple[str, str]] = []

    def name_of(pid: int) -> str:
        if pid not in names:
            try:
                names[pid] = psutil.Process(pid).name().lower()
            except (psutil.Error, OSError):
                names[pid] = ""
        return names[pid]

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                exe = name_of(pid.value)
                if exe in wanted:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    titles.append((exe, buf.value))
        return True

    try:
        user32.EnumWindows(visit, 0)
    except OSError:
        log.debug("No se pudieron leer las ventanas", exc_info=True)
        return []
    return titles


def exe_for_app_id(app_id: str) -> str:
    """App id de SMTC -> nombre del ejecutable: "chrome.exe" -> "chrome.exe", "Chrome" ->
    "chrome.exe", "MSEdge" -> "msedge.exe". Las apps de la Store no tienen uno claro: ""."""
    base = app_id.strip().lower().replace("/", "\\").rsplit("\\", 1)[-1]
    if "!" in base:
        return ""
    return base if base.endswith(".exe") else base + ".exe"


def classify_meeting(windows: Iterable[tuple[str, str]]) -> Platform | None:
    """Reunión de Zoom o Teams en esas ventanas (ejecutable, título), o None."""
    for exe, title in windows:
        platform = DESKTOP_MEETINGS.get(exe.lower())
        haystack = normalize(title)
        if platform is not None and any(_contains(haystack, k) for k in platform.keywords):
            return platform
    return None


def detect(video_app_id: str = "", media_texts: Iterable[str] = (),
           custom: Iterable[str] = ()) -> Platform | None:
    """¿Hay ahora una clase? Vídeo del navegador en una plataforma educativa (datos del vídeo +
    títulos de sus ventanas) o una reunión de Zoom o Teams. `video_app_id` = "" si no hay vídeo.
    """
    custom = tuple(custom)
    browser = exe_for_app_id(video_app_id) if video_app_id else ""
    windows = window_titles({browser, *DESKTOP_MEETINGS} - {""})
    if video_app_id:
        texts = [*media_texts, *(title for exe, title in windows if exe == browser)]
        platform = classify(texts, custom)
        if platform is not None:
            return platform
    return classify_meeting(windows)
